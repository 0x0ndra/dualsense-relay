# Acknowledgements

DualSense Relay is an independent integration of the Classic Pro controller backend from [wozt/pcble2gamepad](https://github.com/wozt/pcble2gamepad/tree/adb16415a03e4ab9de60c8fb49382b1b059a706a), distributed under [GPLv3](LICENSE).

The patch in this project changes build definitions, Bluetooth connection handling, input scheduling, motion reports and diagnostics. Relay supplies the DualSense input and feedback implementation, the deployment units, the web dashboard and tests. The build downloads the upstream source at the revision recorded in [UPSTREAM_COMMIT](backend/UPSTREAM_COMMIT). No prebuilt upstream executable is included.

## Technical references

- [Linux PlayStation HID driver](https://github.com/torvalds/linux/blob/master/drivers/hid/hid-playstation.c) for DualSense reports and compatible vibration.
- [Nintendo Switch Reverse Engineering](https://github.com/dekuNukem/Nintendo_Switch_Reverse_Engineering/blob/master/rumble_data_table.md) for community rumble documentation.
- SDL controller implementations for [PS5](https://github.com/libsdl-org/SDL/blob/main/src/joystick/hidapi/SDL_hidapi_ps5.c) and [Switch](https://github.com/libsdl-org/SDL/blob/main/src/joystick/hidapi/SDL_hidapi_switch.c) for axis conventions.

## Dashboard

- [Manrope](https://github.com/sharanda/manrope) via Fontsource, [SIL Open Font License](panel/public/font-license.txt).
- [Lucide](https://lucide.dev/) SVG icons, [ISC and MIT notices](panel/public/icons-license.txt).
- The controller illustration and Relay mark are project SVG assets. The dashboard screenshot shows synthetic data.

Product names and trademarks belong to their respective owners.
