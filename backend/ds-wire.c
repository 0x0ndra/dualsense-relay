#include "ds-wire.h"
#include <string.h>

/* Bluetooth HIDP transaction (0xa1/0xa2) is included in the Sony CRC. */
static uint32_t crc32_hid(const uint8_t *p, size_t length) {
    uint32_t crc = UINT32_MAX;
    for (size_t i = 0; i < length; ++i) {
        crc ^= p[i];
        for (int bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0);
    }
    return ~crc;
}

static int read16(const uint8_t *p) {
    return (int16_t)(p[0] | p[1] << 8);
}

static void put32(uint8_t *p, uint32_t n) {
    for (int i = 0; i < 4; ++i) p[i] = (uint8_t)(n >> (8 * i));
}

bool ds_decode(const uint8_t *p, size_t size, DsInput *input) {
    if (size < 11 || p[0] != 0xa1) return false;
    bool extended = p[1] == 0x31;
    if (extended) {
        if (size != DS_PACKET_SIZE) return false;
        uint8_t checksum[4];
        put32(checksum, crc32_hid(p, 75));
        if (memcmp(checksum, p + 75, 4)) return false;
    } else if (p[1] != 0x01) return false;

    const uint8_t *d = p + (extended ? 3 : 2);
    *input = (DsInput){.extended = extended};
    memcpy(input->sticks, d, 4);
    memcpy(input->buttons, d + (extended ? 7 : 4), 3);
    if (!extended) return true;

    input->mute = (d[9] & 4) != 0;
    input->travel[0] = d[4];
    input->travel[1] = d[5];
    /* Two four-byte contact records in the common DualSense input report.
     * Only a single valid finger can turn a physical click into a shortcut. */
    const uint8_t *first = d + 32, *second = first + 4;
    if ((first[0] ^ second[0]) & 0x80) {
        const uint8_t *point = first[0] & 0x80 ? second : first;
        unsigned x = point[1] | ((point[2] & 15u) << 8);
        unsigned y = (point[2] >> 4) | (point[3] << 4);
        if (x < 1920 && y < 1080) input->zone = x < 640 ? -1 : x < 1280 ? 0 : 1;
    }
    unsigned level = d[52] & 15, status = d[52] >> 4;
    if (status == 2 || level > 10) level = 10;
    input->battery = (uint8_t)((level * 4 + 9) / 10 << 5);
    if (status == 1) input->battery |= 0x10;

    /* DS (+right,+up,+towards player) -> Pro (-Z,-X,+Y).
     * Nominal scales: 8192 -> 4096 counts/g and 16 -> 13371/936 counts/(deg/s). */
    static const int axis[3] = {2, 0, 1};
    for (int i = 0; i < 3; ++i) {
        int sign = i == 2 ? 1 : -1;
        input->motion[i] = sign * read16(d + 21 + 2 * axis[i]) / 2;
        input->motion[3+i] = sign * read16(d + 15 + 2 * axis[i]) * 13371 / (16 * 936);
    }
    return true;
}

/* One hop only. Sources 0..13 use their default destinations, 14 is
 * microphone, 15..18 the hat, 19/20 outer clicks, 21..28 stick directions.
 * Stick direction order is up, right, down, left on each stick. */
bool ds_map_parse(DsMap *map, const char *text) {
    if (!text) return false;
    DsMap next;
    for (unsigned i = 0; i < DS_INPUTS; ++i) {
        if (*text < '0' || *text > '9') return false;
        int n = *text++ - '0';
        if (*text >= '0' && *text <= '9') n = n * 10 + (*text++ - '0');
        if (n >= DS_SHORTCUTS || *text++ != (i == DS_INPUTS-1 ? 0 : ',')) return false;
        next.to[i] = n;
    }
    *map = next;
    return true;
}

