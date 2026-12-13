# Redesign the SPELL portal and qualify OpenBEXI SPELL v0.8

Build a browser workspace where an operator can plan procedures for every satellite they are authorized to see, follow a run from booking to completion, and reopen its ASRUN from the same timeline. Give developers a separate place to test procedures against DSS. Deliver the redesign and complete the outstanding v0.8 release checks. Report the browser workflow and the full release separately.

Use the sibling checkouts `openbexi_ide` and `openbexi_spell_plugin`. Paths labeled **IDE** or **SPELL** below start at those repository roots. Start with the [operator guide](../docs/SPELL_BROWSER_PORTAL.md), [previous scheduling requirements](prompt-spell-browser-portal-scheduling-qualification.md) and [proposed architecture](../docs/diagrams/release-package/v08_server.png).

This brief supersedes the earlier requirements for a fixed monitor limit, an online controller at dispatch and automatic pause on controller disconnect. Update the active server contracts, acceptance tests and release ledger together. Retain the earlier results with the versions and rules they tested.

**Implementation order**

1. Confirm the architecture, repair the server and driver path, and implement the Executor lifecycle.
2. Deliver the standalone portal, authentication, shared CSS and disconnected experience.
3. Build the combined timeline, resolver, procedure selection and history.
4. Connect the Executor and Monitor pages, control transfer, alerts and ASRUN replay.
5. Add development, independent review and isolated testing.
6. Finish the live DSS console and Admin workflows.
7. Run the complete qualification matrix on the final artifacts. Automate each workflow as you build it so regressions surface early.

## 1. Establish what remains for full v0.8 qualification

The December 12, 2026 evidence covers SPELL 0.8.0 at `07fa0bdc` and IDE 1.2.2 at `8180b2a2`. The local two-satellite browser workflow passed. The full release remained **HOLD** with four failed groups, five blocked and two untested in full. These are starting observations. Verify the current source, releases and evidence before running new work.

Use `docs/v0.8/` in SPELL. Read `CURRENT_STATUS.md`, `ACCEPTANCE_PLAN.md`, `QUALIFICATION_ENVIRONMENTS.json`, `RELEASE_GATES.json` and `evidence/browser-portal-20261212/README.md`. Record the candidate commits, dependency locks, installed wheels, image digests, browser builds and test hosts. Map each requirement to a test, its expected result and a saved receipt. Carry forward a result only when its subject and scope still match.

| Release group | December result | Work required to close it |
| --- | --- | --- |
| Services | NOT RUN | Exercise the full Listener and Context lifecycle. Partition the Listener, recover stale registrations, restart Contexts and race source aliases and revisions. Prove that each request reaches the intended satellite and immutable revision. |
| Native family | FAIL | Restore native child and installed IDE readiness. The December attempts stopped before a valid five-minute measurement. Reproduce the earlier excessive growth, fix the cause and run the original handoff and installed IDE workloads under ASan/UBSan. Pass both 45-second and 300-second checks before the two 3,600-second runs. Retain the 64 MiB growth limit, 1,792 MiB resident peak, 2 GiB cgroup, zero swap, zero OOM events and complete process samples. |
| Legacy compatibility | FAIL | Reproduce and correct the native limits, ranging, memory and scheduled-command failures. Test all 763 requirement IDs against the original positive, boundary, failure and recovery expectations on the final pair. Restore missing fixtures and collect independent native observations. Keep the 241 portable checks and telemetry-conditioned starts visible in the report. |
| Driver faults | FAIL | Reproduce the concurrent command bursts with live heartbeats. Meet the original 2 s and 3 s request deadlines and 1.5 s heartbeat requirement. Test blocked writes, backpressure, lost replies, handoff during a command and uncertain outcomes. Correlate each command to its actual effect and prevent duplicate delivery. |
| IDE and browser | BLOCKED | Run the redesigned journeys in actual Edge and Chrome with separate identities. Qualify installed desktop Run/Debug, prompt handling, reconnect and project-level IntelliJ IDEA and PyCharm integration. Account for every skipped Windows test and rerun required cases. |
| Docker Compose | NOT RUN | Start from clean installation and retained state. Exercise gateway, Listener, worker, host witness and DSS loss, denied network egress, durable restore, worker exhaustion and recovery. Reconcile native command effects and final ASRUNs after interruption. |
| Kubernetes | BLOCKED | Use a representative multi-host Linux cluster with enforced NetworkPolicy. Pin the cluster, networking, storage and images. Demonstrate admission, isolation, worker and node loss, drain, upgrade and rollback under load. |
| Recovery | BLOCKED | Restore state and authority on independent hosts. Reconcile bookings, controller ownership, pending commands and audit history. Prove a stale owner cannot act and recovery cannot start a second execution. |
| Security | BLOCKED | Obtain an independent review of the delivered system. Include standalone pages, authentication, role enforcement, controller handoff, DSS isolation, secret storage and dependencies. Record fixes, retests and the release owner's decision on each outstanding advisory. |
| CI | FAIL | Start from `evidence/browser-portal-20261212/regressions.json`. Fix all six failures and the setup error. The Linux run took about 1,064 seconds. Pass the complete foundation within 600 seconds and every mandatory hosted job for the exact pair. |
| Packaging | BLOCKED | Verify clean builds, wheel contents, licenses, provenance, checksums, offline assets, installation, upgrade and rollback on supported platforms. Verify distributed downloads against the approved artifacts. Keep publication and production deployment within their existing authorizations. |

