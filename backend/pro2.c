/* Nintendo Switch 2 Pro input payloads. See docs/pro2.md for field references.
 * No I/O, allocation, pairing, credentials or implicit controller state. */
#include "pro2.h"
#include <string.h>

size_t pro2_size(void) { return sizeof(Pro2); }

bool pro2_configure(Pro2 *state, const uint8_t *map, size_t size,
                    unsigned deadzone, unsigned threshold) {
    if (!state || !map || size != DS_INPUTS || deadzone > 64 || threshold > 100)
        return false;
    for (size_t i = 0; i < size; i++)
        if (map[i] >= PRO2_TARGETS) return false;
    Pro2 next = {.controls = {.mapped = true, .threshold = threshold}, .deadzone = deadzone};
    memcpy(next.controls.map.to, map, DS_INPUTS);
    *state = next;
    return true;
}

bool pro2_tune(Pro2 *state, const uint8_t *values, size_t size) {
    return state && ds_tuning(&state->controls.tuning, values, size);
}

static void le32(uint8_t *dst, uint32_t value) {
    for (int i = 0; i < 4; ++i) dst[i] = (uint8_t)(value >> (8*i));
}

/* Keep the legacy transfer function bit-for-bit when no overrides are set.
 * A custom response rescales the usable travel after the dead zone. */
static uint16_t axis(int delta, int positive, const Pro2 *s, unsigned side) {
    const DsTuning *t = &s->controls.tuning;
    int zone = t->zone[side] ? t->zone[side] : (int)s->deadzone;
    int distance = delta < 0 ? -delta : delta;
    int span = delta > 0 ? positive : 255 - positive;
    int end = delta > 0 ? 2047 : 2048;
    if (distance < zone) return 2048;
    if (t->zone[side] || t->curve[side]) {
        distance -= zone;
        span -= zone;
    }
    int value = distance * end / span;
    int bend = value * (end - value) / end;
    if (t->curve[side] == 1) value -= bend;
    if (t->curve[side] == 2) value += bend;
    return (uint16_t)(delta > 0 ? 2048 + value : 2048 - value);
}

static void stick(uint8_t *p, const uint8_t *xy, const Pro2 *s, unsigned side) {
    uint16_t x = axis(xy[0]-128, 127, s, side);
    uint16_t y = axis(128-xy[1], 128, s, side);
    p[0] = (uint8_t)x;
    p[1] = (uint8_t)((x >> 8) | (y << 4));
    p[2] = (uint8_t)(y >> 4);
}

static int16_t gyro(int raw) {
    /* Widen before rescaling so fractional degrees are preserved. */
    int64_t precise = (int64_t)raw * 936 * 32767 / (13371 * 2000);
    return precise > 32767 ? 32767 :
           precise < -32768 ? -32768 : (int16_t)precise;
}

/* Switch 1 gyro counts to radians per second. */
static const float RADIANS = 936.0f / 13371.0f * 0.01745329252f;

/* A resting gyro still reports a few counts. Learn that offset while the pad
 * lies still so the orientation does not drift. */
static void settle(Pro2 *s, const int16_t *rate) {
    bool calm = true;
    for (unsigned i = 0; i < 3; ++i) {
        int change = rate[i] - s->before[i];
        s->before[i] = rate[i];
        if (change < -6 || change > 6 || rate[i] < -40 || rate[i] > 40) calm = false;
    }
    s->still = calm ? s->still + 1 : 0;
    if (s->still < 32) return;
    for (unsigned i = 0; i < 3; ++i) s->bias[i] += ((float)rate[i] - s->bias[i]) / 64;
}

/* Body-frame step of q' = q * omega / 2, renormalised without a square root. */
static void rotate(float q[4], const float w[3], float seconds) {
    float x = q[0], y = q[1], z = q[2], r = q[3], h = seconds / 2;
    q[0] += h * (r * w[0] + y * w[2] - z * w[1]);
    q[1] += h * (r * w[1] - x * w[2] + z * w[0]);
    q[2] += h * (r * w[2] + x * w[1] - y * w[0]);
    q[3] += h * (-x * w[0] - y * w[1] - z * w[2]);
    float n = q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3];
    float fix = 1.5f - 0.5f * n;
    fix *= 1.5f - 0.5f * n * fix * fix;
    for (unsigned i = 0; i < 4; ++i) q[i] *= fix;
}

static uint32_t slot(float value, float range) {
    float scaled = (value * 0.70710678f + 0.5f) * range;
    if (scaled <= 0) return 0;
    return scaled >= range - 1 ? (uint32_t)range - 1 : (uint32_t)(scaled + 0.5f);
}

/* The largest of w, x, y, z is left out and the other three follow in cyclic
 * order. The choice only moves when a sent component would leave its range. */
