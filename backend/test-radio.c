/* Only the test target wraps the Linux HCI calls. No adapter is opened. */
#include "link-tune.h"
#include <bluetooth/bluetooth.h>
#include <bluetooth/hci.h>
#include <bluetooth/l2cap.h>
#include <errno.h>
#include <sys/socket.h>
#include <unistd.h>

static int device;
static gboolean refuse_option, refuse_open;
static unsigned sends, closes;
static uint16_t operation, group;
static uint8_t bytes[32];

int __wrap_hci_open_dev(int index) {
    g_assert_cmpint(index, ==, 0);
    if (refuse_open) return -1;
    device = dup(STDERR_FILENO);
    g_assert_cmpint(device, >=, 0);
    return device;
}

int __wrap_hci_close_dev(int fd) {
    g_assert_cmpint(fd, ==, device);
    closes++;
    return close(fd);
}

int __wrap_hci_send_cmd(int fd, uint16_t ogf, uint16_t ocf, uint8_t len, void *params) {
    g_assert_cmpint(fd, ==, device);
    g_assert_cmpuint(len, <=, sizeof(bytes));
    memcpy(bytes, params, len);
    group = ogf;
    operation = ocf;
    sends++;
    return 0;
}

int __wrap_getsockopt(int fd, int level, int name, void *opt, socklen_t *size) {
    g_assert_cmpint(level, ==, SOL_L2CAP);
    g_assert_cmpint(name, ==, L2CAP_CONNINFO);
    g_assert_cmpuint(*size, ==, sizeof(struct l2cap_conninfo));
    if (fd < 0) return -1;
    ((struct l2cap_conninfo *)opt)->hci_handle = 0x234;
    return 0;
}

int __wrap_setsockopt(int fd, int level, int name, const void *opt, socklen_t size) {
    if (refuse_option) {
        errno = EPERM;
        return -1;
    }
    if (level == SOL_HCI) {
        g_assert_cmpint(fd, ==, device);
        g_assert_cmpint(name, ==, HCI_FILTER);
        g_assert_cmpuint(size, ==, sizeof(struct hci_filter));
        const struct hci_filter *filter = opt;
        g_assert_cmpuint(filter->type_mask, ==, 1u << HCI_EVENT_PKT);
        g_assert_cmpuint(filter->event_mask[0], ==, 1u << EVT_NUM_COMP_PKTS);
    } else {
        g_assert_cmpint(level, ==, SOL_BLUETOOTH);
        if (name == BT_POWER)
            g_assert_cmpint(((const struct bt_power *)opt)->force_active, ==, BT_POWER_FORCE_ACTIVE_OFF);
        else {
            g_assert_cmpint(name, ==, BT_FLUSHABLE);
            g_assert_cmpint(*(const int *)opt, ==, 1);
        }
    }
    return 0;
}

static void commands(void) {
    sends = closes = 0;
    g_assert_true(link_tune_sniff(0, 1, 8));
    g_assert_cmpuint(group, ==, OGF_LINK_POLICY);
    g_assert_cmpuint(operation, ==, OCF_SNIFF_MODE);
    const uint8_t sniff[] = {0x34, 2, 8, 0, 8, 0, 1, 0, 0, 0};
    g_assert_cmpmem(bytes, sizeof(sniff), sniff, sizeof(sniff));
    g_assert_true(link_tune_prioritize(0, 1));
    g_assert_cmpuint(group, ==, OGF_VENDOR_CMD);
    g_assert_cmpuint(operation, ==, 0x57);
    g_assert_cmpuint(bytes[2], ==, 1);
    g_assert_true(link_tune_drop_stale(0, 1, 32));
    g_assert_cmpuint(group, ==, OGF_HOST_CTL);
    g_assert_cmpuint(operation, ==, OCF_WRITE_AUTOMATIC_FLUSH_TIMEOUT);
    const uint8_t flush[] = {0x34, 2, 32, 0};
    g_assert_cmpmem(bytes, sizeof(flush), flush, sizeof(flush));
    g_assert_cmpuint(sends, ==, 3);
    g_assert_cmpuint(closes, ==, 3);
}

static void failures(void) {
    LinkWindow w = {0};
    sends = 0;
    g_assert_false(link_tune_sniff(0, -1, 8));
    g_assert_false(link_tune_drop_stale(0, -1, 32));
    g_assert_false(link_tune_prioritize(0, -1));
    g_assert_cmpint(link_window_open(&w, 0, -1, 2), ==, -1);
    refuse_open = TRUE;
    g_assert_false(link_tune_prioritize(0, 1));
    g_assert_cmpint(link_window_open(&w, 0, 1, 2), ==, -1);
    refuse_open = FALSE;
    refuse_option = TRUE;
    g_assert_false(link_tune_sniff(0, 1, 8));
    g_assert_false(link_tune_drop_stale(0, 1, 32));
    g_assert_cmpint(link_window_open(&w, 0, 1, 2), ==, -1);
    g_assert_cmpint(errno, ==, EPERM);
    g_assert_cmpuint(w.limit, ==, 0);
    g_assert_cmpuint(sends, ==, 0);
    refuse_option = FALSE;
    int fd = link_window_open(&w, 0, 1, 2);
    g_assert_cmpint(fd, >=, 0);
    g_assert_cmpuint(w.handle, ==, 0x234);
    g_assert_cmpuint(w.limit, ==, 2);
    close(fd);
}

int main(int argc, char **argv) {
    g_test_init(&argc, &argv, NULL);
    g_test_add_func("/radio/commands", commands);
    g_test_add_func("/radio/failures", failures);
    return g_test_run();
}
