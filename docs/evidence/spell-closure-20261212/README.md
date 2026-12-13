# SPELL v0.8 qualification follow-up

**Decision on 12 December 2026, local time — HOLD.** The release checker accepts 0 of 11 groups. The repositories have uncommitted changes, and external acceptance evidence is missing. No release, migration or real ground-system operation took place.

[Local test results and identities](qualification.json) · [Language test results and changed inputs](language.json) · [Language guide](../../SPELL_LANGUAGE_244.md) · [Architecture matrix](../../SPELL_PORTAL_ARCHITECTURE.md) · [Earlier 40-scenario campaign](../spell-maneuvers-20261212/cases.md)

## What changed

- The shared Listener dispatches SAT-A and SAT-B through separate Context processes. Each single-use worker starts one installed, sanitized CPython 3.13 Executor directly. The adapter checks the sender, procedure, response sequence and terminal status. It rejects an unexpected exit or sanitizer failure. The extension binds to the library loaded by that Executor.
- The catalog gained 20 language exercises under **Test**. Two deliberate negative cases run only in the automated test project. All 22 had the expected outcomes and issued no simulator commands. The native checks cover 45 distinct identifiers. The 241 component tests also passed.
- The driver can commit already waiting, decoded receipts together for one execution grant. It still records intents and actual sends separately, requires both ledger commits, and retains the original FIFO mutex, deadlines and SQLite DELETE journal with FULL synchronization. A disagreement forces an uncertain outcome. The post-change server regression uses this source directly. The prebuilt gateway image in the portal has a separate identity.
- Both recovery probes encountered a race while opening a read-only SQLite WAL backup. The probe now retries a transient open error for up to eight seconds. It never discards WAL data. Compose resumed the same paused booking after the probe correction. A new isolated KinD namespace completed the recovery sequence. The database rejected a write at the storage limit, passed integrity checks and accepted a subsequent write. Each booking retained its original command ID or single effect.
- The first language batch after a restart hit unavailable Context responses. The runner now checks the test DSS before submitting work. The complete evidence comes from a new uninterrupted run. Each recorded execution has exactly one dispatch.

## Three open scenarios

The earlier 37 passes came from multiple revisions. The follow-up reran OPS-01 through OPS-04, RUN-04, RUN-07, CTRL-01 and CTRL-06. The last five scenarios passed. The first three remain open.

| Scenario | Local evidence | Still required |
| --- | --- | --- |
| OPS-01 recovery | A Compose restart preserved an execution at a prompt. Both local deployment types exercised network loss, snapshot restoration, disk exhaustion and continuation. KinD reacquired control under a new epoch. | Repeat loss, drain, restore and rollback with independent machines, storage and witnesses. |
| OPS-02 acceptance | Local suites, scenario results, release preflight and compatibility audit are recorded below. | Resolve full-suite failures and time overruns. Run all mandatory profiles on the same immutable candidate. |
| OPS-03 architecture | Two live workers per deployment were sampled. Each had one Executor and zero private native Listeners, Contexts or GUI bridges. The two satellites reached different DSS endpoints. | Separate the shared portal and Context trust boundaries, prove per-Context storage and driver enforcement, and trace the assigned runtime on the representative deployment. |

## Test results

| Check | Observed result |
| --- | --- |
| Portal, language, scheduler, IPC and audit tests | 109 passed in the portal run and 4 additional evidence tests passed. |
| Compatibility components | 241 passed on Linux. This suite does not execute the complete native language contract. |
| Native procedures | 20 finished, 1 deliberate abort and 1 deliberate assertion failure. Each terminal record matched the expected result. |
| Maneuver and telemetry | All three finished. The last run recorded 2 commands and 82 samples for `maneuver_checkout`, 4 and 85 for `survey_sweep`, and 1 and 27 for `lock_recovery`. The latter recorded a timeout followed by successful recovery. Replay passed after restart. |
| Capacity and ownership | Two waves of ten concurrent procedures completed. One hundred competing immediate submissions produced a single launch. The workflow included a developer, another engineer as reviewer, a scheduler, a controller and two monitors. |
| Browser and package | Chrome and Edge each opened all eight offline routes and found all 20 exercises online. Both passed the per-account settings, filter, saved view, theme and isolation tests. A stale launcher in the cached build was removed. The package verifier rejected the old wheel and accepted the rebuilt 24-file portal payload. The offline archive hash stayed unchanged. |
| TLS simulation | TLS 1.3 and secure WebSocket upgrade succeeded. Default credentials were denied and rotation revoked the old password and session. |
| Linux before the driver change | 1,843 passed and 4 failed in 720.40 seconds. |
| Focused Linux checks | All 95 tests passed in 88.28 seconds, including both receipt tests, controller network loss and the original heartbeat deadlines. |
| Linux after the change | 1,844 passed and 5 failed out of 1,849. Pytest reported 905.09 seconds. The JUnit suite timer recorded 904.96 seconds. Both exceed 600 seconds. |
| Focused repeat after the full suite | 10 passed in 26.54 seconds. All five full-run failures passed on this repeat alongside the three heartbeat and two ledger cases. The timing problem remains unresolved. |

The stalled RELEASE test could not establish that nine other grants proceeded independently. The two- and three-second command bursts reported elapsed times of 2,137 ms and 3,359 ms in their failure traces. Both pending-receipt tests, with and without controller transfer, missed the required ten-request barrier. The diagnostic preserved the original tests, timing limits and ledger durability.

The full Linux run used the local Docker Desktop Linux filesystem. Some browser, simulator, compilation and compatibility work overlapped that run. Repeat the full regression on a dedicated runner. A successful focused run does not replace a failed full run.

## Why every release group remains open

| Release group | Remaining acceptance work |
| --- | --- |
| Services | Complete the Listener partition, stale registry, alias and version concurrency tests on the assigned deployment. |
| Native family | Pass the original sanitizer and memory thresholds before both one-hour profiles. A direct Executor trace does not establish endurance. |
| Compatibility | Recreate all affected positive, boundary, failure and recovery proofs and repeat the preserved negative adapter tests. Resolve the UTC example in the [language guide](../../SPELL_LANGUAGE_244.md). |
| Driver faults | Demonstrate each deadline, concurrent grant isolation and once-only external delivery in the complete original workloads. |
| IDE and browser | Complete installed IntelliJ IDEA and PyCharm project Run/Debug and paired IDE controls. |
| Compose | Verify deployment-wide partitions and loss of the Listener, worker and independent witness. |
| Kubernetes | The test pods ran on one worker on Docker Desktop. Prove host isolation and network enforcement on an independent cluster. |
| Recovery | Demonstrate independent host loss, storage fencing, upgrade rollback and retained authority after restoration. |
| Security | Obtain the independent review and disposition of release advisories. The isolated credential checks cover one profile. |
| CI | Pass the full regression within budget and the mandatory hosted workflows at pinned source identities. |
| Packaging | Rebuild, install, verify and sign off the final distribution against the accepted source and image identities. |

## Interpreting the language numbers

The inherited allocation labels all 763 entries qualified. Hash verification found changed inputs in all 47 referenced reports. The original checker stops at `source_port/legacy_compare_syntax.py`. A separate verification of the historical v0.8 capture archives identified 332 passes, 27 failures and 404 incomplete entries across several builds. None of those aggregates can establish current acceptance. The 45 identifiers reached by the new probes can overlap those sets. They cannot be added to the historical pass count.

The receipts contain summaries and hashes. Raw JUnit files, ASRUNs and deployment traces remain under the ignored local `.qualification/closure/` directory. The clock in these files is UTC, so the local evening appears as 13 December.
