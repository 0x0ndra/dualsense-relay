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

static void le32(uint8_t *dst, uint32_t value) {
    for (int i = 0; i < 4; ++i) dst[i] = (uint8_t)(value >> (8*i));
}

static uint16_t axis(int delta, int positive, int deadzone) {
    if (delta > -deadzone && delta < deadzone) return 2048;
    return (uint16_t)(2048 + (delta > 0 ? delta * 2047 / positive : delta * 2048 / (255-positive)));
}

static void stick(uint8_t *p, const uint8_t *xy, int deadzone) {
    uint16_t x = axis(xy[0]-128, 127, deadzone);
    uint16_t y = axis(128-xy[1], 128, deadzone);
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

/* One tick is 1250 us. Carry fractional ticks between reports. A long pause
 * starts a fresh interval instead of integrating stale rotation. */
static void motion30(Pro2 *s, const DsInput *in, uint32_t stamp, uint8_t *p) {
    uint32_t dt = stamp - s->last_us; /* unsigned subtraction handles rollover */
    unsigned ticks = 1;
    if (s->tracking && dt <= 18000) {
        dt += s->remainder;
        ticks = dt / 1250;
        s->remainder = dt % 1250;
    } else {
        s->remainder = 0;
    }
    s->tracking = true;
    s->last_us = stamp;
    s->tick = (s->tick + ticks) & 4095u;
    p[0] = (uint8_t)s->tick;
    p[1] = (uint8_t)((s->tick >> 8) | (ticks << 4));
    for (unsigned i = 0; i < 3; ++i) {
        int64_t change = (int64_t)in->motion[3+i] * ticks * 936 * INT64_C(4294967296);
        s->phase[i] += (uint32_t)(change / (INT64_C(13371) * 360 * 800));
        le32(p + 4 + 4*i, s->phase[i]);
        le32(p + 16 + 4*i, (uint32_t)in->motion[i] << 16);
    }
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

void pro2_input(Pro2 *s, DsInput in, uint32_t stamp, uint8_t n[63], uint8_t c[63]) {
    uint8_t extra = ds_route(&s->controls, &in);
    uint8_t face = in.buttons[0] >> 4, side = in.buttons[1], system = in.buttons[2];
    static const uint8_t hat[9] = {8,10,2,3,1,5,4,12,0};
    uint8_t dpad = hat[in.buttons[0] & 15]; /* ds_route normalizes hat to 0..8 */
    memset(n, 0, PRO2_REPORT_SIZE);
    memset(c, 0, PRO2_REPORT_SIZE);
    n[0] = (uint8_t)s->count;
    le32(c, s->count++);
    unsigned bars = in.battery >> 5;
    n[1] = (uint8_t)((bars > 4 ? 9 : (bars * 9 + 2)/4) << 2);
    if (in.battery & 16) n[1] |= 3;
    n[2] = ((face & 1) << 2) | ((face & 6) >> 1) | (face & 8) |
           ((side & 2) << 3) | ((side & 8) << 2) | ((side & 32) << 1) | (side & 128);
    n[3] = dpad | ((side & 1) << 4) | ((side & 4) << 3) |
           ((side & 16) << 2) | ((side & 64) << 1);
    n[4] = (system & 3) | extra;
    stick(n + 5, in.sticks, s->deadzone);
    stick(n + 8, in.sticks + 2, s->deadzone);
    n[11] = 0x30;
    if (in.extended) {
        n[14] = 30;
        motion30(s, &in, stamp, n + 15);
    } else {
        s->tracking = false;
    }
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