Reproduce failures on an isolated test deployment so endurance and fault tests cannot take down an operator's active environment. Use the original workloads, concurrency, sanitizer settings and deadlines. Record missing infrastructure or review as **BLOCKED**, identify who or what can unblock it, and continue the independent checks.

### Architecture and deployment

Document the deployed architecture alongside the target. Trace browser → gateway → shared Listener → independent satellite Context → native Executor → driver → destination. Identify the shared calendar, separate simulators, worker capacity and host witness. Show how each Context enforces ownership and isolation. The December portal bound procedures to `context-audit` and used a separate DSS console connection.

- Run one shared Listener and one independent Context per satellite. Keep execution state, ownership, driver bindings, blackboard, subscriptions and audit within the responsible Context. Give each run an isolated native CPython 3.13 Executor. No separate management service is required.
- Replace the finite lifetime pool with dynamically provisioned workers. Replenish slots automatically after exit, quarantine incomplete teardown and report capacity, queue depth and unavailable workers. Do not reuse a previous run's credentials, state or control rights. Preserve admission limits when scaling.
- The server owns scheduling, clock and dispatch. Use persistent database storage for users, roles, satellites, DSS bindings, approved revisions, bookings, session history, execution records, alerts and audit. Commit shared resource allocations atomically across Contexts. Reconcile pending launches and outcomes after restart. Document migrations, backup, restore and rollback.
- Use Docker Compose for local operation and a multi-host Kubernetes environment for production qualification. Prove the same authority, simulator isolation and recovery behavior in both.

**Mandatory architecture compliance matrix.** Compare every component and connection in the README diagram with the delivered system. Include browser roles, Git, routing, Contexts, Executors, compatibility API, driver, GCS and DSS. Document additional components such as the host witness. For each row give the intended behavior, actual process and code location, transport, trust boundary, deployment configuration, test ID, evidence, verdict, deviation and resolution. Record deliberate differences, including the configurable monitor count. Flag anything unverified. Update the diagram to show actual behavior alongside the original target.

**v0.8 and v1.0 boundary.** For v0.8, qualify the complete procedure-to-DSS path, including command receipt, telemetry, failures and recovery. Bring the adapter interface as close as possible to real ground control system (GCS) integration. Exercise configuration, command and telemetry mapping, acknowledgments, timeouts and reconnects with a test adapter. Document outstanding vendor-specific gaps. Keep real satellite connections disabled during these tests. Require separate qualification of each real GCS adapter in **v1.0** before enabling it for operations.

## 2. Make every page independently accessible

Treat these as proposed canonical URLs. Keep bookmarks stable and give each page a distinct document title. Each portal button opens its own URL in a new tab or window. A direct visit, reload or shared bookmark must work without first opening the portal. Preserve the originating timeline's time range, filters, selection and scroll position.

| Page | URL | What a direct visit displays |
| --- | --- | --- |
| SPELL portal | `/workspace/` | Connection status, sign-in and navigation |
| Timeline | `/workspace/timeline/` | One operational timeline across authorized satellites |
| SPELL Development | `/workspace/development/` | Procedure tree, editor and test tools |
| DSS | `/workspace/dss/` | Simulator selection, telemetry and command history |
| Admin | `/workspace/admin/` | Satellites, users, credentials, monitor limits, DSS configurations and sharing approvals |
| SPELL Executor | `/workspace/executor/<session-id>/` | Controller waiting room or attached execution |
| SPELL Monitor | `/workspace/monitor/<session-id>/` | Read-only waiting room or attached execution |
| Test timeline | `/workspace/test-timeline/<test-id>/` | Isolated schedule for a specific draft revision and DSS |

**Render first, connect second.** Package HTML, CSS, fonts, icons, charts, editor and resolver assets locally. Serve page shells independently of the authenticated SPELL gateway. Supply a standalone local build that opens on a clean machine with the SPELL backend down, no previous cache and no CDN. The current gateway can reject a missing client certificate before any HTML reaches the browser. Move that dependency off the public page load. Keep the authenticated boundary on protected APIs and event streams.

Every page must display its layout and a useful disconnected or signed-out state. Show **Connecting**, **Connected**, **Reconnecting** or **Disconnected**, last successful contact and a clear reason for unavailable actions. Distinguish the server connection from the signed-in identity.

Support a fully offline workspace with locally saved drafts and clearly labeled **DEMO** data. Allow browsing sample sessions and editing drafts. Disable all live actions, including dispatch, control, approval, DSS commands and administrative changes. Keep demo data separate from real records. On reconnect, refresh authorized state and require explicit review before submitting a draft. Never replay commands or upload demo data automatically. An offline browser has no effect on work already scheduled or running on the server.

