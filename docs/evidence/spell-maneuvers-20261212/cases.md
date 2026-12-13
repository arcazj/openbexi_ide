# Local scenario results

See the [qualification report](README.md) for scope. The [ledger](ledger.json) includes the original expectations, earlier failures, browser results and hashes.

| ID | Local result | Observation |
| --- | --- | --- |
| UI-01 | PASS | Eight direct routes in the extracted ZIP, including TLM pins, loaded with networking disabled in both browsers. |
| UI-02 | PASS | Local drafts survived reopening. Another account could compare a conflicting change without uploading it. |
| UI-03 | PASS | Local password rotation and separate TLS simulation passed. The default and previous password and old session were refused. WSS upgrade succeeded. |
| UI-04 | PASS | Two independent sessions invalidated on role change. Out-of-scope reads and writes and signed-out requests rejected. |
| UI-05 | PASS | 16 keyboard, size, theme and native zoom combinations. Five surfaces per combination. No reported violations or overflow. Manual review items remain in the ledger. |
| UI-06 | PASS | Checked synchronized time, timezone conversion and removal of inaccessible satellite scope in restored views. |
| UI-07 | PASS | Independent tabs and direct session URLs worked in both browsers. |
| RUN-01 | PASS | All 18 time, mode and presence combinations passed on the service and independently in each browser. Timing measures dispatch, excluding native startup. |
| RUN-02 | PASS | No effect before resume. One accepted resume, one DSS receipt and one ASRUN. |
| RUN-03 | PASS | Unattended, automatic disconnect and resumed manual disconnect completed. |
| RUN-04 | PASS | Prompt preserved through reconnect, invalid and duplicate answers refused. |
| RUN-05 | PASS | Rejected command blocked progress. A lost HTTP reply after one DSS effect reconciled with five receipts. The fault survived restart. Stale and early actions were refused. Only separate acknowledgment and resume reached the next prompt. |
| RUN-06 | PASS | Notifications persisted and stayed distinct from answers and Resume. Both browsers retained warnings after pan, zoom, marking read and reloading. |
| RUN-07 | PASS | Same native job after three Listener/Context restarts before due, at preparing and paused. |
| RUN-08 | PASS | Before, simultaneous and after-due trials raced cancellation, revocation, stale drag, new source and immediate admission. The committed revision ran once. A separate overrun held its resource through the competing window. |
| RUN-09 | PASS | 22 scenarios, 107 records and the 10-minute Antenna-1 shift. |
| RUN-10 | PASS | Overrun retained the reservation. Independent work and later conflicting work completed. |
| CTRL-01 | PASS | Two prompts across two satellite contexts, independently answered. |
| CTRL-02 | PASS | Atomic bind, occupied claim, rejection, disconnect, expiry and accepted paused handoff. |
| CTRL-03 | PASS | Seat expiry and reuse passed over HTTP. Both browsers verified two distinct monitors and the full-capacity message. |
| CTRL-04 | PASS | Limit 1 → 4 → 1 persisted. Four seats grandfathered. Concurrent join denied during transfer. |
| CTRL-05 | PASS | Expired binding and monitor answer refused. Reauthenticated owner answered. Separate audited disabled-owner recovery kept the native prompt. |
| CTRL-06 | PASS | Two waves of 10 concurrent native procedures. One native launch from 100 competing immediate requests. |
| CTRL-07 | PASS | Capacity exhausted and restored. Missing host witness blocked handoff and settlement. Replaced a running worker after one confirmed effect. Audited ERROR, no retry, successful next job. |
| CTRL-08 | PASS | Both browsers opened past sessions and checked completed and aborted runs in history. |
| CTRL-09 | PASS | Full monitor capacity, A → B → A, then transfer raced against outgoing answer. One response recorded. |
| DEV-01 | PASS | Self-approval refused for engineer and administrator. Independent rejection then approval linked to a passing test. |
| DEV-02 | PASS | Independent rollback created a new Git revision while the active and future bookings retained their pinned SHA. |
| DEV-03 | PASS | Test receipt confined to test-dss-a. Outage reported unavailable, operational log unchanged. |
| DEV-04 | PASS | Named exception required, both simulators used the approved destination, revocation persisted. |
| DSS-01 | PASS | Five ordered native driver receipts, exactly one command-count increment and none on SAT-B. |
| DSS-02 | PASS | DSS step, automatic clock, restart and stale-write checks passed. Both browsers followed SAT-B command and telemetry updates. |
| DSS-03 | PASS | Loopback-only simulator profile. Connection loss, timeout, rejection, lost reply after effect and successful reconnect. No duplicate sends. Real vendor protocol deferred to v1.0. |
| DSS-04 | PASS | One of two same-revision clock writes succeeded. Monitor and manual-clock Resume denied. |
| ADM-01 | PASS | User, simulator and satellite CRUD and stale, unauthorized, assigned and built-in administrator guards. |
| ADM-02 | PASS | Failed provision left no record. SAT-C registered live, drained during a booking and preserved its ASRUN. SAT-A identity unchanged. |
| OPS-01 | BLOCKED | Single Docker host only. Independent machine loss, restore, drain and upgrade rollback are unverified. |
| OPS-02 | BLOCKED | The complete Linux run failed and exceeded 600 seconds. Other mandatory release groups remain open. |
| OPS-03 | BLOCKED | Both traces completed locally. Extra private native processes and shared namespaces differ from the target. No representative multi-host trace. |
| OPS-04 | PASS | Developer, independent reviewer, scheduler, controller and two monitors followed one pinned revision from DSS test to unattended dispatch, warning, answer and identical ASRUNs. |
