#include "link-tune.h"
#include "ds-source.h"
#include "ds-wire.h"
#include <string.h>
#include <glib/gstdio.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

/* Synthetic Bluetooth report with CRC independently calculated with zlib. */
static const uint8_t sample[79] = {
    0xa1,0x31,0,128,128,128,128,0,0,0,8,0,4,
    [18]=160,0,0x40,1,0x20,0xfe,100,0,0,32,0xd4,0xfe,
    [55]=7, [75]=0x2f,0x31,0xa6,0x81
};

static void decode(void) {
    DsInput in;
    for (unsigned i = 0; i < sizeof(sample); ++i) g_assert_false(ds_decode(sample, i, &in));
    g_assert_true(ds_decode(sample, sizeof(sample), &in));
    g_assert_true(in.extended && in.mute);
    g_assert_cmphex(in.battery, ==, 0x60);
    g_assert_cmpint(in.motion[0], ==, 150);
    g_assert_cmpint(in.motion[1], ==, -50);
    g_assert_cmpint(in.motion[2], ==, 4096);
    g_assert_cmpint(in.motion[3], ==, 428);
    g_assert_cmpint(in.motion[4], ==, -142);
    g_assert_cmpint(in.motion[5], ==, 285);
    uint8_t corrupt[79];
    memcpy(corrupt, sample, sizeof(sample));
    corrupt[10] ^= 0x10;
    g_assert_false(ds_decode(corrupt, sizeof(corrupt), &in));
}

static void motion(void) {
    DsMotion h = {0};
    DsInput in;
    g_assert_true(ds_decode(sample, sizeof(sample), &in));
    for (int i = 1; i <= 12; ++i) {
        in.motion[0] = i;
        ds_record(&h, &in, 5000*i);
    }
    uint8_t out[50] = {0xa1,0x30};
    ds_stream(&h, out, true, 60000, 45000);
    g_assert_cmphex(out[3], ==, 0x60);
    g_assert_cmphex(out[14], ==, 10);
    g_assert_cmphex(out[26], ==, 11);
    g_assert_cmphex(out[38], ==, 12);
    g_assert_cmphex(out[43], ==, 0x10);
    memset(out+14, 0, 36);
    ds_stream(&h, out, true, 95000, 80000);
    g_assert_cmphex(out[14], ==, 0);
    out[1] = 0x21;
    out[14] = 0x90;
    ds_stream(&h, out, true, 60000, 45000);
    g_assert_cmphex(out[14], ==, 0x90);
    ProState state = {.type=CONTROLLER_PRO, .source_motion=true};
    const uint8_t read_spi[17] = {0xa2,1,[11]=0x10,0x20,0x60,0,0,24};
    g_assert_true(pro_reply(&state, read_spi, sizeof(read_spi), 0, out));
    g_assert_cmphex(out[28], ==, 0x40);
    g_assert_cmphex(out[39], ==, 0x3b);
    g_assert_cmphex(out[40], ==, 0x34);
}

static void effects(void) {
    DsEffects fx = {.profile=DS_REACTIVE, .strength=2, .lights=3};
    uint8_t rumble[] = {0xa2,0x10,0,0,0xc9,0x40,0x40,0,1,0x40,0x72};
    uint8_t out[79];
    g_assert_false(ds_rumble(rumble, 10, 100, &fx));
    g_assert_true(ds_rumble(rumble, sizeof(rumble), 100, &fx));
    ds_encode(&fx, 3, false, out);
    g_assert_cmphex(out[6], ==, 255);
    g_assert_cmphex(out[7], ==, 255);
    g_assert_cmphex(out[14], ==, 0x21);
    g_assert_cmphex(out[25], ==, 0x21);
    g_assert_cmphex(out[47], ==, 10);
    const uint8_t crc[] = {0x98,0x96,0x9d,0x36};
    g_assert_cmpmem(out+75, 4, crc, 4);
    fx.custom_light = true;
    fx.light[1] = 45;
    uint8_t colored[79];
    ds_encode(&fx, 3, false, colored);
    g_assert_cmpmem(colored, 48, out, 48);
    g_assert_cmpmem(colored+48, 3, fx.light, 3);
    fx.low_battery = true;
    ds_encode(&fx, 3, false, colored);
    const uint8_t red[] = {80,0,0};
    g_assert_cmpmem(colored+48, 3, red, 3);
    fx.low_battery = fx.custom_light = false;
    rumble[4] = 1;
    rumble[10] = 0x40;
    g_assert_true(ds_rumble(rumble, sizeof(rumble), 100, &fx));
    g_assert_cmpint(fx.high + fx.low, ==, 0);
    fx.profile = DS_CLICK;
    ds_encode(&fx, 16, false, out);
    g_assert_cmphex(out[2], ==, 0);
    g_assert_cmphex(out[14], ==, 0x25);
    fx.profile = DS_OFF;
    ds_encode(&fx, 17, true, out);
    g_assert_cmphex(out[14], ==, 5);
    g_assert_cmphex(out[25], ==, 5);
    g_assert_cmphex(out[5], ==, 8);
}

