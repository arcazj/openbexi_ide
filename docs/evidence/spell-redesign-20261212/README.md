# SPELL v0.8 simulator qualification · December 12, 2026

**Release decision — HOLD.** All 40 scenario IDs were exercised. **34 passed the local checks and six remain incomplete.** The release also requires every group below to pass on an immutable pair. This is an engineering test record for a working tree, with focused retests after changes. Neither the historical browser workflow nor this simulator campaign qualifies a production build.

[All 40 case results](cases.md) · [Machine-readable ledger](ledger.json) · [Architecture review](../../SPELL_PORTAL_ARCHITECTURE.md) · [Launch and operator guide](../../SPELL_PORTAL_SIMULATION.md) · [Acceptance brief](../../../prompts/spell-v0.8-portal-redesign-and-qualification.md)

## Tested installation

- The new profile runs from IDE `d349c52d57a79992c6e227a531af54f9c9a603d4` plus uncommitted changes. The local SPELL checkout is `6bb3edb39a56d74976642bce3ea131b18f7212d7` with seven workflow reference fixes. The previously installed images contain IDE 1.2.2 and SPELL server 0.8.0 from the earlier pair. Read-only mounts supply the redesigned service and resolver. The newly built wheel was inspected separately.
- Windows 11 build 26300, Python 3.13.15, Docker 29.10.1, Linux amd64, eight CPUs and 8,322,002,944 bytes available to Docker. The service container reports Python 3.13.14. The native worker uses the CPython 3.13 family. The ledger includes image IDs, baseline wheel hashes, source and lock hashes, actual browser versions and UTC observations.
- Playwright 1.62.1 drove installed Edge and Chrome using separate headless contexts. The final browser campaign used Edge 159.0.4402.55 and Chrome 158.0.8127.108. Earlier receipts include a previous Edge build. The extracted portable ZIP loaded all eight direct routes with networking disabled in both browsers. Five connected pages opened on port 19444. The smoke check found SAT-A and SAT-B healthy with ten free workers and no bookings.
- Local credentials, production credentials and engineering review are distinct concerns. The local administrator password was rotated and restored in isolation. Independent review in the application was exercised with a second account. This does not substitute for an independent security review.

## What the evidence shows

| Scenario | Observed result |
| --- | --- |
| RUN-01–04 | The server and both browsers each exercised 18 combinations of time, mode and observer. Dispatch after the due time ranged from 11 to 396 ms in Edge and 20 to 511 ms in Chrome. Each browser verified immediate tab closure before dispatch for both modes. The initial manual pause had no DSS effect. A duplicate Resume or prompt response advanced only once. |
| RUN-05 | A test relay dropped the reply after the simulator accepted the command. Operation `c3c817df-f2d2-400d-a3b6-3c3e5902ca05` was recovered from five matching receipts. The count rose from three to four. The same execution survived restart and required acknowledgment and Resume before the prompt. |
| RUN-06–10 | Per-account notices survived restart. Timed races covered changes before, near and after the due instant. A held resource blocked the competing window. The original 22 scenarios and 107 records were replayed, including the ten-minute Antenna-1 adjustment. |
| CTRL-03, CTRL-04, CTRL-06 | Both browser channels mixed polling and WebSocket admission. Duplicate tabs shared a seat. A third identity received no protected events. Limits survived a restart. Two waves of ten native runs completed. The last race of 100 immediate requests produced one dispatch after 420 ms and 99 conflicts. |
| CTRL-07, CTRL-08 | A killed worker retained one uncertain reservation without retry. The independent witness remains absent. Completed, aborted, failed and cancelled sessions reopened. A deliberately incomplete replay displayed a gap. Replay left execution IDs and simulator counters unchanged. |
| DEV-01–04, DSS-01–04, ADM-01–02 | Independent review, revision rollback, simulator separation, sharing revocation, dynamic satellite registration and retirement passed locally. SAT-A's command count rose once with SAT-B unchanged. Stale and duplicate browser telemetry responses were injected and discarded. |
| OPS-04 | The developer test and scheduled booking pinned Git revision `7eebda2a6a71ebfdacae3e0bb01899427c534de7`. The scheduled booking `28547047-f529-4094-9661-0df658e12fc3` ran as execution `1aae88d7-cbae-4143-a6bb-6afaed144090`. The controller and two monitors received the same ASRUN. The operator exercise used separate HTTP identities. Browser actions were tested in the companion journeys. |

## Eleven mandatory groups