## 3. Design the landing page and permissions

Center **SPELL portal** at the top in a bold, large typeface. Put the server connection indicator at the upper left, with a text label and an icon. Center the labeled **Login** and masked **Password** fields and **Sign in** above the three primary buttons. Replace the form with the signed-in identity, roles and **Sign out** after authentication.

```text
● Connected                     SPELL portal

                  Login                 Password
                  [                   ] [                   ] [ Sign in ]

         [     Timeline     ]  [ SPELL Development ]  [       DSS       ]

                                  [   Admin   ]
```

Keep the three large buttons equal in visual weight and in the order shown. Center **Admin** on its own row below. Explain unavailable permissions beside disabled controls. Preserve the reading and tab order on narrow displays.

Provision `openbexi` as a full administrator across **all satellites in every environment**. Grant all application capabilities, including development, review, approval, scheduling, execution, monitoring, DSS operation, audit and administration. Every identity follows the same single-controller, explicit handoff and independent review rules.

| Environment | Administrator credentials |
| --- | --- |
| Local simulation | Provide `openbexi` / `openbexi` as the initial login. Allow changes through **Admin → Users**. |
| Production | Keep the full administrator role. Require unique credentials before first access and reject the simulator password. Support credential rotation in **Admin → Users**. |

Store password hashes on the server. Keep credentials out of browser bundles, URLs, logs and screenshots. Verify a clean browser can sign in without manually installing a client certificate. Preserve authenticated service-to-service connections.

Enforce roles, satellite access and session ownership on the server for every route, request and event subscription. Test restricted users alongside the administrator. Signing out or losing a role must revoke protected access in other tabs. A direct URL grants no authority.

Offer **Light** and **Dark** themes on every page, remember each user's choice and use shared CSS variables for type, spacing, surfaces, focus and state colors. Aim for a calm operations console with dark text, restrained accents, clear field borders, readable UTC numbers and visible keyboard focus. Meet WCAG AA contrast, pair color with words or symbols, and test keyboard use, zoom, small windows, loading, empty, error and reconnect states on every page.

Keep a global UTC clock visible with server synchronization status and the age of the last successful sync. Show **Local clock · unsynchronized** when disconnected. Identify **SIMULATION**, **OPERATIONAL** or **OFFLINE DEMO** in text and color on every page, including popups, confirmation dialogs and separate tabs. Distinguish a simulated clock from real UTC. Always show the selected satellite and target before an action.

## 4. Put the operational timeline at the center

Use the [legacy timeline](references/legacy-timeline.png) as the visual reference. Reuse the packaged [resolver](../src/openbexi_timeline_resolver/) and its [original timeline](../src/openbexi_timeline_resolver/upstream/timeline_conflict_resolver.html). Retain a pale blue time canvas, alternating satellite bands, fixed satellite labels on the left, stacked sessions, fine hourly grid lines, bold UTC labels along the bottom, a red vertical **Now** line and thin tolerance lines with arrowheads. Keep short sessions independently selectable. Label each session with its procedure, activity and state. Distinguish selected, running, waiting, paused, completed, failed, cancelled and conflicting sessions without relying on color alone.

Show history, live work and future bookings together. Support pan, zoom, date range, **Now**, fit, search and filters for satellite, procedure, activity, state and owner. Let users name, save, reopen and delete timeline views that preserve filters, zoom and time range. Reapply current permissions when loading a saved view. Keep labels and time scale visible while scrolling. Provide a keyboard-accessible list with the same actions. Scope hidden satellites and their data by permission. A shared resource conflict may reveal the resource and occupied interval without exposing the other satellite's private details.

### Right panel design

Combine the [legacy session controls](references/legacy-session-panel.png) and the [current SPELL scheduling form](references/spell-schedule-form.png) in one resizable inspector. The example shows SAT-A waiting for a controller to resume a manual procedure while the operator previews a ten-minute shift for an automatic SAT-B booking.

![Timeline with a Resume required warning on a manual SAT-A session and a SAT-B scheduling panel showing automatic execution and a shared antenna conflict](references/timeline-inspector.png)

| Position | Controls and behavior |
| --- | --- |
| Pinned top | A large, full-width **Select procedures** button. Show the satellite, procedure, revision, execution mode, state and a labeled close control. For a live run show the controller or **Unattended**, connection status, monitor occupancy and limit, pending action and execution ID. |
| Schedule | Choose the booking time using **Immediate**, **Absolute UTC** or **Relative delay**. Show the relevant date and time or delay in minutes. Pair duration with derived end time. Show the approved procedure's **Automatic** or **Manual** execution mode separately. Keep requested, proposed, committed, dispatch and first execution times distinct. |
| Flexibility | Pair tolerance and priority, where 1 is highest. Provide earliest start, latest start, latest end, **Adjust within the time window**, and **Resolve conflicts automatically**. Use precise numeric inputs alongside sliders where useful. |
| Resources | Show activity (CMD, RNG or INFO), DNM service, unary resource, exclusive-use flag and predecessor. Validate against the selected satellite. |
| Conflict and preview | Explain the blocking interval and resource in plain language. Show requested and proposed times together, the shift and affected bookings. **Use next available time** updates the draft. If no legal slot exists, keep the request visible and block confirmation. |
| Expandable details | Show history, dependencies, a readable before/after diff and optional JSON. In simulation, include CMD/RNG/INFO counts, scenario picker and **Generate sessions**. Imports and generated sessions begin as drafts. |
| Pinned bottom | Keep **Preview** and **Confirm booking** in reach. Support **Start now** for immediate admission and **Save changes** or **Cancel booking** for an eligible future booking. Running and historical details are read-only here. |