bool ds_tuning(DsTuning *out, const uint8_t *values, size_t size) {
    if (!out || !values || size != sizeof(*out)) return false;
    for (unsigned i = 0; i < size; ++i) {
        unsigned low = i < 4 ? 96 : i < 7 ? 64 : 0;
        unsigned high = i < 4 ? 160 : i < 7 ? 192 : i < 9 ? 48 : 2;
        if (values[i] < low || values[i] > high) return false;
    }
    memcpy(out, values, size);
    return true;
}

/* Recenter physical inputs before remapping. Scale each half independently
 * to keep both endpoints reachable without filtering or extra frames. */
static void calibrate(const DsTuning *t, DsInput *in) {
    for (int i = 0; i < 4; ++i) {
        int c = t->center[i], x = in->sticks[i];
        if (c == 128) continue;
        int span = x < c ? c : 255 - c;
        int distance = x < c ? c - x : x - c;
        int scaled = (distance * (x < c ? 128 : 127) + span / 2) / span;
        in->sticks[i] = (uint8_t)(x < c ? 128 - scaled : 128 + scaled);
    }
    if (in->extended)
        for (int i = 0; i < 3; ++i)
            in->motion[3+i] -= (int)t->gyro[i] - 128;
}

static const uint8_t masks[14][3] = {
    [DS_CAPTURE]={0,0,2}, [DS_L3]={0,64,0}, [DS_R3]={0,128,0},
    [DS_MINUS]={0,16,0}, [DS_PLUS]={0,32,0}, [DS_L]={0,1,0}, [DS_R]={0,2,0},
    [DS_ZL]={0,4,0}, [DS_ZR]={0,8,0}, [DS_A]={64,0,0}, [DS_B]={32,0,0},
    [DS_X]={128,0,0}, [DS_Y]={16,0,0}, [DS_HOME]={0,0,1}
};

/* The last three destinations are available only in the Pro 2 encoder.
 * Classic parsing and the stored DS_MAP vocabulary stay unchanged. */
uint8_t ds_route(DsControls *ctl, DsInput *input) {
    if (ctl->tuning.center[0]) calibrate(&ctl->tuning, input);
    if (!input->extended) {
        ctl->clicked = false;
        ctl->pressed = 0;
    }
    if (input->extended && ctl->threshold) {
        /* Release a little below the activation point to avoid chatter.
         * Keep at least one unit of release travel at low settings. */
        unsigned on = (ctl->threshold * 255 + 99) / 100;
        unsigned off = on > 10 ? on - 10 : (on + 1) / 2;
        for (unsigned i = 0; i < 2; ++i) {
            uint8_t bit = 4u << i;
            unsigned limit = ctl->pressed & bit ? off : on;
            if (input->travel[i] >= limit) ctl->pressed |= bit;
            else ctl->pressed &= ~bit;
        }
        input->buttons[1] = (input->buttons[1] & ~12u) | ctl->pressed;
    }
    const DsMap defaults = {{0,1,2,3,4,5,6,7,8,9,10,11,12,13,DS_RELAY,
        15,16,17,18,ctl->left,ctl->right,20,21,22,23,24,25,26,27}};
    const uint8_t *to = ctl->mapped ? ctl->map.to : defaults.to;
    const uint8_t *b = input->buttons;
    unsigned level[DS_SHORTCUTS + 3] = {0};
    static const uint8_t directions[] = {1,3,2,6,4,12,8,9};
    unsigned hat = b[0] & 15;
    if (hat < 8) {
        for (int i=0; i<4; i++)
            if (directions[hat] & (1u << i)) level[to[15+i]] = 128;
    }
    if (b[2] & 2) {
        if (!ctl->clicked)
            ctl->held = to[input->zone < 0 ? 19 : input->zone > 0 ? 20 : 0];
        level[ctl->held] = 128;
    }
    ctl->clicked = (b[2] & 2) != 0;
    if (input->mute) level[to[14]] = 128;
    for (int i=1; i<14; ++i) {
        if ((b[0]&masks[i][0]) || (b[1]&masks[i][1]) || (b[2]&masks[i][2]))
            level[to[i]] = 128;
    }
    for (int i=0; i<4; ++i) {
        int delta = input->sticks[i] - 128;
        unsigned distance = delta < 0 ? -delta : delta;
        unsigned dir = (i&1) ? (delta < 0 ? 0 : 2) : (delta < 0 ? 3 : 1);
        unsigned target = to[21 + 4*(i/2) + dir];
        if (distance > level[target]) level[target] = distance;
    }
    /* A half-deflection actuates a digital target. Opposites cancel.
     * Merge duplicate mappings before releasing any destination. */
    memset(input->buttons, 0, sizeof(input->buttons));
    for (int i=0; i<14; ++i)
        if (level[i] >= 64)
            for (int j=0; j<3; ++j) input->buttons[j] |= masks[i][j];
    input->mute = level[DS_RELAY] >= 64;
    int x = (level[DS_RIGHT]>=64) - (level[DS_LEFT]>=64);
    int y = (level[DS_DOWN]>=64) - (level[DS_UP]>=64);
    static const uint8_t hats[9] = {7,0,1,6,8,2,5,4,3};
    input->buttons[0] |= hats[4 + y*3 + x];
    for (int i=0; i<4; ++i) {
        const unsigned *l = level + DS_ANALOG + 4*(i/2);
        unsigned pos = (i&1) ? 2 : 1, neg = (i&1) ? 0 : 3;
        int v = 128 + (int)l[pos] - (int)l[neg];
        input->sticks[i] = v > 255 ? 255 : v;
    }
    return (level[DS_SHORTCUTS] >= 64 ? 16 : 0) |
           (level[DS_SHORTCUTS + 1] >= 64 ? 8 : 0) |
           (level[DS_SHORTCUTS + 2] >= 64 ? 4 : 0);
}