static void window(void) {
    LinkWindow w = {.handle=13,.limit=2};
    link_window_sent(&w, 1000);
    g_assert_true(link_window_ready(&w, FALSE, 8000));
    link_window_sent(&w, 8000);
    g_assert_false(link_window_ready(&w, FALSE, 15000));
    g_assert_false(link_window_ready(&w, FALSE, 16000));
    g_assert_cmpuint(w.delayed, ==, 1);
    g_assert_true(link_window_ready(&w, TRUE, 17000));
    link_window_sent(&w, 17000);
    g_assert_false(link_window_ready(&w, TRUE, 18000));
    uint8_t other[] = {4,0x13,5,1,11,0,2,0};
    uint8_t both[] = {4,0x13,9,2,11,0,5,0,13,0,2,0};
    link_window_event(&w, other, sizeof(other), 19000);
    for (unsigned i=0; i<sizeof(both); ++i) link_window_event(&w,both,i,19500);
    g_assert_cmpuint(w.outstanding, ==, 3);
    int pair[2];
    g_assert_cmpint(socketpair(AF_UNIX,SOCK_SEQPACKET,0,pair), ==, 0);
    g_assert_cmpint(write(pair[0],both,sizeof(both)), ==, sizeof(both));
    g_assert_true(link_window_poll(&w,pair[1],20000));
    g_assert_cmpuint(w.outstanding, ==, 1);
    g_assert_cmpuint(w.completed, ==, 2);
    link_window_sent(&w, 23000);
    g_assert_false(link_window_ready(&w, FALSE, 79999));
    g_assert_true(link_window_ready(&w, FALSE, 80000));
    link_window_sent(&w, 80000);
    g_assert_false(link_window_ready(&w, FALSE, 81000));
    g_assert_cmpuint(w.recovered, ==, 1);
    g_assert_cmpuint(w.outstanding, ==, 3);
    link_window_event(&w,both,sizeof(both),81500);
    g_assert_cmpuint(w.outstanding, ==, 1);
    both[10]=8;
    link_window_event(&w,both,sizeof(both),82000);
    g_assert_cmpuint(w.outstanding, ==, 0);
    close(pair[0]);
    g_assert_false(link_window_poll(&w,pair[1],83000));
    close(pair[1]);
    w.limit=0;
    for (int i=0; i<10; ++i) link_window_sent(&w,90000);
    g_assert_true(link_window_ready(&w,FALSE,90000));
    g_assert_cmpuint(w.outstanding, ==, 0);
}

static void pacing(void) {
    DsPacer p = {0};
    uint8_t pressed[3] = {4}, released[3] = {0};
    ds_sent(&p, 10000);
    g_assert_false(ds_due(&p, 24999, 15000, 6000));
    g_assert_true(ds_due(&p, 25000, 15000, 6000));
    ds_change(&p, pressed, false, 11000);
    ds_change(&p, released, false, 12500);
    g_assert_false(ds_due(&p, 15999, 15000, 6000));
    g_assert_true(ds_due(&p, 16000, 15000, 6000));
    g_assert_false(ds_due(&p, 16000, 15000, 0));
    g_assert_cmphex(p.edges[0].buttons[0], ==, 4);
    ds_sent(&p, 16000);
    g_assert_cmphex(p.edges[0].buttons[0], ==, 0);
    g_assert_true(ds_due(&p, 22000, 15000, 6000));
    ds_sent(&p, 22000);
    g_assert_cmpint(p.count, ==, 0);
    g_assert_cmpint(p.max_us, ==, 9500);
    ds_change(&p, NULL, true, 29000);
    g_assert_true(ds_due(&p, 29000, 15000, 6000));
    for (int i=0; i<5; ++i) ds_change(&p, pressed, false, 30000+i);
    g_assert_cmpuint(p.overflow, ==, 4);
    g_assert_cmpuint(p.count, ==, 1);
}

static void no_log(const char *event, const char *detail) { (void)event; (void)detail; }

static void player_lights(void) {
    const uint8_t expected[] = {0, 4, 31, 10, 31, 31, 31, 21, 31, 31, 31, 31, 31, 31, 31, 27};
    for (unsigned i = 0; i < G_N_ELEMENTS(expected); i++) {
        uint8_t out[DS_PACKET_SIZE];
        DsEffects fx = {.lights=i};
        ds_encode(&fx, 0, FALSE, out);
        g_assert_cmpuint(out[47], ==, expected[i]);
    }
}

static void admission(void) {
    ProState state = {0};
    gint64 release = 0;
    int control[2];
    const char *pad = "01:02:03:04:05:06";
    g_assert_true(ds_source_configure(pad, &state, &release, no_log));
    g_assert_cmpint(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, control), ==, 0);
    for (int i = 0; i < 2; i++) {
        g_assert_false(ds_source_take(i, control[0], pad, BT_SECURITY_LOW));
        g_assert_false(ds_source_take(i, control[0], "10:11:12:13:14:15", BT_SECURITY_HIGH));
    }
    g_assert_false(ds_source_take(2, control[0], pad, BT_SECURITY_MEDIUM));
    g_assert_true(ds_source_take(0, control[0], pad, BT_SECURITY_HIGH));
    ds_source_close();
    close(control[1]);
}