Use two field columns on desktop and one when space is tight. Scroll the body independently of the pinned actions. Collapse optional sections first. On narrow screens open one drawer at a time, restore focus on close and keep the chart selection visible when returning.

**Left panel.** **Select procedures** opens a searchable tree with folders for **BUS**, **Payload**, **Test** and additional project-defined directories. Filter by satellite, approved revision and user access. Show procedure name, short purpose, revision, execution mode and allowed target. Selection fills the right panel and highlights a draft in the proper lane. Keep the draft while switching panels. Selecting a past run replaces the tree with its ASRUN.

**Booking rules.** Use one server-side resolver for immediate starts, future bookings, form edits, dragging, imports and dispatch. Preserve half-open intervals `[start, end)`, earlier accepted bookings at equal priority, predecessor completion, cross-satellite service conflicts and per-resource exclusivity. Compare assigned IDs, including partially overlapping lists. Drafts reserve nothing. Move only eligible future work within its bounds and retain duration. Keep running or paused work fixed and account for overruns. Automatic resolution off still detects conflicts. Require an explicit confirmation of changes. Reject stale schedule revisions and refresh the preview.

For example, SAT-A holds Antenna-1 from 17:00 to 17:10 UTC. SAT-B requests 17:00 for ten minutes at lower priority. Ten minutes of tolerance permits 17:10–17:20. Zero tolerance leaves the request in **Conflict**. Never move it silently.

### Scheduling, execution and controller presence

The schedule determines **when** to dispatch. The approved procedure revision determines **how** to begin. Store `execution_mode` on the revision, default to `automatic`, and pin it with the booking. Display it in selection, review, timeline details, the waiting page and ASRUN. A schedule edit cannot override an approved mode.

At the resolved UTC time, dispatch every valid booking exactly once through the owning Context, even with no connected controller and every browser closed. Recheck the approved revision, start authorization, cancellation, resource availability and uniqueness. A missing browser alone can never make a valid booking late, missed or cancelled. Record the booking, dispatch, native execution ID, first instruction and completion times separately.

| Event | Required server behavior | Timeline and operator action |
| --- | --- | --- |
| `automatic` (default) | Start at the resolved time and run unattended until completion or an event requires human input. | Show **Running** and the controller or **Unattended**. Joining the run does not start it again. |
| `manual` | Launch the Executor at the resolved time **paused before the first procedure instruction or command**. Keep that execution and its resource reservation while paused. | Attach **⚠ Resume required** to the session. An authorized controller selects it, takes control and chooses **Resume**. No second launch. |
| Controller disconnects | Invalidate the lost connection's command authority. Continue the existing run, including a previously resumed manual run. Preserve any pause already in effect. | Show the disconnected state and enable an authorized reconnect. A disconnect alone never transfers ownership or pauses a running procedure. |
| A prompt needs input | Pause at the prompt, persist its ID and wait for the controller's response. | Attach **⚠ Answer required**. Open the pending prompt in CTRL. A monitor can read it. Only the controller can answer. |
| A command fails or another blocking event occurs | Stop further procedure progress at the event. Persist the failure and any known or uncertain effect. Reconcile uncertain outcomes before any retry. | Attach **⚠ Acknowledge required** or **⚠ Resume required**. Explain the cause and offer only valid actions. Acknowledging an alert must never resend a command or implicitly resume a paused run. |
| Server or browser restarts | Restore the run, ownership record, pending event and alert from durable state. Reconcile an ambiguous start before any retry. | Recover the same session with its outstanding action. Preserve **Cancelled**, **Revoked**, **Missed** or **Uncertain** when those are the actual outcomes. |

**Warnings stay attached to the session.** Anchor a high-contrast warning icon and text to its bar and list row. Keep the association through pan, zoom, filtering, reload and reconnect. Add a keyboard-accessible **Needs attention** filter and a count that reveals authorized sessions outside the current view. Selecting the warning focuses the session and presents the relevant action through the normal permission dialog. A monitor sees the reason without controls. Clear or replace the warning only after the server confirms the corresponding state change. Opening a tab, dismissing a notification or acknowledging an unrelated event never clears it.

Give operators a notification center for approaching starts, conflicts, control requests, manual starts, prompts and failures. Link each notice to the specific satellite, session and event. Deduplicate by event ID, restore missed notices after reconnect and distinguish read status from operational acknowledgment.

### What happens when the user selects a session