static void orientation(Pro2 *s, uint8_t *p) {
    const float wire[4] = {s->turn[3], s->turn[0], s->turn[1], s->turn[2]};
    unsigned out = s->chart & 3;
    bool outside = false;
    for (unsigned i = 0; i < 4; ++i) {
        float size = wire[i] < 0 ? -wire[i] : wire[i];
        if (i != out && size > 0.70710678f) outside = true;
    }
    for (unsigned i = 0; outside && i < 4; ++i)
        if (wire[i] * wire[i] > wire[out] * wire[out]) out = i;
    s->chart = out;
    float sign = wire[out] < 0 ? -1 : 1;
    uint32_t a = slot(wire[(out + 1) & 3] * sign, 67108864.0f);
    uint32_t b = slot(wire[(out + 2) & 3] * sign, 33554432.0f);
    uint32_t c = slot(wire[(out + 3) & 3] * sign, 16777216.0f) | out << 24;
    le32(p + 5, a);
    le32(p + 9, b);
    p[13] = (uint8_t)c;
    p[14] = (uint8_t)(c >> 8);
    p[15] = (uint8_t)(c >> 16);
    p[4] = (uint8_t)(c >> 24);
}

/* One tick is 1250 us. A long pause adds no rotation. Axes turn from the
 * Switch 1 frame to the Pro 2 frame: pitch, roll, yaw. Layout and scale follow
 * notsosaelin/PicoSwitch2 (Apache-2.0), verified there on a console. */
static void motion30(Pro2 *s, const DsInput *in, uint32_t stamp, uint8_t *p) {
    if (memcmp(s->last_gyro, s->controls.tuning.gyro, 3)) {
        memcpy(s->last_gyro, s->controls.tuning.gyro, 3);
        memset(s->bias, 0, sizeof(s->bias));
        s->still = 0;
        s->tracking = false;
    }
    uint32_t dt = stamp - s->last_us; /* unsigned subtraction handles rollover */
    if (!s->tracking || dt > 100000) dt = 0;
    if (!s->tracking && !s->turn[0] && !s->turn[1] && !s->turn[2]) s->turn[3] = 1;
    s->tracking = true;
    s->last_us = stamp;
    settle(s, in->motion + 3);
    const float rate[3] = {
        -((float)in->motion[4] - s->bias[1]) * RADIANS,
        ((float)in->motion[3] - s->bias[0]) * RADIANS,
        ((float)in->motion[5] - s->bias[2]) * RADIANS,
    };
    for (uint32_t left = dt; left;) {
        uint32_t step = left > 4000 ? 4000 : left;
        rotate(s->turn, rate, (float)step / 1000000.0f);
        left -= step;
    }
    unsigned ticks = (dt + 625) / 1250;
    ticks = ticks < 1 ? 1 : ticks > 15 ? 15 : ticks;
    s->tick = (s->tick + ticks) & 4095u;
    memset(p, 0, 30);
    p[0] = (uint8_t)s->tick;
    p[1] = (uint8_t)((s->tick >> 8) | (ticks << 4));
    p[3] = 0x0c;
    orientation(s, p);
    const int32_t force[3] = {-in->motion[1], in->motion[0], in->motion[2]};
    for (unsigned i = 0; i < 3; ++i) {
        int64_t scaled = (int64_t)force[i] * 68963;
        le32(p + 16 + 4 * i, (uint32_t)(scaled > INT32_MAX ? INT32_MAX : scaled < INT32_MIN ? INT32_MIN : scaled));
    }
    p[29] = 2;
}

/* Two groups of three subframes. Keep each band's peak across both sides.
 * DualSense compatibility motors cannot reproduce HD waveform frequencies. */
bool pro2_rumble(const uint8_t *data, size_t size, unsigned gain, DsEffects *out) {
    if (!data || !out || size != 33 || gain > 100 || data[0] != 0 ||
        (data[1] & 0xf0) != 0x50 || (data[17] & 0xf0) != 0x50) return false;
    unsigned high = 0, low = 0;
    for (unsigned side = 0; side < 2; ++side) {
        for (unsigned frame = 0; frame < 3; ++frame) {
            const uint8_t *p = data + 2 + side*16 + frame*5;
            unsigned h = (p[1] >> 2) | ((p[2] & 15u) << 6);
            unsigned l = (p[3] >> 6) | (p[4] << 2);
            if (h > high) high = h;
            if (l > low) low = l;
        }
    }
    out->low = (uint8_t)((low * gain * 255 + 51150) / 102300);
    out->high = (uint8_t)((high * gain * 255 + 51150) / 102300);
    return true;
}

