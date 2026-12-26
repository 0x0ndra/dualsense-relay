# Contributing to Relay

Keep changes focused. Start with an issue for new hardware or protocol work. Use a pull request against this repository for Relay changes. Changes intended for pcble2gamepad should follow that project's own development rules.

## Run checks

```bash
git add -p
python3 tools/check_public.py
python3 -B -m unittest discover -s panel
python3 -B -m unittest discover -s tools
dbus-run-session -- python3 -B panel/check_agent.py
node --check panel/public/app.js
./deploy/build.sh "$PWD/build-test"
```

Use a new build directory for each build. The optional second argument is a local Git checkout of pcble2gamepad. The C tests and private D-Bus fixture run without pairing hardware.

The privacy check reads tracked paths from the working tree. Review the staged diff separately and run `gitleaks git --redact .` before pushing. The automated checks cannot identify every private value or inspect screenshot content.

## Hardware reports

Include the board model, adapter chipset, OS family, kernel version, controller type and whether the console was already paired. Describe the sequence of actions, expected and actual results. Specify which behaviour you observed on a real console and which came from tests. For timing results include the sample duration and what each value measures.

Share only redacted summaries. Do not attach configuration, private addresses, Bluetooth captures, raw journals, pairing keys or screenshots of live devices.
