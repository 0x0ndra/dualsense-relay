# Native Switch 2 Pro mode

In this mode the console sees each DualSense as a Pro Controller 2 over Bluetooth LE. The Classic bridge is stopped while it runs.

## What you need

- One ASUS USB-BT500 per controller, enrolled with `install-radios.sh`. Up to two.
- Each DualSense paired with the **Raspberry Pi** adapter in the panel, not with a BT500.

The DualSense pads stay on the Pi radio. Each BT500 is handed to one backend as a raw controller, so BlueZ stops listing it and its tab shows no adapter.

## Use it

1. Select **Gameplay → Switch 2 Pro** in the panel.
2. On the console open **Controllers → Change Grip/Order**.
3. Press PS on one DualSense, wait for it to appear, then press L1+R1.
4. For a second controller, switch the first DualSense off, repeat steps 2 and 3 with the second one, then switch the first back on. The console only paired a new adapter while the other emulated controller was disconnected.

After that each controller reconnects on its own when you press PS. Which DualSense gets which adapter depends on the order you switch them on. **Auto** and **Pi only** return to the Classic bridge.

The Raspberry Pi tab shows whether a controller and the console are connected. Details are in `journalctl -u 'switch-pad-native@*'`. Pairing another DualSense, changing settings or running the controller test stops the native services for a moment.

## Per-controller layouts

Choose the DualSense tile, open **Map → Switch 2 Pro** and select **Remap buttons**. Save to apply the layout to that controller. **Defaults → Save layout** restores only that pad. The same layout follows it across reconnects and adapter changes. The numbers in the panel identify views and can differ from the player order on the console.

Each pad starts with the existing Switch 2 Pro preview layout. Its first custom save creates a private profile on the Pi. Classic layouts stay separate. Forgetting the DualSense also removes its individual profile.

An active backend confirms each new layout to the panel. When upgrading an already running game, reconnect each DualSense once to load the updated backend. Later edits take effect during play.

## Verified and unverified

Verified on a Switch 2 with BT500 adapters (RTL8761B): pairing, reconnection, two controllers at once, the 5 ms connection interval at about 178 reports per second, buttons, sticks, motion aiming, waking a sleeping console with PS, the player lights under the touchpad and vibration.

A DualSense has two motors, so HD vibration is reduced to their strength and does not match the original feel. The console's short built-in vibration samples, such as the one on connection, play as a single pulse.

## How it works

- `pro2-ble.c` answers the console's commands. The `pro2-ble` test replays the public pairing capture of a real controller from [ndeadly/switch2_controller_research](https://github.com/ndeadly/switch2_controller_research) and compares every reply.
- Replies to commands sent after pairing and whole-frame sending on Realtek adapters follow [dodgedoge-dev/switch2-ble-con](https://github.com/dodgedoge-dev/switch2-ble-con).
- The motion block layout follows [notsosaelin/PicoSwitch2](https://github.com/notsosaelin/PicoSwitch2) (Apache-2.0).
- The transport is the [Joy-Con 2 backend of pcble2gamepad](https://github.com/wozt/pcble2gamepad/blob/adb16415a03e4ab9de60c8fb49382b1b059a706a/docs/joycon2-ble.md), patched by `backend/upstream.patch`.
- The backends take turns listening on the Pi radio. One that receives a pad stops listening so the next can.
