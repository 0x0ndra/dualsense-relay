/* DualSense as a wireless input source on the same Classic adapter. */
#define _GNU_SOURCE
#include "ds-source.h"
#include "ds-wire.h"
#include "link-tune.h"
#include <bluetooth/hci.h>
#include <bluetooth/l2cap.h>
#include <errno.h>
#include <glib-unix.h>
#include <glib/gstdio.h>
#include <stdio.h>
#include <string.h>
#include <fcntl.h>
#include <sys/inotify.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#define MGMT_OP_SET_CONNECTABLE 0x0007
#define MGMT_CHANNEL 3
#define PARTIAL_TIMEOUT_SECONDS 12
static gint64 idle_limit_us;
static guint idle_watch;
static gint64 mute_since;

typedef struct { uint16_t center, positive, negative; } Axis;

/* Must match the factory calibration advertised in protocol.c. */
static const Axis axes[4] = {
    {2159, 1466, 1517}, {1916, 1583, 1465}, {2070, 1414, 1522}, {2013, 1510, 1531}
};

static char source[18];
static ProState *state;
static gint64 *release_at;
static DsSourceLog log_event;
static int channels[2] = {-1, -1}, listeners[2] = {-1, -1};
static guint watches[2], listener_watches[2];
static char *shared_pads; /* any of these pads may take this listener */
static bdaddr_t listen_local;
static unsigned reports;
static DsSourceHook on_ready, on_closed;
static gint64 last_change;
static int adapter_index;
DsPacer ds_pacer;
static DsSourceHook on_change;
static DsSourceInput on_input;
static DsMotion motion;
static DsControls controls;
static DsEffects effects;
static gboolean dirty, leds_reset;
static gint64 connected_at, last_output, rumble_until, retry_at;
static unsigned invalid_reports;
static uint8_t sequence;
static int gain, use_motion, enhanced, deadzone, feedback_interval_us;
static uint8_t peak_high, peak_low;
static gboolean vibrating;
static unsigned active_rumble, feedback_sent, extended_reports;
static gint64 confirm_until;
static gint64 identify_until, identify_after;
static int identify_fd = -1;
static guint identify_watch;
static int confirm;

/* A short, anonymous history for the dashboard. systemd owns the private
 * directory in /run. The hot path writes only durations, never input data. */
static DsTimeline *timeline;
static guint gain_watch;
static int gain_fd = -1;
static DsControls *profile_encoder;
static DsProfileParser profile_parse;
static DsMap profile_base;
static char *config_dir, *profile_file, *color_file;

static const char *metrics_dir(void) {
    const char *dir = g_getenv("RUNTIME_DIRECTORY");
    return dir ? dir : "/run/switch-pad-metrics";
}

/* A native slot can change hands. Check the actual pad again in its own
 * event loop before accepting a fixed, rate-limited identification pulse.
 * The socket lives in the service's private runtime directory (0700). */
static gboolean identify(gint fd, GIOCondition condition, gpointer unused) {
    (void)unused;
    if (condition & (G_IO_ERR | G_IO_HUP | G_IO_NVAL)) {
        identify_watch = 0;
        return G_SOURCE_REMOVE;
    }
    struct sockaddr_un peer;
    socklen_t len = sizeof(peer);
    char mac[18];
    ssize_t n = recvfrom(fd, mac, sizeof(mac), MSG_DONTWAIT, (struct sockaddr *)&peer, &len);
    if (n < 0 || !len || len > sizeof(peer)) return G_SOURCE_CONTINUE;
    gint64 now = g_get_monotonic_time();
    gboolean ok = n == 17 && !memcmp(mac, source, 17) && enhanced && reports &&
                  connected_at && state->vibration && gain && now >= identify_after;
    if (ok) {
        identify_until = now + 220000;
        identify_after = now + G_USEC_PER_SEC;
        dirty = TRUE;
    }
    sendto(fd, ok ? "1" : "0", 1, MSG_DONTWAIT | MSG_NOSIGNAL, (struct sockaddr *)&peer, len);
    return G_SOURCE_CONTINUE;
}

