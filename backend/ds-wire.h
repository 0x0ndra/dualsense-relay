#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { DS_PACKET_SIZE = 79, DS_SAMPLES = 8 };
enum DsProfile { DS_OFF, DS_RESIST, DS_REACTIVE, DS_CLICK, DS_PROFILES };

typedef struct {
    uint8_t sticks[4], buttons[3];
    uint8_t travel[2];
    int8_t zone; /* -1 left, 0 center or ambiguous, 1 right */
    bool extended, mute;
    uint8_t battery;
    int16_t motion[6];  /* Switch coordinates, accel then gyro */
} DsInput;

enum DsShortcut {
    DS_CAPTURE, DS_L3, DS_R3, DS_MINUS, DS_PLUS, DS_L, DS_R, DS_ZL, DS_ZR,
    DS_A, DS_B, DS_X, DS_Y, DS_HOME, DS_DISABLED,
    DS_UP, DS_RIGHT, DS_DOWN, DS_LEFT, DS_RELAY, DS_ANALOG, DS_SHORTCUTS = DS_ANALOG + 8
};

enum { DS_INPUTS = 29 };
typedef struct { uint8_t to[DS_INPUTS]; } DsMap;
bool ds_map_parse(DsMap *map, const char *text);

/* Optional profile suffix, in wire order. Gyro offsets use a +128 bias.
 * A zero-initialized struct means the original, uncalibrated response. */
typedef struct {
    uint8_t center[4], gyro[3], zone[2], curve[2];
} DsTuning;
_Static_assert(sizeof(DsTuning) == 11, "Unexpected tuning layout");
bool ds_tuning(DsTuning *out, const uint8_t *values, size_t size);

typedef struct {
    DsMap map;
    DsTuning tuning;
    bool mapped;
    enum DsShortcut left, right, held;
    unsigned threshold;
    bool clicked;
    uint8_t pressed;
} DsControls;

uint8_t ds_route(DsControls *controls, DsInput *input);
void ds_controls(DsControls *controls, DsInput *input);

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
    bool custom_light;
    uint8_t light[3];
} DsEffects;

bool ds_decode(const uint8_t *packet, size_t size, DsInput *input);
void ds_record(DsMotion *history, const DsInput *input, int64_t now);
void ds_stream(const DsMotion *history, uint8_t out[50], bool imu, int64_t now, int64_t previous);
bool ds_rumble(const uint8_t *packet, size_t size, int gain, DsEffects *effects);
void ds_encode(const DsEffects *effects, uint8_t sequence, bool reset_leds, uint8_t out[DS_PACKET_SIZE]);

enum DsGesture { DS_NONE, DS_NEXT_PROFILE, DS_STANDBY };
enum DsGesture ds_mute_action(int64_t *since, bool pressed, int64_t now);
