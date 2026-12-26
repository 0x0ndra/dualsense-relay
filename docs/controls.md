# Controls and tuning

## Everyday use

Wake your Switch 2, then press PS. The input path runs on the Pi without an open browser. Tap mute to change the trigger profile until the next session. Hold mute for two seconds to disconnect. The default idle timeout is ten minutes since the last button or stick change. Gyro movement alone does not reset it.

## Button map

Open **Button map** in the dashboard. Select a control on either drawing or in the list to highlight both ends. On narrow screens, switch between the two controller drawings with the tabs. Turn on **Switch labels on DualSense** to display the console prompts where your fingers go.

![DualSense and Switch Pro controller layouts showing Circle mapped to A](button-map.png)

The map works with the controller disconnected. It is a read-only guide. It does not sample live button presses, send input or change bindings. The mute button controls Relay itself.

| DualSense | Switch action |
| --- | --- |
| Cross, Circle, Square, Triangle | B, A, Y, X |
| L1, R1 | L, R |
| L2, R2 | Digital ZL, ZR |
| Create, Options | Minus, Plus |
| PS | Home |
| Touchpad click, left / center / right | L3 / Capture / R3 by default |
| D-pad | Eight directions |
| Left and right sticks | Corresponding stick movement and L3/R3 clicks |

## Touchpad and trigger settings

Choose **Edit shortcuts** below the controller drawings. Press the touchpad with one finger. The action stays held until the click is released, even if the finger moves. Touch alone does nothing. With two contacts or no valid position, a click sends Capture. Select Capture on both sides to restore the original behavior. Selecting Off disables that side.

The L2/R2 slider changes how far you need to pull before ZL/ZR activates. Zero keeps the hardware switches. At higher settings the release point sits slightly below the activation point to prevent repeated presses near the boundary. This setting is independent of trigger resistance. Both shortcuts and the adjustable threshold require extended DualSense reports.

## Feedback

| Profile | Light | Feel |
| --- | --- | --- |
| 0 · Off | Blue | Free movement |
| 1 · Resistance | Green | Constant resistance |
| 2 · Reactive | Cyan | Resistance tracks game rumble |
| 3 · Click | Purple | Tactile break point |

Red takes priority when the battery is low. Player indicators follow standard player patterns. Relay maps low and high rumble band intensity to DualSense vibration. Waveforms and exact HD Rumble frequencies are lost. Gyro uses nominal scale factors. Check calibration in your game.

## Configuration

Use **Settings** for normal adjustments. Release the vibration slider to save immediately. The bridge picks up the new gain without dropping either Bluetooth link. Other changes still require Save and restart the running bridge. For manual edits use `sudoedit "$(readlink -f /etc/switch-pad.env)"` and restart the service when there is no active game. Use plain, unquoted `NAME=value` lines. Keep this file private.

| Setting | Default | Meaning |
| --- | ---: | --- |
| DS_IDLE_MINUTES | 10 | Disconnect after 1–120 minutes |
| DS_DEADZONE | 8 | Raw stick units, 1–64 |
| DS_ENHANCED | 1 | Extended input and feedback |
| DS_MOTION | 1 | Translate motion when requested |
| DS_RUMBLE | 85 | Rumble gain, 0–100 percent |
| DS_CONFIRM | 1 | Short vibration on profile changes |
| DS_TRIGGER_MODE | 2 | Startup profile, 0–3 |
| DS_TRIGGER_FORCE | 2 | Trigger strength, 0–8. Zero disables resistance. |
| DS_FEEDBACK_INTERVAL_US | 15000 | Coalesce updates, 5000–40000 microseconds |
| SOURCE_SNIFF_SLOTS | 12 | Requested controller interval in 0.625 ms slots. Actual scheduling depends on the radio. |
| SWITCH_PRIORITY | 1 | Vendor-specific priority hint for the onboard radio |
| SWITCH_TX_WINDOW | 2 | Limit pending console reports, 2–6. Zero selects timer pacing. |
| REPORT_INTERVAL_US | 15000 | Periodic report interval |
| CHANGE_INTERVAL_US | 6000 | Normal change-driven spacing in microseconds. Zero disables all early sends. |
| DS_FAST_BUTTONS | 1 | Allow button changes after 4 ms when early sends are enabled. Zero uses the same spacing as stick movements. |
| DS_TRIGGER_POINT | 0 | Original trigger switches or 1–100 percent of trigger travel |
| DS_PAD_LEFT | 1 | Left touchpad action |
| DS_PAD_RIGHT | 2 | Right touchpad action |

For manual configuration the action IDs are 0 Capture, 1 L3, 2 R3, 3 Minus, 4 Plus, 5 L, 6 R, 7 ZL, 8 ZR, 9 A, 10 B, 11 X, 12 Y, 13 Home and 14 Off.

## Measure before tuning

**Overview → Button latency on Pi** shows the last 64 button changes in this session. The blue bar on the right is the newest. Timing begins when the bridge reads an input report and ends when its corresponding output is accepted by the Bluetooth socket. The median is the midpoint. The 95th percentile is the time that at least 95 percent of the samples met or beat. This excludes radio transmission, console processing and the display. Changes in stick position alone do not add samples.

**Devices → Button queue** shows how long button changes waited on the Pi before a successful Bluetooth socket send. The bridge reports the count, mean, maximum and dropped changes every 30 seconds. The counter tracks changes in button state, including releases. The bridge retries pending changes when the radio frees capacity, with a timer as a fallback. The 4 ms setting controls minimum report spacing. End-to-end latency also depends on radio delivery, the console and the display.

**Overview** measures incoming controller packet spacing on the Pi. The dashboard battery indicator uses coarse ten-percent steps. For a separate sample of radio timing during play, run the following from the repository root.

```sh
sudo ./tools/measure.sh 30 0
```

This samples hci0 for 30 seconds. Compare runs with the same game, radio placement, inputs and rumble. Watch the p95 gaps, outstanding packets and discarded button changes. HCI completion indicates host-controller flow control. It does not show when the game processed a button or the display changed. Use a high-speed camera for button-to-screen comparisons.
