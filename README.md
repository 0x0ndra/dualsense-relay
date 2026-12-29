# DualSense Relay for Nintendo Switch 2

[![CI](https://github.com/0x0ndra/dualsense-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/0x0ndra/dualsense-relay/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-GPLv3-blue)](LICENSE)
[![Target](https://img.shields.io/badge/Raspberry_Pi-5-b4ed65)](docs/setup.md)

Use a wireless DualSense on a Nintendo Switch 2 with a Raspberry Pi 5. The Pi handles both Bluetooth Classic connections on its built-in radio, so the basic setup needs no USB adapter or extra microcontroller. With one ASUS USB-BT500 per controller, the console sees up to two pads as [Switch 2 Pro Controllers](docs/native.md).

[Set up your Pi](docs/setup.md) · [Switch 2 Pro mode](docs/native.md) · [Button map](docs/controls.md#button-map) · [Controls and tuning](docs/controls.md) · [Restore normal Bluetooth](docs/setup.md#restore-normal-bluetooth) · [Security](SECURITY.md)

![Relay dashboard with a wireless gamepad illustration, an input timing chart, console status and feedback settings](docs/dashboard.png)

*Dashboard preview with simulated data. The graphs show report spacing and time spent processing button changes on the Pi. End-to-end game latency requires a separate measurement.*

## What it does

- **[Install Relay on your phone](docs/setup.md#add-relay-to-your-home-screen).** Launch the dashboard from your Home Screen while connected to Tailscale.
- **Switch languages.** Use CZ or EN in the header to change the dashboard language. Relay remembers your choice in this browser.
- **Watch live inputs.** Press a button, move either stick or squeeze a trigger to see it on the dashboard. The button map highlights the matching Switch controls.
- **Look up any button.** Open the [interactive button map](docs/controls.md#button-map) and select either controller to see the matching input. You can also display Switch labels on the DualSense.
- **[Remap controls](docs/controls.md#remap-buttons).** Choose a source by pressing it or selecting it on the diagram. Change buttons, all three touchpad zones, stick directions and clicks. Preview changes and save without reconnecting.
- **Play without the dashboard.** Wake the console and press PS. Hold mute for two seconds to disconnect. The default idle timeout is ten minutes.
- **Feel game feedback.** The bridge translates rumble intensity, drives the player LEDs, and generates four local trigger profiles. Tap mute to switch profiles. Adjust vibration in the dashboard while playing.
- **Use motion controls.** Relay translates gyro and accelerometer data when a game requests motion input.
- **Play as a Switch 2 Pro Controller.** [Native mode](docs/native.md) adds the C, GL and GR buttons, wakes the console with PS and gives each DualSense its own layout, calibration, game presets and colors. Try a layout first in the [input preview](docs/pro2.md).
- **[Choose a design for each DualSense](docs/native.md#controller-appearance).** Switch 2 Pro mode includes 32 designs, from Midnight Black and both GTA VI finishes to DualSense Edge. The dashboard, button map and preview use the same artwork. Use **Identify by vibration** to find the selected controller during play.
- **Manage pairing privately.** Pair, select and forget devices, tune feedback and view battery status in a self-hosted dashboard. The web processes exit when idle.

## Before you install

> [!IMPORTANT]
> Use a Pi whose Bluetooth stack you can dedicate to gaming. The helper restarts BlueZ with its standard plugins disabled **across the host**. This can interrupt keyboards, audio, sensors and other Bluetooth applications even with a second adapter. Keep Ethernet or another independent management path available.

| Question | Current support |
| --- | --- |
| What does the console see? | An original Nintendo Switch Pro Controller. With a BT500, a [Switch 2 Pro Controller](docs/native.md). |
| Can two people play through Relay at once? | Yes, in [Switch 2 Pro mode](docs/native.md) with two BT500 adapters. The onboard radio alone carries one controller. [Dual USB Classic mode](docs/setup.md#optional-asus-usb-bt500) is experimental and its two-player gameplay still needs verification. |
| Is the feedback native PS5 haptics? | Rumble intensity and locally generated trigger resistance. No audio haptics or game-authored PS5 effects. HD rumble is reduced to the strength of the two DualSense motors. |
| Can it wake a sleeping Switch 2? | In Switch 2 Pro mode, press PS. With the original profile, wake the console first. |
| What is missing in Switch 2 Pro mode? | NFC for amiibo, the headset jack, GameChat audio and faithful HD rumble. |
| What has been tested? | A real Pi 5, a standard DualSense and a Switch 2 using the onboard radio. Switch 2 Pro mode ran with two DualSense pads on two BT500 adapters, see [what was verified](docs/native.md#verified-and-unverified). Touchpad zones, adjustable activation and button priority have automated coverage and await in-game testing. The public installer and pairing flow still need independent hardware testing. |

## Get started

### Guided setup

For a fresh Raspberry Pi 5 running 64-bit Debian Bookworm or Raspberry Pi OS Bookworm, join the Pi and your trusted admin device to Tailscale with HTTPS enabled. Leave the USB radios unplugged. [Download the source ZIP](https://github.com/0x0ndra/dualsense-relay/archive/refs/heads/main.zip), extract it and open the project folder on the Pi. Run as your normal user.

```sh
./setup.sh
```

Enter your admin device’s Tailscale IPv4 and confirm. Setup checks the Pi and port 8443, installs packages, builds and tests Relay, installs the services and prints the private dashboard URL. Continue with [pairing](docs/setup.md#3-pair-in-the-dashboard). Run `./setup.sh --check` for preflight only. The guided installer stops if it detects an existing installation. [USB radios](docs/setup.md#optional-asus-usb-bt500) are optional after onboard pairing.

### Manual build

On a 64-bit Debian Bookworm based Pi with a working Bluetooth radio, build as a regular user.

```sh
sudo apt update
sudo apt install git build-essential meson ninja-build pkg-config libglib2.0-dev \
  libbluetooth-dev libjson-glib-dev bluez python3 python3-dbus python3-gi dbus-daemon
git clone https://github.com/0x0ndra/dualsense-relay.git
cd dualsense-relay
./deploy/build.sh "$PWD/build"
```

The ZIP and Git checkout both include the [offline gallery](docs/native.md#controller-appearance). The default build also downloads 31 optional product photos from PlayStation and verifies their checksums. Set `RELAY_PHOTOS=0` before the build to skip the photos. The dashboard serves all artwork locally.

The build fetches a [pinned upstream revision](backend/UPSTREAM_COMMIT), applies the patch, and runs the C tests. It does not install services. Continue with the **[installation and first pairing guide](docs/setup.md)**. The dashboard requires Tailscale Serve on the Pi and a trusted Tailscale client. A pre-paired headless setup is also documented.

## How it works

```text
DualSense  ── Bluetooth Classic ──►  Pi 5  ── Bluetooth Classic ──►  Switch 2
           ◄── LEDs and effects ──         ◄──── game feedback ────
                                      │
                            local admin socket
                                      │
                             private web panel
```

In Switch 2 Pro mode the right-hand link is Bluetooth LE from a BT500, one adapter per controller, while every DualSense stays on the Pi radio.

The [C backend](backend/) handles input, pacing and feedback. The [Python panel](panel/) runs outside the game loop. [Timing tools](tools/) summarize radio events without saving packet payloads.

## Credits and license

Relay builds on [wozt/pcble2gamepad](https://github.com/wozt/pcble2gamepad), whose Classic Pro and Joy-Con 2 backends make this possible. Switch 2 Pro mode relies on protocol research by [ndeadly](https://github.com/ndeadly/switch2_controller_research), [dodgedoge-dev](https://github.com/dodgedoge-dev/switch2-ble-con) and [notsosaelin](https://github.com/notsosaelin/PicoSwitch2). See [NOTICE](NOTICE.md) for the exact revision, changes and asset licenses. Distributed under [GNU GPL v3](LICENSE). Independent community project, unaffiliated with Sony or Nintendo.

[Contributions and hardware reports](CONTRIBUTING.md) are welcome. Please keep device addresses, keys and private network details out of issues.