void pro2_native(Pro2 *s, const DsInput *in, uint32_t stamp, uint8_t n[63]) {
    uint8_t face = in->buttons[0] >> 4, side = in->buttons[1], system = in->buttons[2];
    static const uint8_t hat[9] = {8,10,2,3,1,5,4,12,0};
    uint8_t dpad = hat[in->buttons[0] & 15]; /* ds_route normalizes hat to 0..8 */
    memset(n, 0, PRO2_REPORT_SIZE);
    n[0] = (uint8_t)s->count++;
    unsigned bars = in->battery >> 5;
    n[1] = (uint8_t)((bars > 4 ? 9 : (bars * 9 + 2)/4) << 2);
    if (in->battery & 16) n[1] |= 3;
    n[2] = ((face & 1) << 2) | ((face & 6) >> 1) | (face & 8) |
           ((side & 2) << 3) | ((side & 8) << 2) | ((side & 32) << 1) | (side & 128);
    n[3] = dpad | ((side & 1) << 4) | ((side & 4) << 3) |
           ((side & 16) << 2) | ((side & 64) << 1);
    n[4] = system;
    stick(n + 5, in->sticks, s, 0);
    stick(n + 8, in->sticks + 2, s, 1);
    n[11] = 0x30;
    if (in->extended) {
        n[14] = 30;
        motion30(s, in, stamp, n + 15);
    } else {
        s->tracking = false;
    }
}

void pro2_input(Pro2 *s, DsInput in, uint32_t stamp, uint8_t n[63], uint8_t c[63]) {
    uint8_t extra = ds_route(&s->controls, &in);
    in.buttons[2] |= extra;
    memset(c, 0, PRO2_REPORT_SIZE);
    le32(c, s->count);
    pro2_native(s, &in, stamp, n);
    uint8_t face = in.buttons[0] >> 4, side = in.buttons[1], system = in.buttons[2];
    uint8_t dpad = n[3] & 15;
    c[4] = (face & 1) | ((face & 8) >> 2) | ((face & 6) << 1) |
           ((side & 2) << 5) | ((side & 8) << 4);
    c[5] = ((side >> 4) & 3) | ((side & 128) >> 5) | ((side & 64) >> 3) |
           ((system & 3) << 4) | ((extra & 16) << 2);
    c[6] = (dpad & 1) | ((dpad & 8) >> 2) | ((dpad & 6) << 1) |
           ((side & 1) << 6) | ((side & 4) << 5);
    c[7] = (extra & 12) >> 2;
    memcpy(c + 10, n + 5, 6);
    c[41] = 1;
    if (in.extended) {
        le32(c + 42, stamp);
        for (int i=0; i<6; i++) {
            uint16_t value = (uint16_t)(i < 3 ? in.motion[i] : gyro(in.motion[i]));
            c[48 + 2*i] = (uint8_t)value;
            c[49 + 2*i] = (uint8_t)(value >> 8);
        }
    }
}

bool pro2_frame(Pro2 *state, const uint8_t *packet, size_t size, uint32_t stamp,
                  uint8_t *out, size_t capacity) {
    DsInput in;
    if (!state || !packet || !out || capacity < PRO2_REPORT_SIZE ||
        !state->controls.mapped || !ds_decode(packet, size, &in)) return false;
    uint8_t common[PRO2_REPORT_SIZE];
    pro2_input(state, in, stamp, out, common);
    return true;
}

bool pro2_preview(Pro2 *state, const uint8_t *packet, size_t size,
                  uint8_t *out, size_t capacity) {
    return pro2_frame(state, packet, size, 0, out, capacity);
}

/* Exercise one physical input offline. Do not retain gestures between probes. */
bool pro2_example(Pro2 *state, unsigned source, uint8_t *out, size_t capacity) {
    if (!state || !state->controls.mapped || !out || capacity < PRO2_REPORT_SIZE ||
        source >= DS_INPUTS) return false;
    Pro2 probe = *state;
    probe.controls.clicked = false;
    probe.controls.pressed = 0;
    DsInput in = {.extended=true, .sticks={128,128,128,128}, .buttons={8,0,0}};
    if (probe.controls.tuning.center[0]) memcpy(in.sticks, probe.controls.tuning.center, 4);
    static const uint8_t shoulders[] = {64,128,16,32,1,2,4,8};
    if (source == 0 || source == 19 || source == 20) {
        in.buttons[2] = 2;
        in.zone = source == 0 ? 0 : source == 19 ? -1 : 1;
    } else if (source <= 8) {
        in.buttons[1] = shoulders[source-1];
        if (source >= 7) in.travel[source-7] = 255;
    } else if (source <= 12) {
        const uint8_t face[] = {64,32,128,16};
        in.buttons[0] |= face[source-9];
    } else if (source == 13) in.buttons[2] = 1;
    else if (source == 14) in.mute = true;
    else if (source <= 18) in.buttons[0] = (uint8_t)((source - 15)*2);
    else {
        unsigned dir = (source-21)%4;
        in.sticks[2*((source-21)/4) + !(dir & 1)] = dir == 1 || dir == 2 ? 255 : 0;
    }
    uint8_t common[PRO2_REPORT_SIZE];
    pro2_input(&probe, in, 0, out, common);
    return true;
}