static void bond_record(void) {
    ProState state = {0};
    gint64 release = 0;
    g_assert_true(ds_source_configure("01:02:03:04:05:06", &state, &release, no_log));
    uint8_t out[DS_SOURCE_LINK_KEY_SIZE];
    const char *valid = "[DeviceID]\nVendor=1356\nProduct=3302\n[LinkKey]\n"
                        "Key=000000000000000000000000000000ff\nType=4\nPINLength=0\n";
    g_autoptr(GKeyFile) info = g_key_file_new();
    g_assert_true(g_key_file_load_from_data(info, valid, -1, G_KEY_FILE_NONE, NULL));
    g_assert_true(ds_source_parse_bond(info, out));
    g_assert_cmpuint(out[0], ==, 6);
    g_assert_cmpuint(out[7], ==, 4);
    g_assert_cmpuint(out[23], ==, 255);
    g_assert_cmpuint(out[24], ==, 0);
    const char *bad[][3] = {
        {"DeviceID", "Vendor", "0"}, {"DeviceID", "Product", "0"},
        {"LinkKey", "Key", "GG000000000000000000000000000000"}, {"LinkKey", "Key", "00"},
        {"LinkKey", "Type", "3"}, {"LinkKey", "Type", "9"},
        {"LinkKey", "PINLength", "17"}, {"LinkKey", "PINLength", NULL}
    };
    for (size_t i = 0; i < G_N_ELEMENTS(bad); ++i) {
        g_assert_true(g_key_file_load_from_data(info, valid, -1, G_KEY_FILE_NONE, NULL));
        if (bad[i][2]) g_key_file_set_string(info, bad[i][0], bad[i][1], bad[i][2]);
        else g_key_file_remove_key(info, bad[i][0], bad[i][1], NULL);
        memset(out, 0xaa, sizeof(out));
        g_assert_false(ds_source_parse_bond(info, out));
        for (size_t j = 0; j < sizeof(out); ++j) g_assert_cmpuint(out[j], ==, 0xaa);
    }
}

static void save_gain(const char *dir, const char *contents) {
    g_autofree char *draft = g_build_filename(dir, "pending", NULL);
    g_autofree char *dest = g_build_filename(dir, "bridge.env", NULL);
    g_assert_true(g_file_set_contents(draft, contents, -1, NULL));
    g_assert_cmpint(g_rename(draft, dest), ==, 0);
    for (int i = 0; i < 10 && g_main_context_pending(NULL); ++i)
        g_main_context_iteration(NULL, FALSE);
}

static void loopback(void) {
    int control[2], data[2];
    const char *addr = "01:02:03:04:05:06";
    g_assert_cmpint(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, control), ==, 0);
    g_assert_cmpint(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, data), ==, 0);
    ProState state = {.vibration=true, .lights=1};
    gint64 release = 1;
    g_assert_true(ds_source_configure(addr, &state, &release, no_log));
    g_assert_true(ds_source_take(0,control[0],addr,BT_SECURITY_MEDIUM));
    g_assert_true(ds_source_take(1,data[0],addr,BT_SECURITY_MEDIUM));
    uint8_t simple[] = {0xa1,1,255,0,0,255,0x28,0,0,0,0};
    g_assert_cmpint(write(data[1], simple, sizeof(simple)), ==, sizeof(simple));
    g_assert_true(g_main_context_iteration(NULL, FALSE));
    g_assert_cmpint(state.buttons[0], ==, 4);
    g_assert_cmpint(state.sticks[0], ==, 3625);
    g_assert_cmpint(state.sticks[1], ==, 3499);
    g_assert_cmpint(state.sticks[2], ==, 548);
    g_assert_cmpint(state.sticks[3], ==, 482);
    g_assert_cmpint(release, ==, 0);
    uint8_t out[79];
    const uint8_t rumble[] = {0xa2,0x10,0,0,0xc8,0,0,0,0,0,0};
    ds_source_feedback(rumble, sizeof(rumble));
    gint64 now = g_get_monotonic_time();
    ds_source_update(now);
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, 79);
    g_assert_cmpint(out[6], >, 0);
    g_assert_cmpint(out[47], ==, 4);
    g_autofree char *dir = g_dir_make_tmp("relay-XXXXXX", NULL);
    g_autofree char *dest = g_build_filename(dir, "bridge.env", NULL);
    g_assert_true(ds_source_watch_gain(dir));
    save_gain(dir, "DS_RUMBLE=0\n");
    ds_source_pulse(255,255);
    ds_source_update(now+30000);
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, 79);
    g_assert_cmpint(out[6], ==, 0);
    save_gain(dir, "DS_RUMBLE=100\n");
    ds_source_feedback(rumble, sizeof(rumble));
    ds_source_update(now+60000);
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, 79);
    guint full = out[6];
    g_assert_cmpuint(full, >, 0);
    save_gain(dir, "DS_RUMBLE=50\n");
    save_gain(dir, "DS_RUMBLE=101\n");
    ds_source_feedback(rumble, sizeof(rumble));
    ds_source_update(now+90000);
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, 79);
    g_assert_cmpuint(out[6], ==, full / 2);
    /* Updating the map on the same connection changes Cross from B to A.
     * Invalid and incomplete layouts must leave the entire mapping intact. */
    save_gain(dir, "DS_MAP=0,1,2,3,4,5,6,7,8,10,9,11,12,13,19,15,16,17,18,1,2,20,21,22,23,24,25,26,27\n");
    for (int i=0; i<2; i++) {
        g_assert_cmpint(write(data[1], simple, sizeof(simple)), ==, sizeof(simple));
        g_assert_true(g_main_context_iteration(NULL, FALSE));
        g_assert_cmpint(state.buttons[0], ==, 8);
        save_gain(dir, "DS_MAP=0,1,2,3,bad\n");
    }
    g_unlink(dest);
    g_rmdir(dir);
    ds_source_pulse(255,80);
    now = g_get_monotonic_time();
    ds_source_update(now+110000);
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, 79);
    g_assert_cmpint(out[6], ==, 40);
    g_assert_cmpint(out[7], ==, 55);
    ds_source_update(now+200000);
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, 79);
    g_assert_cmpint(out[6], ==, 0);
    ds_source_close();
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, 79);
    g_assert_cmpint(out[14], ==, 5);
    g_assert_cmpint(state.buttons[0], ==, 0);
    close(control[1]);
    close(data[1]);
}

