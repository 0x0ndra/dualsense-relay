#pragma once
#include "ds-wire.h"

/* Input payloads only. BLE omits the USB report ID. */
enum { PRO2_REPORT_SIZE = 63, PRO2_C = DS_SHORTCUTS, PRO2_GL, PRO2_GR, PRO2_TARGETS };

typedef struct {
    DsControls controls;
    uint32_t count;
    unsigned deadzone;
    uint32_t last_us;
    float turn[4], bias[3]; /* orientation x y z w, resting gyro offset */
    int16_t before[3];
    uint8_t last_gyro[3];
    unsigned tick, still, chart;
    bool tracking;
} Pro2;

/* Input is consumed by value. Classic and preview never share a mutable map. */
bool pro2_configure(Pro2 *state, const uint8_t *map, size_t size,
                    unsigned deadzone, unsigned threshold);
bool pro2_tune(Pro2 *state, const uint8_t *values, size_t size);
/* Already routed inputs. The high bits of buttons[2] carry GL, GR and C. */
void pro2_native(Pro2 *state, const DsInput *input, uint32_t timestamp_us,
                 uint8_t native[PRO2_REPORT_SIZE]);
void pro2_input(Pro2 *state, DsInput in, uint32_t timestamp_us,
                uint8_t native[PRO2_REPORT_SIZE], uint8_t common[PRO2_REPORT_SIZE]);

/* Panel adapter. Give each viewer source its own state. */
size_t pro2_size(void);
bool pro2_rumble(const uint8_t *data, size_t size, unsigned gain, DsEffects *out);
bool pro2_frame(Pro2 *state, const uint8_t *packet, size_t size, uint32_t timestamp_us,
                uint8_t *output, size_t capacity);
bool pro2_preview(Pro2 *state, const uint8_t *packet, size_t size,
                  uint8_t *output, size_t capacity);
bool pro2_example(Pro2 *state, unsigned source, uint8_t *output, size_t capacity);
