# OpenBEXI IDE

**[LATEST RELEASE · v1.2.2-rc.2](https://github.com/arcazj/openbexi_ide/releases/tag/v1.2.2-rc.2)** · **[RELEASE NOTES](docs/RELEASE_NOTES.md)** · **[INSTALLATION GUIDE](docs/INSTALL.md)** · **[LIVE DEMO](https://arcazj.github.io/openbexi_ide/)**

**DOWNLOAD APPLICATION** · [Windows x64](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/OpenBEXI-IDE-1.2.2-rc.2-windows-x64.zip) · [Linux x86-64](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/OpenBEXI-IDE-1.2.2-rc.2-linux-x86_64.zip) · [SHA-256](https://github.com/arcazj/openbexi_ide/releases/download/v1.2.2-rc.2/SHA256SUMS.txt)

For native SPELL simulation, download both the [portal and Compose launcher](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/OpenBEXI-SPELL-Portal-0.8.0-rc.3.zip) and the [Docker images](https://github.com/arcazj/openbexi_spell_plugin/releases/download/v0.8.0-rc.3/OpenBEXI-SPELL-Docker-0.8.0-rc.3-linux-amd64.tar.gz). **Prerelease for local simulation.** Production qualification remains open.

[![LAUNCH LIVE DEMO](docs/screenshots/spell-portal/launch-demo.svg)](https://arcazj.github.io/openbexi_ide/)

**[Open the SPELL portal](https://arcazj.github.io/openbexi_ide/)** · [Demo guide](docs/LIVE_DEMO.md) · [Download the offline ZIP](https://arcazj.github.io/openbexi_ide/OpenBEXI-SPELL-demo.zip) · [SHA-256](https://arcazj.github.io/openbexi_ide/SHA256SUMS.txt)

The demo opens as **Flight-01 · Controller** without a login. Choose **Timeline** to follow three simulated satellites. Select the paused `maneuver_checkout` on SAT-A and choose **Control**.

The **DEMO** badge identifies browser playback. **Reset demo** restores the sample schedule in every open demo tab. All commands and readings stay in your browser. [Companion SPELL plugin](https://github.com/arcazj/openbexi_spell_plugin) · [Version history](docs/RELEASE_TAGS.md)

OpenBEXI IDE supports local and shared Python development and debugging on CPython 3.13. Its optional SPELL portal lets a team schedule procedures for simulated satellites, follow execution in the source code and replay the results.

[Run the local simulator](#sign-in-or-explore-offline) · [Screenshot walkthrough](#spell-portal-walkthrough) · [Desktop setup](#use-and-develop) · [Windows installation](#windows-installation) · [Architecture](docs/SPELL_PORTAL_ARCHITECTURE.md)

![SPELL portal in demo mode with Flight-01 in control, Reset demo and the four workspaces](docs/screenshots/spell-portal/live-demo.png)

## Current status

**SPELL v0.8 remains on hold.** All **1,853 Linux server tests passed**, including the four previous failures. The suite took 888.54 seconds against a 600-second limit. Of the [40 deep scenarios](docs/evidence/spell-compliance-20261213/cases.md), **37 passed locally**. Independent recovery, release approval and deployment architecture remain open. The [release preflight](docs/evidence/spell-compliance-20261213/preflight.json) accepted **0 of 11 groups**.

### Try the SPELL 2.4.4 procedures

To execute native procedures, [start the local simulator](#sign-in-or-explore-offline). Open [its Timeline](http://127.0.0.1:19444/workspace/timeline/) and choose **Select procedures**. Search for `checkout` to find the two tests below in **Test**.

Sign in to run a procedure. Select **Preview → Start now**, then select the session and choose **Control** for an interactive run.

| Procedure | What to expect |
| --- | --- |
| [`prompt_checkout`](src/openbexi_portal/procedures/prompt_checkout.py) | Follow the prompts to check all ten types, list return values and timeouts. At P19, wait five seconds for the default. [See the 19 results](docs/evidence/spell-checkouts-20261212/prompt_checkout.txt). |
| [`telemetry_checkout`](src/openbexi_portal/procedures/telemetry_checkout.py) | Read a single snapshot of the assigned DSS and check all 28 expected channels. [See example values](docs/evidence/spell-checkouts-20261212/telemetry_checkout.txt). |

Read **Procedure output** in the finished Executor, Monitor or timeline ASRUN panel. The [operator guide](docs/SPELL_LANGUAGE_244.md#prompt-and-telemetry-checkouts) gives the exact answers and explains how to read the telemetry report.

![Telemetry checkout in the Executor showing engineering values, raw values, quality and UTC acquisition times](docs/screenshots/spell-portal/telemetry-checkout.png)

Search for `lrm_` to find 42 more examples. Try `lrm_verify` for telemetry conditions, `lrm_alarm` for thresholds, `lrm_shared` for conditional updates or `lrm_imports` for a maneuver dictionary.

**The SPELL 2.4.4 portal simulation now exercises [all 763 requirements](docs/evidence/spell-portal-coverage-20261213/requirements.csv).** All 141 procedures produced the expected outcomes. The 71 new procedures cover the 371 previously untested items. The [reference audit](docs/evidence/spell-portal-coverage-20261213/revalidated.json) revalidated all 47 inherited reports and all 3,052 links to positive, boundary, failure and recovery checks.

**SPELL v0.8 remains on hold.** The integrated portal tests use a simulator driver. The [separate delivered-worker checks](docs/evidence/spell-compliance-20261213/adapter.json) still have four open failures involving named telemetry limits, ranging, memory images and scheduled commands. See the [language report](docs/evidence/spell-portal-coverage-20261213/README.md) and [release qualification report](docs/evidence/spell-compliance-20261213/README.md).

## SPELL portal walkthrough

[Timeline](#timeline) · [Executor](#spell-executor) · [Monitor](#spell-monitor) · [DSS](#dss) · [Replay](#asrun-replay) · [Development](#spell-development) · [Admin](#admin) · [Accounts and roles](#accounts-and-roles)

These screenshots follow procedure selection, scheduling, execution and replay across several simulator runs. The portal uses one shared Listener and a separate Context for each satellite. All commands in this walkthrough go to simulators.

### Sign in or explore offline

In the [live demo](https://arcazj.github.io/openbexi_ide/), select **Control** for SAT-A’s paused maneuver. Open the **TLM** pin on line 12. **Step** advances the pointing reading from 28% to 33%. Select **Resume** to continue to the return prompt. Open **Monitor (read only)** from the same session or **DSS** to follow the readings and command receipts in another tab. The [demo guide](docs/LIVE_DEMO.md) also covers the survey, timeout and recovery exercises.

For native execution, keep the two repositories side by side as `openbexi_ide` and `openbexi_spell_plugin`. The local setup requires Python 3.13, Docker with Linux containers and the [two pinned simulation images](docs/SPELL_PORTAL_SIMULATION.md#launch). The demo ZIP contains only browser assets. With the prerequisites installed, start the local simulator from the IDE root.

```powershell
.\.venv\Scripts\python.exe scripts\portal_compose.py up
```

Open [SPELL portal](http://127.0.0.1:19444/workspace/) in Edge or Chrome. **Connected** means the server is reachable. **Offline demo** means you're viewing sample data. On a fresh local simulator, use `openbexi` for both login and password. The badge changes to **Simulation** after sign-in. Each workspace opens in a separate tab.

For the same browser simulation offline, extract the [demo ZIP](https://arcazj.github.io/openbexi_ide/OpenBEXI-SPELL-demo.zip) and open `index.html`. Opening the [unpackaged portal](src/openbexi_portal/web/index.html) directly from a checkout gives you the **Offline demo** fallback with sample previews, local drafts and booking disabled.

### Personalize your workspace

Drag a divider to resize the panels on either side. For example, widen **Records** in Admin or make more room for telemetry in the Executor. On the timeline, drag the divider above **Overview** to change its height. **Double-click a divider to reset it.** With the keyboard, focus the divider, use the arrow keys to move it and press **Enter** to reset.

Sign in with the same account in another browser to restore your panel sizes and **Light** or **Dark** theme. The theme applies to every portal page. Each workspace remembers its own layout. Narrow windows fit or stack the panels without overwriting your saved sizes. Offline demo changes stay in the current browser.

### Timeline

1. Open [Timeline](http://127.0.0.1:19444/workspace/timeline/), select **Schedule** and choose **SAT-A**.
2. Choose **Select procedures → BUS → maneuver_checkout**. The right panel shows the selected revision, simulator and execution mode.
3. Choose **Immediate**, set **Duration** to two minutes and select **Preview**. The main pane shows the selected SPELL revision with line numbers. Check the code and proposed time. **Start now** lights up when the scheduler accepts the slot.
4. Select **Start now** to return to the timeline and start the procedure, or **Cancel** to discard the proposal. To schedule it for later, change **Booking time** to **Absolute UTC** or **Relative delay**. The timeline returns immediately. Check the new slot, then select **Confirm booking**.

![Read-only SPELL preview of maneuver_checkout with Cancel and the highlighted Start now button](docs/screenshots/spell-portal/procedure-preview.png)

To reschedule your session before it starts, select its bar and choose **Edit booking**. Change **Session start (UTC)** or drag the bar to a new time. **Earliest start** and **Latest start** are calculated, read-only times. Choose **Manual** under **Execution mode** to have this session wait for a controller to resume it. Select **Preview → Save changes**.

**Active now** previews an immediate start. Confirm with **Start now** for automatic execution or **Start paused** for manual execution. [View the booking editor](docs/screenshots/spell-portal/booking-editor.png) or [see how the start window works](docs/SPELL_PORTAL_SIMULATION.md#edit-a-session-before-it-starts).

When the toolbar shows **Live**, new bookings, cancellations and execution changes appear automatically. The red line shows the current UTC time down to the second. **Polling** means the timeline is checking for updates every 1.5 seconds while it reconnects.

Here SAT-A is running automatically. SAT-B's manual `survey_sweep` has reached its start time and is waiting for a controller. **Needs attention** finds sessions that require action, including those outside the visible time range.

![Timeline with the UTC toolbar, a running SAT-A maneuver, a paused SAT-B survey, future bookings and the overview below the lanes](docs/screenshots/spell-portal/timeline.png)

Drag the empty grid **left for later times** or **right for earlier times**. A quick drag glides to a stop. In the **Overview** at the bottom, drag the highlighted window to move through the schedule or drag either end to zoom. **Now** returns to the current time.

Search by procedure, satellite, activity type or ID. Press **Enter** for the next match or **Shift + Enter** for the previous one. **Auto scale** fits all matching sessions. **Lock current view** keeps the same UTC range while session states update. See the [timeline controls](docs/SPELL_PORTAL_SIMULATION.md#timeline-controls) for keyboard shortcuts and motion settings.

#### Filters and saved views

The operations timeline and DSS test timeline each remember your search, filters, UTC range, auto scale, lock, chart/list/table mode and **Needs attention** setting. Each has its own saved views. Signing in with another account loads that person's settings.

1. Open **Filters** and choose a satellite, procedure, activity, state or owner. For a specific interval, enter **From UTC** and **To UTC**, then select **Apply range**.
2. Enter a name and select **Save view** to keep a copy of the filters and range. Select a saved view and choose **Open** to restore it in the unlocked chart.
3. **Clear filters** clears the search and filters while keeping saved views. Use **Delete** to remove the selected view. To return to the present, unlock the chart and select **Now**.

<details>
<summary>See a saved view for SAT-A commands in the dark theme</summary>

![The dark timeline toolbar with two active filters, satellite SAT-A and activity CMD, and the SAT-A commands view selected](docs/screenshots/spell-portal/timeline-views.png)

</details>

#### Timeline style

Open **Timeline settings** in the toolbar, choose **Classic**, **Midnight**, **Paper** or **High contrast**, then select **Apply settings**. **Classic** is the original blue chart. Both timelines share your chart style, legend, current time marker, compact rows, glide, overview visibility and 3D setting. The chart style is independent of the page theme.

<details>
<summary>See the four style previews in Timeline settings</summary>

![Timeline settings with Classic selected, three alternative color previews and controls for the legend, current time, row spacing and gliding](docs/screenshots/spell-portal/timeline-settings.png)

</details>

#### Open a session

Select a session bar to open **Control** or **Monitor (read only)**. A future session can stay open while you wait. Eligible sessions start on schedule even if every browser tab is closed.

<details>
<summary>See the session dialog and available monitor seats</summary>

![Session dialog for survey_sweep showing Resume required, zero of two monitor seats occupied, and Monitor and Control options](docs/screenshots/spell-portal/session-access.png)

</details>

### SPELL Executor

Choose **Control** for `maneuver_checkout`. Click the **TLM** pin beside `ReadTLM` or `WaitTLM` to open the telemetry panel on the left. Line 12 is waiting for `TM.AOCS.PROGRESS` to reach 80%. The latest reading is about 61%, and the dashed line marks the threshold. Press **Esc** to close the panel and return to the pin.

![SPELL Executor running maneuver_checkout and waiting on line 12 with a rising progress trend, sample quality and the 80 percent target](docs/screenshots/spell-portal/executor.png)

After the pointing error settles and three consecutive samples confirm lock, the procedure asks whether to return to its starting angle. Choose **Yes** and **Answer prompt** to see the return maneuver.

<details>
<summary>Interrupt a timed wait in a test session</summary>

Choose **Interrupt wait** while a test procedure is waiting. **Complete wait and pause** lets the interval finish. **Skip wait and pause** ends the wait early. Both choices pause before the next instruction. Check the highlighted line and choose **Resume** to continue.

![SPELL Executor on the SAT-A test DSS showing an interrupted WaitFor call and the options to finish or skip the wait](docs/evidence/spell-portal-coverage-20261213/chrome-wait.png)

</details>

<details>
<summary>See the controller prompt after the telemetry condition is satisfied</summary>

![The completed telemetry wait remains pinned as the Executor asks whether to return to the initial pointing angle](docs/screenshots/spell-portal/controller-prompt.png)

</details>

#### Resume after a crash

In the Docker simulation, reopen the **same session** on the timeline and choose **Control**. If the Executor survived, the new satellite Context reconnects to it and requests a pause. A pending prompt stays open. If the Executor also crashed, a replacement worker loads the last compatible native checkpoint and shows **Recovered · Resume required**. Check the current line, telemetry and command receipts before choosing **Resume**. Even automatic procedures wait for a controller after a restore.

A blocking child can return to its original parent. Telemetry waits retain their samples and deadline. If a command finished just before the crash, SPELL checks the matching receipt before continuing. A verified copy on a second local volume can repair a damaged checkpoint at a stable pause. Both copies depend on the same Docker host.

![Recovered commissioning procedure paused on line 5 with Resume, Step and Abort controls and the recovery events](docs/screenshots/spell-portal/executor-recovery.png)

**Outcome uncertain** means SPELL cannot prove where to continue safely. Leave the reservation in place and [review the recovery evidence](docs/SPELL_PORTAL_SIMULATION.md#recover-an-interrupted-procedure). Starting another booking could repeat a command. A missing receipt, a suspended generator or loss of both valid copies can prevent recovery.

### SPELL Monitor

For a manual exercise, schedule **Payload → survey_sweep** on SAT-B. If SAT-A is still using Antenna-1 and Receiver-A, select **Antenna-2** and **Receiver-B** under **Resources**. At the scheduled time, open **Control** and select **Resume**.

A second user can choose **Monitor (read only)** to follow the same execution. One controller owns the execution at a time. Another controller can request a handoff or monitor while waiting.

The survey visits −20°, 0° and 20°. Use the numbered **Visit** buttons to compare repeated waits on the same line. In the second visit below, the simulator is still moving toward 0°. The procedure needs two consecutive `LOCKED` readings to continue.

![Dark SPELL Monitor view showing the second visit to line 10, a SLEWING status and zero of two required lock readings](docs/screenshots/spell-portal/monitor.png)

### DSS

Open [DSS](http://127.0.0.1:19444/workspace/dss/) and select the same satellite and environment as the procedure. Search for `AOCS` and select `TM.AOCS.ANGLE` to plot the pointing angle. The chart and **Live command log** update automatically. Select an execution ID to follow the run or a receipt ID to inspect its acknowledgments. The simulated pointing angle changes with elapsed time even when the packet clock reads **Paused**.

#### Command and telemetry database

Select **Commands** or **Telemetry** in the left **DSS database** panel. Search by name, alias, or description and select an entry to inspect its packet definition. Selecting a telemetry channel also opens its trend in the center.

1. Select the satellite and environment first. For a procedure under development, choose **Development · DSS ONLY**.
2. With DSS or administrator permission, edit the description or give the entry a unique SPELL alias. Numeric channels also accept low and high display warnings. The example below flags 28 V as **Low** because the display threshold is 29 V. Sample quality is still **GOOD**.
3. Select **Review changes**, check the destination and differences, and choose **Save database**. The version and audit history update together. If another user saves first, reload the database before editing again.
4. Use **Export JSON** to download the saved dictionary. **Load JSON** previews a portal export or the command and telemetry tables in a compatible GENERIC `satellite_database.json`. Cancel to leave the saved version untouched.

Aliases can be used by the Development checker and subsequent simulator executions. Running procedures keep their original bindings. A retired alias cannot be reassigned to another entry. The simulator keeps its packet codes, command effects, argument types and engineering conversions. Display warnings do not change procedure alarms. Changes are shared by users of the selected DSS instance, including any satellites mapped to it.

![DSS with a searchable telemetry database on the left, a 28 V sample below the configured display range in the center and AI support on the right](docs/screenshots/spell-portal/dss.png)

#### DSS assistant

Use **Explain entry** or **Check trend** on the right. Choose **Attach DSS snapshot** to include the selected definition, plotted sample, recent values and up to five command summaries. Review the snapshot, edit your question and select **Ask assistant**. The answer is advisory. The assistant cannot issue a command, change the clock or save a database.

### ASRUN replay

Select a finished session on the timeline to open its **ASRUN**, the recorded execution report. **Play**, **Step** and **Seek by event** move through the history. **Replay telemetry** reopens the recorded observations without sending commands.

<details>
<summary>See the completed SAT-A maneuver and its seven telemetry observations</summary>

![ASRUN panel for the finished maneuver with actual dispatch and completion times, replay controls and a link to seven observations](docs/screenshots/spell-portal/asrun.png)

</details>

### SPELL Development

Open [SPELL Development](http://127.0.0.1:19444/workspace/development/) and select a satellite. The left **Procedure library** lists all 51 bundled procedures offline. After sign-in, **Git history** includes the revisions your account can see for that satellite. Search for `checkout` to find the maneuver, prompt and telemetry examples. Clear the search to restore the full list.

![SPELL Development with the searchable procedure library on the left, source editor in the center and AI assistant on the right](docs/screenshots/spell-portal/development.png)

#### Review a draft with AI

Choose **Review draft** or **Plan tests** in the right panel, or enter your own question. Select **Attach source** to share a snapshot of the current editor text. If the assistant proposes a revision, inspect **Proposed source** and select **Apply to draft** to run the editor checks again. **Undo AI edit** restores the previous text. An edit to the draft while waiting invalidates the proposed replacement. Saving to Git, testing and submitting a review remain separate actions.

Both workspace assistants use the model, reasoning level and token limit you select. Enter an OpenAI API token for each request. The token field clears on send. By default only the question is included. Review attachments for sensitive data before sending. The offline package keeps live changes and model calls disabled. Drag either divider to resize the panels. Signed-in users retain separate widths for DSS and Development.

#### Check and correct a procedure

Pause briefly while typing. The editor underlines errors in red and lists their line and column below the source. Select a message to jump to the error. With development access, the portal compiles the draft without running it and checks command and telemetry names against the selected satellite’s test DSS.

![SPELL editor with an unknown command, a suggested telemetry name, a missing colon and Use recommendation buttons](docs/screenshots/spell-portal/development-checks.png)

Each error shows its suggested correction in gold beside the message. Click the correction or **Use recommendation** to apply it and recheck the draft. For example, click `"TM.PAYLOAD.ENABLED"` to replace `"TM.PAYLOAD.ENABLE"` or **Add a colon** to complete the `if` statement. If several names could fit, choose the intended replacement first. **Undo correction** restores the most recent change before you edit again. These edits stay in the source editor until you save them.

Offline checks use the bundled GENERIC names and local syntax hints. The editor cannot resolve every name computed at runtime. For a reopened local draft, choose **Enable live checks** to send the source to the portal compiler. [More about the checks and their limits](docs/SPELL_PORTAL_SIMULATION.md#procedure-checks).

Developers and engineers can **Save to Git** and choose **Test** to open a separate DSS timeline for that revision.

Check **Test evidence** before choosing **Submit for review**. A different engineer must approve the tested revision. Existing bookings keep the revision they were scheduled with.

<details>
<summary>See a DSS test timeline with the procedure search open</summary>

Here, `checkout` matches three procedures. The highlighted revision of `telemetry_checkout` has four finished runs on `test-dss-a`. Choosing another procedure opens its own test timeline and keeps the selected satellite. Each timeline shows only that revision’s test runs.

![DSS test timeline with three search results and four finished telemetry_checkout runs on SAT-A](docs/screenshots/spell-portal/test-timeline.png)

</details>

### Admin

Open [Admin](http://127.0.0.1:19444/workspace/admin/) as an administrator. **Users → Accounts** opens by default. Choose a record on the left and edit it in the center. Expanding a section closes the previous one. The optional [AI assistant](#ai-assistant) is on the right. On smaller screens, expand it below the editor.

Use **Satellites** and **DSS instances** to configure simulator connections. **Monitor capacity** defaults to two distinct monitors per execution. **Audit history** shows who changed a record, when and why.

#### Accounts and roles

In this example, `day-shift` monitors **SAT-A** and `night-shift` monitors **SAT-B**. Both accounts use the **Flight watch** role. The role determines what each user can do, and the account’s satellite list determines where. **Admin** grants access to every satellite.

![Users → Accounts with Flight watch selected for day-shift and SAT-A entered in Satellite IDs](docs/screenshots/spell-portal/admin.png)

1. **Create a role.** Choose **Users → Roles → + New role**. Enter `flight-watch` as the **Role ID** and `Flight watch` as the **Display name**. Check **Monitor** and **DSS**, then select **Save role**.
2. **Assign it.** Under **Accounts**, select a user. For a new account, choose **+ New user** and enter a stable ID and password. Check **Flight watch**, enter the satellite IDs and select **Save**. Saving signs that account out. Use **Manage roles** and **Back to accounts** to create a role without losing an unfinished account form.
3. **Review access.** In **Roles**, search by name or ID. Select **Flight watch** to see its permissions and **Assigned users**. Select a user’s name to open their account.

![Flight watch role granting Monitor and DSS permissions with assigned accounts listed below the permission choices](docs/screenshots/spell-portal/admin-roles.png)

**Change permissions.** Clear **DSS** and select **Save role**. The dialog shows that **Flight watch** will grant only **Monitor**. Review the affected accounts before choosing **Confirm role change**. Changing permissions signs out everyone assigned to the role. **Cancel** keeps the saved permissions.

![Confirmation that changing Flight watch to Monitor will sign out day-shift and night-shift](docs/screenshots/spell-portal/role-confirmation.png)

**Delete a role.** Clear the role on every assigned account, including disabled accounts, and save each one. Every account must retain at least one role. Return to **Roles**, select the custom role, choose **Delete role** and confirm. The six [built-in roles](docs/SPELL_PORTAL_SIMULATION.md#development-and-administration) are protected.

#### AI assistant

The right panel suggests **GPT-6.2 Sol** for everyday edits. Choose **GPT-6.3 Astra** for complex changes, **GPT-6.1 Terra** for fast drafts or **GPT-6 Luna** for simple, low-cost edits. GPT-5.4 and GPT-5.4 mini remain available. The selector shows the reasoning levels supported by each model. Access depends on your OpenAI API project. [Compare the OpenAI models](https://developers.openai.com/api/docs/models).

Select an account or role, choose the model, reasoning level and output token limit, then enter an OpenAI API token. For example, on an account, ask the assistant to “Add `flight-watch` and keep the existing roles.”

**Suggest changes** sends your request and eligible form fields to OpenAI. Password fields stay local and the token field clears on submission. Review the proposed differences and choose **Discard** or **Apply to form**. To commit the edit, select **Save** for an account or **Save role** for a role.

#### Timeline style in Admin

Administrators can also set their own [timeline style](#timeline-style) under **Admin → Timeline style → Save**. This changes the same personal preference as **Timeline settings**. The light or dark page theme stays independent.

<details>
<summary>Compare the four timeline styles</summary>

![Timeline style editor with Classic selected and previews of Midnight, Paper and High contrast](docs/screenshots/spell-portal/timeline-styles.png)

</details>

The operator guide covers [role assignment and session behavior](docs/SPELL_PORTAL_SIMULATION.md#manage-user-roles), [secure setup](docs/SPELL_PORTAL_SIMULATION.md#secure-simulation-profile) and [backups and recovery](docs/SPELL_PORTAL_SIMULATION.md#storage-backup-and-rollback).

## Earlier candidates

The [December certificate-based portal](docs/SPELL_BROWSER_PORTAL.md) uses a separate deployment on port `19443`. Its browser workflow paired SPELL 0.8.0 with IDE 1.2.2.

### November joint candidate

**Joint release on hold.** The tested candidate pairs IDE **1.2.2** (`fadac70d`) with SPELL **0.8.0** (`47e0cb37`) and simulator SDK **0.1.0**. Windows uses online installation. Published IDE 1.2.1 passed ordinary Python Run/Debug and stopped at native reservation. The candidate passed installed Windows native execution and browser handoff. Sustained memory, driver deadlines and inherited compatibility still block stable publication. [Qualification results](https://github.com/arcazj/openbexi_spell_plugin/blob/qualification/ide-spell-20261122/docs/v0.8/evidence/qualification-20261122/README.md)

Both five-minute sanitizer workloads exceeded the approved 64 MiB growth limit on the review rerun. Controller handoff grew by **296.55 MiB** and the installed IDE by **300.16 MiB**, with zero swap. The one-hour checks are gated on both five-minute passes. [Qualification status](docs/CURRENT_STATUS.md) · [Roadmap](ROADMAP.md)

## Use and develop

[Desktop setup and recovery](docs/IDE_SPELL_V07.md) · [Procedure workspace](docs/PROCEDURE_WORKSPACE.md) · [Shared debugging](docs/shared-debugging.md) · [Examples](examples/test_spell/README.md)

The existing local desktop at `http://127.0.0.1:6088` uses the v0.7 native baseline. Follow the setup guide for the matching release. [Development dependencies and retained tooling](docs/DEPENDENCIES.md) describe fresh-checkout verification.

## Windows installation

For a staged Windows wheel, use the SHA-256 digest from its matching trusted build manifest. The [installer](install.ps1) creates a CPython 3.13 virtual environment and verifies the bootstrap and desktop wheels against the [dependency lock](requirements-windows-installer.lock). The browser preview does not require a desktop wheel.

```powershell
.\install.ps1 -Python C:\path\to\python.exe -IdeWheel C:\path\to\openbexi_ide-1.2.2-py3-none-any.whl -IdeWheelSha256 $trustedWheelSha256
```

## Architecture reference

Both diagrams come from the [original architecture package](https://github.com/arcazj/openbexi_spell_plugin/blob/main/docs/v0.8/reference/README.md). The [current status](docs/CURRENT_STATUS.md) describes which parts have been implemented and tested.

**Historical comparison (non-normative)**

![Historical SPELL and OpenBEXI v0.8 architecture comparison](docs/diagrams/release-package/previous_comparison.png)

**Proposed v0.8 server architecture**

The [deployment diagram and compliance matrix](docs/SPELL_PORTAL_ARCHITECTURE.md) compare the simulator with this target. One shared Listener routes SAT-A and SAT-B to separate Context processes. Each active procedure gets a single native Executor in an isolated worker. The local Contexts still share the portal container and database. This installation runs entirely against simulators.

![Proposed OpenBEXI SPELL v0.8 server architecture](docs/diagrams/release-package/v08_server.png)

[Documentation index](docs/README.md) links to setup, detailed evidence and historical records.
