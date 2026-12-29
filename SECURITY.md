# Security and privacy

Relay is experimental software for a trusted home setup. Use the latest main branch for fixes. No independent security audit has been performed.

## Trust boundaries

- **Host Bluetooth.** The helper changes BlueZ plugin settings system-wide and restarts the daemon. A second USB radio does not isolate other Bluetooth applications from that change. See [recovery](docs/setup.md#restore-normal-bluetooth).
- **Local privileges.** The game process and admin worker run as root with restricted capabilities and socket families. The worker can control selected system services, read Bluetooth state, modify pairings and update the bridge configuration. Treat changes to these scripts as privileged code.
- **Network access.** The dashboard relies on a root-owned Unix socket and Tailscale Serve supplying trusted forwarded headers. It checks the configured hostname and client IP. API calls require the expected Origin, JSON and a custom header. Do not use Funnel, a public proxy or an open TCP listener. Restrict access in your tailnet as well.
- **Installed dashboard.** The Home Screen app uses the same Tailscale checks as a browser tab. Its service worker only handles navigation failures. It does not store API results or replay commands.
- **Controller identification.** The admin process checks the active Bluetooth bond and sends the selected address over a Unix datagram socket in the native service’s private runtime directory. The receiver verifies the connected pad and rate-limits the fixed pulse. No network listener is added.
- **Delegation.** Any user or process with access to an approved client could control the bridge. Only the original admin client can allow other devices. Remove stale addresses when a device changes owners or leaves the tailnet.
- **Pairing.** Use a trusted physical environment. A nearby peer can attempt to pair while the console pairing window is open. Verify the console prompt. The underlying backend may write keys before confirmation. Cancelling cannot guarantee recovery of a replaced bond.
- **Live preview.** Any authorized dashboard client can see current button presses, stick positions, trigger travel and the clicked touchpad zone. Pausing the preview affects only that tab. The panel discards the snapshot when the last viewer leaves. It keeps no input history and excludes finger coordinates and motion sensor data from the stream.
- **Calibration and presets.** A requested calibration collects short-lived ranges and averages from the selected controller. The panel returns center values and gyro corrections only. Applying them saves the offsets locally. Preset names, settings and controller-specific filenames are private device data.
- **Telemetry.** The timing sampler has raw Bluetooth access while collecting data. It reports interval summaries and battery state. The bridge keeps the last 64 button processing times in a private runtime directory under /run. The ring stores durations only and is removed when the service stops. The dashboard also displays device identifiers. Local journal entries and Bluetooth captures can contain sensitive data.

## Bluetooth checks

The gamepad input path requires a selected controller and a paired console. The service uses reconnect mode. It checks the source address and the negotiated Bluetooth security level on both HID channels. The panel and backend validate the Sony device identifiers and the format and type of the stored link key. Device names and vendor identifiers alone cannot prove identity. [BT_SECURITY_MEDIUM](https://manpages.debian.org/unstable/libbluetooth-dev/l2cap.7.en.html) permits unauthenticated pairing and does not guarantee protection against a nearby intermediary.

Outside a pairing session, check that `bluetoothctl show` reports both `Pairable: no` and `Discoverable: no`. The radio remains connectable for reconnects. [BlueZ adapter settings](https://bluez.readthedocs.io/en/latest/adapter-api/) apply system-wide. When deliberately pairing, stay near the console and cancel any unexpected prompt. If pairing is interrupted, verify those settings again. Keep the kernel, firmware and BlueZ updated through the OS package manager.

## Reporting

Use [private vulnerability reporting](https://github.com/0x0ndra/dualsense-relay/security/advisories/new) if available. If unavailable, request a private contact method in an issue without publishing sensitive details. Include a version and a minimal description of the affected component.

Never upload bridge environment files, private hostnames, raw journals, Bluetooth addresses, packet captures, keys, or the contents of system pairing directories. Revoke exposed access and replace affected bonds if needed.
