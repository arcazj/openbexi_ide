# Local simulator case results

The [ledger](ledger.json) contains the requested triggers, acceptance conditions, phase results and receipt locations. Each ID counts once. A missing required phase prevents a pass.

| ID | Result | Evidence and remaining work |
| --- | --- | --- |
| UI-01 | PASS | msedge PASS · chrome PASS. Open every route directly from the standalone build with a clean profile, no network, no server and no prior cache. Reload each URL. |
| UI-02 | PASS | msedge PASS · chrome PASS. Edit and reopen an offline draft. Restore connectivity with a changed server revision and a different user. |
| UI-03 | BLOCKED | Local initial password rotated, previous password denied, administrator restored in isolated test stack. msedge BLOCKED · chrome BLOCKED. Production credential checks require a separately deployed production service. Local rotation is tested by the API suite. No deployed production credential provider. |
| UI-04 | PASS | Two independent sessions invalidated on role change. Out-of-scope reads and writes and signed-out requests rejected. msedge PASS · chrome PASS. |
| UI-05 | BLOCKED | msedge BLOCKED · chrome BLOCKED. Compare both themes in both browsers at desktop and narrow widths and 200% zoom. Navigate using keyboard only. Full AA, native 200% browser zoom, keyboard-only operation and contrast review are outstanding. |
| UI-06 | PASS | msedge PASS · chrome PASS. Change the workstation time zone, introduce local clock drift and interrupt clock synchronization. Save a view, then remove access to one satellite. |
| UI-07 | PASS | msedge PASS · chrome PASS. Open each portal button, select a procedure in each folder, preview a booking and open a future session in both CTRL and MON. Return to the original tab. |
| RUN-01 | PASS | Service portion. All 18 timing, mode and observer combinations dispatched once. Verify actual waiting tabs and closure separately in the browser presence campaign. msedge PASS · chrome PASS. |
| RUN-02 | PASS | No effect before resume. One accepted resume, one DSS receipt and one ASRUN. |
| RUN-03 | PASS | Unattended, automatic disconnect and resumed manual disconnect completed. |
| RUN-04 | PASS | Prompt preserved through reconnect, invalid and duplicate answers refused. |
| RUN-05 | PASS | Rejected command blocked progress. A lost HTTP reply after one DSS effect reconciled with five receipts. The fault survived restart. Stale and early actions were refused. Only separate acknowledgment and resume reached the next prompt. |
| RUN-06 | PASS | Approach, pause, claim, conflict, missed start, prompt and failure each produced one notice. Read status survived a second sign-in and Listener restart without resuming a job. msedge PASS · chrome PASS. |
| RUN-07 | PASS | Same native job after three Listener/Context restarts before due, at preparing and paused. |
| RUN-08 | PASS | Before, simultaneous and after-due trials raced cancellation, revocation, stale drag, new source and immediate admission. The committed revision ran once. A separate overrun held its resource through the competing window. |
| RUN-09 | PASS | 22 scenarios, 107 records and the 10-minute Antenna-1 shift. |
| RUN-10 | PASS | Overrun retained the reservation. Independent work and later conflicting work completed. |
| CTRL-01 | PASS | Two prompts across two satellite contexts, independently answered. |
| CTRL-02 | PASS | Atomic bind, occupied claim, rejection, disconnect, expiry and accepted paused handoff. |
| CTRL-03 | PASS | HTTP portion. Two distinct monitor seats enforced during race and reuse, including lease expiry. WebSocket admission requires the browser companion. msedge PASS · chrome PASS. |
| CTRL-04 | PASS | Limit 1 → 4 → 1 persisted. Four seats grandfathered. Concurrent join denied during transfer. |
| CTRL-05 | PASS | Expired binding and monitor answer refused. Reauthenticated owner answered. Separate audited disabled-owner recovery kept the native prompt. |
| CTRL-06 | PASS | Two waves of 10 concurrent native procedures. One native launch from 100 competing immediate requests. |
| CTRL-07 | BLOCKED | Stopped a paused worker. One uncertain execution held without retry or command. Failed worker stays quarantined. The separate host witness and lost-worker reconciliation require the production deployment. |
| CTRL-08 | PASS | msedge PASS · chrome PASS. Select completed, failed, aborted and never-started sessions. Open, toggle and close ASRUN. Seek across prompts, controller changes and missing records during replay. |
| CTRL-09 | PASS | Full monitor capacity, A → B → A, then transfer raced against outgoing answer. One response recorded. |
| DEV-01 | PASS | Self-approval refused for engineer and administrator. Independent rejection then approval linked to a passing test. |
| DEV-02 | PASS | Independent rollback created a new Git revision while the active and future bookings retained their pinned SHA. |
| DEV-03 | PASS | Test receipt confined to test-dss-a. Outage reported unavailable, operational log unchanged. |
| DEV-04 | PASS | Named exception required, both simulators used the approved destination, revocation persisted. |
| DSS-01 | PASS | Five ordered native driver receipts, exactly one command-count increment and none on SAT-B. |
| DSS-02 | PASS | Service portion. Manual step and automatic resume/pause. Restart retained tick. Stale writes rejected. Browser replay is a separate required receipt. msedge PASS · chrome PASS. |
| DSS-03 | PASS | Loopback-only simulator profile. Connection loss, timeout, rejection, lost reply after effect and successful reconnect. No duplicate sends. Real vendor protocol deferred to v1.0. |
| DSS-04 | PASS | One of two same-revision clock writes succeeded. Monitor and manual-clock Resume denied. |
| ADM-01 | PASS | User, simulator and satellite CRUD and stale, unauthorized, assigned and built-in administrator guards. |
| ADM-02 | PASS | Failed provision left no record. SAT-C registered live, drained during a booking and preserved its ASRUN. SAT-A identity unchanged. |
| OPS-01 | BLOCKED | Compose gateway and Context restart at a native prompt retained ownership state, job and report. Representative multi-host Compose/Kubernetes recovery, disk-full, network policy enforcement and platform rollback remain blocked. |
| OPS-02 | BLOCKED | Release manifest and local foundation receipts inventoried. See the eleven-group decision ledger. Endurance, 763-ID compatibility, installed IDEs, representative cluster, hosted CI, independent security and package sign-off remain open. |
| OPS-03 | BLOCKED | Two satellite traces with distinct DSS destinations and native worker I/O mounts. Workers have no network. Only the Compose process topology is exercised. Independent Kubernetes hosts unavailable. |
| OPS-04 | PASS | Developer, independent reviewer, scheduler, controller and two monitors followed one pinned revision from DSS test to unattended dispatch, warning, answer and identical ASRUNs. |
