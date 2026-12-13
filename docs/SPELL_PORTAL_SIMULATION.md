# SPELL portal for local simulation

Use [the portal](http://127.0.0.1:19444/workspace/) for local work. The initial simulator login and password are both `openbexi`. Change the password in **Admin → Users**. Each tester should have a distinct account and browser profile. All tabs for the same browser profile share a session. This deployment serves simulation traffic over loopback HTTP. Keep it on a trusted workstation. Do not publish the port, put a proxy in front of it, or attach real spacecraft.

To explore without Docker, open the [browser demo](LIVE_DEMO.md). The [language results](evidence/spell-portal-coverage-20261213/README.md) cover the local simulator. The [release tests](evidence/spell-compliance-20261213/README.md) and [architecture matrix](SPELL_PORTAL_ARCHITECTURE.md) explain the remaining gaps. The [earlier TLS candidate](SPELL_BROWSER_PORTAL.md) has its own calendar on port 19443.

## Launch

Use Docker Desktop with Linux containers, Python 3.13 and the two exact local image IDs listed in [portal_compose.py](../scripts/portal_compose.py). Compose uses `pull_policy=never`. Use the [installation guide](INSTALL.md) to download the portal ZIP and load the Docker archive with both runtime images. The source directories are mounted read-only from this checkout. The installed service image supplies the SPELL server, GENERIC DSS and Git. Use a clean project name and port for tests. Keep the companion `openbexi_spell_plugin` checkout next to `openbexi_ide`. On `up`, [the driver builder](../scripts/portal_driver.py) verifies and mounts its integrated GENERIC driver and packet codecs. The simulation uses private worker storage for dictionary and memory report files.

```powershell
cd C:\projects\openbexi_ide
.\.venv\Scripts\python.exe scripts\portal_compose.py up
.\.venv\Scripts\python.exe scripts\portal_compose.py ps
```

Wait for **Connected** and free workers in the timeline. The default capacity is ten concurrent native jobs across the installation. A job reserves a slot before native startup. At most two cold starts proceed together. A slot only returns after terminal recording and a fresh worker process. Use `scripts\portal_compose.py stop` to stop the default stack after draining it. The command retains volumes.

The [SPELL 2.4.4 guide](SPELL_LANGUAGE_244.md) lists the 42 published `lrm_` entries in **Select procedures → Test**. Recreate idle workers with `scripts/portal_compose.py up` to enable the integrated simulator driver. Restart the portal after draining it so that existing databases receive any missing examples. The initializer preserves existing revisions with the same name.

The launcher starts a local host observer, `scripts/portal_witness.py`. It inspects only the selected project's worker containers. The portal reads the observations from `.session/spell-witness/<project>`. If observations become stale, control transfers and new starts are withheld. Run the same `up` command after a host restart to restore observation. Keep the same project name, port and slot count. No container needs the Docker socket.

### Secure simulation profile

Use a separate empty Compose project for the production password policy. Supply a private directory containing `server.crt`, `server.key` and `bootstrap.txt`. Use a certificate valid for the selected loopback address and trusted by the testing client. Give the initial administrator an individually generated password of at least 16 characters. Keep all three files outside version control. Mounts are read-only in the Listener. The initial password only provisions an empty database. Rotating the account invalidates earlier sessions. A local volume cannot be converted by switching the startup flag.

```powershell
.\.venv\Scripts\python.exe scripts\portal_compose.py --project spell-redesign-secure --port 19470 --secure C:\private\spell-tls up
```

This profile uses HTTPS, WSS, secure cookies and the same simulation endpoints. It does not authorize a production deployment or a real GCS connection.

### Offline

Open [index.html](../src/openbexi_portal/web/index.html) directly or extract the full portable archive into one folder and open `index.html`. Keep the catalog, parser and editor scripts beside it. No sign-in or network is needed. Direct bookmarks use `index.html?page=timeline`, `?page=development`, `?page=admin`, `?page=dss` or `?page=monitor&id=demo-1`. The demo includes illustrative data. Live controls are disabled.

**Save local draft** writes to the browser's local storage on that device. Local files and HTTP sites have separate storage origins. Treat drafts as unencrypted local files. Use the same profile and origin to reopen one. Only save information suitable for the local profile. When connectivity returns, review the target and compare the draft with the current source. **Save to Git** explicitly creates a new version. No automatic upload or command replay occurs.

### Procedure checks

In **SPELL Development**, search the left library by folder, name or revision. Signed-in developers and engineers see the selected satellite’s revisions and shared examples. The library remains usable if a checker script is unavailable.

After a short pause in typing, the editor checks syntax and references such as `Send`, `BuildTC`, `GetTM`, `ReadTLM`, `WaitTLM` and `Verify`. With development access, the Listener compiles the text in memory using the same Python and SPELL rules as **Save to Git**, including `<>`, `Step` and `Goto`. The satellite Context reads the assigned test simulator’s catalog and supplemental telemetry names. This simulator provides nine commands and 28 telemetry channels. Names are case sensitive. Switching satellites requests a new list. The editor reuses the result for up to 30 seconds.

Select an issue to highlight the corresponding text. Click the underlined suggestion or **Use recommendation** to apply the correction immediately. Where the intended name is ambiguous, select an entry from the list first. **Undo correction** reverses the last correction until the next edit. Some errors require a manual edit. Reduced-motion mode keeps the underlines steady. The checker never runs the procedure, transmits a command, saves a revision or books a test.

Literal names and simple string assignments can be checked as you type. Computed names and runtime behavior still require a DSS test. An unknown name is advisory so deliberate failure cases such as `lrm_recover` can still exercise error recovery. Syntax errors still block saving to Git.

The offline editor uses a packaged parser and a snapshot of the public GENERIC names. A reopened local draft stays in local mode until you choose **Enable live checks** or save to Git. If a live service fails, the status identifies the missing check. **Check again** retries it.

## Personal panel sizes

Drag the line between panels with a mouse or touch, then release to save. To resize by keyboard, tab to the divider and press the arrow keys along its direction of travel. Hold **Shift** for larger steps. **Home** and **End** choose the smallest and largest sizes. Double-click or press **Enter** to restore one divider to its default. Press **Esc** during a drag to cancel.

| Workspace | Adjustable panels |
| --- | --- |
| Admin | Records on the left and AI assistant on the right. The editor takes the remaining space. |
| Timeline and DSS test timeline | Procedure or ASRUN panel, scheduling panel and overview height |
| SPELL Development | Procedure library and source editor |
| Executor and Monitor | Execution sidebar, including pinned telemetry |
| DSS | Telemetry table and plot widths, plus command log height |

The Listener stores sizes for the signed-in account. Each workspace keeps separate sizes, including the two timelines. A small screen temporarily limits widths or stacks the panels. Widening the window restores the preferred sizes. The offline demo uses separate browser storage. Deleting an account also deletes its preferences and saved views from the Listener.

### Personal settings and saved views

Use **Dark** or **Light** in the header to set the page theme for your account. Sign in on another browser connected to the same Listener to restore it. On first use, the portal can import an earlier browser's theme, display settings and named views for the same login. Open the browser profile and portal address you used before. Existing server choices take precedence. Local procedure drafts and anonymous demo settings stay on the device.

| Where the preference applies | What the Listener remembers |
| --- | --- |
| All pages | Light or dark theme |
| Both timelines | Chart style, legend, current time marker, compact rows, glide, overview visibility and 3D |
| Separately for operations and DSS test | Search, satellite, procedure, activity, state, owner, whether Filters is open, chart/list/table mode, Needs attention, manual UTC range, Auto scale, Lock current view, saved views and the selected view |

The **Filters** count shows how many filters are active even when the controls are closed. To save a view, set your filters and range, enter a name and select **Save view**. The snapshot contains the six search and filter fields and the UTC interval. Each timeline holds up to 100 views per account. Saving under the same name updates the snapshot. To restore one, switch to the chart, unlock it, choose a name in **Saved views** and select **Open**. **Delete** removes only the selected snapshot.

**Clear filters** clears all six fields and exits **Needs attention**. It leaves the range and saved views intact. If you return to an earlier time range, unlock the chart and select **Now** to see the current time. Live updates continue while the range is locked.

## Timeline controls

The operations timeline and the DSS test timeline use the same navigation controls. The toolbar shows the midpoint of the visible range in UTC. The red line marks the current time. The overview shows the filtered schedule across satellites, including sessions outside the main view.

**Live** means the timeline has a read-only WebSocket connection. A change to a visible session updates the chart, overview, warnings and open session details. The session dialog offers **View ASRUN** when execution finishes. Watching the timeline uses no monitor seat. The red time markers continue moving while **Lock current view** holds the same time range.

If the connection drops, **Polling** means the browser checks the server every 1.5 seconds and retries the WebSocket automatically. Returning to the tab also requests the latest state. **Offline demo** shows sample sessions only.

| Goal | Action |
| --- | --- |
| Move through time | Drag an empty part of the grid left to see later sessions or right to see earlier ones. A trackpad swipe or **Shift + mouse wheel** also works. Grab the grid again to stop a glide. |
| Jump or zoom | Click the overview to center the window there. Drag the window to pan or its edges to resize. Use the calendar for a specific UTC time, **Now** to return or **Fit** to show all matches once. |
| Navigate by keyboard | Focus the chart and use **←** or **→** to pan, **+** or **−** to zoom and **Home** to return to now. Tab to an overview handle and press **←** or **→** to move it. Hold **Shift** for a larger step. |
| Find a session | Search by procedure, satellite, activity type or ID. Use **Enter** or **Shift + Enter** to cycle through matches. **Timeline details** shows the selection. **Needs attention** includes warnings hidden by the current filters. |
| Keep a range | **Auto scale** refits the chart as matches change. Manual navigation turns it off. **Lock current view** freezes the displayed range while the server continues updating session states. Use **Filters** to save and reopen a named range and its filters. |
| Change the display | Switch between the chart, list and table. The eye toggles the overview. **3D** adds depth to the lanes. **Timeline settings** controls color, row spacing, the legend, the time marker and gliding. The browser's reduced-motion preference also disables gliding. |
| Save your colors | Open **Timeline settings**, choose **Classic**, **Midnight**, **Paper** or **High contrast** and select **Apply settings**. Both timelines use your display choices. The page theme remains independent. |

## Preview a procedure

Select a procedure and choose **Preview** on either timeline. The main pane shows the exact revision in the booking, with line numbers and syntax highlighting. The scheduling panel shows the proposed time and any conflicts. Previewing a procedure does not reserve resources or start execution.

| Choice | Result |
| --- | --- |
| **Start now** or **Start paused** | Return to the timeline and submit the immediate booking. These controls stay disabled if the scheduler reports a conflict. |
| Change **Booking time**, **Session start (UTC)** or **Delay** | Return to the timeline and check the new slot. Select **Confirm booking** or **Save changes** to accept it. |
| **Back to timeline** | View the proposed slot on the chart while keeping the booking form open. |
| **Cancel** or **Escape** | Discard the preview without starting a procedure or changing a saved booking. To withdraw an existing booking, use **Edit booking → Cancel booking** and confirm. |

The signed-out and offline demos preview the same 51 public procedures shipped with the simulator. **Select procedures** shows 3 BUS, 2 Payload and 46 Test entries. Search for `checkout` to see the maneuver, prompt and telemetry checkouts together. Clear the search to restore the list. Booking and execution remain disabled.

In a signed-in session, the list follows the selected satellite and the account’s permissions. The DSS test timeline also includes the revision opened from Development. Choosing another procedure opens its own DSS test timeline. Existing bookings keep their original revision.

## Edit a session before it starts

Select one of your future sessions and choose **Edit booking**, or drag its bar to a new time. The same editor works on the operations and DSS test timelines.

1. Enter **Session start (UTC)** to set an absolute time, or choose **Relative delay**. **Earliest start** and **Latest start** are read-only. For example, a 14:00 start with five minutes of tolerance gives a 14:00–14:05 window. A ten-minute duration and a **Latest end** of 14:12 narrow it to 14:00–14:02. Leave **Latest end** blank to let the deadline move with the session.
2. To require a controller to resume the session, switch **Execution mode** from **Automatic** to **Manual**. This affects only the selected booking. A procedure that requires manual execution stays manual.
3. Select **Preview**, check the proposed time and resource conflicts, then select **Save changes**. Another edit or the start of dispatch invalidates an open editor. Select the session again to see its current state.

To bring a booking forward to the current time, choose **Active now**. It previews an immediate start with zero tolerance. The booking stays unchanged until you confirm with **Start now** or **Start paused**. A paused session shows **Resume required** on the timeline.

![Booking editor with Manual selected, a 04:00 UTC start and a calculated 04:00–04:05 start window](screenshots/spell-portal/booking-editor.png)

## Operator exercise

1. In [Timeline](http://127.0.0.1:19444/workspace/timeline/), select **Schedule**, choose a satellite, then **Select procedures**. The included BUS examples are `status_check` (manual) and `commissioning` (prompt). Payload includes `payload_enable`, which uses the local simulator adapter to send `CMD1`. Test includes `pass_report`.
2. Choose **Immediate**, **Absolute UTC** or **Relative delay**. Enter duration, start tolerance for a future booking, priority and applicable resources. Use **Preview** and inspect the proposed time and other changes before committing. The owner can cancel or edit a future booking. The calendar uses UTC and half-open intervals. Active runs retain resources through overrun.
3. Select the booking and choose **Control** or **Monitor (read only)**. The new tab can wait before dispatch. The server launches eligible work with all tabs closed. **Manual** waits at the native initial pause. **Automatic** runs until completion or a blocking event. The **Needs attention** filter finds warnings outside the current time range. Reading a notice leaves the warning intact.
4. Only the bound controller can answer a prompt or resume. Disconnect leaves ownership with that identity and permits running code to continue. The control lease is 15 seconds. A second controller can request control for 60 seconds. The owner must pause native execution or keep a prompt pending, then explicitly release control. The recipient must reconnect and resume or answer. A denied request grants no authority. **Notices** remembers read status across sign-ins. **Mark read** leaves the execution unchanged.
5. Two distinct monitors per execution are allowed initially. Multiple tabs for one identity use one lease. Explicit departure releases the identity's seat. Idle leases expire after 30 seconds. Terminal cleanup releases all seats. Lowering the limit preserves existing admissions while refusing new joins until capacity returns.
6. Selecting a terminal session opens its ASRUN. Use **Play**, **Step** and **Seek** to review recorded events. The report and command receipts remain read-only. Escape or a second selection dismisses the panel. A booking that never ran has a booking history.
7. Open [DSS](http://127.0.0.1:19444/workspace/dss/) to inspect telemetry, select a trend, and correlate command IDs and acknowledgment sequences. The console polls automatically. SAT-A uses a manual clock. SAT-B supports automatic clock control. A running simulator may reject an operator command until paused. Inspect an uncertain effect before considering any further action. Never repeat a command solely because the browser timed out.

## Pointing exercises and telemetry pins

Use **Timeline → Schedule → Select procedures**. Allow two minutes in the booking for training. A prompt can hold the resource past the planned end. Use **SPELL Development → Test** to exercise a draft on its separate development DSS.

| Folder | Procedure | What to observe |
| --- | --- | --- |
| BUS | `maneuver_checkout` | Starts automatically. Reads safe mode and the starting angle, moves by 35 simulated degrees, checks progress, pointing error and three consecutive lock readings. Answer Yes to return to the original angle or No to remain at the offset. |
| Payload | `survey_sweep` | Starts paused. Choose **Control → Resume**. The three positions are −20°, 0° and 20°. The procedure checks battery energy, waits for stable lock at each position and verifies payload status. It restores the original angle and leaves a previously enabled payload enabled. |
| Test | `lock_recovery` | Sends one simulated maneuver, deliberately times out after three seconds, waits again and checks the residual rate. One timeout followed by a completed run is expected. |

Open **Control** or **Monitor** for a session. Click a **TLM** pin beside `ReadTLM` or `WaitTLM`, or focus it with Tab and press Enter. The left panel shows the channel, observation or comparison, quality, elapsed time, stable acquisitions, recent values and UTC trend. For a pointing channel it also shows the acquisition phase, angle and goal. The dashed line is the threshold for a numeric wait. The panel reads saved samples. Opening it never sends a command or resumes execution.

Click the pin again, choose **Close** or press Escape to return to the code. The **Visit** buttons distinguish repeated calls to one line in a loop. To inspect a completed run, select the past session on the timeline and choose **Replay telemetry** in the ASRUN panel. Offline examples are labeled demo data.

```python
from openbexi_sim import ReadTLM, Slew, WaitTLM

home = ReadTLM("TM.AOCS.ANGLE")
Slew(15, seconds=10)
WaitTLM("TM.AOCS.PROGRESS", ">=", 80, timeout=20)
WaitTLM("TM.AOCS.STATUS", "==", "LOCKED", timeout=12, stable=3)
```

The exercise uses a smooth synthetic angle curve and a two-second settling interval. `Slew` accepts angles from −180° to 180° and whole durations from 2 to 60 seconds. It uses GENERIC `TCNAME` with `ARG1` set to the angle and `ARG2` set to 64000 plus the duration. The original setpoint effect is retained. Each successful effect persists an exercise start time and target in its DSS. A restart preserves the elapsed trajectory. Safe mode and a second slew during acquisition are rejected.

The derived `TM.AOCS` angle, rate, error, progress, target and status channels advance with elapsed exercise time, independently of the GENERIC packet clock. They supplement the HTTP telemetry response and are outside the binary packet digest. They model no flight dynamics. A stable wait counts distinct valid acquisition timestamps. Frozen packet channels need new packets to accumulate stable readings. Quality loss interrupts consecutive matches. A changed DSS epoch fails the observation. Timeouts raise `TimeoutError`. A run permits 256 observations. Each retains its first sample and up to 159 recent samples.

## Development and administration

In [SPELL Development](http://127.0.0.1:19444/workspace/development/), choose the target and execution mode. Save source under a Python module name, review its syntax and open **Test**. A new URL pins the draft SHA and shows its DSS-only timeline. Test work uses a separate simulator and calendar namespace by default. The bundled `openbexi_sim.Send` helper accepts GENERIC commands. Ordinary Python source executes inside the native worker. Only grant development access to trusted authors.

A successful test enables submission of that revision. A different engineer must review the source, mode, target, change note and evidence. An administrator cannot self-approve. Editing pending work creates a new draft. Restoring an older revision also creates a draft and needs another test and review. Existing bookings retain their original SHA.

| Role | Access within granted satellites |
| --- | --- |
| Monitor | Follow scheduled sessions, request a monitor seat, read history and DSS |
| Controller | Monitor, book, cancel or edit own future sessions, claim control and operate an execution |
| Developer | Create revisions, run DSS-only tests, submit tested drafts and read simulator data |
| Engineer | Developer capabilities and independent approval or rejection |
| DSS | Read simulator data and operate its clock |
| Administrator | All application roles across satellites, identity and configuration changes, audit and owner recovery |

[Admin](http://127.0.0.1:19444/workspace/admin/) manages accounts, satellite bindings, provisioned simulator endpoints, monitor capacity and audit history. Changes use record versions. Editing an account revokes its active sign-ins. The built-in administrator remains enabled. Set up a second engineer before submitting work.

**Users** opens by default. Expand a section to close the previous one, then search for a record or start a new one. Save edits before switching records. **Audit history** is read-only.

**Admin → Timeline style** edits the administrator’s own color choice. Select **Save** to update your open timelines. Every signed-in user can set the same preference from **Timeline settings**. Fresh installations start with **Classic**. An existing installation keeps its previously shared style as the starting appearance until each user chooses a style.

### Manage user roles

Under **Users**, switch between **Accounts** and **Roles**. Selecting **Manage roles** from an account opens the same role editor. **Back to accounts** returns to the form with your unsaved entries intact. Save any changes before leaving the Users section.

1. In **Roles**, choose **+ New role**. Enter a stable ID such as `flight-watch` and a display name such as *Flight watch*. Select **Monitor** and **DSS**, then choose **Save role**. The six built-in roles in the table above remain available for direct assignment. A custom role combines their permissions and cannot contain another custom role.
2. Under **Accounts**, select a user, check **Flight watch**, set the satellite IDs and select **Save**. Clear a checkbox to remove an assignment. An account needs at least one role. Permissions from all checked roles add together. **Admin** grants full access across all satellites, including when granted through a custom role.
3. Search **Roles** by name or ID. Select a role to see its permissions and the users who have it. Selecting an assigned user opens that account. Edit the display name or permissions and save. A permission change asks for confirmation, signs out assigned accounts and releases their monitor seats. Renaming alone keeps users signed in. The scheduler checks the current permissions again before dispatch.
4. To retire a custom role, remove it from every account, including disabled users. Select **Delete role** and confirm. **Audit history** records the actor, reason and values before and after each change.

The AI assistant can draft a custom role or suggest an assignment. When requesting an assignment, use the exact custom role ID. The assistant receives the selected form’s values. The list of other accounts and roles stays local.

### Request a record change with the AI assistant

The right panel opens beside the editor on large screens. On narrower screens it stacks below the editor. Drag the assistant's left divider to the left to widen it or focus the divider and use the arrow keys. Admin remembers the width for your account.

The [OpenAI model catalog](https://developers.openai.com/api/docs/models) lists the current models and pricing. The portal suggests **GPT-6.2 Sol** for everyday edits, **GPT-6.3 Astra** for complex changes, **GPT-6.1 Terra** for quick drafts and **GPT-6 Luna** for simple, low-cost edits. GPT-5.4 and GPT-5.4 mini remain selectable. Your OpenAI project must have access to the selected model. Changing models preserves a compatible reasoning level and otherwise returns to **Medium**.

1. Select an editable record. Choose a model and reasoning level, set the maximum output tokens and enter your OpenAI API token. Use the local simulator on loopback or a trusted HTTPS deployment.
2. Describe one change, such as “Set the monitor limit to three” in **Monitor capacity**. Keep secrets out of the text. **Suggest changes** sends the request, record type, ID and eligible form values to OpenAI through the Listener. The Listener uses the token for that request only. The input clears on submission. Password fields, approval flags, audit history and the reason for change stay out of the model request.
3. Review each proposed value and the reported token usage. Choose **Discard** or **Apply to form**. Check any access or resource changes, enter a reason where required and select **Save**. A suggestion cannot approve DSS sharing or save a record. If someone else has changed the record, reopen it and request a fresh suggestion.

### Configure a simulator

For a trial satellite, use the spare `dss-c` and `test-dss-c` endpoints. Assign distinct resources and grant satellite scopes. Confirm health and test the assigned connection. Disable a satellite to refuse new work, cancel unwanted future sessions and drain existing work. Keep records referenced by history. For an exception to DSS separation, choose the same named endpoint in both fields, check the sharing approval and supply a reason. Drain before changing a binding. Both calendars then contend for shared resources. Revocation restores distinct bindings.

For a permanently unavailable owner, disable that user's account. Wait for the lease to expire. With the same native execution still reporting a fresh pause or prompt, select the disabled account in Admin and choose **Release disabled owner**. Supply an incident reference. This audited action releases ownership without resuming. An eligible controller must then bind. A running, stale or uncertain worker is ineligible. Investigate uncertain native outcomes in the isolated deployment. Preserve the database, worker spools and simulator evidence. No automatic retry or forced slot reuse is provided.

For a lost worker, **Admin → Review worker loss** requires the current execution ID, a fresh independently observed replacement, an idle new incarnation and no pending or uncertain command outcome. Review the simulator receipts and supply an incident reference. Settlement records an audited **ERROR** with a missing terminal ASRUN, releases the reservation and never repeats the command. If the outcome is still uncertain, keep the reservation and preserve the evidence.

## Recover an interrupted procedure

1. Reopen the original timeline session. The reservation, execution ID, source revision, satellite, simulator, owner, command receipts and event history stay with that session. Choose **Control** and reconnect if prompted. A monitor remains read-only. A new control lease invalidates commands from the old tab. If a second controller asked for control, the original owner can still review the request until its original expiry. Reconnecting does not renew the request or give control to the requester.
2. Check **Events**. When the portal or a satellite Context restarts, it reconnects to a surviving Executor and asks it to pause at the next native interruption point. A blocking call can take time to reach this point. An open prompt still needs an answer. An existing command failure still needs review.
3. If the worker or native Executor died, wait for **Recovered · Resume required**. Check the highlighted line and the last command result. Select **Resume** to continue. An interrupted prompt can appear again. A restored `WaitTLM` keeps its observation ID, samples and original deadline. Time spent offline counts toward the timeout. A blocking child procedure resumes under its original parent. Inspect the highlighted child line before continuing.
4. For **Outcome uncertain**, keep the reservation, database, worker volumes and simulator evidence. If both copies are inconsistent, an effect is ambiguous or the saved state cannot be restored, review the last event and command receipts before using **Admin → Review worker loss**. Settlement closes the run as **ERROR**.

Compose restarts crashed services. The Listener supervises satellite Contexts. A worker with a stale Context heartbeat requests a pause after four seconds. A synchronous command already awaiting a response stays blocked. A cold restore requires a new worker boot on the reserved slot, verified by the host observer. The Context renews the signed assignment and preserves the source, simulator, child revisions and command and telemetry dictionary. The Executor starts paused. Recovery never launches the procedure from the beginning.

Each slot keeps a second copy on its own `/recovery` volume during a pause, an untimed prompt or a protected telemetry wait. It contains the native checkpoint, matching ASRUN history, driver database and recovery metadata. The worker verifies file hashes before repairing the primary. Advancing invalidates the copy first. Both volumes are local to the same Docker host. Keep them with the original portal database and runtime.

A checkpoint records a **source-line boundary**. An interrupted read, delay or other local expression may run again. When a single simulator command on that line is confirmed, the worker can consume its original result once. Its ID, execution, checkpoint and request must match the Context journal. If the server lost the result before committing it, it can check the five simulator receipt stages for that operation and simulator epoch. A command failure or recovered reply that requires acknowledgment stays blocked until the controller chooses **Acknowledge**, then **Resume**.

A missing effect record, multiple effects on one line, an in-flight prompt answer, a shared-data write or an unresolved command can prevent safe continuation. The native checkpoint codec cannot restore live file handles, sockets, subprocesses, threads, generator frames or concurrent nonblocking children. Procedures with generator expressions can run with line checkpointing disabled. A completed simulator RPC error retains the original exception cause and details, with a fresh local lock. Destruction of all valid storage copies cannot be repaired by this mechanism. Keep the same runtime and never import checkpoint files from another source.

To reproduce the crash probes, use the dedicated two-worker project below with port 19491 free. The harness stops processes and intentionally damages test checkpoints and command metadata. Wait for both workers to be ready. Stop only this test project when finished.

```powershell
python scripts/portal_compose.py --project spell-redesign-check-continuation --port 19491 --slots 2 up
python scripts/qualify_portal_recovery.py
python scripts/qualify_portal_compose_storage.py --output .qualification/compose-storage
python scripts/portal_compose.py --project spell-redesign-check-continuation --port 19491 --slots 2 stop
```

## Storage, backup and rollback

The simulator initializes a schema on first start. It adds portal tables to a separate SQLite calendar, using WAL and full synchronous commits. The `data` volume contains `portal.sqlite` and `procedures.git`. The six simulator volumes, directional worker spools and each slot’s `slotN-recovery` volume belong to the same Compose project. No migration from the certificate candidate is performed.

For a consistent backup, stop admitting work, drain active jobs, record any remaining reservations and stop the stack. Record image IDs, source hashes, project name, port and slot count. Archive the complete set of stopped project volumes with your approved Docker volume backup tooling, including the SQLite WAL and Git objects. Protect backups like account and source data. Restore the complete set into an isolated project with no live routes. Verify users, SHA references, calendar state, DSS counters, terminal reports and ownership before allowing access. Never run two schedulers over the same state. Roll back using the matching code and volume set. Independent-host restore and rollback still need qualification.

## Reproduce the checks

Use a fresh test project for each qualification campaign. The API harness requires a project whose name starts with `spell-redesign-check` or `spell-redesign-qa` and verifies the mapped port. The load tests can stop simulators, restart the listener and terminate a worker. Keep `CTRL-07` last. Record a unique output path. The release ledger lists the exact subsets and earlier failures. The browser harness requires Node, the Playwright package and both installed browsers. The original certificate harness remains available without `--redesign`.

```powershell
$env:PYTHONPATH = 'C:\projects\openbexi_spell_plugin\server\src;C:\projects\openbexi_spell_plugin\src;C:\projects\openbexi_ide\src'
.\.venv\Scripts\python.exe -m pytest -q tests/test_portal_missions.py tests/test_portal_redesign.py tests/test_timeline_resolver.py tests/test_spell_language_244.py tests/test_executor_session.py tests/test_language_evidence.py
.\.venv\Scripts\python.exe scripts/portal_compose.py --project spell-redesign-qa --port 19446 --slots 3 up
.\.venv\Scripts\python.exe scripts/qualify_spell_portal.py --redesign --output .qualification/browser-proof
.\.venv\Scripts\python.exe scripts/portal_compose.py --project spell-redesign-check9 --port 19454 up
.\.venv\Scripts\python.exe scripts/qualify_spell_portal_load.py --redesign --project spell-redesign-check9 --port 19454 --output .qualification/service-proof --cases RUN-02 RUN-03 RUN-04 CTRL-06 CTRL-07
.\.venv\Scripts\python.exe -m pip wheel --no-index --no-build-isolation --no-deps --wheel-dir .qualification/wheels .
```

To exercise Admin in Chrome and Edge, use the isolated project below. This check creates a temporary account and role, verifies assignment, permission changes, session revocation and deletion, and changes the test timeline style. Playwright supplies sample AI replies, so the check needs no API token.

```powershell
.\.venv\Scripts\python.exe scripts/portal_compose.py --project spell-redesign-qa-admin --port 19472 --slots 3 up
node scripts/qualify_admin_ui.cjs .qualification/admin-ui/browser
node scripts/qualify_panel_preferences.cjs
node scripts/qualify_user_preferences.cjs
.\.venv\Scripts\python.exe scripts/portal_compose.py --project spell-redesign-qa-admin --port 19472 --slots 3 stop
```

If you change a bundled procedure, run `.\.venv\Scripts\python.exe scripts/package_spell_offline.py --refresh-catalog` before building the wheel. This regenerates `web/catalog.js` from the distribution sources in `exercises.INITIAL`. It never reads a live registry. Packaging checks that the catalog is current and that the wheel matches the source tree.

The browser parser and its MIT notices ship in `web/spell-parser.js`. Ordinary builds and offline use need no npm installation. To update the parser or its public names, use the paired GENERIC checkout and a running simulator worker. The build script reads function names from the installed SPELL source and combines the GENERIC catalog with the extra channels listed in `telemetry_checkout`. Run these commands before building the wheel.

```powershell
npm.cmd install --prefix .qualification/dev-checks --ignore-scripts --no-fund --no-audit @lezer/python@1.1.18 @lezer/common@1.5.7 @lezer/highlight@1.2.5 @lezer/lr@1.4.13 esbuild@0.25.12
.\.venv\Scripts\python.exe scripts/build_spell_parser.py .qualification/dev-checks
```

Build the portable ZIP from the wheel with the following command.

```powershell
.\.venv\Scripts\python.exe scripts/package_spell_offline.py .qualification/wheels/openbexi_ide-1.2.2-py3-none-any.whl
```

To test Development in Chrome and Edge with Playwright, extract the ZIP to `.qualification/dev-checks/offline` and run `node scripts/qualify_spell_development.cjs .qualification/dev-checks 19486` with an isolated simulator on port 19486. The test checks all examples, missing checker scripts, inline errors, direct corrections, undo, scrolling, stale replies, DSS availability and local drafts. It does not save a Git revision or book a run.

To test timeline navigation without a server, run `node scripts/qualify_timeline_navigation.cjs .qualification/timeline-navigation` with Playwright, Chrome and Edge installed. Append the directory containing the extracted `index.html` to check the portable build. The script checks mouse, touch and keyboard navigation, spring motion, reduced motion, range locking, filters and responsive layouts.

To test the booking editor in Chrome and Edge, start the isolated simulator below. Wait for the satellite contexts and workers to be ready. The test compares the displayed code with the selected revision, cancels a preview during a delayed response and checks that a saved booking survives cancellation. It also reschedules `lrm_logic`, checks stale edits and runs both automatic and manual starts on the DSS test timeline.

```powershell
.\.venv\Scripts\python.exe scripts/portal_compose.py --project spell-redesign-check-booking --port 19484 --slots 3 up
node scripts/qualify_booking_editor.cjs
.\.venv\Scripts\python.exe scripts/portal_compose.py --project spell-redesign-check-booking --port 19484 --slots 3 stop
```

To check live updates, use the dedicated simulator below. Wait for its satellite contexts and workers to be ready. The browser test uses two signed-in sessions, creates and cancels future bookings, runs the manual `status_check` procedure and temporarily interrupts the timeline connection. It also checks that a delayed response cannot hide a newer change.

```powershell
.\.venv\Scripts\python.exe scripts/portal_compose.py --project spell-redesign-qa-realtime --port 19470 --slots 3 up
node scripts/qualify_timeline_live.cjs .qualification/realtime
.\.venv\Scripts\python.exe scripts/portal_compose.py --project spell-redesign-qa-realtime --port 19470 --slots 3 stop
```

The service harness returns a nonzero exit code for incomplete cases. Read `results.json` and the per-operation `events.jsonl`. Inspect all browser verdicts in `browser.json` even if Node exits successfully. RUN-01 requires the additional browser presence campaign. RUN-05 requires the dedicated reply-loss profile. RUN-06, CTRL-03 and DSS-02 need both service and browser evidence. The [campaign notes](evidence/spell-maneuvers-20261212/README.md) give the commands and test order. Keep original limits when reproducing the independent Linux and sanitizer gates.
