/* Exercise the actual GLib send timer with Unix sockets in place of both
 * radios. Include the two implementations only here to reach private event
 * handlers without adding a test interface to either production binary. */
#define main controller_main
#include "../src/jc2-backend.c"
#undef main
#include "pro2-link.c"
#include <assert.h>

static void quiet(const char *event, const char *details) {
    (void)event;
    (void)details;
}

static void sample_pad(int fd, uint8_t x, uint8_t buttons) {
    uint8_t sample[] = {0xa1, 1, x, 128, 128, 128, buttons, 0, 0, 0, 0};
    assert(write(fd, sample, sizeof sample) == sizeof sample);
    assert(g_main_context_iteration(NULL, FALSE));
}

static void complete(Backend *b) {
    const uint8_t credit[] = {HCI_EVENT_PKT, EVT_NUM_COMP_PKTS, 5, 1, 0, 0, 1, 0};
    handle_event(b, credit, sizeof credit);
    assert(g_main_context_iteration(NULL, FALSE));
}

int main(void) {
    int radio[2], data[2], control[2];
    assert(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, radio) == 0);
    assert(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, data) == 0);
    assert(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, control) == 0);
    Backend b = {
        .side=JC2_PRO, .source="test", .connected=TRUE, .acl_mtu=27, .le_tx=251,
        .whole_frames=TRUE, .acl_credits=1, .fd=radio[0], .session={.mtu=247, .streaming=TRUE}
    };
    const char *addr = "01:02:03:04:05:06";
    DsTimeline h = {0};
    ds_pacer.timeline = &h;
    assert(pro2_configure(&encoder, default_map, DS_INPUTS, 8, 0));
    assert(ds_source_configure(addr, &b.state, &b.release_at, quiet));
    ds_source_profiles(&encoder.controls, pro2_link_map);
    ds_source_set_input_hook(input);
    assert(ds_source_take(0, control[0], addr, BT_SECURITY_MEDIUM));
    assert(ds_source_take(1, data[0], addr, BT_SECURITY_MEDIUM));
    sample_pad(data[1], 128, 8);
    enum { HEADER = 5 + 4 + 3, SIZE = HEADER + PRO2_REPORT_SIZE };
    uint8_t packet[SIZE + 1];
    assert(report_tick(&b));
    assert(recv(radio[1], packet, sizeof packet, MSG_DONTWAIT) == SIZE);
    assert(!b.acl_credits && h.sequence == 0);
    b.report_timer = g_timeout_add(60000, report_tick, &b);

    /* A tap during three blocked ticks. The stick moves again before credit
     * returns. No old analog reports should be sitting in the TX queue. */
    for (int i = 0; i < 3; i++) {
        sample_pad(data[1], 16 + i*20, i == 1 ? 0x28 : 8);
        assert(report_tick(&b));
        assert(b.input_waiting && g_queue_is_empty(&b.tx));
        assert(h.sequence == 0 && b.tx_packets == 1);
    }
    sample_pad(data[1], 255, 8);
    assert(ds_pacer.count == 2);
    complete(&b);
    assert(recv(radio[1], packet, sizeof packet, MSG_DONTWAIT) == SIZE);
    assert(packet[HEADER+2] == 1 && h.sequence == 2 && ds_pacer.count == 1);
    unsigned x = packet[HEADER+5] | ((packet[HEADER+6] & 15u) << 8);
    assert(x > 3000);
    assert(report_tick(&b));
    complete(&b);
    assert(recv(radio[1], packet, sizeof packet, MSG_DONTWAIT) == SIZE);
    assert(packet[HEADER+2] == 0 && h.sequence == 4 && !ds_pacer.count);
    assert(!b.acl_credits && b.tx_packets == 3);

    /* Failed socket writes do not advance the timeline or consume a press. */
    sample_pad(data[1], 128, 0x28);
    b.fd = -1;
    b.acl_credits = 1;
    assert(report_tick(&b));
    assert(ds_pacer.count == 1 && h.sequence == 4);
    b.session.streaming = FALSE;
    assert(report_tick(&b));
    assert(!ds_pacer.count && !ds_pacer.sent_at);
    g_source_remove(b.report_timer);
    ds_source_close();
    close(data[1]);
    close(control[1]);
    close(radio[0]);
    close(radio[1]);
    return 0;
}
