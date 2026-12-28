#include "ds-pacer.h"
#include <string.h>

/* Keep the most recent stick position, but preserve short button taps in order.
 * Bound the queue so a stalled radio cannot replay a long sequence later. */
void ds_change(DsPacer *p, const uint8_t *buttons, bool moved, int64_t now) {
    if (moved && !p->stick_at) p->stick_at = now;
    if (!buttons) return;
    if (p->count == sizeof(p->edges) / sizeof(p->edges[0])) {
        p->overflow += p->count;
        p->count = 0;
    }
    DsEdge *edge = &p->edges[p->count++];
    memcpy(edge->buttons, buttons, 3);
    edge->at = now;
}

bool ds_due(const DsPacer *p, int64_t now, int64_t interval, int64_t minimum) {
    if (!p->sent_at) return true;
    /* A button edge can use the next slot earlier than analog motion.
     * Zero minimum still requests strictly periodic reports. */
    if (p->count && p->fast_buttons && minimum > 4000) minimum = 4000;
    if ((p->count || p->stick_at) && minimum && minimum < interval) interval = minimum;
    return now - p->sent_at >= interval;
}

/* A sustained stall must not replay old commands when the radio recovers.
 * Retain a fresh suffix, leaving the current state intact if all taps expired. */
void ds_recent_buttons(DsPacer *p, uint8_t latest[3], int64_t now) {
    unsigned stale = 0;
    while (stale < p->count && now - p->edges[stale].at > 40000) ++stale;
    if (stale) {
        p->overflow += stale;
        p->count -= stale;
        memmove(p->edges, p->edges + stale, p->count * sizeof(p->edges[0]));
    }
    if (p->count) memcpy(latest, p->edges[0].buttons, 3);
}

void ds_sent(DsPacer *p, int64_t now) {
    int64_t start = p->stick_at;
    if (p->count) {
        int64_t wait = now - p->edges[0].at;
        /* Only successful sends reach here. Odd sequence = write in progress. */
        if (p->timeline) {
            uint32_t seq = atomic_fetch_add(&p->timeline->sequence, 1);
            p->timeline->us[(seq / 2) % DS_HISTORY] = wait > UINT32_MAX ? UINT32_MAX : (uint32_t)wait;
            atomic_store(&p->timeline->sequence, seq + 2);
        }
        p->button_count++;
        p->button_total += wait;
        if (wait > p->button_max) p->button_max = wait;
        if (!start || p->edges[0].at < start) start = p->edges[0].at;
        p->count--;
        memmove(p->edges, p->edges + 1, p->count * sizeof(p->edges[0]));
    }
    if (start) {
        int64_t elapsed = now - start;
        if (elapsed > p->max_us) p->max_us = elapsed;
        p->total_us += elapsed;
        p->changes++;
    }
    p->stick_at = 0;
    p->sent_at = now;
}
