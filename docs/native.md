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

## Controller appearance

The Bluetooth suffix on each player tab identifies the paired DualSense. To find a controller, choose its tile and press **Settings → Design → Identify by vibration**. The selected DualSense vibrates for 220 ms without pausing gameplay. The button requires a connected pad and nonzero vibration. The backend accepts one pulse per second. You can also move a stick in the live view. Select its tile and open **Settings → Design → All designs**. Choose from 19 standard finishes, 10 limited editions, two Edge designs and one custom design. Set the light bar separately below the gallery.

![The ten illustrated limited editions in the offline gallery](gallery.png)

The Pi cannot detect a physical finish. The design only changes the artwork on the dashboard, map and preview. Selecting Edge does not enable extra controls.

Both the source ZIP and Git checkout include all 32 choices. The default build also fetches optional front views from PlayStation into `build/gallery` and checks each file against [gallery.json](../panel/gallery.json). If a download fails or its checksum changes, that design keeps its illustration. The panel only serves local files.

- To skip photo downloads, use `RELAY_PHOTOS=0 ./deploy/build.sh "$PWD/build"`. Builds with a custom upstream repository skip them by default.
- To retry downloads as a regular user, run `python3 tools/gallery.py "$PWD/build/gallery"` before [installing the USB radios](setup.md#optional-asus-usb-bt500). Use the same build directory for both commands. The installer checks the files again and preserves previously installed photos when a replacement is unavailable.

The design and light bar follow the pad across reconnects and USB slot changes. Pick white and **Trigger profile** to restore the defaults. The low battery warning takes priority even when the light bar is off. Changing colors leaves player LEDs, rumble, trigger effects and game presets alone. Forgetting the pad clears its preferences.

## Connection status

The selected pad has separate links to the Pi and the console. **Pi only** means the DualSense is connected but its console link is unconfirmed. The console count covers both players. The trigger card tracks the selected pad's live mode, including changes made with the Relay button. **Pause** stops both native listeners until you enable them again, even across a router reload.

## Calibration and game profiles

Select a DualSense and open **Settings → Stick response**. This section applies only to the selected controller in Switch 2 Pro mode.

1. Rest the pad on a solid surface, release both sticks and press **Calibrate**. Keep it still for 1.5 seconds. The panel rejects unstable, interrupted or out-of-range measurements.
2. Check both graphs and press **Apply tuning**. The first number shows deflection after centering and mapping. The second shows the expected output. Centering preserves both ends of each axis. Gyro calibration corrects the resting offset.
3. Adjust the two output sticks separately. **Linear** follows the stick, **Precise** gives finer control near the center, and **Quick** gives more output with less travel. Dead zone zero inherits the shared setting. A custom curve or dead zone stretches the remaining travel to full scale.
4. Save the current button assignments, curves and dead zones under a game name. Each pad holds up to eight presets. Pick **Use profile** to switch manually. Store any layout you want to keep before loading another. Calibration stays with the physical pad.

**Default tuning → Apply tuning** resets centers, gyro offsets, curves and dead zones. Saved game presets and button assignments stay intact. To reset buttons separately, use the button map. Forgetting the controller removes its tuning and presets.

## Input timing

On a BT500 that can send a full report in one packet, the bridge waits for a free transmit buffer before building a report. A delayed send uses the newest sticks and motion. The bridge keeps up to four button transitions in order, discarding old transitions after 40 ms or on overflow. Controllers that require fragmented reports keep the original transfer path.

The Overview graph follows the selected DualSense, even when it reconnects to a different BT500. It shows the last 64 button transitions sent successfully, from the Pi reading the input to the local Bluetooth socket accepting the packet. A 5 ms connection interval describes the radio schedule. Measuring a button press all the way to a visible response requires separate equipment.

The offline `pro2-pacing` test replaces both radios with local sockets, stalls the sender and checks the newest stick sample, short taps, timer wakeup and failed writes.

## Verified and unverified

Verified on a Switch 2 with BT500 adapters (RTL8761B): pairing, reconnection, two controllers at once, the 5 ms connection interval at about 178 reports per second, buttons, sticks, motion aiming, waking a sleeping console with PS, the player lights under the touchpad and vibration.

A DualSense has two motors, so HD vibration is reduced to their strength and does not match the original feel. The console's short built-in vibration samples, such as the one on connection, play as a single pulse.

## How it works

- `pro2-ble.c` answers the console's commands. The `pro2-ble` test replays the public pairing capture of a real controller from [ndeadly/switch2_controller_research](https://github.com/ndeadly/switch2_controller_research) and compares every reply.
- Replies to commands sent after pairing and whole-frame sending on Realtek adapters follow [dodgedoge-dev/switch2-ble-con](https://github.com/dodgedoge-dev/switch2-ble-con).
- The motion block layout follows [notsosaelin/PicoSwitch2](https://github.com/notsosaelin/PicoSwitch2) (Apache-2.0).
- The transport is the [Joy-Con 2 backend of pcble2gamepad](https://github.com/wozt/pcble2gamepad/blob/adb16415a03e4ab9de60c8fb49382b1b059a706a/docs/joycon2-ble.md), patched by `backend/upstream.patch`.
- The backends take turns listening on the Pi radio. One that receives a pad stops listening so the next can.
