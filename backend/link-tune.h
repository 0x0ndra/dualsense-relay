#pragma once
#include <glib.h>
#include <stdint.h>

/* Slots are 0.625 ms. Both act on the ACL link that carries the given L2CAP socket. */
int link_tune_setting(const char *name, int fallback);
gboolean link_tune_sniff(int adapter_index, int l2cap_fd, uint16_t interval_slots);
gboolean link_tune_prioritize(int adapter_index, int l2cap_fd);
gboolean link_tune_drop_stale(int adapter_index, int l2cap_fd, uint16_t timeout_slots);

/* Only observe completion counts for this socket's ACL handle. */
typedef struct {
    uint16_t handle;
    unsigned limit, outstanding, peak, delayed, recovered, completed;
    gint64 last_progress;
    gboolean deferring;
} LinkWindow;

void link_window_event(LinkWindow *window, const uint8_t *packet, size_t size, gint64 now);
gboolean link_window_ready(LinkWindow *window, gboolean button, gint64 now);
void link_window_sent(LinkWindow *window, gint64 now);
int link_window_open(LinkWindow *window, int adapter_index, int l2cap_fd, unsigned limit);
gboolean link_window_poll(LinkWindow *window, int fd, gint64 now);
