/* DualSense input and feedback for the native Switch 2 Pro link. */
#include "pro2-link.h"
#include "pro2-ble.h"
#include "link-tune.h"
#include <bluetooth/hci.h>
#include <bluetooth/hci_lib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

static const uint8_t default_map[DS_INPUTS] = {
    28, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 19, 15, 16, 17, 18, 29, 30,
    20, 21, 22, 23, 24, 25, 26, 27
};

static Pro2 encoder;
static DsInput latest;
static gboolean live, motion = TRUE;
static ProState *state;
static DsSourceHook on_closed;

gboolean pro2_link_map(const char *text, uint8_t out[DS_INPUTS]) {
    if (!text) return FALSE;
    g_auto(GStrv) parts = g_strsplit(text, ",", -1);
    if (g_strv_length(parts) != DS_INPUTS) return FALSE;
    for (unsigned i = 0; i < DS_INPUTS; i++) {
        guint64 value;
        if (!g_ascii_string_to_unsigned(parts[i], 10, 0, PRO2_TARGETS - 1, &value, NULL))
            return FALSE;
        out[i] = (uint8_t)value;
    }
    return TRUE;
}

static uint16_t scale(int raw, const uint16_t axis[3]) {
    int delta = raw - 2048;
    return (uint16_t)(axis[0] + (delta > 0 ? delta * axis[1] / 2047 : delta * axis[2] / 2048));
}

/* The encoder is centred on 2048 with full 12-bit travel. */
void pro2_link_scale(uint8_t p[3], const uint16_t x[3], const uint16_t y[3]) {
    uint16_t a = scale(p[0] | (p[1] & 15) << 8, x);
    uint16_t b = scale(p[1] >> 4 | p[2] << 4, y);
    p[0] = (uint8_t)a;
    p[1] = (uint8_t)(a >> 8 | b << 4);
    p[2] = (uint8_t)(b >> 4);
}

/* Only buttons need history. Preserve taps even if two HID reports arrive
 * in one dispatch. Motion and sticks always come from the newest sample. */
static void input(const DsInput *in, uint8_t extra, gint64 received_at) {
    DsInput next = *in;
    next.buttons[2] |= extra;
    if (live && ds_pacer.sent_at && memcmp(latest.buttons, next.buttons, 3))
        ds_change(&ds_pacer, next.buttons, false, received_at);
    latest = next;
    live = TRUE;
}

void pro2_link_idle(void) {
    ds_pacer.count = 0;
    ds_pacer.sent_at = 0;
}

static void closed(void) {
    live = FALSE;
    if (on_closed) on_closed();
}

/* The Classic bridge leaves only its own pad in the kernel key list. Put every
 * bonded pad back, or the second one fails authentication. */
static void load_bonds(int index, const bdaddr_t *local, char **pads, ProState *controller,
                       gint64 *release, DsSourceLog log) {
    enum { LOAD_LINK_KEYS = 0x12, HEADER = 6, COUNT = 3, LIMIT = 8 };
    struct sockaddr_hci control = {.hci_family = AF_BLUETOOTH, .hci_dev = HCI_DEV_NONE,
                                   .hci_channel = HCI_CHANNEL_CONTROL};
    uint8_t request[HEADER + COUNT + LIMIT * DS_SOURCE_LINK_KEY_SIZE] = {LOAD_LINK_KEYS, 0};
    char adapter[18];
    unsigned count = 0;
    ba2str(local, adapter);
    for (char **pad = pads; *pad && count < LIMIT; pad++)
        if (ds_source_configure(*pad, controller, release, log) &&
            ds_source_link_key(adapter, request + HEADER + COUNT + count * DS_SOURCE_LINK_KEY_SIZE))
            count++;
    size_t size = COUNT + count * DS_SOURCE_LINK_KEY_SIZE;
    request[2] = (uint8_t)index;
    request[3] = (uint8_t)(index >> 8);
    request[4] = (uint8_t)size;
    request[5] = (uint8_t)(size >> 8);
    request[HEADER + 1] = (uint8_t)count;
    int fd = socket(AF_BLUETOOTH, SOCK_RAW | SOCK_CLOEXEC, BTPROTO_HCI);
    if (fd < 0) return;
    if (!count || bind(fd, (struct sockaddr *)&control, sizeof(control)) < 0 ||
        write(fd, request, HEADER + size) < 0)
        log("source_key_error", "Could not load the pad bonds");
    close(fd);
}

gboolean pro2_link_open(const char *adapter, const char *mac, ProState *controller,
                        gint64 *release, DsSourceLog log, DsSourceHook ready,
                        DsSourceHook closed_hook) {
    uint8_t map[DS_INPUTS];
    bdaddr_t local;
    if (!adapter || !g_regex_match_simple("^hci[0-9]{1,5}$", adapter, 0, 0)) return FALSE;
    int index = (int)g_ascii_strtoull(adapter + 3, NULL, 10);
    if (hci_devba(index, &local) < 0) return FALSE;
    if (!pro2_link_map(g_getenv("PRO2_MAP"), map)) memcpy(map, default_map, sizeof(map));
    int deadzone = link_tune_setting("DS_DEADZONE", 8);
    motion = link_tune_setting("PRO2_MOTION", 1) != 0;
    int threshold = link_tune_setting("DS_TRIGGER_POINT", 0);
    if (!pro2_configure(&encoder, map, sizeof(map), (unsigned)deadzone, (unsigned)threshold))
        return FALSE;
    state = controller;
    state->vibration = TRUE;
    on_closed = closed_hook;
    g_auto(GStrv) pads = g_strsplit(mac ? mac : "", ",", -1);
    if (!pads[0]) return FALSE;
    load_bonds(index, &local, pads, controller, release, log);
    if (!ds_source_configure(pads[0], controller, release, log)) return FALSE;
    ds_source_profiles(&encoder.controls, pro2_link_map);
    ds_source_share(mac);
    ds_source_set_hooks(ready, closed);
    ds_source_set_input_hook(input);
    return ds_source_listen(&local, index);
}

void pro2_link_poll(gint64 now) { ds_source_update(now); }

gboolean pro2_link_report(uint8_t features, gint64 now, uint8_t out[PRO2_REPORT_SIZE]) {
    if (!live) return FALSE;
    DsInput frame = latest;
    ds_recent_buttons(&ds_pacer, frame.buttons, now);
    pro2_native(&encoder, &frame, (uint32_t)now, out);
    if (!(features & 4) || !motion || !ds_source_motion_enabled()) {
        memset(out + 14, 0, 31);
        if (features & 4) out[14] = 0x28;
    }
    if (features & 0x20) out[11] |= 8;
    pro2_link_scale(out + 5, pro2_ble_sticks[0], pro2_ble_sticks[1]);
    pro2_link_scale(out + 8, pro2_ble_sticks[2], pro2_ble_sticks[3]);
    return TRUE;
}

void pro2_link_feedback(const uint8_t *rumble, uint8_t lights) {
    DsEffects levels = {0};
    state->lights = lights;
    if (rumble && pro2_rumble(rumble, 33, (unsigned)ds_source_gain(), &levels))
        ds_source_levels(levels.low, levels.high);
    else
        ds_source_feedback(NULL, 0);
}

void pro2_link_sample(uint8_t id) {
    gboolean strong = id == 1 || id == 5;
    ds_source_pulse(strong ? 110 : 40, strong ? 110 : 70);
}

void pro2_link_close(void) {
    on_closed = NULL;
    ds_source_close();
}