static gboolean parse_profile(const char *text, uint8_t out[DS_INPUTS]) {
    DsMap layout;
    if (!ds_map_parse(&layout, text)) return FALSE;
    memcpy(out, layout.to, DS_INPUTS);
    return TRUE;
}

static void check_identify(int fd, const char *address, char expected) {
    g_assert_cmpint(send(fd, address, strlen(address), 0), ==, (int)strlen(address));
    while (g_main_context_pending(NULL)) g_main_context_iteration(NULL, FALSE);
    char reply;
    g_assert_cmpint(recv(fd, &reply, 1, MSG_DONTWAIT), ==, 1);
    g_assert_cmpint(reply, ==, expected);
}

static void pad_profiles(void) {
    const char *first = "01:02:03:04:05:06", *second = "10:11:12:13:14:15";
    const char *swap = "0,1,2,3,4,5,6,7,8,10,9,11,12,13,19,15,16,17,18,1,2,20,21,22,23,24,25,26,27";
    const char *base = "0,1,2,3,4,5,6,7,8,9,10,11,12,13,19,15,16,17,18,1,2,20,21,22,23,24,25,26,27";
    g_autofree char *dir = g_dir_make_tmp("relay-XXXXXX", NULL);
    g_autofree char *other = g_build_filename(dir, "pro2-map-01:02:03:04:05:06.csv", NULL);
    g_autofree char *path = g_build_filename(dir, "pro2-map-10:11:12:13:14:15.csv", NULL);
    g_autofree char *env = g_build_filename(dir, "bridge.env", NULL);
    g_autofree char *ack = g_build_filename(dir, "profile", NULL);
    g_autofree char *trigger = g_build_filename(dir, "trigger", NULL);
    g_autofree char *color = g_build_filename(dir, "pro2-map-10:11:12:13:14:15.color", NULL);
    g_assert_true(g_file_set_contents(color, "ffffff,ff0080", -1, NULL));
    g_autofree char *old = g_strdup(g_getenv("RUNTIME_DIRECTORY"));
    g_setenv("RUNTIME_DIRECTORY", dir, TRUE);
    g_assert_true(g_file_set_contents(path, swap, -1, NULL));
    DsControls encoder = {.mapped = true};
    g_assert_true(ds_map_parse(&encoder.map, base));
    ProState state = {0};
    gint64 release = 0;
    int data[2], control[2];
    g_assert_cmpint(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, control), ==, 0);
    g_assert_cmpint(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, data), ==, 0);
    g_assert_true(ds_source_configure(first, &state, &release, no_log));
    ds_source_share("01:02:03:04:05:06,10:11:12:13:14:15");
    ds_source_profiles(&encoder, parse_profile);
    g_assert_true(ds_source_watch_gain(dir));
    g_assert_true(ds_source_take(0,control[0],second,BT_SECURITY_MEDIUM));
    g_assert_true(ds_source_take(1,data[0],second,BT_SECURITY_MEDIUM));
    g_assert_cmpuint(encoder.map.to[10], ==, DS_A);
    g_autofree char *confirmed = NULL;
    gsize length;
    g_assert_true(g_file_get_contents(ack, &confirmed, &length, NULL));
    g_assert_cmpmem(confirmed, 17, second, 17);
    g_assert_cmpmem(confirmed+17, length-17, encoder.map.to, DS_INPUTS);
    g_autofree char *mode = NULL;
    g_assert_true(g_file_get_contents(trigger, &mode, &length, NULL));
    g_assert_cmpuint(length, ==, 18);
    g_assert_cmpmem(mode, 17, second, 17);
    g_assert_cmpuint(mode[17], ==, DS_REACTIVE);
    g_assert_true(g_file_set_contents(other, base, -1, NULL));
    g_assert_true(g_file_set_contents(path, "1,2", -1, NULL));
    save_gain(dir, "DS_MAP=0,1,2,3,4,5,6,7,8,9,10,11,12,13,19,15,16,17,18,1,2,20,21,22,23,24,25,26,27\n");
    g_assert_cmpuint(encoder.map.to[10], ==, DS_A);
    uint8_t cross[] = {0xa1,1,128,128,128,128,0x28,0,0,0,0};
    for (int i=0; i<2; ++i) {
        g_assert_cmpint(write(data[1], cross, sizeof(cross)), ==, sizeof(cross));
        g_assert_true(g_main_context_iteration(NULL, FALSE));
        g_assert_cmpint(state.buttons[0], ==, i ? 4 : 8);
        if (!i) {
            g_assert_cmpint(g_rename(other, path), ==, 0);
            save_gain(dir, "DS_RUMBLE=75\n");
            g_assert_cmpuint(encoder.map.to[10], ==, DS_B);
        }
    }
    g_autofree char *custom = g_strconcat(swap, "\n132,128,128,128,130,128,128,5,10,1,2", NULL);
    uint8_t frame[79];
    gint64 now = g_get_monotonic_time();
    ds_source_update(now);
    g_assert_cmpint(recv(data[1],frame,79,MSG_DONTWAIT), ==, 79);
    const uint8_t pink[] = {80,0,40};
    g_assert_cmpmem(frame+48, 3, pink, 3);
    const char *updates[] = {"ffffff,zzzzzz", "eeeeee,ff0080", "ffffff,000000", "ffffff,auto"};
    for (unsigned i = 0; i < G_N_ELEMENTS(updates); i++) {
        g_assert_true(g_file_set_contents(color, updates[i], -1, NULL));
        while (g_main_context_pending(NULL)) g_main_context_iteration(NULL, FALSE);
        ds_source_update(now + (i+1)*30000);
        int size = recv(data[1], frame, 79, MSG_DONTWAIT);
        if (i < 2) g_assert_cmpint(size, ==, -1);
        else {
            g_assert_cmpint(size, ==, 79);
            g_assert_cmpint(frame[48]+frame[49]+frame[50] > 0, ==, i == 3);
        }
    }
    g_unlink(color);
    g_assert_true(g_file_set_contents(path, custom, -1, NULL));
    save_gain(dir, "DS_RUMBLE=75\n");
    g_assert_cmpuint(encoder.tuning.center[0], ==, 132);
    g_assert_cmpuint(encoder.tuning.curve[1], ==, 2);
    g_assert_cmpuint(encoder.map.to[10], ==, DS_A);
    g_clear_pointer(&confirmed,g_free);
    g_assert_true(g_file_get_contents(ack, &confirmed, &length, NULL));
    g_assert_cmpmem(confirmed + 17 + DS_INPUTS, length - 17 - DS_INPUTS, &encoder.tuning, sizeof(DsTuning));
    g_autofree char *invalid = g_strconcat(base, "\n132,128,128,128,130,128,128,5,10,1,3", NULL);
    g_assert_true(g_file_set_contents(path, invalid, -1, NULL));
    save_gain(dir, "DS_RUMBLE=75\n");
    g_assert_cmpuint(encoder.map.to[10], ==, DS_A);
    g_assert_cmpuint(encoder.tuning.curve[1], ==, 2);
    g_assert_true(g_file_set_contents(path, base, -1, NULL));
    save_gain(dir, "DS_RUMBLE=75\n");
    g_assert_cmpuint(encoder.map.to[10], ==, DS_B);
    g_assert_cmpuint(encoder.tuning.center[0], ==, 0);
    uint8_t released[79];
    memcpy(released, sample, sizeof(sample));
    released[12] = 0;
    const uint8_t crc[] = {0x1e,0x9c,0x1a,0x18};
    memcpy(released+75, crc, sizeof(crc));
    for (int i = 0; i < 2; ++i) {
        g_assert_cmpint(write(data[1], i ? released : sample, sizeof(sample)), ==, sizeof(sample));
        g_assert_true(g_main_context_iteration(NULL, FALSE));
    }
    g_clear_pointer(&mode,g_free);
    g_assert_true(g_file_get_contents(trigger, &mode, &length, NULL));
    g_assert_cmpuint(length, ==, 18);
    g_assert_cmpuint(mode[17], ==, DS_CLICK);
    g_autofree char *socket_path = g_build_filename(dir, "identify", NULL);
    struct sockaddr_un target = {.sun_family=AF_UNIX};
    int client = socket(AF_UNIX, SOCK_DGRAM, 0);
    g_assert_cmpint(client, >=, 0);
    g_assert_cmpint(bind(client, (struct sockaddr *)&target, sizeof(sa_family_t)), ==, 0);
    g_strlcpy(target.sun_path, socket_path, sizeof(target.sun_path));
    g_assert_cmpint(connect(client, (struct sockaddr *)&target, sizeof(target)), ==, 0);
    check_identify(client, second, '0'); /* vibration disabled */
    state.vibration = true;
    check_identify(client, first, '0');
    check_identify(client, "bad", '0');
    check_identify(client, second, '1');
    check_identify(client, second, '0'); /* cooldown */
    ds_source_levels(12, 8);
    ds_source_update(g_get_monotonic_time()+150000);
    g_assert_cmpint(recv(data[1],frame,79,MSG_DONTWAIT), ==, 79);
    g_assert_cmpuint(frame[6], ==, 75);
    g_assert_cmpuint(frame[7], ==, 82);
    ds_source_update(g_get_monotonic_time()+300000);
    g_assert_cmpint(recv(data[1],frame,79,MSG_DONTWAIT), ==, 79);
    g_assert_cmpuint(frame[6]+frame[7], ==, 0);
    close(client);
    ds_source_close();
    g_assert_false(g_file_test(socket_path, G_FILE_TEST_EXISTS));
    g_assert_false(g_file_test(trigger, G_FILE_TEST_EXISTS));
    g_assert_false(g_file_test(ack, G_FILE_TEST_EXISTS));
    if (old) g_setenv("RUNTIME_DIRECTORY",old,TRUE);
    else g_unsetenv("RUNTIME_DIRECTORY");
    close(control[1]);
    close(data[1]);
    g_unlink(env);
    g_unlink(path);
    g_rmdir(dir);
}

