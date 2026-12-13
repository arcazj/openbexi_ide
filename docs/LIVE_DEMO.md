# Explore the SPELL portal

[![Launch live demo](screenshots/spell-portal/launch-demo.svg)](https://arcazj.github.io/openbexi_ide/)

The browser demo runs on sample data. It needs no account or installation. The timeline shows two satellites, and the editor includes 51 example procedures. Use **All workspaces** to return to the launcher.

## Follow a pointing maneuver

1. Open [SPELL Executor](https://arcazj.github.io/openbexi_ide/?page=executor) and select the **TLM** pin beside `TM.AOCS.PROGRESS`. The sample starts five seconds into the exercise.
2. Choose **Step one second**. The progress reading advances from 28% to 33%. Use **Run example** to continue, then **Pause example** to inspect individual readings.
3. Watch the highlighted line advance from progress to pointing error and then lock status. The first leg ends at the prompt after three consecutive `LOCKED` readings. **Replay** starts the sample again.
4. Open [Monitor](https://arcazj.github.io/openbexi_ide/?page=monitor) for a repeating read-only replay. It has its own playback clock.

## Explore the other workspaces

- [Timeline](https://arcazj.github.io/openbexi_ide/?page=timeline) shows the sample schedule. Drag left or right, use **Find next activity** or change the view.
- [SPELL Development](https://arcazj.github.io/openbexi_ide/?page=development) lets you inspect and edit a procedure. Drafts saved locally remain in this browser. Use only sample data.
- [DSS](https://arcazj.github.io/openbexi_ide/?page=dss) shows generated telemetry. Choose a parameter to plot it or open a receipt in the command log.
- [Administration](https://arcazj.github.io/openbexi_ide/?page=admin) shows illustrative accounts, roles, satellites and timeline styles. Changes cannot be submitted to a server.

The sample replays use prepared readings. The static site cannot run uploaded code, issue commands, contact an AI provider or connect to a live server. For native procedure execution, use the [local Docker simulator](SPELL_PORTAL_SIMULATION.md#launch).

## Use the demo offline

Download [OpenBEXI-SPELL-demo.zip](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.1/OpenBEXI-SPELL-demo.zip) and compare its SHA-256 digest with the [release checksums](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.1/SHA256SUMS.txt). Extract the complete ZIP to a new folder. Open `index.html` in Chrome or Edge, keeping the scripts and styles beside it.

## Reproduce the site

From the IDE root with Python 3.13, build into a new directory. The generator takes only the portal web assets, the bundled procedure catalog and the demo files. The Pages branch contains no application database, credentials or service image.

```powershell
py -3.13 scripts/build_spell_demo.py .qualification/demo --zip .qualification/OpenBEXI-SPELL-demo.zip
```

The browser tests require Node.js, Playwright and the installed browser. They check all six workspaces, navigation, sample telemetry, the mobile launcher and the absence of server requests.

```powershell
node scripts/qualify_spell_demo.cjs https://arcazj.github.io/openbexi_ide/ chrome
node scripts/qualify_spell_demo.cjs https://arcazj.github.io/openbexi_ide/ msedge
```