The historical decisions appear separately in `../openbexi_spell_plugin/docs/v0.8/RELEASE_GATES.json`. The prior failures remain unresolved until the original workloads pass. NOT RUN below means that only a subset of the required deployment matrix ran. BLOCKED identifies missing prerequisites or incomplete evidence. The CI failure is measured on this host.

| Group | Decision | Evidence and next step |
| --- | --- | --- |
| Services | NOT RUN | Satellite processes and Listener restarts worked locally. Complete partitions, stale registrations, alias and revision races with the deployed service. |
| Native family | BLOCKED | The local worker uses a smaller ASan quarantine for capacity. Restore installed readiness and run both original 45 s and 300 s scenarios before the two 3,600 s trials. Preserve 64 MiB growth, 1,792 MiB peak, 2 GiB cgroup, zero swap and OOM events, continuous process sampling and original sanitizer settings. |
| Legacy compatibility | BLOCKED | Resolve missing fixtures and the inherited limits, ranging, memory and scheduled-command failures. Reconcile 241 portable checks, telemetry-conditioned starts and all four dimensions for each of 763 IDs against the final pair. |
| Driver faults | BLOCKED | The GENERIC path and fault double passed locally. Reproduce the original delivered-driver bursts under 2 s and 3 s deadlines with 1.5 s heartbeats, blocked writes and in-flight handoff. |
| IDE and browser | BLOCKED | UI-03 lacks production provisioning. UI-05 covers both themes at 1440, 720 and 390 px with limited keyboard checks. Native 200% zoom and full keyboard and AA review are outstanding. Verify installed desktop, IntelliJ IDEA and PyCharm workflows. |
| Docker Compose | NOT RUN | Complete the deployment-wide disk-full, witness, isolation, storage restore and rollback trials. A shared-host simulation cannot prove independent failure domains. |
| Kubernetes | BLOCKED | Supply representative independent hosts and enforced NetworkPolicy. Verify admission, loss, drain, upgrade and rollback under load. |
| Recovery | BLOCKED | Restore and fence stale authority on an independent host. Reconcile uncertain effects and reservations before reissuing capacity. |
| Security | BLOCKED | Obtain independent review of the delivered system, credential isolation and dependencies, and release-owner decisions on advisories. |
| CI | FAIL | Linux passed 1,847 tests in **897.88 seconds**, exceeding the original 600 s limit by 297.88 seconds. The required hosted runs for the final pair are absent. |
| Packaging | BLOCKED | Local wheel contents and ZIP bytes matched. Reproduce approved releases, licenses, provenance, clean installs, upgrades, rollback and download verification across platforms. |

The companion repository's `scripts/check_v08_release.py` returned exit code 1 with `full_v08_qualified=false` and `eligible_for_publication=false`. It identified local changes and eleven unqualified gates. The ledger retains its output under `publication_preflight`. This preflight uses the companion manifest's IDE pin. The new local overlay still requires a paired release build.

Real spacecraft connections were disabled. Each real GCS adapter needs separate v1.0 validation. No release, external publication or production migration took place.

## Regression history

The initial Linux run had 1,846 passes and one IDE checkout alignment failure in 793.75 seconds. Seven workflow references were aligned to the sibling manifest's `8180b2a2` pin. The complete rerun had zero failed or skipped tests but exceeded the time budget. This pin still identifies the prior IDE candidate. A final paired commit must replace it for hosted qualification.

The initial Windows run had 308 passes, 31 skips and a failure in the test that counted multiline decorators. After fixing the test and supplying the exact Docker runtime image, the full rerun had **317 passes and 23 skips in 861.74 seconds**. The 13 namespace and nine reaping cases require Linux. The Windows account could not create symlinks. All 23 tests passed separately in Linux in 2.70 seconds. Windows symlink behavior remains unverified. A later focused check had **31 passes** including the acknowledgment regression.

Earlier failures included native startup pressure, two immediate admissions after a missed window, heartbeat contention, an incorrect assumption about scenario-wide acknowledgment numbering, a missing DSS outage reason and an uncertain SAT-B delivery on a loaded host. The fixes included limiting concurrent cold starts, batching heartbeat writes and serializing booking writers. The uncertain run remained fenced. A separate isolated trace passed, which does not settle that earlier outcome. Later tests caught a stale native status replacing an acknowledgment hold and a transient automatic-start pause generating an extra notice. Dedicated retests passed. The ledger preserves initial failures alongside selected results. An invalid case name stopped the `finalB` invocation before assertions. Its log is retained separately.

## Reproduction and receipts

