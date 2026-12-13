# SPELL v0.8 qualification · December 13, 2026

**Release decision — hold.** All four previous Linux failures passed in the full suite. The [40 deep scenarios](cases.md) yielded 37 local passes and three open operations cases. The [11-group preflight](preflight.json) still denies release. This campaign used local simulation and a working tree with uncommitted changes.

## Linux server

The previous [recovery campaign](../spell-recovery-20261213/README.md#linux-failure-detail) reported four failures among 1,849 tests. The server now combines queued command reservations in batches of up to ten. It records each intent in both ledgers. The original caller checks its grant, binding and deadline again immediately before sending. A failed second commit prevents the send. Duplicate requests cannot reuse another caller's reservation.

| Check | Result |
| --- | --- |
| FIFO, ledger and mutex checks | 48 passed, including the new queue, duplicate, revocation and failed commit tests |
| Heartbeats under concurrent deadlines | Both burst sizes and the barrier passed |
| Uncertain release with nine other grants | Passed |
| Three rounds of ten concurrent requests | Both deadline settings passed |
| [Full Linux suite](linux.xml.gz) | 1,853 passed, zero failed, zero skipped. Pytest took 888.54 seconds |
| [Windows portal, runtime, timeline, SDK, checkout and client tests](windows.xml.gz) | 308 passed |
| [Additional evidence, installation and adapter checks](renewal-tests.xml.gz) | 12 passed |
| Portable compatibility | 241 passed with warnings treated as errors |

The [Linux runner](foundation.ps1) uses the pinned Docker image, a fresh Linux volume and the local browser dependency wheels. It keeps the original SQLite durability settings and command deadlines. The test run measures the entire suite through completion. The formal release runner stops at 600 seconds, so its time requirement remains unmet. A separate 121-test run under simultaneous build and simulator load produced four timing failures. The subsequent full run passed every case. No claim of guaranteed latency under arbitrary host load follows from this result.

## Recovery and UI

All ten crash probes passed. They exercised a live call stack, simultaneous failures, nested calls, a handled driver exception, a blocking child, a restored receipt, checkpoint repair, telemetry waits, uncertain effects and corrupt state. Both Docker Compose and local KinD preserved the execution, booking and command identities during a network cut and database exhaustion. Both recovered from the pending prompt, advanced the ownership epoch from 1 to 3 and finished. Both ran on Docker Desktop.

Chrome and Edge each exercised 18 start-time, execution-mode and presence combinations. Both also opened eight pages from the packaged offline build without errors. The accessibility campaign checked five screens across 16 combinations of browser, theme, width and zoom. The automated checks reported zero violations. Incomplete automated checks are recorded in the [qualification ledger](qualification.json). The secure simulator confirmed TLS 1.3, the WebSocket upgrade, rejection of default credentials and revocation after password rotation.

The ten-worker test passed two waves of ten procedures and admitted one launch from 100 simultaneous requests. In an earlier overlapping run, a start timed out and left occupied slots. Its project was stopped and the affected service cases were rerun on fresh isolated deployments. A browser sign-in also timed out during that overlap and passed on rerun. The ledger retains the attempts.

## Language evidence

**763 of 763 requirements passed the native reference checker.** The [61 native suites](language.json) supplied 2,157 checks. All 47 reports were rebuilt and the original checker verified the 3,052 links from requirements to positive, boundary, failure and recovery evidence. The [reference matrix](reference.csv) names the report and check for each link. Several requirements can cite the same underlying check. The [portal matrix](requirements.csv) shows which of these requirements the portal examples exercised.

The companion SPELL checkout stores the renewed reports under `conformance/evidence/v08-d031c3054a3ca961/`. Its active `conformance/coverage.json` retains the previous requirement-to-check mapping. The audit found zero reports with changed inputs after installation. The earlier allocation had changes in all 47.

An [isolated copy](isolation.json) contained only the checker, inventory, allocation, renewed reports and their 570 declared inputs. The checker accepted all 763 requirements in that copy with Python isolated from the local environment. Appending one newline to a producer in the copy caused the checker to reject the changed input.

The two environments use different images and answer different questions. The reference tests follow the callable signatures `ClearSharedDataScopes` and `CompareMemoryImages` where prose and index spellings differ. For example 29 the UTC rule yields 1144009954, two hours later than the printed epoch. See the [operator guide](../../SPELL_LANGUAGE_244.md#reproduce-the-checks) for the procedure checks.

| Environment | What was checked |
| --- | --- |
| Native language reference | The upstream inventory, the four evidence dimensions for each item and the installed native and driver wheels. The [paired builds](build.json) matched on the wheel, all six native artifacts, Python sources and composition. Each passed eight independent install and removal tests. |
| Portal and delivered worker | Procedures through the local SAT-A test DSS, plus the four preserved adapter probes through the installed v0.8 worker and client. The [comparison](adapter.json) binds the differences to the image, execution and procedure hashes. |

### Delivered worker

The portal exercised [70 procedures](qualification.json) in separate executions. All 68 normal procedures finished, the requested abort returned `ABORTED` and the deliberate failure returned `ERROR`. The portal examples exercise 392 distinct inventory items. In an earlier run a replaced worker restored the active procedure to a controller-resumable pause. That held its booking and blocked the remaining requests. The successful rerun used a fresh simulator.

The worker reached `FINISHED`. Each of its four individual checks failed. Three sources were byte-identical to the reference tests. The reference version of the limit test also closes two SQLite connections explicitly. It keeps the same limit calls and assertions.

| Case | Reference | Delivered worker | Remaining work |
| --- | --- | --- | --- |
| Named telemetry limit | Pass | Rejected the `Limits` modifier | Support named profile selection in the telemetry proxy and Context. |
| Ranging | Pass | Type error starting the ranging operation | Validate the request conversion at the worker and DSS boundary. |
| Memory image | Pass | Driver rejected the image request | Implement and verify image operations in the deployed adapter. |
| Scheduled command | Pass | Driver rejected the UTC lookup | Support the time service, timed dispatch and receipt reconciliation in the deployed adapter. |

The Context driver admits five original RPC methods for command creation and sending, telemetry creation, lookup and refresh. The test leaves admission checks in place. The worker needs a verified implementation for each additional operation and a fresh run on the delivery images before the release gate can pass.

### Evidence recovery

The [archive index](capture-index.json.gz) records the expected lengths and SHA-256 values for 3,649 workspace files and 12 earlier negative captures. The [restoration tool](restore_captures.py) reads archived objects into a new directory. It reconstructed 19 omitted Python caches from source without executing the code. All 19 match their historical byte hashes. A second restoration verified every file. The historical counterexamples remain mandatory.

The original test fixtures pointed to deleted working directories. After restoration, 15 checks rejected the older source versions. After installation, [231 tests passed](replayed.xml.gz) in 96.52 seconds. They replayed the producer checks, exercised the conformance gate and verified that missing, altered and mismatched evidence is rejected.

The first paired build attempt failed a native reconnection test. A fresh offline, uncached build with the same source and toolchain produced the same wheel as the retained first successful build. The first native sequence stopped at the telemetry `between-list:recovery` case with status `ERROR`. The runner revalidated the first 28 suites before retrying. A later attempt hit a native IPC startup timeout during wait controls. It revalidated all 43 passing suites before retrying that suite. Both retries kept the original time limits and order.

### Reproduce the checks

Run from the IDE checkout in PowerShell with the sibling SPELL checkout. See the [simulation instructions](../../SPELL_LANGUAGE_244.md#reproduce-the-checks) to collect a new portal run. The reference checker needs the paired checkout and the installed evidence directory. The portal audit also needs the original execution records, Docker image identities and local runtime files.

```powershell
$python = ".\.venv\Scripts\python.exe"
$spell = "..\openbexi_spell_plugin"
$run = ".qualification\compliance-20261213"
& $python "$spell\conformance\check.py"
& $python scripts\check_language_244.py "$run\language2"
& $python scripts\check_language_244.py "$run\language2" --adapter "$run\adapter\limitprobe\dec13spellvalidation"
```

The first two commands passed. The last command checks the four individual worker results. Its nonzero exit records the outstanding delivery failures. The reference checker uses the upstream label `v0.5` for the inherited 2.4.4 language gate. The separate v0.8 release checker applies all eleven groups.

For a fresh renewal, use the companion distribution runner's complete 61-suite result, its matching image build, the independent build pair and the two directories produced by [restoring the archive](restore_captures.py). The archived object store and raw local runs are external inputs. The index alone cannot reconstruct the archive. Use both test environments on CPython 3.13. The first full renewal produced 44 reports. Three producers needed the plugin's pinned `pypdf==6.20.0` to compare the reference pages to the original callable names.

```powershell
$paths = @(
    "$spell\driver_plugin\src", "$spell\server\src", "$spell\src", ".\src",
    ".\.venv\Lib\site-packages", "$spell\.venv\Lib\site-packages"
) | ForEach-Object { (Resolve-Path $_).Path }
$env:PYTHONPATH = $paths -join ";"
& $python scripts\renew_language_244.py --build $imageBuild --native-pair $pair --historical "$mirror\historical" --retained "$mirror\retained" $sequence
```

[Renewal](../../../scripts/renew_language_244.py) stages a new directory and leaves the active allocation untouched. [Installation](../../../scripts/install_language_244.py) takes the printed directory as its sole argument. It requires an unedited allocation, compares every requirement and check to the original mapping, verifies both locations and switches the allocation atomically. The original historical reports remain available. To replay the producer tests, set `SPELL_CAPTURE_MIRROR` to the restored historical directory and `SPELL_LANGUAGE_REPLAY` to the verified report directory.

## Remaining release work

The [publication preflight](preflight.json) evaluated an uncommitted checkout. Its reasons include older delivery results. The local Linux pass above supersedes the older failure count for this source run. An accepted release receipt still needs a fixed candidate and the required environment.

| Group | Evidence still needed |
| --- | --- |
| Services | Partition the Listener, recover stale registrations and race aliases and versions across Contexts. |
| Native runtime | Complete the five-minute prerequisites and both one-hour endurance scenarios with process and resource measurements. |
| Compatibility | Run all four dimensions on the delivered worker. The [adapter comparison](adapter.json) identifies the four reproduced failures. |
| Driver faults | Repeat the original deadlines, acknowledgments and uncertain-effect recovery on the delivered driver under concurrent load. |
| IDE and browser | Record project-level Run and Debug in IntelliJ IDEA and PyCharm on the delivery pair. |
| Compose | Complete the production topology, isolation, worker loss, storage and native command settlement scenarios. |
| Kubernetes | Use independent hosts and storage with enforced network policies. Test node loss, admission, drain and upgrade. |
| Recovery | Demonstrate independent state restoration, authority fencing and native command settlement across hosts. |
| Security | Obtain an independent implementation review and a release-owner decision on open advisories. |
| CI | Meet the 600-second Linux test budget and complete required hosted jobs against the fixed candidate pair. |
| Packaging | Verify new distribution artifacts after all release prerequisites pass. |

No production deployment, real GCS operation or publication took place.
