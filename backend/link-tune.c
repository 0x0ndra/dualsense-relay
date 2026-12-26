/* Radio scheduling hints for two Classic links sharing one adapter. */
#include "link-tune.h"
#include <bluetooth/bluetooth.h>
#include <bluetooth/hci.h>
#include <bluetooth/hci_lib.h>
#include <bluetooth/l2cap.h>
#include <sys/socket.h>
#include <errno.h>
#include <unistd.h>

int link_tune_setting(const char *name, int fallback) {
    const char *value = g_getenv(name);
    if (!value || !*value) return fallback;
    char *end = NULL;
    errno = 0;
    gint64 n = g_ascii_strtoll(value, &end, 10);
    if (errno || *end || n < G_MININT || n > G_MAXINT) return fallback;
    return (int)n;
}

static gboolean command(int adapter_index, uint16_t ogf, uint16_t ocf, void *params, uint8_t length) {
    int device = hci_open_dev(adapter_index);
    if (device < 0) return FALSE;
    gboolean sent = hci_send_cmd(device, ogf, ocf, length, params) >= 0;
    hci_close_dev(device);
    return sent;
}

static gboolean link_handle(int l2cap_fd, uint16_t *handle) {
    struct l2cap_conninfo info;
    socklen_t size = sizeof(info);
    if (getsockopt(l2cap_fd, SOL_L2CAP, L2CAP_CONNINFO, &info, &size) < 0) return FALSE;
    *handle = info.hci_handle;
    return TRUE;
}

gboolean link_tune_sniff(int adapter_index, int l2cap_fd, uint16_t interval_slots) {
    uint16_t handle;
    if (!link_handle(l2cap_fd, &handle)) return FALSE;
    /* Do not let each feedback write take the pad out of its negotiated
     * interval. The Switch socket retains its default power policy. */
    struct bt_power power = {.force_active = BT_POWER_FORCE_ACTIVE_OFF};
    if (setsockopt(l2cap_fd, SOL_BLUETOOTH, BT_POWER, &power, sizeof(power)) < 0)
        return FALSE;
    sniff_mode_cp sniff = {
        .handle = htobs(handle),
        .max_interval = htobs(interval_slots),
        .min_interval = htobs(interval_slots),
        .attempt = htobs(1),
        .timeout = htobs(0),
    };
    return command(adapter_index, OGF_LINK_POLICY, OCF_SNIFF_MODE, &sniff, SNIFF_MODE_CP_SIZE);
}

/* Broadcom/Cypress vendor command: favour this link when two piconets compete for the radio. */
gboolean link_tune_prioritize(int adapter_index, int l2cap_fd) {
    uint16_t handle;
    if (!link_handle(l2cap_fd, &handle)) return FALSE;
    uint8_t params[3] = {(uint8_t)handle, (uint8_t)(handle >> 8), 0x01};
    return command(adapter_index, OGF_VENDOR_CMD, 0x0057, params, sizeof(params));
}

/* Reports the radio could not send in time are dropped instead of arriving late. */
gboolean link_tune_drop_stale(int adapter_index, int l2cap_fd, uint16_t timeout_slots) {
    uint16_t handle;
    int flushable = 1;
    if (!link_handle(l2cap_fd, &handle)) return FALSE;
    if (setsockopt(l2cap_fd, SOL_BLUETOOTH, BT_FLUSHABLE, &flushable, sizeof(flushable)) < 0) return FALSE;
    struct __attribute__((packed)) { uint16_t handle, timeout; } flush = {htobs(handle), htobs(timeout_slots)};
    return command(adapter_index, OGF_HOST_CTL, OCF_WRITE_AUTOMATIC_FLUSH_TIMEOUT, &flush, sizeof(flush));
}


/* Number Of Completed Packets events contain (handle, count) pairs.
 * Classic HID reports fit in one ACL packet on the Pi (1021-byte MTU).
 * A completion can include control traffic, so this is a pacing estimate,
 * not a delivery guarantee. Never charge the DualSense link to the Switch. */
void link_window_event(LinkWindow *w, const uint8_t *p, size_t n, gint64 now) {
    if (n < 4 || p[0] != HCI_EVENT_PKT || p[1] != EVT_NUM_COMP_PKTS ||
        n != (size_t)p[2] + 3 || n != 4u + 4u * p[3]) return;

    for (size_t i = 4; i < n; i += 4) {
        uint16_t handle = p[i] | (p[i+1] << 8);
        unsigned count = p[i+2] | (p[i+3] << 8);
        if (handle != w->handle || !count) continue;
        w->outstanding -= MIN(count, w->outstanding);
        w->completed += count;
        w->last_progress = now;
    }
}

void link_window_sent(LinkWindow *w, gint64 now) {
    if (!w->limit) return;
    if (!w->outstanding) w->last_progress = now;
    ++w->outstanding;
    w->peak = MAX(w->peak, w->outstanding);
    w->deferring = FALSE;
}

gboolean link_window_ready(LinkWindow *w, gboolean button, gint64 now) {
    if (!w->limit) return TRUE;
    /* One extra slot lets a press/release overtake a pending analog update.
     * Never hold a subcommand reply behind this gate. */
    unsigned cap = w->limit + (button ? 1u : 0u);
    if (w->outstanding < cap) return TRUE;
    if (now - w->last_progress >= 60000) {
        /* Recover if an event was lost. Admit a single probe per timeout. */
        ++w->recovered;
        /* A delayed completion still belongs to the original packets.
         * Forgiving them on every timeout would slowly fill the radio. */
        if (w->outstanding > w->limit + 1) w->outstanding = w->limit;
        w->last_progress = now;
        return TRUE;
    }
    if (!w->deferring) ++w->delayed;
    w->deferring = TRUE;
    return FALSE;
}

int link_window_open(LinkWindow *w, int adapter_index, int l2cap_fd, unsigned limit) {
    *w = (LinkWindow){0};
    if (!link_handle(l2cap_fd, &w->handle)) return -1;
    int fd = hci_open_dev(adapter_index);
    if (fd < 0) return -1;
    struct hci_filter filter;
    hci_filter_clear(&filter);
    hci_filter_set_ptype(HCI_EVENT_PKT, &filter);
    hci_filter_set_event(EVT_NUM_COMP_PKTS, &filter);
    if (setsockopt(fd, SOL_HCI, HCI_FILTER, &filter, sizeof(filter)) < 0) {
        int error = errno;
        close(fd);
        errno = error;
        return -1;
    }
    w->limit = limit;
    return fd;
}

gboolean link_window_poll(LinkWindow *w, int fd, gint64 now) {
    uint8_t p[260];
    for (int i = 0; i < 32; ++i) {
        ssize_t size = recv(fd, p, sizeof(p), MSG_DONTWAIT);
        if (size < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return TRUE;
        if (size < 0 && errno == EINTR) continue;
        if (size <= 0) return FALSE;
        link_window_event(w, p, (size_t)size, now);
    }
    return TRUE;
}