The [operator guide](../../SPELL_PORTAL_SIMULATION.md) lists image prerequisites and build commands. Use an isolated workstation, exact pinned images and fresh Compose names. Avoid reusing a populated project for a clean run. The commands below use example ports from this campaign. Keep the operator's `spell-redesign` project on 19444 separate. The harness can interrupt workers, stop DSS and restart the test portal.

```powershell
$python = '.\.venv\Scripts\python.exe'
$out = '.qualification/recheck'
$env:PYTHONPATH = 'C:\projects\openbexi_spell_plugin\server\src'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:OPENBEXI_EXECUTION_TEST_IMAGE = 'sha256:280f64d0d798d06691354131d292e4fddd7a227c5f03381b8d70cdae501322dd'
New-Item -ItemType Directory -Path $out
& $python -m pytest -q -p no:cacheprovider --basetemp="$out/pytest-ide" tests --junitxml="$out/windowsFinal.xml"
& $python -m pytest -q -p no:cacheprovider --basetemp="$out/pytest-contracts" tests/test_portal_redesign.py tests/test_timeline_resolver.py --junitxml="$out/contracts3.xml"
& $python scripts/portal_compose.py --project spell-redesign-check8 --port 19457 --slots 10 up
& $python scripts/qualify_spell_portal_load.py --redesign --project spell-redesign-check8 --port 19457 --output "$out/candidate" --cases CTRL-06 RUN-01 RUN-02 RUN-03 RUN-04 RUN-07 RUN-08 RUN-09 RUN-10 DSS-01 DSS-02 DSS-03 DSS-04 UI-03 UI-04 CTRL-02 CTRL-03 CTRL-04 CTRL-01 CTRL-05 CTRL-09 DEV-01 DEV-02 DEV-03 DEV-04 ADM-01 ADM-02 OPS-01 OPS-02 OPS-03 OPS-04 CTRL-07
& $python scripts/portal_compose.py --project spell-redesign-check8 --port 19457 --slots 10 stop
& $python scripts/portal_compose.py --project spell-redesign-check-ack --port 19456 --slots 3 --drop-ack up
& $python scripts/qualify_spell_portal_load.py --redesign --project spell-redesign-check-ack --port 19456 --output "$out/alerts2" --cases RUN-06 RUN-05 RUN-02 RUN-03 RUN-04
& $python scripts/qualify_spell_portal_load.py --redesign --project spell-redesign-check-ack --port 19456 --output "$out/race1" --cases RUN-08
& $python scripts/portal_compose.py --project spell-redesign-check-ack --port 19456 --slots 3 --drop-ack stop
& $python scripts/portal_compose.py --project spell-redesign-qa --port 19446 --slots 3 up
& $python scripts/qualify_spell_portal.py --redesign --output "$out/browserCandidate"
& $python scripts/qualify_spell_portal.py --redesign --presence --output "$out/presence"
& $python scripts/portal_compose.py --project spell-redesign-qa --port 19446 --slots 3 stop
```

The [Linux foundation runner](../../../scripts/qualify_redesign_foundation.ps1) takes `-OutputDirectory` and `-BrowserWheels`. It archives tracked SPELL sources, overlays the checkout workflow pins, installs the offline wheels and runs the unfiltered server tests in an isolated container. This campaign used `F:\openbexi-builds\qualification-20261122\public-launch\browser-wheels`. The platform-specific follow-up used the same pinned builder with `python -m pytest -q -p no:cacheprovider tests/test_process_pid_namespaces.py tests/test_process_reaping.py tests/test_editor_productivity.py::test_project_escape_symlink_is_not_indexed --junitxml=/receipts/platform-skips.xml`.

Raw records remain under the workstation's ignored `.qualification/redesign-v08/`. Each service run has `results.json`, `events.jsonl` and individual `<booking-id>.json` files for captured terminal details. Browser receipts include `browser.json`, timing records and screenshots. XML and logs retain diagnostics. The ledger records the case, seed, evidence line numbers, timestamps, hashes and available actor, revision, booking, execution and command IDs. Its `attempts` field preserves earlier outcomes. No worktree snapshot is asserted to be an immutable build.

Run `python scripts/report_spell_redesign.py` on the original receipt tree to rebuild the summary. The dated defaults select `candidate`, `alerts`, `alerts2`, `race1` and `timing` in that order, with `browserCandidate` and `presence` as required browser phases. The latest selected phase replaces its earlier result, including any failure. `alerts` supplies the independent HTTP monitor race. `alerts2` supersedes the notification failure. `timing` repeated the full dispatch and load matrices on a fresh ten-slot project after the worker correction. The report also reads `platform.json`, `deployment.json`, the local wheel, ZIP and source trees. Keep the original receipts intact when running another campaign.