void ds_controls(DsControls *ctl, DsInput *input) {
    (void)ds_route(ctl, input);
}

void ds_record(DsMotion *h, const DsInput *input, int64_t now) {
    if (!input->extended) return;
    h->battery = input->battery;
    h->valid = true;
    DsSample *sample = &h->samples[h->next++ % DS_SAMPLES];
    sample->time_us = now;
    memcpy(sample->values, input->motion, sizeof(sample->values));
}

void ds_stream(const DsMotion *h, uint8_t out[50], bool imu, int64_t now, int64_t previous) {
    if (!h->valid || (out[1] != 0x30 && out[1] != 0x21)) return;
    out[3] = (out[3] & 15) | h->battery;
    if (!imu || out[1] != 0x30) return;

    /* Three chronological samples per report. Never repeat stale rotation on stalls. */
    const DsSample *latest = &h->samples[(h->next - 1) % DS_SAMPLES];
    if (now - latest->time_us > 30000) return;
    int64_t step = previous && now - previous < 15000 ? (now - previous) / 3 : 5000;
    for (int i = 0; i < 3; ++i) {
        int64_t target = latest->time_us - (2 - i) * step;
        const DsSample *best = latest;
        for (int k = 1; k < DS_SAMPLES; ++k) {
            const DsSample *s = &h->samples[(h->next - 1 - k) % DS_SAMPLES];
            if (!s->time_us || now - s->time_us > 30000) break;
            if (s->time_us + best->time_us < 2 * target) break;
            best = s;
        }
        for (int j = 0; j < 6; ++j) {
            uint16_t v = (uint16_t)best->values[j];
            out[14 + 12*i + 2*j] = (uint8_t)v;
            out[15 + 12*i + 2*j] = (uint8_t)(v >> 8);
        }
    }
}

/* Approximate the Pro amplitude curve using 8-bit anchor points, interpolating
 * every four codes. Preserve silence, saturate above nominal full scale. */
