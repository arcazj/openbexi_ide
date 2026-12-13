# Explore the SPELL portal

[![Launch live demo](screenshots/spell-portal/launch-demo.svg)](https://arcazj.github.io/openbexi_ide/)

Use `openbexi` for both **Login** and **Password**. The browser checks these public sample credentials locally. Use sample data throughout the demo.

The **DEMO** badge stays visible after sign-in. **Connected** means the JavaScript simulator is ready. The [Docker portal](SPELL_PORTAL_SIMULATION.md#launch) shows **SIMULATION** after sign-in and connects to the native SPELL services.

## Follow one session in two tabs

1. Open **Timeline**. Select the paused `maneuver_checkout` session on SAT-A and choose **Control**.
2. On line 12, select the **TLM** pin beside `TM.AOCS.PROGRESS`. The left panel shows 25%. Select **Step** to advance to 30%.
3. Return to the Timeline tab and choose **Monitor (read only)** for the same session. In Control, select **Resume** and then **Pause**. Both tabs follow the same playback when opened in the same browser profile.
4. Select a finished session on the timeline to see its example history. To reset the schedule, **Sign out** and sign back in.

## Explore the other screens

| Workspace | Try it |
| --- | --- |
| Timeline | Choose **Select procedures**, select `lrm_logic` and click **Preview**. **Start now** adds a sample booking. **Cancel** discards the preview. |
| SPELL Development | Browse 51 examples, edit a copy and expand **Syntax view & side-by-side comparison**. **Save local draft** keeps your changes in this browser. |
| DSS | Watch generated telemetry change, select a channel and open a sample command receipt. |
| Admin | Browse example users, roles, satellites, simulators, monitor limits and timeline styles. |

The demo repeats a simple sequence of line highlights and sample values. It does not evaluate code, resolve scheduling conflicts, issue commands, change server records or contact AI providers. Actions that need the full installation are disabled or explain the limitation. Signing out clears the shared sample schedule. Local drafts and display preferences remain in browser storage.

## Run the demo offline

Download [OpenBEXI-SPELL-demo.zip](https://arcazj.github.io/openbexi_ide/OpenBEXI-SPELL-demo.zip) and compare its SHA-256 digest with the [published checksum](https://arcazj.github.io/openbexi_ide/SHA256SUMS.txt). Extract the complete archive and open `index.html` in Chrome or Edge. Keep the scripts and stylesheet beside it.

## Build and test

The Pages build copies the portal's web files and adds the demo adapter, a static build marker and a content security policy that blocks outgoing connections and form submissions. The ordinary Docker portal and offline fallback do not load the adapter. Query parameters cannot enable it.

From the IDE checkout, use Python 3.13 and a new output directory. The build writes the static site, ZIP and `SHA256SUMS.txt` together.

```powershell
py -3.13 scripts/build_spell_demo.py .qualification/demo --zip .qualification/demo/OpenBEXI-SPELL-demo.zip
Get-FileHash .qualification/demo/OpenBEXI-SPELL-demo.zip -Algorithm SHA256
```

The browser tests use Node.js, Playwright and installed browsers. They check the login, all six workspaces, shared playback, sample booking, mobile layout and network isolation. To test an extracted ZIP, substitute its `file:///.../index.html` URL.

```powershell
node scripts/qualify_spell_demo.cjs https://arcazj.github.io/openbexi_ide/ chrome
node scripts/qualify_spell_demo.cjs https://arcazj.github.io/openbexi_ide/ msedge
```
