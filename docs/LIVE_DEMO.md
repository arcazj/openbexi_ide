# Explore the SPELL portal

[![Launch live demo](screenshots/spell-portal/launch-demo.svg)](https://arcazj.github.io/openbexi_ide/)

The demo opens as **Flight-01 · Controller** with no login. The **DEMO** badge stays visible. **Connected** means the browser simulator is ready. The [local Docker portal](SPELL_PORTAL_SIMULATION.md#launch) still requires authentication for controller access and shows **SIMULATION** after sign-in.

## Follow a session across tabs

1. Open **Timeline** and select the paused `maneuver_checkout` on SAT-A. Choose **Control** to open the Executor. Leave the Timeline tab open.
2. Select the **TLM** pin beside `TM.AOCS.PROGRESS` on line 12. **Step** moves the reading from 28% to 33%. The small progress bar above the source tracks the whole procedure. The bar in the telemetry panel tracks the current move.
3. Choose **Monitor (read only)** in the same Timeline dialog. Open **DSS** from the portal and select SAT-A. Use the same browser profile for all four tabs.
4. Select **Resume** in Control. The progress, pointing error and lock checks run in order. **Pause** holds the current step across tabs. A reload preserves the paused state.
5. At the return prompt, choose **Yes** to send a simulated return command or **No** to finish at 35°. Confirm with **Answer prompt**. Check the DSS command log and select the finished session on Timeline to review its history.

## Try another scenario

| Workspace | Try it |
| --- | --- |
| Timeline | Choose **Select procedures**, choose `commissioning` and open **Preview**. **Start now** adds a sample booking. **Cancel** discards the preview. A manual booking waits for **Resume**. |
| SAT-B | Follow `survey_sweep` through three positions. Inspect the separate telemetry visits and the payload commands in DSS. |
| SAT-C | Open `lock_recovery` in Control. Select **Acknowledge**, then **Resume**. The recovery checks telemetry again without repeating the original command. |
| SPELL Development | Browse 51 examples, edit a copy and expand **Syntax view & side-by-side comparison**. **Save local draft** keeps your changes in this browser. |
| DSS | Select a satellite and a channel to plot. Open a command receipt to check its time, target and result. |
| Admin | Browse sample accounts, roles, satellites, simulators, monitor limits and timeline styles. |

**Reset demo → Restore sample sessions** resets bookings, operator choices and command history across open demo tabs. Local drafts and display preferences remain in browser storage.

The browser uses scripted readings for the example missions and a source walkthrough for other procedures. It cannot execute arbitrary SPELL code, resolve scheduling conflicts, publish drafts, contact AI services or send commands to spacecraft. Use the Docker installation for native execution and server-side validation.

## Run the demo offline

Download [OpenBEXI-SPELL-demo.zip](https://arcazj.github.io/openbexi_ide/OpenBEXI-SPELL-demo.zip) and compare its SHA-256 digest with the [published checksum](https://arcazj.github.io/openbexi_ide/SHA256SUMS.txt). Extract the complete archive and open `index.html` in Chrome or Edge. Keep the scripts and stylesheet beside it.

## Build and test

The Pages build copies the portal's web files and adds the demo adapter, a static build marker and a content security policy that blocks outgoing connections and form submissions. The ordinary Docker portal and offline fallback do not load the adapter. Query parameters cannot enable it.

From the IDE checkout, use Python 3.13 and a new output directory. The build writes the static site, ZIP and `SHA256SUMS.txt` together.

```powershell
py -3.13 scripts/build_spell_demo.py .qualification/demo --zip .qualification/demo/OpenBEXI-SPELL-demo.zip
Get-FileHash .qualification/demo/OpenBEXI-SPELL-demo.zip -Algorithm SHA256
```

The browser tests use Node.js, Playwright and installed browsers. The checks cover automatic controller access, all six workspaces, shared telemetry, prompts, warnings, aborts, booking, history, reset, mobile layout and network isolation. To test an extracted ZIP, substitute its `file:///.../index.html` URL.

```powershell
node --test tests/test_spell_playback.cjs
node scripts/qualify_spell_demo.cjs https://arcazj.github.io/openbexi_ide/ chrome
node scripts/qualify_spell_demo.cjs https://arcazj.github.io/openbexi_ide/ msedge
```
