# Current qualification status

## Redesigned local simulator

**SPELL v0.8 remains on hold.** The [browser demo](LIVE_DEMO.md) includes 51 example procedures. The [local simulator](SPELL_PORTAL_SIMULATION.md) can run them through the native Executor. The [language campaign](evidence/spell-portal-coverage-20261213/README.md) exercised all 763 reference IDs through 141 test procedures and revalidated all 47 inherited reports. The [release campaign](evidence/spell-compliance-20261213/README.md) records four outstanding delivered-worker failures, 37 of 40 deep scenarios passing locally and no approved release groups out of 11. Earlier results below belong to their original builds.

## December browser portal

The local simulator workflow passed on SPELL 0.8.0 at `07fa0bdc` and IDE 1.2.2 at `8180b2a2`. Both workstation browsers exercised native execution, two-seat monitoring, handoff and independent DSS. The full joint release remains on hold. [Operator instructions](SPELL_BROWSER_PORTAL.md)

## November 22 joint execution

**Hold the release.** The tested candidate is IDE 1.2.2 (`fadac70d`) and SPELL 0.8.0 (`47e0cb37`). The installed Windows owner and observer saw native completion, and the browser retained the original root and child through explicit handoff and reconnect. The original five-minute sanitizer runs exceeded 64 MiB. Complete native evidence covers 332/763 inherited requirements across the dated builds. [Exact tests and remaining gates](https://github.com/arcazj/openbexi_spell_plugin/blob/qualification/ide-spell-20261122/docs/v0.8/evidence/qualification-20261122/README.md)

## November 6 reference

Updated November 6, 2026 UTC. **IDE v1.2.1 and SPELL v0.8-rc1 remain unqualified.** All eleven full-release groups are open. The reference Linux foundation passed **1,823 tests in 423.326 seconds**, with zero failures, errors or skips and the original 600-second limit. Matched concurrent requests and heartbeats pass under measured conditions; preserved storage-stall failures prevent an unconditional reliability claim.

The complete **303.491-second** Context/bridge diagnostic captured all eight processes and zero swap, but growth was **304.76 MiB** against **64 MiB** allowed. No conforming memory correction is established. Both original one-hour scenarios remain pending; cleanup and branch consolidation do not qualify a release.

## Exact subjects

| Subject | Identity / result |
| --- | --- |
| Published IDE v1.2.1 | `08c314fb6b802b407cbabe01777072884d2b7504`; unqualified |
| Published SPELL v0.8-rc1 | `ce45fa4fd31b77cb97a1ef3621aa3906d2c94dda`; unqualified prerelease |
| Latest preserved product runtime | SPELL `c5529d02a49c89a8919b965ffb4eb43498eb0cdf`; no cleanup runtime change |
| Reference foundation | `d84c624708c2121ce008a88269cf7cf70bbec739`; 1,823 passed / 423.326 s |
| Complete memory diagnostic | `47ebd1c091e0299213f9ee3978cf4e74d513fddf`; 319,567,872-byte growth / zero swap |
| Pre-cleanup latest commits | IDE `f14bd292e8dac77aa000c6590e16b503e831e113`; SPELL `d577d45455a56f4e355ab986ac15391f01a4191c` |

The [complete investigation](https://github.com/arcazj/openbexi_spell_plugin/blob/main/docs/v0.8/CONTEXT_DSS_DEADLINES_20261105.md) records identical-input local/Linux comparisons, individual lock/commit/durable-I/O/RPC timings, live heartbeat results, source hashes, exact ELF attribution and retained failures. Matched local and Linux sets passed 18/18 each. A contended local set failed 11/18 and an earlier Linux set failed one original two-second check; those results remain counterexamples.

The complete diagnostic retained 169 samples (143 soak), eight process identities and 178 successful heartbeats. Growth is predominantly anonymous retention with nearly flat live allocation totals and rising sanitizer quarantine. Executors dominate, followed by Context and bridge. This does not prove a growing live-object leak or establish a sufficient correction. Reducing workload, durability or sanitizer quarantine would change the experiment.

## Binding acceptance and next work

Follow the [SPELL acceptance plan](https://github.com/arcazj/openbexi_spell_plugin/blob/main/docs/v0.8/ACCEPTANCE_PLAN.md), [resource contract](https://github.com/arcazj/openbexi_spell_plugin/blob/main/docs/v0.8/NATIVE_RESOURCE_ACCEPTANCE.md) and [release gates](https://github.com/arcazj/openbexi_spell_plugin/blob/main/docs/v0.8/RELEASE_GATES.json) unchanged. Keep the original request deadlines, required concurrency, 600-second foundation budget, 45/300/3,600-second workloads, 64 MiB growth limit, 1,792 MiB resident peak, 2 GiB recovery limit and zero swap. All eleven release groups remain false. Historical short passes do not replace complete deployed, compatibility, security, recovery or sustained acceptance.

Establish and validate a measured memory correction, then pass the original 300-second gate before both original hours. The enforced-NetworkPolicy cluster and independent implemented-system reviewer remain external prerequisites. Public v0.8 provisioning remains disabled. The existing desktop uses the v0.7 native baseline.

The [roadmap](../ROADMAP.md) records the work order. [Repository maintenance](REPOSITORY_MAINTENANCE.md) records cleanup, fresh-checkout validation and archive recovery. Earlier reports are immutable evidence for their named subjects, including failures; documentation and merge commits do not inherit runtime qualification.
