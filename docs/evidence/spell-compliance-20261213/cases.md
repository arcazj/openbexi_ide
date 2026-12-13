# SPELL v0.8 deep tests · December 13, 2026

**37 passed locally and 3 remain blocked.** The table combines reruns from isolated Docker deployments. The [qualification ledger](qualification.json) lists the service attempts, timestamps, browser versions and receipt hashes. The [full report](README.md) describes limitations, failures and release gates. See the [original scenarios](../../../prompts/spell-v0.8-portal-redesign-and-qualification.md) for acceptance criteria.

The service runs used disposable Docker projects. Browser results refer to Chrome and Edge. UI-03 includes the separate TLS simulation. UI-05 includes the separate native zoom and keyboard campaign. The two supplemental checks cover the parts missing from the browser smoke test. RUN-01 includes 18 actual browser combinations per browser.

| Case | Local result | Observed outcome | Evidence |
| --- | --- | --- | --- |
| RUN-01 | PASS | All 18 timing, mode and observer combinations dispatched once. Each browser repeated all 18, including closure before dispatch. | service2, presence |
| RUN-02 | PASS | No effect before resume. One accepted resume, one DSS receipt and one ASRUN. | service2 |
| RUN-03 | PASS | Unattended, automatic disconnect and resumed manual disconnect completed. | service2 |
| RUN-04 | PASS | Prompt preserved through reconnect, invalid and duplicate answers refused. | service2 |
| RUN-05 | PASS | Rejected command blocked progress. A lost HTTP reply after one DSS effect reconciled with five receipts. The fault survived restart. Stale and early actions were refused. Only separate acknowledgment and resume reached the next prompt. | ack |
| RUN-06 | PASS | The timeline showed alerts for approaching starts, pauses, handoffs, conflicts, missed starts, prompts and failures. Read status synchronized across tabs. | service2, web2 |
| RUN-07 | PASS | Same native job after three Listener/Context restarts before due, at preparing and paused. | service2 |
| RUN-08 | PASS | Before, simultaneous and after-due trials raced cancellation, revocation, stale drag, new source and immediate admission. The committed revision ran once. A separate overrun held its resource through the competing window. | service2 |
| RUN-09 | PASS | 22 scenarios, 107 records and the 10-minute Antenna-1 shift. | service2 |
| RUN-10 | PASS | Overrun retained the reservation. Independent work and later conflicting work completed. | service2 |
| CTRL-01 | PASS | Two prompts across two satellite contexts, independently answered. | service2 |
| CTRL-02 | PASS | Atomic bind, occupied claim, rejection, disconnect, expiry and accepted paused handoff. | service2 |
| CTRL-03 | PASS | Two monitor seats were enforced through races, reuse and expiry. Checked in both browsers. | service2, web2 |
| CTRL-04 | PASS | Limit 1 → 4 → 1 persisted. Four seats grandfathered. Concurrent join denied during transfer. | service2 |
| CTRL-05 | PASS | Expired binding and monitor answer refused. Reauthenticated owner answered. Separate audited disabled-owner recovery kept the native prompt. | service2 |
| CTRL-06 | PASS | Two waves of 10 concurrent native procedures. One native launch from 100 competing immediate requests. | wave |
| CTRL-07 | PASS | Capacity exhausted and restored. Missing host witness blocked handoff and settlement. Replaced a running worker after one confirmed effect. Audited ERROR, no retry, successful next job. | service4 |
| CTRL-08 | PASS | Replayed a cancellation, completed runs and a handoff. An injected gap was reported. No command or execution was added by replay. | web2 |
| CTRL-09 | PASS | Full monitor capacity, A → B → A, then transfer raced against outgoing answer. One response recorded. | service4 |
| DEV-01 | PASS | Self-approval refused for engineer and administrator. Independent rejection then approval linked to a passing test. | service4 |
| DEV-02 | PASS | Independent rollback created a new Git revision while the active and future bookings retained their pinned SHA. | service4 |
| DEV-03 | PASS | Test receipt confined to test-dss-a. Outage reported unavailable, operational log unchanged. | service4 |
| DEV-04 | PASS | Named exception required, both simulators used the approved destination, revocation persisted. | service4 |
| DSS-01 | PASS | Five ordered native driver receipts, exactly one command-count increment and none on SAT-B. | service4 |
| DSS-02 | PASS | Manual step and automatic pause and resume worked. The tick survived restart. Both browsers received live updates. | service4, web2 |
| DSS-03 | PASS | Loopback-only simulator profile. Connection loss, timeout, rejection, lost reply after effect and successful reconnect. No duplicate sends. Real vendor protocol deferred to v1.0. | service4 |
| DSS-04 | PASS | One of two same-revision clock writes succeeded. Monitor and manual-clock Resume denied. | service4 |
| ADM-01 | PASS | User, simulator and satellite CRUD and stale, unauthorized, assigned and built-in administrator guards. | service4 |
| ADM-02 | PASS | Failed provision left no record. SAT-C registered live, drained during a booking and preserved its ASRUN. SAT-A identity unchanged. | service4 |
| UI-01 | PASS | Eight offline pages loaded and reloaded in each browser. Live operations stayed disabled. | web2 |
| UI-02 | PASS | Reopened an offline draft under another account and compared the source conflict without uploading it. | web2 |
| UI-03 | PASS | Local credential rotation passed. Separate TLS 1.3 and WebSocket checks confirmed new credentials, default rejection and revocation of the previous session. | service4, web2, TLS |
| UI-04 | PASS | Two independent sessions invalidated on role change. Out-of-scope reads and writes and signed-out requests rejected. | service4, web2 |
| UI-05 | PASS | Both themes and browsers at desktop and narrow widths, 100% and 200% native zoom. All 16 keyboard and accessibility runs passed. | web2, axe, ZIP |
| UI-06 | PASS | Saved views followed updated satellite permissions. The timeline used server UTC across browser time zones. | web2 |
| UI-07 | PASS | The four destinations opened in separate tabs. A previewed reservation opened monitor and control views before dispatch and was cancelled without a launch. | web2 |
| OPS-01 | BLOCKED | Both local deployments retained a prompt, command identity and execution across restart. Isolated snapshot rollback passed. Independent hosts, storage loss, drain and rollback remain open. | service4, Compose, KinD |
| OPS-02 | BLOCKED | Release preflight rejected all eleven groups. All 1,853 Linux tests passed in 888.54 seconds, exceeding the 600-second release limit. | service4, Linux, preflight |
| OPS-03 | BLOCKED | Compose and KinD showed distinct DSS destinations and one native Executor per active worker. Per-Context isolation and the target deployment trace remain open. | service4, KinD |
| OPS-04 | PASS | Developer, independent reviewer, scheduler, controller and two monitors followed one pinned revision from DSS test to unattended dispatch, warning, answer and identical ASRUNs. | service4 |