static void open_identify(void) {
    if (!profile_file || !g_getenv("RUNTIME_DIRECTORY")) return;
    struct sockaddr_un address = {.sun_family = AF_UNIX};
    g_autofree char *path = g_build_filename(metrics_dir(), "identify", NULL);
    if (g_strlcpy(address.sun_path, path, sizeof(address.sun_path)) >= sizeof(address.sun_path)) return;
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (fd < 0) return;
    g_unlink(path);
    if (bind(fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
        close(fd);
        return;
    }
    identify_fd = fd;
    identify_watch = g_unix_fd_add(fd, G_IO_IN, identify, NULL);
}

/* Trigger selection is local to the connected pad and survives a layout edit.
 * Publish only on connect and profile changes, never on ordinary reports. */
static void publish_trigger(void) {
    if (!profile_file || !g_getenv("RUNTIME_DIRECTORY")) return;
    g_autofree char *path = g_build_filename(metrics_dir(), "trigger", NULL);
    char record[18];
    memcpy(record, source, 17);
    record[17] = (char)effects.profile;
    if (!g_file_set_contents(path, record, sizeof(record), NULL)) {
        g_unlink(path);
        log_event("trigger_status_error", "Could not confirm trigger profile");
    }
}

static void start_timeline(void) {
    g_autofree char *path = g_build_filename(metrics_dir(), "buttons", NULL);
    int fd = open(path, O_RDWR | O_CREAT | O_EXCL |
                  O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0) return;
    if (ftruncate(fd, sizeof(*timeline)) == 0) {
        void *mapping = mmap(NULL, sizeof(*timeline), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        if (mapping != MAP_FAILED) {
            timeline = mapping;
            memset(timeline, 0, sizeof(*timeline));
            ds_pacer.timeline = timeline;
        }
    }
    close(fd);
}

void ds_source_profiles(DsControls *encoder, DsProfileParser parse) {
    profile_encoder = encoder;
    profile_parse = parse;
    profile_base = encoder->map;
    controls = *encoder;
}

/* The first row is the original button CSV. A second row is optional. */
static gboolean parse_tuning(const char *row, DsTuning *out) {
    g_auto(GStrv) fields = g_strsplit(row, ",", -1);
    uint8_t values[sizeof(DsTuning)];
    if (g_strv_length(fields) != sizeof(values)) return FALSE;
    for (unsigned i = 0; i < sizeof(values); ++i) {
        guint64 value;
        if (!g_ascii_string_to_unsigned(fields[i], 10, 0, 255, &value, NULL)) return FALSE;
        values[i] = (uint8_t)value;
    }
    return ds_tuning(out, values, sizeof(values));
}

/* Once on admission, then only on a save for this pad. Preserve the running
 * encoder's motion integration, clocks and trigger hysteresis. */
static void read_profile(void) {
    g_autofree char *path = g_build_filename(config_dir, profile_file, NULL);
    g_autofree char *data = NULL;
    g_autoptr(GError) error = NULL;
    DsMap next = profile_base;
    DsTuning tuning = {0};
    gsize length;
    if (g_file_get_contents(path, &data, &length, &error)) {
        if (length != strlen(data)) return;
        char *row = strchr(data, '\n');
        if (row) {
            *row++ = 0;
            if (!parse_tuning(row, &tuning)) return;
        }
        if (!profile_parse(data, next.to)) return;
    } else if (!g_error_matches(error, G_FILE_ERROR, G_FILE_ERROR_NOENT)) return;
    if (!controls.mapped || memcmp(&next, &controls.map, sizeof(next))) {
        mute_since = 0;
        controls.clicked = false;
        controls.map = next;
        controls.mapped = true;
    }
    if (memcmp(&next, &profile_encoder->map, sizeof(next))) {
        profile_encoder->clicked = false;
        profile_encoder->map = next;
    }
    controls.tuning = profile_encoder->tuning = tuning;
    /* Acknowledge the exact layout in the private, transient service directory.
     * The dashboard can distinguish an old process from a live update. */
    const char *runtime = g_getenv("RUNTIME_DIRECTORY");
    if (runtime) {
        g_autofree char *ack = g_build_filename(runtime, "profile", NULL);
        char bytes[17 + DS_INPUTS + sizeof(tuning)];
        memcpy(bytes, source, 17);
        memcpy(bytes + 17, next.to, DS_INPUTS);
        gsize used = 17 + DS_INPUTS;
        if (tuning.center[0]) {
            memcpy(bytes + used, &tuning, sizeof(tuning));
            used += sizeof(tuning);
        }
        if (!g_file_set_contents(ack, bytes, (gssize)used, NULL))
            log_event("profile_status_error", "Could not confirm layout");
    }
}

/* Read gain and the button map from the root-owned panel config after an atomic save.
 * No disk polling, subprocess or new radio connection. */
static void read_gain(const char *path) {
    g_autofree char *data = NULL;
    if (!g_file_get_contents(path, &data, NULL, NULL)) return;
    g_auto(GStrv) lines = g_strsplit(data, "\n", -1);
    guint64 value = 0;
    gboolean valid = FALSE;
    for (int i = 0; lines[i]; i++) {
        if (!profile_encoder && g_str_has_prefix(lines[i], "DS_MAP=")) {
            DsMap next;
            if (ds_map_parse(&next, lines[i]+7) &&
                (!controls.mapped || memcmp(&next, &controls.map, sizeof(next)))) {
                controls.map = next;
                controls.mapped = true;
                mute_since = 0;
                controls.clicked = false;
            }
        }
        if (g_str_has_prefix(lines[i], "DS_RUMBLE="))
            valid = g_ascii_string_to_unsigned(lines[i] + strlen("DS_RUMBLE="),
                                               10, 0, 100, &value, NULL);
    }
    if (!valid || (int)value == gain) return;
    gain = (int)value;
    /* Discard the previous gain's latched motor peaks, especially on mute. */
    effects.high = effects.low = peak_high = peak_low = 0;
    identify_until = confirm_until = rumble_until = 0;
    dirty = TRUE;
    g_autofree char *detail = g_strdup_printf("percent=%d", gain);
    log_event("source_gain", detail);
}

/* The panel writes shell,light in hex. Keep the existing peak LED intensity.
 * Explicit black turns the bar off while "auto" follows the trigger profile. */
static void read_color(void) {
    g_autofree char *path = g_build_filename(config_dir, color_file, NULL);
    g_autofree char *row = NULL;
    gsize length;
    if (!g_file_get_contents(path, &row, &length, NULL)) return;
    if ((length != 11 && length != 13) || row[6] != ',') return;
    for (int i = 0; i < 6; i++)
        if (!g_ascii_isxdigit(row[i])) return;
    bool custom = length == 13;
    uint8_t light[3] = {0};
    if (custom) {
        for (int i = 0; i < 3; i++) {
            int hi = g_ascii_xdigit_value(row[7 + i*2]);
            int lo = g_ascii_xdigit_value(row[8 + i*2]);
            if (hi < 0 || lo < 0) return;
            light[i] = (uint8_t)(((hi*16 + lo)*80 + 127) / 255);
        }
    } else if (memcmp(row + 7, "auto", 4)) return;
    if (effects.custom_light != custom || memcmp(light, effects.light, 3)) {
        effects.custom_light = custom;
        memcpy(effects.light, light, 3);
        dirty = TRUE;
    }
}

static gboolean gain_changed(gint fd, GIOCondition condition, gpointer user) {
    if (condition & (G_IO_ERR | G_IO_HUP | G_IO_NVAL)) {
        gain_watch = 0;
        return G_SOURCE_REMOVE;
    }
    _Alignas(struct inotify_event) char buffer[4096];
    ssize_t n = read(fd, buffer, sizeof(buffer));
    gboolean gain_dirty = FALSE, profile_dirty = FALSE, color_dirty = FALSE;
    for (ssize_t i = 0; i < n;) {
        const struct inotify_event *e = (const struct inotify_event *)(buffer+i);
        gboolean overflow = (e->mask & IN_Q_OVERFLOW) != 0;
        gain_dirty |= overflow || (e->len && !strcmp(e->name, "bridge.env"));
        profile_dirty |= overflow || (profile_file && e->len && !strcmp(e->name, profile_file));
        color_dirty |= overflow || (color_file && e->len && !strcmp(e->name, color_file));
        i += sizeof(*e) + e->len;
    }
    if (gain_dirty) read_gain(user);
    if (profile_file && profile_dirty) read_profile();
    if (color_file && color_dirty) read_color();
    return G_SOURCE_CONTINUE;
}

gboolean ds_source_watch_gain(const char *directory) {
    if (gain_fd >= 0) return FALSE;
    g_free(config_dir);
    config_dir = g_strdup(directory);
    gain_fd = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
    if (gain_fd < 0) return FALSE;
    if (inotify_add_watch(gain_fd, directory, IN_MOVED_TO | IN_CLOSE_WRITE) < 0) {
        close(gain_fd);
        gain_fd = -1;
        return FALSE;
    }
    char *path = g_build_filename(directory, "bridge.env", NULL);
    gain_watch = g_unix_fd_add_full(G_PRIORITY_DEFAULT, gain_fd, G_IO_IN,
                                    gain_changed, path, g_free);
    read_gain(path);
    return TRUE;
}

static int setting(const char *name, int fallback, int min, int max) {
    int n = link_tune_setting(name, fallback);
    return n >= min && n <= max ? n : fallback;
}

void ds_source_set_change_hook(DsSourceHook hook) { on_change = hook; }
void ds_source_set_input_hook(DsSourceInput hook) { on_input = hook; }
int ds_source_gain(void) { return gain; }

static gboolean send_effects(const DsEffects *fx, gboolean reset) {
    uint8_t packet[DS_PACKET_SIZE];
    ds_encode(fx, sequence, reset, packet);
    ssize_t n = send(channels[1], packet, sizeof(packet), MSG_NOSIGNAL | MSG_DONTWAIT);
    if (n != (ssize_t)sizeof(packet)) return FALSE;
    sequence++;
    feedback_sent++;
    return TRUE;
}

/* Save an onset that might otherwise disappear between two writes. */
static void latch(void) {
    if (!vibrating) {
        peak_high = MAX(peak_high, effects.high);
        peak_low = MAX(peak_low, effects.low);
    }
    if (!effects.high && !effects.low) return;
    active_rumble++;
    rumble_until = g_get_monotonic_time() + 180000;
}

/* Motor levels already decoded and scaled by the caller. */
void ds_source_levels(uint8_t low, uint8_t high) {
    if (!enhanced) return;
    if (!state->vibration) low = high = 0;
    if (low != effects.low || high != effects.high) dirty = TRUE;
    effects.low = low;
    effects.high = high;
    latch();
}

void ds_source_feedback(const uint8_t *packet, size_t size) {
    if (!enhanced) return;
    uint8_t high = effects.high, low = effects.low;
    if (!state->vibration) {
        effects.high = effects.low = peak_high = peak_low = 0;
    } else if (ds_rumble(packet, size, gain, &effects)) {
        latch();
    }
    if (!state->vibration) {
        if (identify_until || confirm_until) dirty = TRUE;
        identify_until = confirm_until = 0;
    }
    if (high != effects.high || low != effects.low || effects.lights != state->lights) dirty = TRUE;
    effects.lights = state->lights;
}

/* Diagnostic process only. Respect the user's gain and bound the pulse. */
void ds_source_pulse(uint8_t low, uint8_t high) {
    if (!connected_at || !enhanced || !gain || !reports) return;
    effects.low = (uint8_t)(MIN(low, 110) * gain / 100);
    effects.high = (uint8_t)(MIN(high, 110) * gain / 100);
    rumble_until = g_get_monotonic_time() + 140000;
    dirty = TRUE;
}

void ds_source_update(gint64 now) {
    if (!enhanced || !connected_at || !reports || now < retry_at) return;
    if (effects.high || effects.low || peak_high || peak_low) {
        if (now >= rumble_until) {
            effects.high = effects.low = peak_high = peak_low = 0;
            dirty = TRUE;
        } else if (now - last_output >= 70000) dirty = TRUE;
    }
    if (confirm_until && now >= confirm_until) {
        confirm_until = 0;
        dirty = TRUE;
    }
    if (identify_until && now >= identify_until) {
        identify_until = 0;
        dirty = TRUE;
    }
    /* First output requests enhanced input. Release the Bluetooth startup LED
     * animation in a separate frame, then reapply the player and profile. */
    gboolean reset = !leds_reset && now - connected_at >= 2100000;
    if (!motion.valid && now - last_output >= 1000000 && now - connected_at < 5000000)
        dirty = TRUE;
    if ((!dirty && !reset) || now - last_output < feedback_interval_us) return;
    DsEffects frame = effects;
    frame.high = MAX(frame.high, peak_high);
    frame.low = MAX(frame.low, peak_low);
    if (confirm_until) frame.low = MAX(frame.low, (uint8_t)(gain * 3 / 4));
    if (identify_until) {
        frame.low = MAX(frame.low, (uint8_t)(gain * 11 / 10));
        frame.high = MAX(frame.high, (uint8_t)gain);
    }
    if (!send_effects(&frame, reset)) {
        if (errno == EAGAIN || errno == EINTR) retry_at = now + 2000;
        else {
            log_event("source_feedback_error", strerror(errno));
            retry_at = now + 1000000;
        }
        return;
    }
    last_output = now;
    if (reset) leds_reset = TRUE;
    vibrating = frame.high || frame.low;
    peak_high = peak_low = 0;
    dirty = reset || (!identify_until && !confirm_until &&
                      (frame.high != effects.high || frame.low != effects.low));
}

void ds_source_stats(void) {
    char detail[160];
    snprintf(detail, sizeof(detail),
             "reports=%u extended=%u invalid=%u rumble_rx=%u feedback_tx=%u trigger=%u",
             reports, extended_reports, invalid_reports, active_rumble, feedback_sent,
             (unsigned)effects.profile);
    log_event("dualsense", detail);
    snprintf(detail, sizeof(detail),
             "edges=%u avg_us=%" G_GINT64_FORMAT " max_us=%" G_GINT64_FORMAT " discarded=%u",
             ds_pacer.button_count,
             (gint64)(ds_pacer.button_count ? ds_pacer.button_total / ds_pacer.button_count : 0),
             (gint64)ds_pacer.button_max, ds_pacer.overflow);
    log_event("button_wait", detail);
    ds_pacer.button_count = 0;
    ds_pacer.button_total = ds_pacer.button_max = 0;
}

void ds_source_decorate(uint8_t out[50], gint64 now) {
    if (ds_source_enabled()) ds_stream(&motion, out, use_motion && state->imu, now, ds_pacer.sent_at);
}


static uint16_t axis(int index, int delta) {
    if (delta > -deadzone && delta < deadzone) return axes[index].center;
    int positive = (index & 1) ? 128 : 127;
    int negative = 255 - positive;
    int value = delta > 0 ? axes[index].center + delta * axes[index].positive / positive
                          : axes[index].center + delta * axes[index].negative / negative;
    return (uint16_t)CLAMP(value, 0, 4095);
}

static void neutral(void) {
    memset(state->buttons, 0, 3);
    for (int i = 0; i < 4; i++) state->sticks[i] = axes[i].center;
}

static gboolean apply(const uint8_t *sticks, const uint8_t *b, gint64 received_at) {
    static const uint8_t hats[9] = {0x02, 0x06, 0x04, 0x05, 0x01, 0x09, 0x08, 0x0a, 0x00};
    uint8_t hat = b[0] & 0x0f;
    uint8_t right = 0, shared = 0, left = hats[hat > 8 ? 8 : hat];
    uint8_t before[3];
    uint16_t sticks_before[4];
    memcpy(before, state->buttons, 3);
    memcpy(sticks_before, state->sticks, sizeof(sticks_before));

    if (b[0] & 0x10) right |= 0x01;
    if (b[0] & 0x80) right |= 0x02;
    if (b[0] & 0x20) right |= 0x04;
    if (b[0] & 0x40) right |= 0x08;
    if (b[1] & 0x02) right |= 0x40;
    if (b[1] & 0x08) right |= 0x80;
    if (b[1] & 0x01) left |= 0x40;
    if (b[1] & 0x04) left |= 0x80;
    if (b[1] & 0x10) shared |= 0x01;
    if (b[1] & 0x20) shared |= 0x02;
    if (b[1] & 0x80) shared |= 0x04;
    if (b[1] & 0x40) shared |= 0x08;
    if (b[2] & 0x01) shared |= 0x10;
    if (b[2] & 0x02) shared |= 0x20;

    state->buttons[0] = right;
    state->buttons[1] = shared;
    state->buttons[2] = left;
    state->sticks[0] = axis(0, sticks[0] - 128);
    state->sticks[1] = axis(1, 128 - sticks[1]);
    state->sticks[2] = axis(2, sticks[2] - 128);
    state->sticks[3] = axis(3, 128 - sticks[3]);
    *release_at = 0;
    reports++;
    gboolean buttons = memcmp(before, state->buttons, 3) != 0;
    gboolean moved = memcmp(sticks_before, state->sticks, sizeof(sticks_before)) != 0;
    if (buttons || moved) {
        last_change = g_get_monotonic_time();
        if (on_change) ds_change(&ds_pacer, buttons ? state->buttons : NULL, moved, received_at);
    }
    return buttons || moved;
}

static void drop(void) {
    if (identify_fd >= 0) {
        if (identify_watch) g_source_remove(identify_watch);
        identify_watch = 0;
        close(identify_fd);
        identify_fd = -1;
        g_autofree char *path = g_build_filename(metrics_dir(), "identify", NULL);
        g_unlink(path);
    }
    identify_after = identify_until = 0;
    if (channels[1] >= 0 && last_output) {
        DsEffects off = {0};
        send_effects(&off, FALSE);
    }
    motion = (DsMotion){0};
    ds_pacer = (DsPacer){.fast_buttons=ds_pacer.fast_buttons};
    controls.clicked = false;
    controls.pressed = 0;
    effects.high = effects.low = effects.lights = peak_high = peak_low = 0;
    vibrating = FALSE;
    confirm_until = 0;
    active_rumble = feedback_sent = extended_reports = 0;
    effects.low_battery = false;
    mute_since = 0;
    leds_reset = FALSE;
    if (idle_watch) {
        g_source_remove(idle_watch);
        idle_watch = 0;
    }
    connected_at = last_output = rumble_until = retry_at = sequence = 0;
    gboolean was_connected = channels[0] >= 0 || channels[1] >= 0;
    for (int i = 0; i < 2; i++) {
        if (watches[i]) g_source_remove(watches[i]);
        if (channels[i] >= 0) close(channels[i]);
        watches[i] = 0;
        channels[i] = -1;
    }
    if (profile_file && g_getenv("RUNTIME_DIRECTORY")) {
        g_autofree char *ack = g_build_filename(metrics_dir(), "profile", NULL);
        g_autofree char *trigger = g_build_filename(metrics_dir(), "trigger", NULL);
        g_unlink(ack);
        g_unlink(trigger);
    }
    g_clear_pointer(&profile_file, g_free);
    g_clear_pointer(&color_file, g_free);
    effects.custom_light = false;
    neutral();
    char detail[96];
    snprintf(detail, sizeof(detail), "peer=%s reports=%u invalid=%u", source, reports, invalid_reports);
    invalid_reports = 0;
    log_event("source_closed", detail);
    reports = 0;
    if (was_connected && on_closed) on_closed();
}

static gboolean idle_check(gpointer unused) {
    (void)unused;
    idle_watch = 0;
    if (channels[0] < 0 || channels[1] < 0) {
        log_event("source_incomplete", "HID channel timeout");
    } else {
        gint64 remaining = idle_limit_us - (g_get_monotonic_time() - last_change);
        if (remaining > 0) {
            idle_watch = g_timeout_add((guint)((remaining + 999) / 1000), idle_check, NULL);
            return G_SOURCE_REMOVE;
        }
        log_event("source_idle", "Idle timeout, returning to standby");
    }
    drop();
    return G_SOURCE_REMOVE;
}

static gboolean process_input(const uint8_t *packet, size_t size) {
    const gint64 received_at = g_get_monotonic_time();
    DsInput input;
    if (!ds_decode(packet, size, &input)) {
        invalid_reports++;
        return FALSE;
    }
    uint8_t extra = (enhanced || controls.mapped) ? ds_route(&controls, &input) : 0;
    if (on_input) on_input(&input, extra, received_at);
    if (enhanced && input.extended) {
        gint64 now = g_get_monotonic_time();
        if (!motion.valid) log_event("source_enhanced", source);
        extended_reports++;
        ds_record(&motion, &input, now);
        gboolean low = input.battery <= 0x20 && !(input.battery & 0x10);
        if (low != effects.low_battery) dirty = TRUE;
        effects.low_battery = low;
        enum DsGesture action = ds_mute_action(&mute_since, input.mute, now);
        if (action == DS_STANDBY) {
            log_event("source_standby", "Microphone button held");
            drop();
            return FALSE;
        }
        if (action == DS_NEXT_PROFILE) {
            effects.profile = (effects.profile + 1) % DS_PROFILES;
            publish_trigger();
            static const char *names[] = {"off", "resistance", "reactive", "click"};
            log_event("source_trigger", names[effects.profile]);
            if (confirm && state->vibration && gain) confirm_until = now + 65000;
            dirty = TRUE;
            last_change = now;
        }
    }
    return apply(input.sticks, input.buttons, received_at);
}

static gboolean receive(gint fd, GIOCondition cond, gpointer user) {
    int index = GPOINTER_TO_INT(user);
    gboolean changed = FALSE;
    if (cond & (G_IO_HUP | G_IO_ERR | G_IO_NVAL)) goto disconnected;

    /* After paging the console or a burst on the shared radio, consume
     * queued stick samples before dispatch. Bound work for the FIFO thread. */
    for (int i = 0; i < 16; ++i) {
        uint8_t packet[128];
        ssize_t size = recv(fd, packet, sizeof(packet), MSG_DONTWAIT);
        if (size < 0 && errno == EINTR) continue;
        if (size < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) break;
        if (size <= 0) goto disconnected;
        if (index == 1 && process_input(packet, (size_t)size)) changed = TRUE;
        if (channels[index] < 0) return G_SOURCE_REMOVE;
    }
    if (changed && on_change) on_change();
    return G_SOURCE_CONTINUE;

disconnected:
    watches[index] = 0;
    drop();
    return G_SOURCE_REMOVE;
}

gboolean ds_source_configure(const char *mac, ProState *controller, gint64 *release, DsSourceLog log) {
    if (!mac || bachk(mac) != 0) return FALSE;
    g_strlcpy(source, mac, sizeof(source));
    for (char *c = source; *c; c++) *c = g_ascii_toupper(*c);
    state = controller;
    release_at = release;
    log_event = log;
    idle_limit_us = (gint64)setting("DS_IDLE_MINUTES", 10, 1, 120) * 60 * G_USEC_PER_SEC;
    confirm = setting("DS_CONFIRM", 1, 0, 1);
    feedback_interval_us = setting("DS_FEEDBACK_INTERVAL_US", 15000, 5000, 40000);
    gain = setting("DS_RUMBLE", 85, 0, 100);
    effects.profile = setting("DS_TRIGGER_MODE", DS_REACTIVE, DS_OFF, DS_PROFILES-1);
    effects.strength = setting("DS_TRIGGER_FORCE", 2, 0, 8);
    enhanced = setting("DS_ENHANCED", 1, 0, 1);
    use_motion = enhanced && setting("DS_MOTION", 1, 0, 1);
    deadzone = setting("DS_DEADZONE", 8, 1, 64);
    controls = (DsControls){
        .left = setting("DS_PAD_LEFT", DS_L3, 0, DS_SHORTCUTS - 1),
        .right = setting("DS_PAD_RIGHT", DS_R3, 0, DS_SHORTCUTS - 1),
        .threshold = setting("DS_TRIGGER_POINT", 0, 0, 100),
    };
    controls.mapped = ds_map_parse(&controls.map, g_getenv("DS_MAP"));
    ds_pacer.fast_buttons = setting("DS_FAST_BUTTONS", 1, 0, 1);
    return TRUE;
}

gboolean ds_source_motion_enabled(void) { return use_motion; }
gboolean ds_source_enabled(void) { return source[0] != 0; }

void ds_source_set_hooks(DsSourceHook ready, DsSourceHook closed) {
    on_ready = ready;
    on_closed = closed;
}

static void close_listeners(void) {
    for (int i = 0; i < 2; i++) {
        if (listener_watches[i]) g_source_remove(listener_watches[i]);
        if (listeners[i] >= 0) close(listeners[i]);
        listener_watches[i] = 0;
        listeners[i] = -1;
    }
}

/* Backends that take turns on one adapter serve whichever listed pad arrives. */
void ds_source_share(const char *pads) {
    g_free(shared_pads);
    shared_pads = g_ascii_strup(pads, -1);
}

static gboolean known(const char *address) {
    if (!g_ascii_strcasecmp(address, source)) return TRUE;
    if (!shared_pads || channels[0] >= 0 || channels[1] >= 0 || bachk(address) != 0) return FALSE;
    g_auto(GStrv) pads = g_strsplit(shared_pads, ",", -1);
    if (!g_strv_contains((const char *const *)pads, address)) return FALSE;
    g_strlcpy(source, address, sizeof(source));
    return TRUE;
}

gboolean ds_source_take(int index, int client, const char *address, uint8_t level) {
    if (index < 0 || index >= 2 || client < 0 || !address || !ds_source_enabled() ||
        level < BT_SECURITY_MEDIUM || !known(address))
        return FALSE;
    if (channels[index] >= 0) {
        close(client);
        return TRUE;
    }
    if (!idle_watch) idle_watch = g_timeout_add_seconds(PARTIAL_TIMEOUT_SECONDS, idle_check, NULL);
    if (profile_encoder && config_dir && !profile_file) {
        profile_file = g_strdup_printf("pro2-map-%s.csv", source);
        color_file = g_strdup_printf("pro2-map-%s.color", source);
        read_color();
        read_profile();
    }
    channels[index] = client;
    watches[index] = g_unix_fd_add(client, G_IO_IN | G_IO_HUP | G_IO_ERR, receive, GINT_TO_POINTER(index));
    char detail[64];
    snprintf(detail, sizeof(detail), "peer=%s psm=%d", address, index ? 19 : 17);
    log_event("source_connected", detail);
    if (channels[0] >= 0 && channels[1] >= 0) {
        last_change = g_get_monotonic_time();
        connected_at = last_change;
        open_identify();
        publish_trigger();
        dirty = TRUE;
        if (shared_pads) close_listeners(); /* the next backend may listen now */
        if (on_ready) on_ready();
    }
    return TRUE;
}

/* Called once the console link is up: paging the console must not compete with a mode change. */
void ds_source_throttle(void) {
    int slots = link_tune_setting("SOURCE_SNIFF_SLOTS", 0);
    if (channels[1] < 0 || slots <= 0) return;
    if (!link_tune_sniff(adapter_index, channels[1], (uint16_t)slots))
        log_event("source_sniff_error", strerror(errno));
    else log_event("source_throttled", source);
}

static gboolean accept_source(gint fd, GIOCondition cond, gpointer user) {
    (void)cond;
    struct sockaddr_l2 addr = {0};
    socklen_t size = sizeof(addr);
    int client = accept4(fd, (struct sockaddr *)&addr, &size, SOCK_NONBLOCK | SOCK_CLOEXEC);
    if (client < 0) return G_SOURCE_CONTINUE;
    char address[18];
    ba2str(&addr.l2_bdaddr, address);
    struct bt_security security = {0};
    socklen_t len = sizeof(security);
    if (getsockopt(client, SOL_BLUETOOTH, BT_SECURITY, &security, &len) < 0 ||
        len < sizeof(security.level) ||
        !ds_source_take(GPOINTER_TO_INT(user), client, address, security.level)) {
        log_event("source_rejected", "Untrusted Bluetooth channel");
        close(client);
    }
    return G_SOURCE_CONTINUE;
}

static gboolean set_connectable(int mgmt_index) {
    struct sockaddr_hci address = {.hci_family = AF_BLUETOOTH, .hci_dev = HCI_DEV_NONE, .hci_channel = MGMT_CHANNEL};
    uint8_t request[7] = {MGMT_OP_SET_CONNECTABLE, 0, (uint8_t)mgmt_index, (uint8_t)(mgmt_index >> 8), 1, 0, 1};
    int fd = socket(AF_BLUETOOTH, SOCK_RAW | SOCK_CLOEXEC, BTPROTO_HCI);
    if (fd < 0) return FALSE;
    gboolean sent = bind(fd, (struct sockaddr *)&address, sizeof(address)) == 0 &&
                    write(fd, request, sizeof(request)) >= 0;
    close(fd);
    return sent;
}

static gboolean open_listeners(void) {
    for (int i = 0; i < 2; i++) {
        struct sockaddr_l2 address = {.l2_family = AF_BLUETOOTH, .l2_psm = htobs(i ? 19 : 17)};
        bacpy(&address.l2_bdaddr, &listen_local);
        int central = L2CAP_LM_MASTER;
        listeners[i] = socket(AF_BLUETOOTH, SOCK_SEQPACKET | SOCK_NONBLOCK | SOCK_CLOEXEC, BTPROTO_L2CAP);
        if (listeners[i] >= 0 && setsockopt(listeners[i], SOL_L2CAP, L2CAP_LM, &central, sizeof(central)) < 0)
            log_event("source_role_error", strerror(errno));
        struct bt_security security = {.level = BT_SECURITY_MEDIUM};
        if (listeners[i] < 0 ||
            setsockopt(listeners[i], SOL_BLUETOOTH, BT_SECURITY, &security, sizeof(security)) < 0 ||
            bind(listeners[i], (struct sockaddr *)&address, sizeof(address)) < 0 ||
            listen(listeners[i], 1) < 0) {
            int reason = errno;
            close_listeners();
            errno = reason;
            return FALSE;
        }
        listener_watches[i] = g_unix_fd_add(listeners[i], G_IO_IN, accept_source, GINT_TO_POINTER(i));
    }
    return TRUE;
}

static gboolean retry_listen(gpointer unused) {
    (void)unused;
    if (!open_listeners()) return G_SOURCE_CONTINUE;
    log_event("source_listening", source);
    return G_SOURCE_REMOVE;
}

gboolean ds_source_listen(const bdaddr_t *local, int mgmt_index) {
    if (!ds_source_enabled()) return TRUE;
    adapter_index = mgmt_index;
    start_timeline();
    const char *slot = g_getenv("RELAY_SLOT");
    gboolean usb = !g_strcmp0(slot, "usb1") || !g_strcmp0(slot, "usb2");
    g_autofree char *directory = g_build_filename("/etc/switch-pad", usb ? slot : NULL, NULL);
    if (!ds_source_watch_gain(directory) && !access(directory, F_OK))
        log_event("source_gain_error", "Live gain updates unavailable");
    bacpy(&listen_local, local);
    if (!open_listeners()) {
        int reason = errno;
        if (!shared_pads || reason != EADDRINUSE) {
            log_event("source_listen_error", strerror(reason));
            return FALSE;
        }
        log_event("source_waiting", "Another backend is listening");
        g_timeout_add(300, retry_listen, NULL);
    }
    gboolean require_ready = usb || g_getenv("RELAY_INPUT_TEST") != NULL;
    if (!set_connectable(mgmt_index)) {
        log_event("source_connectable_error", strerror(errno));
        if (require_ready) return FALSE;
    }
    if (require_ready) {
        g_autofree char *ready = g_build_filename(metrics_dir(), "ready", NULL);
        if (!g_file_set_contents(ready, "1", 1, NULL)) return FALSE;
    }
    log_event("source_listening", source);
    return TRUE;
}

/* The backend's Load Link Keys replaces the kernel list, so the source bond must ride along. */
size_t ds_source_link_key(const char *adapter, uint8_t out[DS_SOURCE_LINK_KEY_SIZE]) {
    if (!ds_source_enabled() || !adapter || bachk(adapter) != 0) return 0;
    g_autofree char *path = g_strdup_printf("/var/lib/bluetooth/%s/%s/info", adapter, source);
    g_autoptr(GKeyFile) info = g_key_file_new();
    if (!g_key_file_load_from_file(info, path, G_KEY_FILE_NONE, NULL) ||
        !ds_source_parse_bond(info, out)) {
        log_event("source_key_error", "Missing or invalid DualSense pairing record");
        return 0;
    }
    return DS_SOURCE_LINK_KEY_SIZE;
}

gboolean ds_source_parse_bond(GKeyFile *info, uint8_t out[DS_SOURCE_LINK_KEY_SIZE]) {
    if (!ds_source_enabled()) return FALSE;
    int vendor = g_key_file_get_integer(info, "DeviceID", "Vendor", NULL);
    int product = g_key_file_get_integer(info, "DeviceID", "Product", NULL);
    if (vendor != 1356 || (product != 3302 && product != 3570)) return FALSE;
    g_autofree char *hex = g_key_file_get_string(info, "LinkKey", "Key", NULL);
    if (!hex || strlen(hex) != 32 || strspn(hex, "0123456789abcdefABCDEF") != 32)
        return FALSE;
    /* SSP combination keys only. Legacy, debug and changed keys are not pad bonds. */
    int type = g_key_file_get_integer(info, "LinkKey", "Type", NULL);
    if (type != 4 && type != 5 && type != 7 && type != 8) return FALSE;
    g_autoptr(GError) error = NULL;
    int pin = g_key_file_get_integer(info, "LinkKey", "PINLength", &error);
    if (error || pin < 0 || pin > 16) return FALSE;
    memset(out, 0, DS_SOURCE_LINK_KEY_SIZE);
    str2ba(source, (bdaddr_t *)out);
    out[7] = (uint8_t)type;
    for (int i = 0; i < 16; ++i)
        out[8+i] = (uint8_t)(g_ascii_xdigit_value(hex[2*i]) * 16 + g_ascii_xdigit_value(hex[2*i+1]));
    out[24] = (uint8_t)pin;
    return TRUE;
}

void ds_source_close(void) {
    if (!ds_source_enabled()) return;
    if (gain_watch) g_source_remove(gain_watch);
    gain_watch = 0;
    if (gain_fd >= 0) close(gain_fd);
    gain_fd = -1;
    if (timeline) munmap(timeline, sizeof(*timeline));
    timeline = NULL;
    ds_pacer.timeline = NULL;
    on_closed = NULL;
    drop();
    on_input = NULL;
    profile_encoder = NULL;
    profile_parse = NULL;
    g_clear_pointer(&config_dir, g_free);
    close_listeners();
}