static unsigned dispatches;

static void dispatched(void) { ++dispatches; }

static void shared_radio(void) {
    int control[2], data[2];
    const char *addr = "01:02:03:04:05:06";
    g_assert_cmpint(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, control), ==, 0);
    g_assert_cmpint(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, data), ==, 0);
    ProState state = {.vibration=true};
    gint64 release = 0;
    g_assert_true(ds_source_configure(addr, &state, &release, no_log));
    g_assert_true(ds_source_take(0,control[0],addr,BT_SECURITY_MEDIUM));
    g_assert_true(ds_source_take(1,data[0],addr,BT_SECURITY_MEDIUM));
    ds_source_set_change_hook(dispatched);
    uint8_t input[] = {0xa1,1,128,128,128,128,8,0,0,0,0};
    for (int i = 0; i < 3; ++i) {
        input[2] = 155 + i * 50;
        input[6] = i == 1 ? 0x28 : 0x08;
        g_assert_cmpint(write(data[1], input, sizeof(input)), ==, sizeof(input));
    }
    g_assert_true(g_main_context_iteration(NULL, FALSE));
    g_assert_cmpuint(dispatches, ==, 1);
    g_assert_cmpint(state.sticks[0], ==, 3625);
    g_assert_cmpuint(ds_pacer.count, ==, 2);
    g_assert_cmpint(ds_pacer.edges[0].buttons[0], ==, 4);
    g_assert_cmpint(ds_pacer.edges[1].buttons[0], ==, 0);

    uint8_t out[79];
    gint64 now = g_get_monotonic_time();
    ds_source_update(now);
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, 79);
    uint8_t pulse[] = {0xa2,0x10,0,0,0xc8,0,0,0,0,0,0};
    ds_source_feedback(pulse, sizeof(pulse));
    pulse[4] = 0;
    ds_source_feedback(pulse, sizeof(pulse));
    ds_source_update(now + 14999);
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, -1);
    ds_source_update(now + 15000);
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, 79);
    g_assert_cmpint(out[6], >, 0);
    ds_source_update(now + 30000);
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, 79);
    g_assert_cmpint(out[6], ==, 0);
    g_assert_cmpint(write(data[1],sample,sizeof(sample)), ==, sizeof(sample));
    g_assert_true(g_main_context_iteration(NULL, FALSE));
    uint8_t released[79];
    memcpy(released, sample, sizeof(sample));
    released[12] = 0;
    const uint8_t crc[] = {0x1e,0x9c,0x1a,0x18};
    memcpy(released+75, crc, sizeof(crc));
    g_assert_cmpint(write(data[1],released,sizeof(released)), ==, sizeof(released));
    g_assert_true(g_main_context_iteration(NULL, FALSE));
    ds_source_update(now + 45000);
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, 79);
    g_assert_cmpint(out[7], >, 0);
    g_assert_cmpint(out[14], ==, 0x25);
    ds_source_update(now + 180000);
    g_assert_cmpint(recv(data[1],out,79,MSG_DONTWAIT), ==, 79);
    g_assert_cmpint(out[7], ==, 0);
    ds_source_set_change_hook(NULL);
    ds_source_close();
    close(data[1]);
    close(control[1]);
}

