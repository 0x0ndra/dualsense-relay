#pragma once
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint8_t buttons[3];
    int64_t at;
} DsEdge;

typedef struct {
    DsEdge edges[4];
    unsigned count, overflow, busy, changes;
    bool fast_buttons;
    unsigned button_count;
    int64_t button_total, button_max;
    int64_t stick_at, total_us, max_us, sent_at;
} DsPacer;

void ds_change(DsPacer *p, const uint8_t *buttons, bool moved, int64_t now);
bool ds_due(const DsPacer *p, int64_t now, int64_t interval, int64_t minimum);
void ds_sent(DsPacer *p, int64_t now);
