# SPELL v0.8 recovery and qualification · December 13, 2026

**Release decision — hold.** The [40 deep tests](cases.md) produced **37 local passes and three blocked operations cases** across the development runs and reruns. All ten [crash probes](../../../scripts/qualify_portal_recovery.py) passed in the final simulation build. The [release preflight](preflight.json) accepted **0 of 11 required groups** and found runtime source changes in the candidate checkout. No release was published.

These results apply to a local simulator with persistent volumes. They do not establish zero data loss, independent host failover, or suitability for flight operations. See the [operator recovery steps](../../SPELL_PORTAL_SIMULATION.md#recover-an-interrupted-procedure) and [machine-readable evidence ledger](qualification.json).

## What survived a crash

| Injected condition | What the probe verified |
| --- | --- |
| Satellite Context loss, then portal loss | The existing native loop paused after each reconnection. The same owner could rebind and resume. The old control epoch was refused. |
| Portal, worker and simulator lost together | The same execution and source revision returned on the reserved slot. The loop checked its accumulated values. The confirmed simulator command appeared once. |
| Repeated interruption at a nested prompt | A portal restart retained the prompt. Two native restores returned to the same question. Answering produced the expected value of 43 and two distinct commands. |
| Worker loss inside a driver exception handler | After the controller resumed and answered, the exception, its cause and the driver's original diagnostic matched their pre-crash values. |
| Blocking child stopped at a prompt | The child returned to its original parent. The parent retained its local list and completed. |
| Crash on the same line as a successful command | The resumed call consumed the original verified receipt. No second simulator command was sent. |
| Damaged primary checkpoint and missing ASRUN | The verified second copy repaired both files. The execution returned to the prompt and kept its earlier command history. |
| Telemetry wait interrupted | The observation ID, first sample, channel, start and deadline stayed the same. The wait timed out at its original deadline. |
| Missing evidence linking the command to the interrupted statement | Resume was denied. The isolated test operator reconciled the one effect and recorded an audited error. |
| Both checkpoint copies corrupted | The slot remained reserved and the procedure could not restart. The test closed the case through audited settlement. |

The last two tests pass when SPELL refuses to guess where to resume. The secondary volume holds a verified snapshot at stable stops. A controller action invalidates it before execution advances. A crash can still interrupt an expression, and a delay or read may repeat. Transactions outside the simulator, nonblocking concurrent children, unconfirmed answers, multiple effects on one line, live handles and missing or inconsistent journals can require reconciliation. The native runtime cannot serialize a suspended generator. Procedures with generator expressions can run with line checkpointing disabled. A loss of all trustworthy copies or of the shared host remains outside the local guarantee.

## Test results

| Campaign | Observation |
| --- | --- |
| Windows portal, runtime, timeline and language checks | 232 passed on the final rerun. An additional 75 checkout, SDK example and client tests passed. |
| Linux server suite | 1,845 passed, four failed, zero skipped. Pytest reported 1,195.34 seconds against the unchanged 600-second limit. |
| Native language exercises | **70 of 70** produced the expected outcomes in 70 distinct executions, including the deliberate abort and error. The audit covered **392 of 763** reference items and left **371 unprobed**. It found changed inputs in all 47 inherited reports. The upstream allocation was rejected. |
| Browser and access checks | Edge 159 and Chrome 158 completed the workspace scenarios. Each browser ran all 18 combinations of launch timing, start mode and controller presence. The rebuilt offline ZIP loaded eight routes in each browser with zero reported errors. The dedicated TLS 1.3 simulation verified WebSocket upgrade, credential rotation, session revocation and rejection of the default credentials. |
| Keyboard and layout | Both browsers completed 16 theme, size and zoom configurations in total, with five screens per configuration. No automated violations were reported. Axe marked 50 contrast checks and 16 ARIA checks incomplete. Keyboard, focused-element visibility, fixed actions and supplemental dialog contrast assertions passed. Manual review is still needed for inconclusive checks. |
| Maneuvers | Three simulator procedures finished, including timeout recovery and replay after restart. A separate late resume produced a single progress sample. A new run with 42 progress samples exercised the trend chart. |
| Docker Compose and local KinD | Both storage drills isolated one simulator, verified continued access to the other, and exercised SQLite disk exhaustion on a bounded copy. Both verified database integrity and unchanged table fingerprints after rollback on a restored copy. A controller reacquired the same execution under a new epoch and completed with the original command ID. |
| Deployment boundary | KinD used one Docker Desktop host, with the tested pods on one node. The application reached the designated simulator. Both native workers were denied network access to it. Each sampled worker contained one native Executor. Host, storage and control-plane independence remain unverified. |

### Linux failure detail

Run [the local Linux script](foundation.ps1) from the IDE root with a fresh output directory and the directory of browser dependency wheels. It used the pinned image, the paired source checkout and local wheels. The run included working tree changes and shared Docker Desktop with other local tests. The follow-up selected all six cases in the three affected test functions. It took 38.06 seconds and produced two passes and four failures. The original time limits remained in force.

| Test | Full suite | Focused rerun |
| --- | --- | --- |
| `test_original_concurrent_deadlines_with_live_heartbeats` | `burst2` failed | `burst2`, `burst3` and `barrier` failed |
| `test_one_uncertain_execution_does_not_block_nine_other_grants` | `stall-RELEASE` failed | `stall-RELEASE` failed |
| `test_three_ten_request_bursts_keep_original_receipts_and_no_busy_loss` | Cases 2 and 3 failed | Both passed |

Investigate the command deadlines, the disconnect during a burst and isolation of an unresolved effect. A focused pass does not clear a failure from the full run. Require a new full run on the final immutable pair within budget.

## What still blocks qualification

**OPS-01** needs representative recovery across independently failing hosts and storage. **OPS-02** needs accepted evidence for the entire release. **OPS-03** needs proof that the deployed Listener, satellite Contexts, assigned native workers, stores and driver boundaries match the [architecture](../../SPELL_PORTAL_ARCHITECTURE.md). The local portal shares process supervision and storage across its satellite Contexts.

| Required group | Remaining work on the same release candidate |
| --- | --- |
| Services | Complete Listener partition, stale registration and concurrent alias and version tests. |
| Native Executor family | Pass both five-minute prerequisites, then run both original one-hour profiles with process and resource evidence. |
| Compatibility | Close the four negative adapter cases. Verify all four dimensions for all 763 requirements. The [prior renewal](../spell-language-244-20261213/renewal-progress.json) recorded 23 of 47 renewed reports and 265 qualified rows. That separate campaign left 24 reports and 498 rows open. The current audit flagged changed inputs in all 47 inherited reports. Regenerate or revalidate each against the final delivery pair. |
| Driver faults | Meet the original two-second concurrent deadlines, prove on-time acknowledgments and reconcile uncertain native effects. |
| IDE and browser | Supply project-level IntelliJ IDEA and PyCharm Run and Debug receipts and the outstanding desktop acceptance results. |
| Compose | Complete the deployment-wide loss and egress matrix. Restore durable state and reconcile native command effects on the target topology. |
| Kubernetes | Run on independent hosts with enforced network policies and independent persistence. Exercise admission, drain, faults, upgrade and rollback. |
| Recovery | Verify restoration of state and command outcomes under independent host and storage failure, fencing stale owners and workers. |
| Security | Obtain an independent review of the implemented system and a release-owner disposition for outstanding advisories. |
| CI | Resolve the Linux failures and runtime overrun. Run the hosted mandatory jobs on pinned, clean candidate commits. |
| Packaging | Rebuild and verify stable distributions from the accepted pair. Publication waits for all gates and the independent review. |

No independent multi-host installation or independent security review was available. Any real ground-control adapter requires separate validation.

## Evidence scope and reruns

The ledger records the latest results and earlier service and browser attempts. The first load test included queue time in the native loader budget. After correcting the start of that measurement, two waves of ten ran and 100 competing starts yielded one launch. A lease renewal discarded a pending handoff, leaving a reservation that blocked dependent cases. Those cases ran again in an isolated project. The dropped-reply test initially required an extra pause. The corrected worker recognized the synchronous fault and the next controller Resume reached the prompt after acknowledgment.

The Windows standby tests first exposed a read-only file descriptor that could not be flushed. Early browser runs encountered inherited filters, a saved zoom range and a stale future booking. The reruns selected the actual reservation and fit the timeline before replay. The first native campaign produced 66 expected outcomes from 70 procedures. It exposed a lock inside a completed RPC exception and a generator expression that the line checkpoint codec could not save. The second run passed all four previously failing cases, `lrm_recover`, `lrm_adjust`, `lrm_build_recover` and `lrm_exports`. The native crash campaign also verified a restored exception handler. The final build repeated the lost reply, restart, worker loss and handoff scenarios. The remaining 40-case evidence includes earlier runs as identified in the ledger.

[Reproduction instructions](../../SPELL_PORTAL_SIMULATION.md#recover-an-interrupted-procedure) describe the disposable crash and storage projects. Detailed local artifacts are under `.qualification/continuity-20261213/`. The ledger records SHA-256 hashes of the retained reports. Browser profiles, raw logs, credentials and checkpoint files are excluded from this document. The tests span working tree revisions and do not constitute a single clean release run.
