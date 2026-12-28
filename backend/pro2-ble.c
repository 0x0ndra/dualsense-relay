/* Switch 2 Pro Controller identity over BLE. Values follow the public pairing capture
 * btle_procon2_pairing_decrypted.pcapng in ndeadly/switch2_controller_research.
 * No I/O and no keys. */
#include "pro2-ble.h"
#include <stdio.h>
#include <string.h>

const uint8_t pro2_ble_cfg3[8] = {0x44, 0x3d, 0xd0, 0x15, 0xf8, 0x9e, 0x93, 0x2e};

const uint16_t pro2_ble_sticks[4][3] = {
    {1971, 1582, 1594}, {2102, 1510, 1520}, {2092, 1489, 1578}, {2112, 1590, 1570}
};

static const uint8_t product[] = {
    0x7e, 0x05, 0x69, 0x20, 0x01, 0x06, 0x01,
    0x23, 0x23, 0x23, 0xa0, 0xa0, 0xa0, 0xe6, 0xe6, 0xe6, 0x32, 0x32, 0x32
};
static const uint8_t gyro[] = {
    0x3b, 0xe0, 0xd3, 0x41, 0xc6, 0x60, 0x6a, 0xbc, 0x4d, 0xd7, 0xa2, 0xbb, 0x71, 0x1e, 0xdd, 0x37
};
static const uint8_t stick_model[] = {
    0x01, 0xad, 0xd9, 0x9a, 0x55, 0x56, 0x65, 0xa0, 0x00, 0x0a, 0xa0, 0x00, 0x0a, 0xe2,
    0x20, 0x0e, 0xe2, 0x20, 0x0e, 0x9a, 0xad, 0xd9, 0x9a, 0xad, 0xd9, 0x0a, 0xa5, 0x50,
    0x0a, 0xa5, 0x50, 0x2f, 0xf6, 0x62, 0x2f, 0xf6, 0x62, 0x0a, 0xff, 0xff
};
static const uint8_t accel[] = {
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0xa6, 0xf2, 0x62, 0xbd, 0xa8, 0x00, 0x08, 0x3d, 0x2f, 0xed, 0x20, 0x41
};
static const uint8_t feature_11_03[] = {
    0x01, 0x20, 0x03, 0x00, 0x00, 0x0a, 0xe8, 0x1c, 0x3b, 0x79, 0x7d, 0x8b, 0x3a, 0x0a, 0xe8,
    0x9c, 0x42, 0x58, 0xa0, 0x0b, 0x42, 0x0a, 0xe8, 0x9c, 0x41, 0x58, 0xa0, 0x0b, 0x41
};

/* Retail firmware 2.1.4, Pro Controller type, Bluetooth 12.0.0, DSP 0.2.3. */
static const uint8_t firmware[] = {2, 1, 4, 0x02, 12, 0, 0, 0, 0, 2, 3, 0};
static const uint8_t updated[4] = {0};
static const uint8_t battery_voltage[] = {0xa5, 0x0e, 0x00, 0x00};
static const uint8_t battery_charge[] = {0x34, 0x00, 0x83, 0x00};
static const uint8_t reply_18_01[] = {0x00, 0x00, 0x40, 0xf0, 0x00, 0x00, 0x60, 0x00};

static void overlay(uint32_t at, uint8_t *out, size_t size,
                    uint32_t field, const uint8_t *data, size_t length) {
    for (size_t i = 0; i < length; i++)
        if (field + i >= at && field + i < at + size) out[field + i - at] = data[i];
}

/* Three packed 12-bit pairs: centre, positive travel, negative travel. */
static void stick(const uint16_t x[3], const uint16_t y[3], uint8_t out[9]) {
    for (unsigned i = 0; i < 3; i++) {
        out[3 * i] = (uint8_t)x[i];
        out[3 * i + 1] = (uint8_t)(x[i] >> 8 | y[i] << 4);
        out[3 * i + 2] = (uint8_t)(y[i] >> 4);
    }
}

