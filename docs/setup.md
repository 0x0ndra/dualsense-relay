# Installation and first pairing

After [guided setup](../README.md#guided-setup), skip to [pairing](#3-pair-in-the-dashboard). For manual setup start with the [build steps](../README.md#manual-build). Use a dedicated Raspberry Pi 5 running 64-bit Debian Bookworm or Raspberry Pi OS Bookworm with systemd. The integrated adapter must be powered and appear as `hci0`. Keep a wired keyboard or SSH session available during setup.

## 1. Check the host

Run these on the Pi. Keep their output private.

```sh
systemctl is-active bluetooth
hciconfig hci0
command -v hcitool
tailscale serve status
```

- Verify that the adapter is up. Radio priority tuning assumes the Pi 5 onboard chipset. For the optional USB mode, finish onboard setup first.
- The panel uses [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve). Join the Pi and your admin device to a tailnet with HTTPS enabled. Use a Serve version that accepts a Unix socket target and forwards the original client address and hostname.
- Reserve HTTPS port 8443 **only if it is free**. If the port already serves something, stop here. Avoid resetting Serve, which would remove unrelated routes.
- Review [the service permissions](../SECURITY.md). Pairing or starting the bridge changes Bluetooth for the entire Pi.

## 2. Install

On your **admin computer**, find its Tailscale IPv4 address in the Tailscale app or run `tailscale ip -4`. Enter this address below when prompted on the **Pi**. Do not enter the Pi's address.

Run from the repository root in Bash.

```bash
host=$(tailscale status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
read -rp "Admin computer Tailscale IPv4: " admin_ip
sudo ./deploy/install.sh "$PWD/build" &&
sudo ./panel/install.sh "$host:8443" "$admin_ip" &&
sudo tailscale serve --bg --https=8443 unix:/run/switch-pad-web.sock
```

Open the URL printed by Serve on the admin computer. If the panel rejects the request, check the exact HTTPS hostname, port, client IPv4 and Serve configuration. The admin computer can allow another trusted Tailscale device in **Settings**. Anyone using an allowed device can manage pairings.

The installer preserves existing bridge settings. On a fresh installation both address fields start empty. The panel installer moves the file into a root-only directory at `/etc/switch-pad/bridge.env` and keeps `/etc/switch-pad.env` as a symlink.

## 3. Pair in the dashboard

The dashboard follows your browser language on the first visit. Use **CZ / EN** in the header to change language without changing settings for other users. Reloading the page does not start a scan or console pairing. The **Add** and **Pair** buttons open instructions first.

Pair only in a trusted location. Confirming a pairing operation interrupts an existing session.

1. Choose **Devices → Controllers → Add**. With the controller off, hold Create and PS until the light flashes rapidly. Start scanning and select your controller within 60 seconds.
2. On the console open **Controllers → Change Grip/Order**. Choose **Devices → Console → Pair** in Relay. Choose **Start pairing**. Relay waits for up to 90 seconds with the Pi discoverable.
3. Confirm only if the expected controller appears on your console. Wait for the bridge to return to standby, then press PS on the DualSense.
4. Verify the buttons, gyro and rumble in a compatible game. After a successful first connection, enable startup on boot.

```sh
sudo systemctl enable switch-pad.service
```

In Czech the same actions are **Zařízení → Ovladače → Přidat → Začít hledat** and **Zařízení → Konzole → Spárovat → Spustit párování**. To cancel either operation while waiting, use **Cancel pairing** or **Zrušit párování**. Closing the tab alone does not cancel the operation.

You can now close the panel. **Pause** stops the game process and persists across reboots. The Bluetooth compatibility service stays active while paused. Use the recovery steps below to release the radio.

## Add Relay to your Home Screen

Connect the phone to Tailscale. If it is a second device, open **Settings → Additional devices** on the original admin device and allow the phone’s Tailscale IPv4. This grants full bridge control. Open your private dashboard URL on the phone.

- **iPhone** — in Safari choose **Share → Add to Home Screen**, enable **Open as Web App** when offered, then tap **Add**. [Apple’s instructions](https://support.apple.com/guide/iphone/turn-a-website-into-an-app-iph42ab2f3a7/ios).
- **Android or desktop** — choose **Settings → Install Relay → Install** when available, or use the browser’s install menu.

Relay needs a live connection to the Pi. An offline launch offers a retry link. The service worker never stores dashboard content or queues API calls. Removing the icon does not revoke access. Remove the phone’s address in **Additional devices** to revoke it.

## Optional ASUS USB-BT500

This experimental mode uses one or two dedicated ASUS USB-BT500 adapters (USB ID `0b05:190e`). Each adapter runs one independent Classic Pro Controller bridge. Dual USB discovery and simultaneous local HID listeners have been tested. Two live controllers in a game on one Switch 2 still need verification. The same adapters also drive [native Switch 2 Pro mode](native.md), which has been verified with two controllers.

1. Complete onboard pairing, enable startup and verify your original setup. Keep its saved pairings. Build the current version and plug in the BT500 adapters.
2. Run `sudo ./panel/install-radios.sh "$PWD/build"` from the repository root. This registers up to two adapters by Bluetooth address. Run it again to add a second adapter later. On a Pi with a USB radio blocked, check `sudo rfkill list bluetooth` and unblock only the matching numeric ID with `sudo rfkill unblock ID`. Some systems remember this per USB port.
3. Refresh the dashboard and select **BT500 · 1**. Under **Devices**, add the DualSense. Optionally [test the controller without the console](pro2.md#check-a-physical-controller-without-a-console). Then pair your console on that same adapter. Repeat on **BT500 · 2** with a different DualSense and the same console. Pair one at a time. Leave the existing **Raspberry Pi** profile intact. The dashboard tabs select which profile to manage. The console decides player order.
4. To keep the onboard pairing on a recent DualSense, follow [Sony's multi-device instructions](https://www.playstation.com/en-us/support/hardware/dualsense-controller-support/). Use an unused slot on each controller. From power off, hold its face button and then hold PS for five seconds for pairing. Hold the matching combination for three seconds to switch back later.

**Gameplay → Pi only** switches back to the original built-in Bluetooth bridge even with both adapters plugged in. It enables the Pi profile, keeps USB pairings and settings, and disconnects USB gameplay. The choice survives a reboot. If needed, switch back to the original pairing slot on the DualSense. **Gameplay → Auto** restores USB priority. The separate adapter tabs select which profile to view or edit.

The router listens for BlueZ events. Each USB adapter needs its own controller and console bonds. An unconfigured USB adapter leaves the original bridge alone. When USB is ready, an existing onboard connection can finish. Unplug both adapters or pause both USB profiles to return to the onboard bridge, provided its profile is enabled. Switching radios breaks the affected Bluetooth link and may require switching slots on the DualSense. A profile's mappings, vibration settings, live inputs and metrics stay separate. The router does not start discovery.

To disable USB routing before restoring normal Bluetooth, first stop the router and both instances.

```sh
sudo systemctl stop switch-pad-input@pi.service switch-pad-input@usb1.service switch-pad-input@usb2.service
sudo systemctl disable --now switch-pad-router.service
sudo systemctl stop switch-pad@usb1.service switch-pad@usb2.service
```

## Pre-paired headless setup

If this Pi already holds a BlueZ DualSense bond and a matching root-owned Classic Pro pairing from the pinned backend, you can skip the panel and Tailscale. Run `sudo ./deploy/install.sh "$PWD/build"`, then `sudoedit /etc/switch-pad.env`. Set both empty address fields to the corresponding uppercase Bluetooth addresses from your own local pairings. Addresses alone cannot establish a bond. Start with `sudo systemctl enable --now switch-pad.service`. This mode has no panel startup guard. Keep the integrated adapter on hci0.

## Restore normal Bluetooth

Finish or cancel any pairing first. If you enabled [USB routing](#optional-asus-usb-bt500), stop it as described above. If you installed the panel, disable the specific route you created and stop both panel sockets and processes. Skip this block for headless installations. Confirm that 8443 still belongs to Relay before removing the route.

```sh
sudo tailscale serve --https=8443 off
sudo systemctl disable --now switch-pad-web.socket switch-pad-admin.socket
sudo systemctl stop switch-pad-web.service switch-pad-admin.service
```

Then stop the bridge and its helper. The helper removes its temporary Bluetooth override and restarts BlueZ. Other Bluetooth devices may need to reconnect.

```sh
sudo systemctl disable --now switch-pad.service
sudo systemctl stop switch-pad-bluez.service
systemctl status bluetooth --no-pager
```

These steps leave your settings, pairings and installed files in place. If the helper failed during startup and its runtime override remains, inspect `systemctl cat bluetooth.service` locally. Only if the override belongs to Relay, run `sudo /opt/switch-pad/bluez-mode.sh restore`.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Panel returns 403 | Use the exact Serve URL from the allowed device. Verify the original client address is forwarded. Avoid a second proxy. |
| Bridge does not start | Check both selected devices, pause state, hci0 identity and service logs locally. A new Bluetooth address requires pairing again. |
| Controller connects but the console does not | Wake the console before pressing PS. Confirm the selected console and try Reconnect. |
| Other Bluetooth apps stopped working | Follow the recovery steps above. The helper affects every adapter managed by the system BlueZ daemon. |
| No trigger effect | Enable game vibration, select a profile other than Off and check that strength is above zero. Reactive mode follows rumble. |
| Build directory already exists | Choose a new directory. The build script refuses to overwrite an existing tree. |

The journal may contain device identifiers. Use the [reporting checklist](../CONTRIBUTING.md) before sharing diagnostics.
