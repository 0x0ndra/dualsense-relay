#pragma once
#include "ds-wire.h"

/* Input payloads only. BLE omits the USB report ID. */
enum { PRO2_REPORT_SIZE = 63, PRO2_C = DS_SHORTCUTS, PRO2_GL, PRO2_GR, PRO2_TARGETS };

typedef struct {
    DsControls controls;
    uint32_t count;
    unsigned deadzone;
} Pro2;

/* Input is consumed by value. Classic and preview never share a mutable map. */
bool pro2_configure(Pro2 *state, const uint8_t *map, size_t size,
                    unsigned deadzone, unsigned threshold);
void pro2_input(Pro2 *state, DsInput in, uint32_t timestamp_us,
                uint8_t native[PRO2_REPORT_SIZE], uint8_t common[PRO2_REPORT_SIZE]);

/* Panel adapter. Give each viewer source its own state. */
size_t pro2_size(void);
bool pro2_preview(Pro2 *state, const uint8_t *packet, size_t size,
                  uint8_t *output, size_t capacity);
bool pro2_example(Pro2 *state, unsigned source, uint8_t *output, size_t capacity);
