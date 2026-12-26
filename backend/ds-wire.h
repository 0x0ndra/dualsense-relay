#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { DS_PACKET_SIZE = 79, DS_SAMPLES = 8 };
enum DsProfile { DS_OFF, DS_RESIST, DS_REACTIVE, DS_CLICK, DS_PROFILES };

typedef struct {
    uint8_t sticks[4], buttons[3];
    bool extended, mute;
    uint8_t battery;
    int16_t motion[6];  /* Switch coordinates, accel then gyro */
} DsInput;

typedef struct {
    int64_t time_us;
    int16_t values[6];
} DsSample;

typedef struct {
    DsSample samples[DS_SAMPLES];
    unsigned next;
    uint8_t battery;
    bool valid;
} DsMotion;

typedef struct {
    uint8_t low, high, lights, strength;
    enum DsProfile profile;
    bool low_battery;
} DsEffects;

bool ds_decode(const uint8_t *packet, size_t size, DsInput *input);
void ds_record(DsMotion *history, const DsInput *input, int64_t now);
void ds_stream(const DsMotion *history, uint8_t out[50], bool imu, int64_t now, int64_t previous);
bool ds_rumble(const uint8_t *packet, size_t size, int gain, DsEffects *effects);
void ds_encode(const DsEffects *effects, uint8_t sequence, bool reset_leds, uint8_t out[DS_PACKET_SIZE]);

enum DsGesture { DS_NONE, DS_NEXT_PROFILE, DS_STANDBY };
enum DsGesture ds_mute_action(int64_t *since, bool pressed, int64_t now);
