/* Nintendo pairing arithmetic for the BLE backend, without an OpenSSL dependency. */
#include "../src/pairing.h"
#include <string.h>

static uint8_t box[256];

static uint8_t rotate(uint8_t x, int n) { return (uint8_t)(x << n | x >> (8 - n)); }
static uint8_t twice(uint8_t x) { return (uint8_t)(x << 1 ^ (x >> 7) * 0x1b); }

/* FIPS-197 S-box from the multiplicative inverse and the affine transform. */
static void build_box(void) {
    uint8_t p = 1, q = 1;
    do {
        p ^= twice(p);
        q ^= (uint8_t)(q << 1);
        q ^= (uint8_t)(q << 2);
        q ^= (uint8_t)(q << 4);
        if (q & 0x80) q ^= 0x09;
        box[p] = q ^ rotate(q, 1) ^ rotate(q, 2) ^ rotate(q, 3) ^ rotate(q, 4) ^ 0x63;
    } while (p != 1);
    box[0] = 0x63;
}

static void encrypt(const uint8_t key[16], const uint8_t in[16], uint8_t out[16]) {
    uint8_t keys[176], s[16], t[16];
    if (!box[0]) build_box();
    memcpy(keys, key, 16);
    uint8_t round_constant = 1;
    for (unsigned i = 16; i < sizeof(keys); i += 4) {
        memcpy(t, keys + i - 4, 4);
        if (i % 16 == 0) {
            uint8_t first = t[0];
            t[0] = box[t[1]] ^ round_constant;
            t[1] = box[t[2]];
            t[2] = box[t[3]];
            t[3] = box[first];
            round_constant = twice(round_constant);
        }
        for (unsigned j = 0; j < 4; j++) keys[i + j] = keys[i + j - 16] ^ t[j];
    }
    for (unsigned i = 0; i < 16; i++) s[i] = in[i] ^ keys[i];
    for (unsigned round = 1; round <= 10; round++) {
        for (unsigned i = 0; i < 16; i++) t[i] = box[s[(i + 4 * (i % 4)) % 16]];
        for (unsigned i = 0; i < 16; i++) {
            const uint8_t *c = t + (i & ~3u);
            uint8_t mixed = t[i] ^ c[0] ^ c[1] ^ c[2] ^ c[3] ^ twice(t[i] ^ c[(i + 1) % 4]);
            s[i] = (round < 10 ? mixed : t[i]) ^ keys[16 * round + i];
        }
    }
    memcpy(out, s, 16);
}

void pairing_compute_ltk(const uint8_t a1[16], const uint8_t b1[16], uint8_t ltk[16]) {
    for (unsigned i = 0; i < 16; i++) ltk[i] = a1[i] ^ b1[i];
}

/* Key and challenge are byte reversed on the wire. */
gboolean pairing_compute_b2(const uint8_t *ltk, const uint8_t *a2, uint8_t *b2, GError **error) {
    (void)error;
    uint8_t key[16], challenge[16];
    for (unsigned i = 0; i < 16; i++) {
        key[i] = ltk[15 - i];
        challenge[i] = a2[15 - i];
    }
    encrypt(key, challenge, b2);
    return TRUE;
}
