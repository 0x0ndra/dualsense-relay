/* Two-minute DualSense test. Never opens a connection to a console.
 * The existing source listener accepts only the configured encrypted pad. */
#include "ds-source.h"
#include "pro2.h"
#include <bluetooth/hci.h>
#include <bluetooth/hci_lib.h>
#include <glib-unix.h>
#include <signal.h>
#include <string.h>

static GMainLoop *loop;
static ProState controller;
static gboolean connected;
static gint64 last_test;
static guint tick;

static void log_event(const char *event, const char *detail) {
    (void)detail; /* No addresses or button data in the diagnostic journal. */
    g_message("%s", event);
}

static gboolean stop(gpointer unused) {
    (void)unused;
    g_main_loop_quit(loop);
    return G_SOURCE_REMOVE;
}

static gboolean update(gpointer unused) {
    (void)unused;
    ds_source_update(g_get_monotonic_time());
    return G_SOURCE_CONTINUE;
}

static void ready(void) {
    connected = TRUE;
    ds_source_feedback(NULL, 0);
    tick = g_timeout_add(8, update, NULL);
}

static void closed(void) {
    connected = FALSE;
    g_main_loop_quit(loop);
}

static gboolean pulse(gpointer unused) {
    (void)unused;
    gint64 now = g_get_monotonic_time();
    if (!connected || now - last_test < G_USEC_PER_SEC) return G_SOURCE_CONTINUE;
    /* Known two-channel stimulus. Only this fixed pulse can be requested. */
    uint8_t sample[33] = {0};
    sample[1] = sample[17] = 0x50;
    sample[4] = 4;
    sample[22] = 96;
    DsEffects levels = {0};
    if (pro2_rumble(sample, sizeof(sample), 100, &levels)) {
        ds_source_pulse(levels.low, levels.high);
        last_test = now;
    }
    return G_SOURCE_CONTINUE;
}

int main(int argc, char **argv) {
    const char *slot = g_getenv("RELAY_SLOT");
    if (argc != 4 || (g_strcmp0(slot, "pi") && g_strcmp0(slot, "usb1") && g_strcmp0(slot, "usb2")) ||
        !g_regex_match_simple("^hci[0-9]{1,5}$",argv[1],0,0) || bachk(argv[2])) return 2;
    int index = (int)g_ascii_strtoull(argv[1]+3, NULL, 10);
    bdaddr_t local, actual;
    if (index >= 65535 || str2ba(argv[2], &local) || hci_devba(index,&actual) ||
        bacmp(&local,&actual)) return 2;
    gint64 release = 0;
    controller.vibration = TRUE;
    controller.lights = !strcmp(slot, "usb2") ? 3 : 1;
    if (!ds_source_configure(argv[3], &controller, &release, log_event)) return 2;
    loop = g_main_loop_new(NULL, FALSE);
    ds_source_set_hooks(ready, closed);
    g_unix_signal_add(SIGTERM, stop, NULL);
    g_unix_signal_add(SIGINT, stop, NULL);
    g_unix_signal_add(SIGUSR1, pulse, NULL);
    gboolean ok = ds_source_listen(&local, index);
    if (ok) {
        g_timeout_add_seconds(120, stop, NULL);
        g_main_loop_run(loop);
    }
    if (tick) g_source_remove(tick);
    ds_source_close();
    g_main_loop_unref(loop);
    return ok ? 0 : 1;
}
