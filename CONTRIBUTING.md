# Contributing to Relay

Keep changes focused. Start with an issue for new hardware or protocol work. Use a pull request against this repository for Relay changes. Changes intended for pcble2gamepad should follow that project's own development rules.

## Run checks

```bash
python3 tools/check_public.py
python3 -B -m unittest discover -s panel
python3 -B -m unittest discover -s tools
dbus-run-session -- python3 -B panel/check_agent.py
for f in panel/public/*.js; do node --check "$f"; done
node --test panel/test_remap.cjs
ruff check panel tools
ruff format --check panel tools
shellcheck deploy/*.sh panel/*.sh tools/*.sh
./deploy/build.sh "$PWD/build-test"
```

The browser test in `panel/test_ui.cjs` uses synthetic responses for all requests. Use Playwright Core 1.61.1 and set `CHROME_BIN` to an installed Chrome or Chromium executable. See the [CI workflow](.github/workflows/ci.yml) for the exact invocation. The suite checks both languages, mobile and desktop layouts, language persistence and pairing dialogs.

Use a new build directory for each build. The optional second argument is a local Git checkout of pcble2gamepad. The C tests and private D-Bus fixture run without pairing hardware.

CI uses Ruff 0.17.8 and runs the Python panel and private D-Bus tests together with branch coverage enabled. The combined statement and branch score must be at least 85% for the panel runtime modules. Test files and the fake D-Bus service are excluded. The C tests run in release mode and again with ASan and UBSan. The radio tests replace HCI calls in the test executable only.

For changes to Bluetooth behavior, check the selected radio, console confirmation, cancellation, standby and both live links on a dedicated test setup. Record which steps used hardware. Do not start pairing on a shared Pi during a game.

The privacy check reads tracked and non-ignored untracked paths from the working tree. Review the staged diff separately and run `gitleaks git --redact .` before pushing. The automated checks cannot identify every private value or inspect screenshot content.

## Hardware reports

Include the board model, adapter chipset, OS family, kernel version, controller type and whether the console was already paired. Describe the sequence of actions, expected and actual results. Specify which behaviour you observed on a real console and which came from tests. For timing results include the sample duration and what each value measures.

Share only redacted summaries. Do not attach configuration, private addresses, Bluetooth captures, raw journals, pairing keys or screenshots of live devices.
