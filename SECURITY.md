# Security and privacy

Relay is experimental software for a trusted home setup. Use the latest main branch for fixes. No independent security audit has been performed.

## Trust boundaries

- **Host Bluetooth.** The helper changes BlueZ plugin settings system-wide and restarts the daemon. A second USB radio does not isolate other Bluetooth applications from that change. See [recovery](docs/setup.md#restore-normal-bluetooth).
- **Local privileges.** The game process and admin worker run as root with restricted capabilities and socket families. The worker can control selected system services, read Bluetooth state, modify pairings and update the bridge configuration. Treat changes to these scripts as privileged code.
- **Network access.** The dashboard relies on a root-owned Unix socket and Tailscale Serve supplying trusted forwarded headers. It checks the configured hostname and client IP. API calls require the expected Origin, JSON and a custom header. Do not use Funnel, a public proxy or an open TCP listener. Restrict access in your tailnet as well.
- **Delegation.** Any user or process with access to an approved client could control the bridge. Only the original admin client can allow other devices. Remove stale addresses when a device changes owners or leaves the tailnet.
- **Pairing.** Use a trusted physical environment. A nearby peer can attempt to pair while the console pairing window is open. Verify the console prompt. The underlying backend may write keys before confirmation. Cancelling cannot guarantee recovery of a replaced bond.
- **Telemetry.** The timing sampler has raw Bluetooth access while collecting data. It reports interval summaries and battery state. The bridge keeps the last 64 button processing times in a private runtime directory under /run. The ring stores durations only and is removed when the service stops. The dashboard also displays device identifiers. Local journal entries and Bluetooth captures can contain sensitive data.

## Reporting

Use [private vulnerability reporting](https://github.com/0x0ndra/dualsense-relay/security/advisories/new) if available. If unavailable, request a private contact method in an issue without publishing sensitive details. Include a version and a minimal description of the affected component.

Never upload bridge environment files, private hostnames, raw journals, Bluetooth addresses, packet captures, keys, or the contents of system pairing directories. Revoke exposed access and replace affected bonds if needed.
