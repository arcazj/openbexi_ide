# SPELL v0.8 qualification follow-up · December 12, 2026

**HOLD.** Of 40 scenarios, 37 passed the local checks and three remain incomplete. The release preflight found **0 of 11 mandatory groups qualified**. It exited with code 1. No publication, production migration or real GCS connection took place.

[All 40 results](cases.md) · [Evidence ledger](ledger.json) · [Operator guide](../../SPELL_PORTAL_SIMULATION.md) · [Architecture comparison](../../SPELL_PORTAL_ARCHITECTURE.md) · [Acceptance brief](../../../prompts/spell-v0.8-portal-redesign-and-qualification.md) · [Earlier campaign](../spell-redesign-20261212/README.md)

These are working-tree results. The ledger retains failed attempts alongside focused reruns. The latest applicable service and browser observations determine the local result. UI-03 and UI-05 also require the separate TLS and accessibility evidence. The 37 passes span incremental changes. They do not certify a single final pair of installed artifacts.

## Native exercises and telemetry

The final exercise run on the isolated Compose installation finished at 00:12:32 UTC on December 13. Both satellite Contexts ran concurrently during the first two procedures. The development test used a separate simulator.

| Procedure | Destination | Commands | Samples | Result |
| --- | --- | ---: | ---: | --- |
| `maneuver_checkout` | SAT-A · dss-a | 2 | 78 | Checked progress, pointing error and stable lock. Answered the return prompt and verified the final angle. |
| `survey_sweep` | SAT-B · dss-b | 4 | 90 | No command before Resume. Checked three positions and returned to the initial angle. The payload was already enabled. |
| `lock_recovery` | SAT-A · test-dss-a | 1 | 27 | One deliberate timeout. Acquired stable lock on the next wait without sending another command. |

Every command had five delivery records. The procedures finished with native ASRUNs. The runner compared all saved observations after a Listener and Context restart. All 195 samples survived. These are synthetic pointing exercises driven by elapsed simulation time. They do not model orbital dynamics.

In a separate live run, a controller in Edge and a monitor in Chrome pinned the same wait on line 12. Both observed **80.58%** at the 80% crossing and received 59 WebSocket frames each. The test also checked the return leg, seven telemetry observations, two effects, focus return on Escape, the absence of monitor command controls and zero page errors. [Light controller screenshot](executor.png) · [Dark monitor screenshot](monitor.png)

## Follow-up on the six open scenarios

| Case | Local result | Evidence and limit |
| --- | --- | --- |
| UI-03 | PASS | Rotated the local credential. An isolated TLS 1.3 simulation rejected the default credential and required a unique bootstrap. Rotation invalidated the prior password and session. WSS upgraded with HTTP 101. The five browser assets and collected logs passed the credential checks. |
| UI-05 | PASS | 16 combinations covered Edge and Chrome, light and dark themes, desktop and narrow widths, and native 100% and 200% zoom. Keyboard navigation and focus return passed. The 80 axe scans reported no violations or horizontal overflow. The lowest measured dialog contrast was 6.05 to 1. Checks marked incomplete by axe remain visible in the ledger and require manual review for broader accessibility claims. |
| CTRL-07 | PASS | Exhausted the pool and interrupted the host witness during handoff. A missing witness blocked transfer. Replaced a worker after one confirmed command, refused premature and unauthorized settlement, and recorded one audited error with no fabricated ASRUN. A subsequent job finished without replaying the first effect. |
| OPS-01 | BLOCKED | Compose and KinD rehearsed network loss, a full SQLite filesystem on an isolated copy, backup integrity and recovery around a live prompt. The command identity survived. Both environments share one physical host. Test independent host and storage loss, node drain, upgrade and rollback on representative machines. |
| OPS-02 | BLOCKED | The full Linux server regression both failed and exceeded the time limit. Complete the eleven groups below on the same immutable pair. |
| OPS-03 | BLOCKED | Both satellite traces reached distinct DSS destinations in Compose and KinD. The shared Listener routes to separate Context processes over authenticated local RPC. Each single-use worker still starts a private native Listener, Context and two bridges alongside its Executor. The portal and satellite Contexts share a UID, database and network namespace. Replacing the native launch path and verifying multi-host boundaries are still required for exact README compliance. |

The KinD runs used namespace `spell-v08-local-9acca3f5` on `obxqual2211-worker2`. The test verified worker network denial and permitted access from the portal. It recreated the portal during a prompt, retained the execution and command IDs, advanced the control epoch and finished the procedure. The disposable namespace was removed. The isolated Compose projects were stopped with volumes retained. The operator project stayed separate. Its original SAT-A report retained SHA-256 `33394a8199f3e9ebf34cbd3bc5f240d3cb5ffaa30a6bef75c07bb710c2d9b3f8`.

## Timing, failures and retests