1. **Upcoming or live.** Open the inspector and a dialog naming the satellite, procedure, start, owner and available seats. Ask **How do you want to follow this session?** Offer **Monitor (read only)**, **Control** and **Cancel**. Explain unavailable options. Cancel keeps the details open. Selecting a session alone never starts or resumes it.
2. **Future booking.** Either page can open early. Show the resolved UTC time, execution mode, countdown, schedule changes and controller status. A waiting page consumes no live monitor seat. At dispatch, attach to the existing execution after checking admission. Display the actual state, including a manual pause.
3. **Control.** Allow one active controlling connection per execution. An eligible controller can claim an unowned session atomically. A controller can manage several distinct executions at once, on one or multiple satellites. Keep bindings, prompts, actions and alerts scoped to the execution ID. Prevent duplicate execution of one logical procedure in a Context.
4. **Handoff.** If another controller owns the run, show their identity and offer **Request control**, **Monitor** and **Cancel**. Ask the owner, for example, **Release control of this execution to Bob?** Offer **Release control** and **Keep control**. On acceptance verify the native pause, transfer authority atomically and invalidate the old binding. Require the successor to reconnect and explicitly resume when allowed. Preserve outstanding prompts and failures. Rejection, expiry and disconnect never imply consent. Offer monitoring when permitted. A returning owner must reauthenticate and rebind. Document a separate audited recovery path for a permanently unavailable owner.
5. **Monitor.** Open a separate read-only URL. Default to **two distinct monitors per execution**. Admin can change the limit. Count authenticated identities across tabs, devices, HTTPS and WebSockets. Show current occupancy and configured capacity, for example **Monitoring full (2 of 2)**. Close a seat on explicit departure, lease expiry or terminal cleanup. An eligible monitor may request control.
6. **Live run.** Show CTRL or MON, source line, child procedure, progress, prompts, events and results. Only CTRL can issue authorized Run, Resume, Pause, Step, Abort, Close, Acknowledge and prompt actions. Keep both views attached through completion.
7. **History and replay.** Selecting a completed, failed or aborted run opens the ASRUN on the left. Show pinned revision, UTC times, schedule and execution IDs, controller history, commands, responses, alerts and final result. Offer read-only **Replay** with play, pause, speed, seek and step by event. Reconstruct the recorded sequence, including pauses and ownership changes, without executing code or transmitting commands. Mark gaps in the record. **Close**, Escape or selecting the same session again dismisses the panel. Another selection replaces the report. For work that never ran, show booking history and the reason.

## 5. Give developers a separate DSS test workflow

Enable **SPELL Development** for developers, satellite engineers and authorized administrators. Provide a main editor with syntax highlighting, validation, source navigation, save, Git history and side-by-side revision comparison. The left panel holds folders, target satellite, simulator, scenario, **Execution mode** (Automatic by default or Manual), revision, validation results and **Test**. Keep unapproved drafts out of the operational catalog.

**Test** snapshots the exact draft and opens its separate **SIMULATION · DSS ONLY** timeline. Show the bound DSS, test fixtures, clock mode and expected results in the left panel. Reuse booking, execution, monitoring and ASRUN views with distinct test IDs, storage and resource assignments. Enforce simulator routing on the server, including direct API calls and retries. A missing simulator blocks execution. Never fall back to a real satellite or production adapter. Return diagnostics, command history, expected versus actual results and test ASRUN to the editor.

**Separate simulators by default.** Development and operations use independent DSS instances. Allow an administrator to approve an explicit exception for a named DSS and the specified environments. Record the approver, reason, scope and revocation. Show **SHARED DSS** on both timelines, the editor, execution pages and console. Coordinate resource use and simulator changes across both environments. An exception grants no production access. Revocation must prevent further shared launches and preserve running work and history.

**Independent approval.** An author submits the exact source revision, execution mode, target, change summary and test evidence. A different authorized engineer reviews the diff and approves or rejects it with a recorded decision. No author, including an administrator, can approve their own work. Enforce this on the server. A change to source, mode or target invalidates the pending approval. Only an approved revision may enter the operational catalog. Rollback selects a prior revision through the same independent review process. Preserve pinned bookings, active executions and their original ASRUNs.

## 6. Build a live DSS console

