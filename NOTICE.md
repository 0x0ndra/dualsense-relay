# Acknowledgements

DualSense Relay is an independent integration of the Classic Pro and Joy-Con 2 controller backends from [wozt/pcble2gamepad](https://github.com/wozt/pcble2gamepad/tree/adb16415a03e4ab9de60c8fb49382b1b059a706a), distributed under [GPLv3](LICENSE).

The patch in this project changes build definitions, Bluetooth connection handling, input scheduling, motion reports and diagnostics. Relay supplies the DualSense input and feedback implementation, the deployment units, the web dashboard and tests. The build downloads the upstream source at the revision recorded in [UPSTREAM_COMMIT](backend/UPSTREAM_COMMIT). No prebuilt upstream executable is included.

## License history

The parent revision [e79f95b](https://github.com/wozt/pcble2gamepad/blob/e79f95be6f2f59b9de0f96f6f3657a5daa0f03a0/LICENSE) carried the [MIT notice](LICENSES/pcble2gamepad-legacy-MIT.txt). Upstream [switched to GPLv3](https://github.com/wozt/pcble2gamepad/commit/80a078573c41b4dfa24c873141e3973b7bc272e6) on October 2, 2026. Relay's [pinned revision](https://github.com/wozt/pcble2gamepad/blob/adb16415a03e4ab9de60c8fb49382b1b059a706a/LICENSE) is a descendant of that change. Relay modifies the Classic backend in place and compiles it with the DualSense sources into one executable. The project is distributed under GPLv3.

The [upstream protocol notes](https://github.com/wozt/pcble2gamepad/blob/adb16415a03e4ab9de60c8fb49382b1b059a706a/poc/README.md#scope-and-provenance) credit NUXBT for the SDP record and protocol and calibration constants. The [NUXBT](LICENSES/NUXBT-MIT.txt) and [NXBT](LICENSES/NXBT-MIT.txt) MIT notices are preserved here. These notices apply to their respective components. Relay uses the BlueZ backend. Its build does not use the separate BTstack experiment.

## Technical references

- [Linux PlayStation HID driver](https://github.com/torvalds/linux/blob/master/drivers/hid/hid-playstation.c) for DualSense reports and compatible vibration.
- [Nintendo Switch Reverse Engineering](https://github.com/dekuNukem/Nintendo_Switch_Reverse_Engineering/blob/master/rumble_data_table.md) for community rumble documentation.
- [Switch 2 controller research](https://github.com/ndeadly/switch2_controller_research) for the Bluetooth LE attributes, commands, reports and the pairing capture replayed by the `pro2-ble` test.
- [switch2-ble-con](https://github.com/dodgedoge-dev/switch2-ble-con) for replies to commands sent after pairing and whole-frame sending on Realtek adapters.
- [PicoSwitch2](https://github.com/notsosaelin/PicoSwitch2) (Apache-2.0) for the layout of the motion block.
- SDL controller implementations for [PS5](https://github.com/libsdl-org/SDL/blob/main/src/joystick/hidapi/SDL_hidapi_ps5.c) and [Switch](https://github.com/libsdl-org/SDL/blob/main/src/joystick/hidapi/SDL_hidapi_switch.c) for axis conventions.

## Dashboard

- [Manrope](https://github.com/sharanda/manrope) via Fontsource, [SIL Open Font License](panel/public/font-license.txt).
- [Lucide](https://lucide.dev/) SVG icons, [ISC and MIT notices](panel/public/icons-license.txt).
- The controller diagrams, illustrated finishes and Relay mark are project SVG assets. Screenshots use synthetic data. The custom Resident Evil design is an AI-generated fan illustration.
- Optional product photos come from [PlayStation](https://www.playstation.com/en-us/accessories/dualsense-wireless-controller/) and [PlayStation Direct](https://direct.playstation.com/). The [download manifest](panel/gallery.json) records their sources and SHA-256 checksums. Product photos remain the property of their respective owners and are excluded from the source distribution.

Product names and trademarks belong to their respective owners.
