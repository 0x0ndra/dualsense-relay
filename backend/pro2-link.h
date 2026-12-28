#pragma once
#include "ds-source.h"
#include "pro2.h"

/* DualSense on a kernel-managed Classic adapter feeding a native Switch 2 Pro link. */
gboolean pro2_link_open(const char *adapter, const char *mac, ProState *state, gint64 *release,
                        DsSourceLog log, DsSourceHook ready, DsSourceHook closed);
void pro2_link_idle(void);
void pro2_link_poll(gint64 now);
/* False until the pad has sent input. Features are the console's enabled feature bits. */
gboolean pro2_link_report(uint8_t features, gint64 now, uint8_t out[PRO2_REPORT_SIZE]);
/* Rumble is the 33-byte output report, or NULL when only the player lights changed. */
void pro2_link_feedback(const uint8_t *rumble, uint8_t lights);
/* One of the console's built-in vibration samples, played as a short pulse. */
void pro2_link_sample(uint8_t id);
void pro2_link_close(void);

/* Pure helpers, exposed for tests. */
gboolean pro2_link_map(const char *text, uint8_t out[DS_INPUTS]);
void pro2_link_scale(uint8_t packed[3], const uint16_t x[3], const uint16_t y[3]);