static int amplitude(int code) {
    static const uint8_t curve[] = {
        0,4,9,17,30,36,42,51,59,64,70,76,83,91,99,108,
        117,128,140,152,166,181,197,215,235,255
    };
    if (code >= 100) return 255;
    int i = code / 4;
    return curve[i] + ((curve[i+1] - curve[i]) * (code % 4) + 2) / 4;
}

bool ds_rumble(const uint8_t *p, size_t size, int gain, DsEffects *fx) {
    if (size < 11 || p[0] != 0xa2 ||
        (p[1] != 0x10 && !(p[1] == 0x01 && size >= 12))) return false;
    int low = 0, high = 0;
    for (int i = 3; i <= 7; i += 4) {
        int hi = amplitude(p[i+1] >> 1);
        int lo = p[i+3] < 0x40 ? 0 : amplitude(2 * (p[i+3] - 0x40) + (p[i+2] >> 7));
        if (hi > high) high = hi;
        if (lo > low) low = lo;
    }
    fx->high = (uint8_t)(high * gain / 100);
    fx->low = (uint8_t)(low * gain / 100);
    return true;
}

static void trigger(uint8_t *p, const DsEffects *fx) {
    int strength = fx->strength;
    if (fx->profile == DS_OFF || !strength) {
        p[0] = 0x05;
        return;
    }
    if (fx->profile == DS_CLICK) {
        p[0] = 0x25;
        p[1] = (1 << 2) | (1 << 6);
        p[3] = (uint8_t)(strength - 1);
        return;
    }
    if (fx->profile == DS_REACTIVE) {
        int peak = fx->low > fx->high ? fx->low : fx->high;
        strength += ((8 - strength) * peak + 127) / 255;
    }
    p[0] = 0x21;
    p[1] = 0xfc;  /* zones 2..9 */
    p[2] = 0x03;
    uint32_t forces = 0;
    for (int i = 2; i < 10; ++i)
        forces |= (uint32_t)(strength - 1) << (3 * i);
    put32(p + 3, forces);
}

void ds_encode(const DsEffects *fx, uint8_t sequence, bool reset_leds, uint8_t out[DS_PACKET_SIZE]) {
    static const uint8_t colors[DS_PROFILES][3] = {
        {0, 0, 45}, {0, 44, 18}, {0, 36, 80}, {55, 0, 45}
    };
    memset(out, 0, DS_PACKET_SIZE);
    out[0] = 0xa2;
    out[1] = 0x31;
    out[2] = (uint8_t)(sequence << 4);
    out[3] = 0x10;
    uint8_t *d = out + 4;
    d[0] = 0x0f; /* compatible vibration + both triggers */
    d[1] = reset_leds ? 0x08 : 0x14;
    d[2] = fx->high;
    d[3] = fx->low;
    trigger(d + 10, fx);
    trigger(d + 21, fx);
    switch (fx->lights & 15) {
        case 0: d[43] = 0; break;
        case 1: d[43] = 0x04; break;
        case 3: d[43] = 0x0a; break;
        case 7: d[43] = 0x15; break;
        case 15: d[43] = 0x1b; break;
        default: d[43] = 0x1f; break;
    }
    if (fx->low_battery) d[44] = 80;
    else if (fx->custom_light) memcpy(d + 44, fx->light, 3);
    else memcpy(d + 44, colors[fx->profile], 3);
    put32(out + 75, crc32_hid(out, 75));
}

/* Only a confirmed hold can disconnect. A lost release cannot arm a timer. */
enum DsGesture ds_mute_action(int64_t *since, bool pressed, int64_t now) {
    if (!*since) {
        if (pressed) *since = now;
        return DS_NONE;
    }
    int64_t elapsed = now - *since;
    if (pressed && elapsed < 2000000) return DS_NONE;
    *since = 0;
    if (pressed) return DS_STANDBY;
    return elapsed < 2000000 ? DS_NEXT_PROFILE : DS_NONE;
}
