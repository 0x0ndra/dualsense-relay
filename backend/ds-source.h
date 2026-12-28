#pragma once
#include "protocol.h"
#include "ds-pacer.h"
#include "ds-wire.h"
#include <bluetooth/bluetooth.h>
#include <glib.h>

#define DS_SOURCE_LINK_KEY_SIZE 25

typedef void (*DsSourceLog)(const char *event, const char *detail);
typedef void (*DsSourceHook)(void);
typedef void (*DsSourceInput)(const DsInput *input, uint8_t extra, gint64 received_at);

gboolean ds_source_configure(const char *mac, ProState *state, gint64 *release_at, DsSourceLog log);
gboolean ds_source_enabled(void);
void ds_source_set_hooks(DsSourceHook ready, DsSourceHook closed);
gboolean ds_source_take(int index, int client, const char *address, uint8_t level);
gboolean ds_source_parse_bond(GKeyFile *info, uint8_t out[DS_SOURCE_LINK_KEY_SIZE]);
/* The native encoder owns a second copy for the unmapped input stream. */
typedef gboolean (*DsProfileParser)(const char *text, uint8_t out[DS_INPUTS]);
void ds_source_profiles(DsControls *encoder, DsProfileParser parse);
gboolean ds_source_watch_gain(const char *directory);
/* Comma-separated pads. Listening then waits for its turn and ends once a pad is in. */
void ds_source_share(const char *pads);
gboolean ds_source_listen(const bdaddr_t *local, int mgmt_index);
size_t ds_source_link_key(const char *adapter, uint8_t out[DS_SOURCE_LINK_KEY_SIZE]);
void ds_source_throttle(void);
void ds_source_close(void);

extern DsPacer ds_pacer;
gboolean ds_source_motion_enabled(void);
void ds_source_set_change_hook(DsSourceHook hook);
void ds_source_feedback(const uint8_t *packet, size_t size);
void ds_source_pulse(uint8_t low, uint8_t high);
/* Routed input, including the three extra native targets, and feedback in motor levels. */
void ds_source_set_input_hook(DsSourceInput hook);
int ds_source_gain(void);
void ds_source_levels(uint8_t low, uint8_t high);
void ds_source_update(gint64 now);
void ds_source_stats(void);
void ds_source_decorate(uint8_t out[50], gint64 now);