Open DSS directly, including when no procedure is running. Use the [NASA Open MCT real-time display](https://nasa.github.io/openmct/static/files/Open_MCT_Users_Guide.pdf#page=24) as a reference for a moving UTC window, plots and telemetry tables. Use [Yamcs command history](https://docs.yamcs.org/yamcs-studio/display-runner/command-history/) as a reference for command origin, sequence and acknowledgment detail. Adapt the layout to the actual GENERIC simulator data.

- **Header** — Satellite, simulator, scenario, connection, simulator clock, UTC, clock mode, epoch, revision and age of the latest sample. Offer Pause, Step and supported Resume actions only to authorized users.
- **Main display** — Organize available telemetry by subsystem. Pair a searchable parameter table with trends for selected values. Include units, time, quality, configured limits and alarm state. Mark stale or unavailable channels explicitly.
- **Live command log** — Dedicate a visible scrollable area to commands issued by SPELL procedures. Show time, satellite, procedure, execution ID, sequence, command, permitted arguments, acknowledgment, result and latency. Link a row to its originating run. Preserve pending, rejected, uncertain and failed results. Distinguish issued commands from confirmed simulator effects.
- **Updates** — Stream telemetry, alarms and command updates automatically, with bounded polling where needed. Provide **no Refresh button**. Detect gaps, reconnect and resynchronize without duplicate rows or repeated commands. Preserve the user's scroll position when inspecting history. Verify that switching satellites clears the old subscription and cannot mix data.

## 7. Provide standalone administration

Open **Admin** at its own URL. Provide searchable lists, detail forms and create, read, update and delete actions for all three record types. Apply permissions on the server and validate changes before saving.

| Record | Manage |
| --- | --- |
| Satellites | Stable ID, display name, Context, approved procedure folders and revisions, resources, DSS binding, health and enabled state |
| Users | Identity, credential rotation, roles, satellite scope, development, independent review, scheduling, control, monitoring, DSS and administration permissions, account status and session revocation |
| DSS instances | ID, label, approved endpoint, protocol, satellite mapping, environment, sharing exception, scenario, clock capabilities, connection test, health and enabled state |

**Monitor limit.** Expose the maximum read-only monitors per execution in Admin. Default to two, persist changes, display the effective limit and enforce it atomically across all access paths. Specify and test how a decrease affects existing admissions. Never grant a new seat when occupancy meets or exceeds the limit. The one-controller rule is independent of this setting.

**Live satellite changes.** Add a satellite, provision its independent Context and workers, validate its DSS and permissions and register the healthy route with the Listener without restarting SPELL. Update authorized timelines automatically. Roll back partial provisioning on failure. Retire a satellite by stopping new bookings, resolving pending work, draining active runs and unregistering the Context. Preserve history and keep other satellites running.

Show dependencies before deletion, require confirmation and protect active runs, bookings, historical references and the last administrator. Support deactivation where records must be retained. Reject stale edits. Provide a searchable audit trail for every configuration, credential, role, approval, exception and permission change. Include actor, UTC time, target, reason, outcome and redacted before/after values. Verify changes across open tabs.

## 8. Run the deep qualification tests

Implement these as repeatable tests. Run unit checks on the scheduler, permissions and state transitions, integration tests across the real Listener, Context, database, native workers and DSS, then end-to-end tests on installed images in **Microsoft Edge and Google Chrome**. Use isolated operator profiles, at least two satellites, separate development and operations simulators, two engineers, an administrator and enough distinct users to exceed the highest monitor limit under test. Extend the existing IDE browser and load harnesses in `scripts/qualify_spell_portal.py` and `scripts/qualify_spell_portal_load.py`.

For every case record the setup, exact trigger, expected state, actual state and cleanup. Correlate booking ID, execution ID, procedure revision, actor, event or command ID and UTC timestamps across the browser, server, native Executor, DSS and ASRUN as applicable. Check durable records after restart. Use controlled time for boundary cases and real elapsed time for final dispatch, deadline and endurance evidence. Repeat races in both orderings and simultaneously. Save seeds, iteration counts and the first failure. A screenshot alone cannot prove a native start, a pause or a simulator effect.

### Portal, permissions and usability

| ID | Exercise | Pass condition |
| --- | --- | --- |
| UI-01 | Open every route directly from the standalone build with a clean profile, no network, no server and no prior cache. Reload each URL. | All page layouts, local assets, sample data and navigation work. Live actions remain disabled. No login certificate error blocks page rendering. |
| UI-02 | Edit and reopen an offline draft. Restore connectivity with a changed server revision and a different user. | No command or draft is silently submitted. Local and demonstration records stay separate. Review and conflict handling precede any import. |
| UI-03 | Sign in as `openbexi` locally, rotate the password, test the previous password, then repeat with production settings. | The local initial login works. Production rejects the default password and accepts its unique credential. Full admin access remains available. No credentials appear in client assets, logs or URLs. |
| UI-04 | Open protected deep links as a restricted user. Revoke a role while two tabs are open and sign out. | Layouts remain accessible. Protected data, streams and mutations follow current permissions in every tab. |
| UI-05 | Compare both themes in both browsers at desktop and narrow widths and 200% zoom. Navigate using keyboard only. | Check contrast, focus, labels, dialog focus return, bar selection, both drawers, conflict text and fixed actions. No control is hidden by overflow. |
| UI-06 | Change the workstation time zone, introduce local clock drift and interrupt clock synchronization. Save a view, then remove access to one satellite. | The server dispatch instant is unchanged. UTC, clock quality and environment remain clear. Reopening the saved view excludes revoked data. |
| UI-07 | Open each portal button, select a procedure in each folder, preview a booking and open a future session in both CTRL and MON. Return to the original tab. | Each page has a distinct reloadable URL. The selected revision, schedule preview, filters and scroll position survive navigation. Early visits consume no monitor seat and issue no start. |

### Scheduling and native execution

| ID | Exercise | Pass condition |
| --- | --- | --- |
| RUN-01 | Combine Immediate, Absolute UTC and Relative delay with Automatic and Manual. For each, test a bound controller, an open monitor with no controller, and all browsers closed at dispatch. For immediate admission, disconnect after server acceptance and before worker dispatch. Include a procedure with no mode set. | For all 18 combinations, each valid booking dispatches once, never early. For fixed times allow at most one second of scheduler polling latency. Measure native startup separately. Missing mode means Automatic. Manual creates one paused execution. |
| RUN-02 | Put an observable DSS command first in a manual test procedure. Wait past the start, close all tabs, reconnect and race two Resume attempts. | Before Resume there are zero executed procedure instructions and zero DSS effects. The warning persists. Only one authorized Resume succeeds and the first command takes effect once. |
| RUN-03 | Run a procedure unattended to completion. Disconnect during another automatic run and during a resumed manual run. | No spurious pause, abort, restart or ownership transfer. The same native execution continues and its ASRUN accounts for every step. |
| RUN-04 | Disconnect immediately before, during and after a prompt. Reconnect from a new tab, replay the event stream and submit duplicate responses. | The procedure waits at the prompt. One warning references its event ID. Only one valid answer advances that execution. |
| RUN-05 | Exercise a rejected command, a lost acknowledgment after DSS applied the command and another blocking event. Acknowledge from a stale tab, then the authorized tab. | No subsequent step runs while blocked. The stale action fails. Acknowledgment, resolution and Resume remain distinct. Reconciliation finds the actual effect without duplicating it. |
| RUN-06 | Pan, zoom, filter, reload and reconnect while several sessions need attention. Dismiss a notification without acting. | Each warning remains attached to the correct session until confirmed resolution. The attention list finds off-screen sessions. Notices for approaching starts, conflicts, claims and failures appear once per event. |
| RUN-07 | Restart the scheduler before the due time, after launch commitment but before receipt, and while a manual run is paused. | Resolve the durable launch identity, preserve pending actions and avoid duplicate execution. If state cannot be proven, show Uncertain and reconcile before retry. |
| RUN-08 | Race a due booking with cancellation, grant revocation, source change, stale drag, resource overrun and an immediate start. | The winning committed revision governs dispatch. Invalid or cancelled bookings cannot start. The recorded decision explains every conflict, rejection or missed window. |
| RUN-09 | Replay all 22 scenarios and 107 records, including the unresolved conflicts in 1.4 and 7.2. Add touching intervals, array intersections, mixed exclusivity, equal priority, dependencies and cross-satellite contention. | Preview, committed schedule and dispatch use the same rules. The Antenna-1 example shifts by ten minutes with tolerance and remains blocked with zero tolerance. |
| RUN-10 | Leave a manual procedure paused beyond its planned end. Schedule a competing session on the same resource and another on an independent resource. Resume the original after reconnecting. | The original retains its reservation and warning. Conflicting work cannot start while it holds the resource. Independent work runs on time. Recalculate availability after actual release. |

### Ownership, monitor capacity and worker recovery

| ID | Exercise | Pass condition |
| --- | --- | --- |
| CTRL-01 | Have one operator control several sessions across SAT-A and SAT-B. Present prompts concurrently. | Each action affects only its intended execution. Pausing one session leaves all others unchanged. |
| CTRL-02 | Race two authorized claims on an unowned run. Attempt another claim on an occupied run. Accept, reject, time out and disconnect in separate trials. | At most one active controller. An occupied run transfers only after explicit acceptance and verified pause. The previous binding loses authority and the successor resumes the same execution. |
| CTRL-03 | Begin with two monitors, race a third identity, reconnect one user from multiple tabs and mix polling with WebSockets. Test departure and lease expiry. | Two distinct identities are admitted by default. Duplicate tabs cost no extra seat. The third sees **Monitoring full (2 of 2)** and receives no protected events. Released capacity becomes available once. |
| CTRL-04 | Change the Admin limit to one and then four. Lower it while occupied, restart the service and race joins with a handoff. | The displayed count matches server admission. The configured policy survives restart, governs new admissions and never creates another controller. |
| CTRL-05 | Close the controlling browser during an outstanding prompt. Try a monitor answer, an expired binding and an authorized owner reconnect. | The prompt persists. Unauthorized responses have no effect. A valid rebind can answer without another launch. Record and test the documented owner recovery path separately. |
| CTRL-06 | Run ten distinct procedures concurrently. Race 100 starts for a single logical procedure in one Context. Run successive waves beyond the original worker pool size. | Ten independent procedures can progress. The race yields one admission. Workers are replenished without manual deployment and without residual credentials or state. |
| CTRL-07 | Interrupt worker provisioning, terminate a worker mid-run, exhaust capacity and interrupt the host witness during a handoff. | No second owner or duplicate effect. Report unavailable capacity and uncertain outcomes. Restore healthy capacity and reconcile failed runs before reclaiming their resources. |
| CTRL-08 | Select completed, failed, aborted and never-started sessions. Open, toggle and close ASRUN. Seek across prompts, controller changes and missing records during replay. | Recorded ordering and gaps are visible. Never-started work has booking history only. Replay causes zero native launches and zero outgoing commands. |
| CTRL-09 | Transfer control A → B → A with all monitor seats occupied. Race handoff against a prompt answer or acknowledgment from the outgoing owner. Repeat with an interrupted handoff. | Each accepted action belongs to exactly one valid owner at that instant. Preserve the same execution, pending event and correct seat count. Neither a stale answer nor a stale acknowledgment can advance it. |

### Development, DSS and administration

| ID | Exercise | Pass condition |
| --- | --- | --- |
| DEV-01 | Create and test a draft. Attempt self-approval as an engineer and as an administrator. Have a second engineer reject, then review and approve a corrected revision. | Only the independently approved revision enters the operational catalog. Editing the source, target or mode requires a new review. The audit links each decision to the exact diff and test evidence. |
| DEV-02 | Roll back a revision while an older booking and an active execution exist. | The rollback requires independent review. The booked and running revisions and their historical evidence remain intact. |
| DEV-03 | Issue a command from a draft using the test timeline. Try an operational target and repeat with the test DSS unavailable. | Only the selected test DSS records the effect. The other simulator and operational schedule remain unchanged. No live adapter fallback occurs. |
| DEV-04 | Attempt to share a DSS without approval. Approve one named exception, run both environments, revoke it and restart. | Sharing is denied by default. Only the approved scope can share. Both interfaces show the shared target. Revocation prevents new shared runs and the audit preserves the decision. |
| DSS-01 | Follow a real procedure command from source line through driver receipt, simulator effect, telemetry change, command log and ASRUN. Compare the other satellite. | IDs, values, acknowledgments and timestamps agree. Only the bound simulator changes. An audit-only record cannot satisfy this case. |
| DSS-02 | Pause and step a manual clock, resume an automatic one, switch satellites, restart DSS and replay delayed, duplicate or out-of-order events. | Automatic updates recover without a Refresh button. Stale epochs are rejected. No duplicate command rows, mixed telemetry or fabricated success. |
| DSS-03 | Simulate adapter connection loss, timeout, rejection and ambiguous acknowledgment using a GCS test double. | Record contract coverage and unresolved vendor assumptions. Verify the environment has no live satellite route. Keep the v1.0 real-adapter verdict separate. |
| DSS-04 | Open DSS without a running procedure. Submit a clock action just as another operator changes the revision. Try Resume on a manual-clock instance and a write as a read-only user. | The console updates automatically. Only valid, authorized changes take effect. Stale or unsupported actions give a clear reason. No cross-satellite effects occur. |
| ADM-01 | Create, read, update and delete users, satellite definitions and DSS records. Try conflicting edits, unauthorized changes and deletion of an active dependency or last administrator. | Valid changes persist. Invalid changes leave state intact. The audit identifies actor, scope, UTC, outcome and redacted changes. |
| ADM-02 | Add SAT-C during a SAT-A run, fail one provisioning attempt, retry, schedule work and retire SAT-C. | No SPELL restart. No partial route survives failure. SAT-A keeps its execution ID and makes progress. SAT-C appears only to authorized users, drains and retains history after retirement. |

### Deployment and evidence

| ID | Exercise | Pass condition |
| --- | --- | --- |
| OPS-01 | Repeat the required loss, network isolation, disk-full and restore scenarios in Compose and on the representative Kubernetes cluster. Include independent host failure, node drain and upgrade rollback. | Preserve authority, calendar, pending alerts, command outcomes and history. Prove isolation and identify any discrepancy between deployments. |
| OPS-02 | Execute all eleven groups in section 1 on the final artifacts, including the full native endurance sequence, 763-ID matrix, original deadline tests, installed IDEs, hosted CI and independent review. | Link every requirement and architecture row to a reproducible receipt. Keep failed, incomplete and blocked cases visible. A focused rerun cannot establish a full-suite pass. |
| OPS-03 | Trace one run per satellite through the deployed processes in Compose and Kubernetes. Compare actual component identities, network connections, mounts and driver endpoints with the architecture matrix. | Each Context reaches its own worker and configured simulator. Shared and isolated dependencies match the matrix. Report every unexpected route, extra process or unverified boundary. |
| OPS-04 | Conduct a complete operator exercise. A developer tests a revision on DSS, a second engineer approves it, and a scheduler books it. Close all browsers, trigger an input request, then reconnect a controller and two monitors, finish the run and replay the ASRUN. | A single revision and execution identity link the approved booking to the observed native run. The warning survives the absence of a controller. All three users see the same result. The recorded command count matches the simulator's effects. |

### Release decision

Deliver reproducible build and launch commands, standalone and connected URLs, operator and developer instructions, an updated architecture diagram, the permission matrix, test results and a machine-readable release ledger. Record the exact command, environment, artifacts, UTC run time, expected and observed outcome and evidence path for every check. Preserve failures alongside reruns. Report **PASS**, **FAIL**, **BLOCKED** or **NOT RUN** for each group, with the next action for each remaining gap. Mark full v0.8 **QUALIFIED** only when every mandatory criterion passes on the final release pair. Otherwise report **HOLD**.
