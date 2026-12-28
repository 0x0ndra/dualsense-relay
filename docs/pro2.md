# Switch 2 Pro input preview

The **Button map → Switch 2 Pro → Preview** tab exercises the encoder locally. The active bridge remains a Classic Pro Controller. Neither the preview tab nor the **Test** button starts pairing or transmits a test press. Physical presses on a connected DualSense still reach the game through the existing Classic layout.

Choose an adapter, then open the tab. Tap a control in the diagram or select one of 29 sources and press **Test**. The Pi generates the report and returns its buttons and stick positions. The default preview uses left, center and right touchpad clicks for GL, C and GR. Edit those assignments or restore defaults using the map editor. The original mapping is preserved in each profile. The preview layout lives in its own root-only `pro2-map.json` next to that profile's settings.

## Scope

- [Input report definitions](https://github.com/ndeadly/switch2_controller_research/blob/master/hid_reports.md) describe the two formats implemented by [the C encoder](../backend/pro2.c). The BLE values are 63 bytes without the USB report ID.
- The model-specific format (0x09) handles buttons, power estimated from DualSense battery bars, and 12-bit sticks. The common format (0x05) includes nominal motion samples. Packed motion in 0x09, voltage in 0x05, audio and NFC fields remain idle. Calibration, axis orientation and power estimates still require hardware validation.
- The panel displays just the button and stick fields of 0x09. The live preview runs against validated DualSense frames while a viewer is present. Timing measurements still refer to the Classic bridge.
- Native console pairing, authenticated BLE transport, wake, GameChat, HD rumble 2, audio and NFC are unavailable. A generated input report by itself does not establish a console connection. The real [Nintendo hardware specifications](https://www.nintendo.com/ph/hardware/switch2/accessories/controller.html) include dedicated hardware features.

## Install on an existing dual USB setup

Use the [current build](../README.md#get-started) in a new directory. Once any pairing has finished and the dashboard is idle, run `sudo ./panel/install-preview.sh "$PWD/build"` on the Pi. This backs up the panel and updates only the preview and panel files. The Bluetooth processes, credentials and Classic configuration remain in place. A fresh install with `install-radios.sh` includes the preview.

For a quick offline check run `cc -std=c11 backend/test-pro2.c backend/pro2.c backend/ds-wire.c -o /tmp/relay-pro2-test && /tmp/relay-pro2-test` as an ordinary user. The same test runs during the Meson build.
