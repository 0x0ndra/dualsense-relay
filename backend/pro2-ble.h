#pragma once
#include <stddef.h>
#include <stdint.h>

/* Framing of the Pro 2 command characteristic 0x0016 and its replies on 0x001e. */
enum { PRO2_BLE_PREFIX = 33, PRO2_BLE_PAD = 14, PRO2_BLE_REPLY = 0x001e };

extern const uint8_t pro2_ble_cfg3[8];
/* Factory stick calibration served to the console: centre, positive and negative travel
 * for left X, left Y, right X, right Y. Reports must use the same scale. */
extern const uint16_t pro2_ble_sticks[4][3];

/* Flash contents with an erased 0xFF background. The serial follows the adapter address. */
void pro2_ble_memory(const uint8_t address[6], uint32_t at, uint8_t *out, size_t size);
/* Replies that differ from Joy-Con 2. Returns the payload size, or -1 for shared handling. */
int pro2_ble_command(const uint8_t address[6], uint8_t command, uint8_t sub,
                     const uint8_t *payload, size_t size, uint8_t *out, size_t capacity);
