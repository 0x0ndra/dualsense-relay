# Switch 2 Pro input preview

The **Button map → Switch 2 Pro → Preview** tab exercises the encoder locally. The active bridge remains a Classic Pro Controller. Neither the preview tab nor the **Test** button starts pairing or transmits a test press. Physical presses on a connected DualSense still reach the game through the existing Classic layout.

Choose an adapter, then open the tab. Tap a control in the diagram or select one of 29 sources and press **Test**. The Pi generates the report and returns its buttons and stick positions. The default preview uses left, center and right touchpad clicks for GL, C and GR. Edit those assignments or restore defaults using the map editor. The original mapping is preserved in each profile. The preview layout lives in its own root-only `pro2-map.json` next to that profile's settings.

## Check a physical controller without a console

Already paired on the Pi? Choose **Raspberry Pi** while the original bridge is in standby and start at step 2. If USB is active, first select **Gameplay → Pi only**. Starting the test temporarily stops the Classic bridge. A connected game blocks the test. Use **Stop** to return immediately or wait two minutes. The router re-applies the selected gameplay mode even if the test fails. Press PS again to reconnect.

1. Choose **BT500 · 1** in **Devices** and add one DualSense. If the controller already uses the onboard radio, use a spare pairing slot as described in [USB setup](setup.md#optional-asus-usb-bt500). Leave console pairing for later.
2. Open **Button map → Switch 2 Pro → Preview** and press **Start 2 min test**. Press PS on the paired controller. Press buttons, move the sticks and rotate the controller. With motion enabled, the bar shows the strongest gyro axis, reaching full scale at 180 degrees per second.
3. Try the trigger profile selected in Settings. **Vibration** requests one 140 ms pulse at the configured gain. Zero gain disables the button. The helper limits requests to one pulse per second.
4. To check a second controller, repeat with **BT500 · 2** and a different pad. Use separate tabs to see both. **Stop**, disconnection or the two-minute timer ends each check. Closing a tab leaves the timer running.
5. For gameplay, [pair the console separately](setup.md#optional-asus-usb-bt500). A profile already configured for gameplay uses the existing bridge for live inputs. Physical button presses can affect your game.

The test service starts on demand. For a USB test, use an enrolled, powered-off, unblocked BT500 with a selected DualSense bond, no selected console and no running bridge. The Pi test uses the existing controller and console profile and checks for active connections before taking over. Both tests verify adapter identity and close or reject pairing windows before startup. It only listens for the selected controller on an encrypted link. It never initiates discovery or pairs a device. The service checks adapter identity again before powering down. The preview sends the panel one aggregate motion level without raw IMU samples or touch coordinates.

## Scope

- [Input report definitions](https://github.com/ndeadly/switch2_controller_research/blob/master/hid_reports.md) describe the two formats implemented by [the C encoder](../backend/pro2.c). The BLE values are 63 bytes without the USB report ID.
- The model-specific format (0x09) handles buttons, power estimated from DualSense battery bars, and 12-bit sticks. The common format (0x05) includes nominal motion samples. The experimental [30-byte motion block](https://github.com/notsosaelin/PicoSwitch2/blob/main/docs/switch2/report-0x09-motion-analysis.md) in 0x09 uses a wrapping 800 Hz clock, accumulated angular motion and fixed-point acceleration. The 40-byte variant, voltage, audio and NFC remain unimplemented. Calibration, axis orientation and power estimates require hardware validation.
- The [feedback decoder](../backend/pro2.c) tests a [33-byte payload](https://github.com/JoeGeC/joycon2android/blob/main/docs/protocol.md#hd-rumble) with [packed subframes](https://github.com/libsdl-org/SDL/blob/main/src/joystick/hidapi/SDL_hidapi_switch2.c). It uses the peak amplitude of each band across both channels. The local pulse uses fixed test data. It does not reproduce HD waveforms or receive live feedback from a Switch 2 Pro session.
- The panel displays the button and stick fields of 0x09 and a gyro activity bar. The live preview runs against validated DualSense frames while a viewer is present. The controller interval measures incoming reports. Console dispatch timing is available only on the Classic bridge.
- Native console pairing, authenticated BLE transport, wake, GameChat, HD rumble 2, audio and NFC are unavailable. A generated input report by itself does not establish a console connection. The real [Nintendo hardware specifications](https://www.nintendo.com/ph/hardware/switch2/accessories/controller.html) include dedicated hardware features.

## Install on an existing dual USB setup

Use the [current build](../README.md#get-started) in a new directory. Once any pairing has finished and the dashboard is idle, run `sudo ./panel/install-preview.sh "$PWD/build"` on the Pi. This backs up the panel and installs the preview, the controller test helper and its on-demand service. The adapter router and web panel reload. The Bluetooth daemon, credentials and Classic configuration remain in place. A fresh install with `install-radios.sh` includes the preview.

For a quick offline check run `cc -std=c11 backend/test-pro2.c backend/pro2.c backend/ds-wire.c -o /tmp/relay-pro2-test && /tmp/relay-pro2-test` as an ordinary user. The same test runs during the Meson build.