/* Test-only report generator. Encode a finger in either Sony contact slot. */
static void contact(uint8_t *p, int slot, unsigned x) {
    p[35] = p[39] = 0x80;
    uint8_t *d = p + 35 + 4*slot;
    d[0] = 3;
    d[1] = x;
    d[2] = (x >> 8) | 0x10;
    d[3] = 10;
}

static void seal(uint8_t *p) {
    uint32_t sum = UINT32_MAX;
    for (int i=0; i<75; ++i) {
        sum ^= p[i];
        for (int n=0; n<8; ++n)
            sum = (sum & 1) ? (sum >> 1) ^ 0xedb88320u : sum >> 1;
    }
    for (int i=0; i<4; ++i) p[75+i] = ~sum >> (8*i);
}

static void shortcuts(void) {
    uint8_t data[79];
    memcpy(data, sample, 79);
    data[12] = 2;
    DsInput in;
    DsControls c = {.left=DS_L3, .right=DS_R3};
    const unsigned positions[] = {639,640,1279,1280,1919,1920};
    const int zones[] = {-1,0,0,1,1,0};
    for (int i=0; i<6; i++) {
        contact(data,i%2,positions[i]);
        seal(data);
        g_assert_true(ds_decode(data,79,&in));
        g_assert_cmpint(in.zone,==,zones[i]);
    }
    /* A moving finger can't change actions while held. */
    contact(data,0,200);
    seal(data);
    g_assert_true(ds_decode(data,79,&in));
    ds_controls(&c,&in);
    g_assert_cmphex(in.buttons[1],==,64);
    g_assert_cmphex(in.buttons[2],==,0);
    contact(data,1,1500);
    seal(data);
    g_assert_true(ds_decode(data,79,&in));
    ds_controls(&c,&in);
    g_assert_cmphex(in.buttons[1],==,64);
    data[12]=0;
    seal(data);
    g_assert_true(ds_decode(data,79,&in));
    ds_controls(&c,&in);
    g_assert_cmphex(in.buttons[1],==,0);
    data[12]=2;
    seal(data);
    g_assert_true(ds_decode(data,79,&in));
    ds_controls(&c,&in);
    g_assert_cmphex(in.buttons[1],==,128);
    /* Two fingers, or no finger, fall back to Capture. */
    for (int i=0; i<2; ++i) {
        data[35]=data[39]=i?128:0;
        seal(data);
        g_assert_true(ds_decode(data,79,&in));
        c.clicked=false;
        ds_controls(&c,&in);
        g_assert_cmphex(in.buttons[2],==,2);
    }
    c.clicked=false;
    c.right=DS_A;
    in=(DsInput){.extended=true,.zone=1,.buttons={0x28,0,2}};
    ds_controls(&c,&in);
    g_assert_cmphex(in.buttons[0],==,0x68);
    g_assert_cmphex(in.buttons[2],==,0);
    c.left=DS_DISABLED;
    c.clicked=false;
    in=(DsInput){.extended=true,.zone=-1,.buttons={8,0,3}};
    ds_controls(&c,&in);
    g_assert_cmphex(in.buttons[2],==,1);
}