void pro2_ble_memory(const uint8_t address[6], uint32_t at, uint8_t *out, size_t size) {
    uint8_t head[18] = {0x01, 0x00}, calibration[9];
    uint32_t unit = address[0] | address[1] << 8 | address[2] << 16 | (uint32_t)address[3] << 24;
    snprintf((char *)head + 2, 15, "HEJ7%010u", (unsigned)unit);
    memset(out, 0xff, size);
    overlay(at, out, size, 0x13000, head, sizeof(head));
    overlay(at, out, size, 0x13012, product, sizeof(product));
    overlay(at, out, size, 0x13040, gyro, sizeof(gyro));
    for (unsigned side = 0; side < 2; side++) {
        uint32_t base = 0x13080 + side * 0x40;
        stick(pro2_ble_sticks[2 * side], pro2_ble_sticks[2 * side + 1], calibration);
        overlay(at, out, size, base, stick_model, sizeof(stick_model));
        overlay(at, out, size, base + sizeof(stick_model), calibration, sizeof(calibration));
    }
    overlay(at, out, size, 0x13100, accel, sizeof(accel));
    overlay(at, out, size, 0x1fd010, updated, sizeof(updated));
}

static int fixed(const uint8_t *data, size_t length, uint8_t *out, size_t capacity) {
    if (capacity < length) return -1;
    memcpy(out, data, length);
    return (int)length;
}

/* Which of the requested features exist, in the order the console expects. */
static int features(uint8_t mask, uint8_t sub, uint8_t selected, uint8_t *out, size_t capacity) {
    size_t length = sub == 0x01 ? 12 : sub == 0x06 ? 40 : 4;
    if (capacity < length) return -1;
    memset(out, 0, length);
    if (sub == 0x06) out[4] = selected;
    if (sub != 0x01) return (int)length;
    out[4] = mask & 0x01 ? 7 : 0;
    out[5] = mask & 0x02 ? 7 : 0;
    out[6] = mask & 0x04 ? 1 : 0;
    out[7] = mask & 0x80 ? 1 : 0;
    out[8] = mask & 0x10 ? 1 : 0;
    out[9] = mask & 0x20 ? 3 : 0;
    return (int)length;
}

int pro2_ble_command(const uint8_t address[6], uint8_t command, uint8_t sub,
                     const uint8_t *payload, size_t size, uint8_t *out, size_t capacity) {
    if (command == 0x02 && sub == 0x04 && size >= 8 && capacity >= 8u + payload[0]) {
        uint32_t at = payload[4] | payload[5] << 8 | payload[6] << 16 | (uint32_t)payload[7] << 24;
        memset(out, 0, 4);
        out[0] = payload[0];
        memcpy(out + 4, payload + 4, 4);
        pro2_ble_memory(address, at, out + 8, payload[0]);
        return 8 + payload[0];
    }
    if (command == 0x0c)
        return features(size ? payload[0] : 0, sub, size > 4 ? payload[4] : 0, out, capacity);
    if (command == 0x10 && sub == 0x01) return fixed(firmware, sizeof(firmware), out, capacity);
    if (command == 0x11 && sub == 0x03)
        return fixed(feature_11_03, sizeof(feature_11_03), out, capacity);
    if (command == 0x11 && sub == 0x01) return fixed((const uint8_t[]){1, 0, 0, 0}, 4, out, capacity);
    if (command == 0x0b && sub == 0x03)
        return fixed(battery_voltage, sizeof(battery_voltage), out, capacity);
    if (command == 0x0b && sub == 0x04)
        return fixed(battery_charge, sizeof(battery_charge), out, capacity);
    if (command == 0x18 && sub == 0x01) return fixed(reply_18_01, sizeof(reply_18_01), out, capacity);
    if (command == 0x18 && sub == 0x03 && capacity) {
        out[0] = size ? payload[0] : 0;
        return 1;
    }
    if (command == 0x16 && sub == 0x01 && capacity >= 24) {
        memset(out, 0, 24);
        return 24;
    }
    if (command == 0x07 && sub == 0x01) return fixed((const uint8_t[]){0}, 1, out, capacity);
    if (command == 0x09 || command == 0x0a) return 0;
    return -1;
}
