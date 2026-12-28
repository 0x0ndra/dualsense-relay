# DualSense Relay for Nintendo Switch 2

[![CI](https://github.com/0x0ndra/dualsense-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/0x0ndra/dualsense-relay/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-GPLv3-blue)](LICENSE)
[![Target](https://img.shields.io/badge/Raspberry_Pi-5-b4ed65)](docs/setup.md)

Use a wireless DualSense on a Nintendo Switch 2 with a Raspberry Pi 5. The Pi handles both Bluetooth Classic connections on its built-in radio. No USB adapter or extra microcontroller is required.

[Set up your Pi](docs/setup.md) · [Button map](docs/controls.md#button-map) · [Controls and tuning](docs/controls.md) · [Restore normal Bluetooth](docs/setup.md#restore-normal-bluetooth) · [Security](SECURITY.md)

![Relay dashboard with a wireless gamepad illustration, an input timing chart, console status and feedback settings](docs/dashboard.png)

*Dashboard preview with simulated data. The graphs show report spacing and time spent processing button changes on the Pi. End-to-end game latency requires a separate measurement.*

**Development branch** · [Switch 2 Pro input preview](docs/pro2.md) includes a separate C, GL and GR layout and a two-minute DualSense test on the idle Pi or either BT500. Use **Gameplay → Pi only** to restore onboard play. The console connection uses the original Pro Controller profile by default. With one BT500 per controller, [native Switch 2 Pro mode](docs/native.md) connects up to two DualSense pads as Pro Controller 2.

## What it does

- **Switch languages.** Use CZ or EN in the header to change the dashboard language. Relay remembers your choice in this browser.
- **Watch live inputs.** Press a button, move either stick or squeeze a trigger to see it on the dashboard. The button map highlights the matching Switch controls.
- **Look up any button.** Open the [interactive button map](docs/controls.md#button-map) and select either controller to see the matching input. You can also display Switch labels on the DualSense.
- **[Remap controls](docs/controls.md#remap-buttons).** Choose a source by pressing it or selecting it on the diagram. Change buttons, all three touchpad zones, stick directions and clicks. Preview changes and save without reconnecting.
- **Play without the dashboard.** Wake the console and press PS. Hold mute for two seconds to disconnect. The default idle timeout is ten minutes.
- **Feel game feedback.** The bridge translates rumble intensity, drives the player LEDs, and generates four local trigger profiles. Tap mute to switch profiles. Adjust vibration in the dashboard while playing.
- **Use motion controls.** Relay translates gyro and accelerometer data when a game requests motion input.
- **Manage pairing privately.** Pair, select and forget devices, tune feedback and view battery status in a self-hosted dashboard. The web processes exit when idle.

## Before you install

> [!IMPORTANT]
> Use a Pi whose Bluetooth stack you can dedicate to gaming. The helper restarts BlueZ with its standard plugins disabled **across the host**. This can interrupt keyboards, audio, sensors and other Bluetooth applications even with a second adapter. Keep Ethernet or another independent management path available.

| Question | Current support |
| --- | --- |
| What does the console see? | An original Nintendo Switch Pro Controller |
| Can two people play through Relay at once? | One controller on the onboard radio. [Experimental dual USB mode](docs/setup.md#optional-asus-usb-bt500) runs one Classic Pro bridge per BT500. Two-player gameplay still needs verification. |
| Is the feedback native PS5 haptics? | Rumble intensity and locally generated trigger resistance. No audio haptics or game-authored PS5 effects. |
| Can it wake a sleeping Switch 2? | Wake the console first. |
| What has been tested? | A real Pi 5, a standard DualSense and a Switch 2 using the onboard radio. Touchpad zones, adjustable activation and button priority have automated coverage and await in-game testing. The public installer and pairing flow still need independent hardware testing. |

## Get started

On a 64-bit Debian Bookworm based Pi with a working Bluetooth radio, build as a regular user.

```sh
sudo apt update
sudo apt install git build-essential meson ninja-build pkg-config libglib2.0-dev \
  libbluetooth-dev libjson-glib-dev bluez python3 python3-dbus python3-gi dbus-daemon
git clone https://github.com/0x0ndra/dualsense-relay.git
cd dualsense-relay
./deploy/build.sh "$PWD/build"
```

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

The [C backend](backend/) handles input, pacing and feedback. The [Python panel](panel/) runs outside the game loop. [Timing tools](tools/) summarize radio events without saving packet payloads.

## Credits and license

Relay builds on [wozt/pcble2gamepad](https://github.com/wozt/pcble2gamepad), whose Classic Pro backend makes this possible. See [NOTICE](NOTICE.md) for the exact revision, changes and asset licenses. Distributed under [GNU GPL v3](LICENSE). Independent community project, unaffiliated with Sony or Nintendo.

[Contributions and hardware reports](CONTRIBUTING.md) are welcome. Please keep device addresses, keys and private network details out of issues.