static void trigger_point(void) {
    DsControls c={.threshold=20};
    const int travel[][3]={{50,51,8},{51,48,12},{42,40,4},{0,0,0}};
    for(unsigned i=0; i<G_N_ELEMENTS(travel); i++) {
        DsInput in={.extended=true,.travel={travel[i][0],travel[i][1]},.buttons={8,15,0}};
        ds_controls(&c,&in);
        g_assert_cmpint(in.buttons[1],==,travel[i][2]+3);
    }
    c.threshold=0;
    DsInput normal={.extended=true,.buttons={8,4,0}};
    ds_controls(&c,&normal);
    g_assert_cmphex(normal.buttons[1],==,4);
    c.threshold=1;
    DsInput tiny={.extended=true,.travel={3,0}};
    ds_controls(&c,&tiny);
    g_assert_cmphex(tiny.buttons[1],==,4);
    tiny.travel[0]=0;
    ds_controls(&c,&tiny);
    g_assert_cmphex(tiny.buttons[1],==,0);
    c.threshold=100;
    DsInput full={.extended=true,.travel={255,254}};
    ds_controls(&c,&full);
    g_assert_cmphex(full.buttons[1],==,4);
    DsInput simple={.buttons={8,8,2}};
    ds_controls(&c,&simple);
    g_assert_cmphex(simple.buttons[1],==,8);
    g_assert_cmphex(simple.buttons[2],==,2);
}

static void remap(void) {
    const char *map = "0,1,2,3,4,5,6,7,8,9,10,11,12,13,19,15,16,17,18,1,2,20,21,22,23,24,25,26,27";
    DsControls c = {.mapped=true};
    g_assert_true(ds_map_parse(&c.map,map));
    g_assert_false(ds_map_parse(&c.map,"0,1"));
    g_assert_false(ds_map_parse(&c.map,"28,1"));
    g_autofree char *bad = g_strconcat(map,",0",NULL);
    g_assert_false(ds_map_parse(&c.map,bad));
    g_assert_cmpint(c.map.to[28],==,27);
    for (int i=0; i<256; ++i) {
        DsInput in={.extended=true,.sticks={i,255-i,0,255},.buttons={0xf0 | i%9,i,1}};
        DsInput before=in;
        ds_controls(&c,&in);
        g_assert_cmpmem(in.sticks,4,before.sticks,4);
        g_assert_cmpmem(in.buttons,3,before.buttons,3);
    }
    DsInput rest={.extended=true,.sticks={128,128,128,128},.buttons={8}};
    DsInput in=rest;
    c.map.to[DS_A]=DS_B;
    c.map.to[DS_B]=DS_A;
    in.buttons[0]=0x28;
    ds_controls(&c,&in);
    g_assert_cmpint(in.buttons[0],==,0x48);
    c.map.to[DS_A]=DS_DISABLED;
    c.map.to[DS_UP]=DS_B;
    c.map.to[DS_RIGHT]=DS_DOWN;
    in=rest; in.buttons[0]=0x41;
    ds_controls(&c,&in);
    g_assert_cmpint(in.buttons[0],==,0x24);
    in=rest; in.mute=true;
    c.map.to[14]=DS_HOME;
    ds_controls(&c,&in);
    g_assert_false(in.mute);
    g_assert_cmpint(in.buttons[2],==,1);
    in=rest; in.buttons[2]=2;
    c.map.to[DS_CAPTURE]=DS_RELAY;
    ds_controls(&c,&in);
    g_assert_true(in.mute);
    g_assert_cmpint(in.buttons[2],==,0);
    c.map.to[21]=DS_ZR;
    c.map.to[22]=DS_ANALOG+7;
    c.map.to[DS_B]=DS_ANALOG+2;
    in=rest; in.sticks[0]=218; in.sticks[1]=64; in.buttons[0]=0x28;
    ds_controls(&c,&in);
    g_assert_cmpint(in.sticks[2],==,38);
    g_assert_cmpint(in.sticks[1],==,255);
    g_assert_cmpint(in.buttons[1],==,8);
    in=rest; in.sticks[1]=65;
    ds_controls(&c,&in);
    g_assert_cmpint(in.buttons[1],==,0);
    for (unsigned i=0; i<DS_INPUTS; i++) {
        for (unsigned j=0; j<DS_SHORTCUTS; j++) {
            c.map.to[i]=j;
            in=(DsInput){.extended=true,.mute=true,.buttons={0xf1,255,3},.sticks={0,255,255,0}};
            ds_controls(&c,&in);
            g_assert_cmpint(in.buttons[0]&15,<=,8);
            ds_controls(&c,&rest);
            g_assert_cmpint(rest.buttons[0],==,8);
            g_assert_cmpint(rest.buttons[1]|rest.buttons[2]|rest.mute,==,0);
        }
    }
}