- **RUN-01 and CTRL-06** covered all 18 scheduling, mode and attendance combinations on the service and in each browser. Dispatch followed the due time by 5–319 ms in Edge and 11–275 ms in Chrome. These values exclude native startup. Two ten-worker waves passed. One of 100 competing immediate requests launched. Early trials included a missed window and a tab that closed after dispatch. Immediate bookings now commit separately from dispatch. Deadline processing runs independently of worker reconciliation. The one-second window was retained.
- **Load sensitivity remains.** During an overlapping test run, SAT-B applied a command whose HTTP reply timed out. Its uncertain result held the antenna and blocked two dependent checks. Five matching acknowledgments became available later. The Context now checks for late records without resending the command. A dedicated reply-loss run recovered operation `6f2a4ad5-af0b-4605-818c-8653213621f4` and required separate acknowledgment and Resume after restart. The two-satellite trace and full operator journey passed when rerun. A separate live pin trial missed its start window under load before a successful rerun. This warrants further sustained-load testing.
- **CTRL-07** initially checked the slot list while the preceding single-use worker was restarting. The harness now waits for the witnessed pool to be healthy before deliberately interrupting it. It still requires consecutive slot IDs, an idle pool, fenced ownership, exactly one effect and successful subsequent work.

## Mandatory release groups

The status below applies to the current work. Prior native and legacy failures remain unresolved until reproduced and corrected on the final release pair.

| Group | Status | Evidence and next action |
| --- | --- | --- |
| Services | BLOCKED | Live provisioning, retirement, restart, command routing and scheduling races passed locally. Test Listener partition, stale registrations and the complete concurrent alias and revision matrix. |
| Native family | BLOCKED | The installed runtime still has private compatibility processes. The local capacity profile uses 768 MiB workers and a 16 MiB sanitizer quarantine. Restore the prescribed sanitizer profile and installed readiness. Pass both original 45 s and 300 s scenarios before two 3,600 s runs. Preserve the 64 MiB growth limit, 1,792 MiB peak, 2 GiB cgroup, zero swap, zero OOM events and complete process samples. |
| Legacy compatibility | BLOCKED | All 241 portable tests passed. Resolve missing native fixtures and the limits, ranging, memory and scheduled-command gaps. Complete positive, boundary, failure and recovery observations for each of 763 IDs, including telemetry-conditioned starts. |
| Driver faults | FAIL | The two-second burst case reported 2,190 ms during the full suite. The three-second case passed. All 52 driver tests passed separately in 38.44 s. Reproduce the two-second failure under sustained load, preserve the 1.5 s heartbeats and verify blocked writes and in-flight handoff. |
| IDE and browser | BLOCKED | Windows ran 328 passing tests with 23 skips. The 13 namespace cases, nine reaping cases and one symlink case passed on Linux. The Windows account could not create symlinks. All 42 focused tests passed. Verify the remaining Windows case on a capable account and qualify the installed IDE, IntelliJ IDEA and PyCharm. |
| Docker Compose | BLOCKED | Fresh projects, retained data, simulator outages, admission, network denial, transfer fencing, worker loss and storage recovery were exercised. Verify full deployment restore and rollback using the exact release images. |
| Kubernetes | BLOCKED | On one Docker host, the tests verified a network policy, two native paths and pod recovery. Repeat on a representative multi-host Linux cluster with independent nodes and storage. |
| Recovery | BLOCKED | Recovered known command effects, held uncertain outcomes and retained prompt identity. Demonstrate independent snapshot restoration, authority and effect fencing after host loss, and an upgrade rollback. |
| Security | BLOCKED | TLS policy, revocation, role filtering, monitor limits, authenticated IPC and scope checks passed locally. Obtain independent security review and disposition of outstanding advisories for the exact images. |
| CI | FAIL | The unfiltered Linux server run recorded 1,846 passes and one failure in 856.52 s against 600 s allowed. Its JUnit suite clock was 855.16 s. Fix the failure and meet the original budget. Rerun required hosted jobs on both pinned commits. |
| Packaging | BLOCKED | Built the IDE wheel, extracted its five standalone assets and tested all eight routes offline in Edge and Chrome. Both browsers saw the live catalog. Verify reproducible distribution, licensing, provenance, clean installs, upgrade, rollback and independent approval on the release pair. |

## Evidence and reproduction

The IDE checkout was `d349c52d57a79992c6e227a531af54f9c9a603d4` with local changes. SPELL was `6bb3edb39a56d74976642bce3ea131b18f7212d7` with local changes. The release preflight still references the earlier IDE pin `8180b2a2cfc294f29b8327950a2e4d68b52356f0`. The simulator mounts local code over existing image dependencies. The ledger records image IDs, lock and file hashes, run IDs, timing, earlier failures and JUnit digests. Raw evidence is under `.qualification/mission-v08/` on the test machine. The [run instructions](reproduce.md) describe the test order, dedicated ports and report command.