static void timeline(void) {
    DsTimeline h = {0};
    DsPacer p = {.timeline=&h};
    uint8_t buttons[3] = {0};
    ds_sent(&p, 5);
    ds_change(&p, NULL, true, 10);
    ds_sent(&p, 20);
    g_assert_cmpuint(h.sequence, ==, 0);
    for (int i = 1; i <= 70; i++) {
        ds_change(&p, buttons, false, i*1000);
        ds_sent(&p, i*1000+i);
    }
    g_assert_cmpuint(h.sequence, ==, 140);
    g_assert_cmpuint(h.us[5], ==, 70);
    g_assert_cmpuint(h.us[6], ==, 7);
}

static void recent_buttons(void) {
    DsTimeline h = {0};
    DsPacer p = {.timeline=&h};
    uint8_t down[3] = {0x28, 0, 16}, up[3] = {8}, frame[3] = {8};
    ds_change(&p, down, false, 1000);
    ds_change(&p, up, false, 3500);
    ds_recent_buttons(&p, frame, 5000);
    g_assert_cmpmem(frame, 3, down, 3);
    /* Unsuccessful writes leave the tap at the head and record no time. */
    ds_recent_buttons(&p, frame, 7000);
    g_assert_cmpuint(h.sequence, ==, 0);
    g_assert_cmpmem(frame, 3, down, 3);
    ds_sent(&p, 7200);
    g_assert_cmpuint(h.us[0], ==, 6200);
    ds_recent_buttons(&p, frame, 11000);
    g_assert_cmpmem(frame, 3, up, 3);
    ds_sent(&p, 11300);
    g_assert_cmpuint(h.us[1], ==, 7800);
    ds_change(&p, down, false, 12000);
    ds_change(&p, up, false, 52500);
    ds_recent_buttons(&p, frame, 53000);
    g_assert_cmpuint(p.count, ==, 1);
    g_assert_cmpmem(frame, 3, up, 3);
    memcpy(frame, down, 3);
    ds_recent_buttons(&p, frame, 100000);
    g_assert_cmpmem(frame, 3, down, 3);
    g_assert_cmpuint(p.count, ==, 0);
    g_assert_cmpuint(p.overflow, ==, 2);
    g_assert_cmpuint(h.sequence, ==, 4);
}

static void button_priority(void) {
    DsPacer p={.fast_buttons=true};
    uint8_t buttons[3]={8};
    ds_sent(&p,10000);
    ds_change(&p,NULL,true,10500);
    g_assert_false(ds_due(&p,14000,15000,6000));
    ds_change(&p,buttons,false,11900);
    g_assert_false(ds_due(&p,13999,15000,6000));
    g_assert_true(ds_due(&p,14000,15000,6000));
    g_assert_false(ds_due(&p,14000,15000,0));
    ds_sent(&p,14000);
    g_assert_cmpuint(p.button_count,==,1);
    g_assert_cmpint(p.button_total,==,2100);
    g_assert_cmpint(p.button_max,==,2100);
    g_assert_cmpint(p.total_us,==,3500);
    g_assert_false(ds_due(&p,20000,15000,6000));
}

static void gestures(void) {
    int64_t since = 0;
    g_assert_cmpint(ds_mute_action(&since,false,10), ==, DS_NONE);
    g_assert_cmpint(ds_mute_action(&since,true,100), ==, DS_NONE);
    g_assert_cmpint(ds_mute_action(&since,false,50000), ==, DS_NEXT_PROFILE);
    g_assert_cmpint(ds_mute_action(&since,false,51000), ==, DS_NONE);
    g_assert_cmpint(ds_mute_action(&since,true,100000), ==, DS_NONE);
    g_assert_cmpint(ds_mute_action(&since,true,2099999), ==, DS_NONE);
    g_assert_cmpint(ds_mute_action(&since,true,2100000), ==, DS_STANDBY);
    g_assert_cmpint(ds_mute_action(&since,false,2150000), ==, DS_NONE);
}

int main(int argc, char **argv) {
    g_test_init(&argc, &argv, NULL);
    g_setenv("DS_ENHANCED","1",TRUE);
    g_setenv("DS_CONFIRM","1",TRUE);
    g_setenv("DS_TRIGGER_MODE","2",TRUE);
    g_setenv("DS_TRIGGER_FORCE","2",TRUE);
    g_setenv("DS_RUMBLE","85",TRUE);
    g_setenv("DS_FEEDBACK_INTERVAL_US","15000",TRUE);
    g_test_add_func("/ds/player-lights", player_lights);
    g_test_add_func("/ds/admission", admission);
    g_test_add_func("/ds/bond", bond_record);
    g_test_add_func("/ds/remap",remap);
    g_test_add_func("/ds/decode",decode);
    g_test_add_func("/ds/motion",motion);
    g_test_add_func("/ds/effects",effects);
    g_test_add_func("/ds/pacing",pacing);
    g_test_add_func("/ds/loopback",loopback);
    g_test_add_func("/ds/shared-radio",shared_radio);
    g_test_add_func("/ds/window",window);
    g_test_add_func("/ds/gestures",gestures);
    g_test_add_func("/ds/shortcuts",shortcuts);
    g_test_add_func("/ds/trigger-point",trigger_point);
    g_test_add_func("/ds/recent-buttons",recent_buttons);
    g_test_add_func("/ds/button-priority",button_priority);
    g_test_add_func("/ds/timeline",timeline);
    g_test_add_func("/ds/pad-profiles",pad_profiles);
    return g_test_run();
}
