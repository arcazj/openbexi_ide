# Reproducing the local SPELL checks

Use the [launch and roles guide](../../SPELL_PORTAL_SIMULATION.md) for prerequisites, TLS material, service images, offline URLs, backups and the operator stack. Run the commands from the IDE checkout in PowerShell with its Python 3.13 virtual environment and Docker Desktop in Linux mode. Browser tests require Edge, Chrome, Node, Playwright and axe-core. The test host used Playwright 1.62.1 and axe-core 4.10.3.

Use a fresh output directory and empty test volumes for a new campaign. The runs below book work, change QA credentials, stop containers and simulate failure. Do not point these tests at the operator deployment. The harnesses check the mapped loopback port. Stop a completed test project using its original Compose arguments with `stop`. This preserves its volumes. Run the fault and load campaigns separately from timing-sensitive browser checks.

## Deployment map

| Compose project | Port | Slots | Options and purpose |
| --- | ---: | ---: | --- |
| `spell-redesign-check-mission` | 19461 | 3 | Exercises, TLM pins, zoom, storage and service subsets |
| `spell-redesign-check-secure` | 19462 | 2 | `--secure` with a separate directory containing a server key, trusted loopback certificate and unique bootstrap credential |
| `spell-redesign-qa-maneuvers` | 19463 | 3 | Browser journeys and timed presence |
| `spell-redesign-check-ack-mission` | 19464 | 2 | `--drop-ack` for RUN-05 and RUN-06 |
| `spell-redesign-check-qualification` | 19465 | 10 | Primary service suite |
| `spell-redesign-check-waves` | 19466 | 10 | CTRL-06, RUN-01 and service reruns |
| `spell-redesign-check-end` | 19467 | 3 | Final provisioning and operations reruns, followed by CTRL-07 |

## Service and browser commands

Create each project with `scripts/portal_compose.py --project NAME --port PORT --slots COUNT [options] up`. The earlier local runs used the output root `.qualification/mission-v08`. The [ledger](ledger.json) stores every service invocation as an argument array under `service_runs`, including the project, port, ordered case list, seed, start time and corresponding output directory. Each `results.json` contains individual case results. Each `events.jsonl` includes the operation timeline. Read the remaining conditions even if the local portion succeeded.

```powershell
$py = '.\.venv\Scripts\python.exe'
$r = '.qualification/mission-repeat'
& $py scripts/portal_compose.py --project spell-redesign-check-mission --port 19461 --slots 3 up
& $py scripts/qualify_maneuvers.py --output "$r/attempt3"
node scripts/qualify_portal_telemetry.cjs "$r/pins3"
node scripts/qualify_portal_accessibility.cjs "$r/zoom4"
& $py scripts/qualify_portal_recovery.py "$r/storage1"

& $py scripts/portal_compose.py --project spell-redesign-qa-maneuvers --port 19463 --slots 3 up
$env:SPELL_BROWSER_PORT = '19463'
node scripts/qualify_redesign_browser.cjs "$r/browsers2"
node scripts/qualify_redesign_browser.cjs "$r/browsers5" --presence

& $py scripts/portal_compose.py --project spell-redesign-check-ack-mission --port 19464 --slots 2 --drop-ack up
& $py scripts/qualify_redesign.py --project spell-redesign-check-ack-mission --port 19464 --cases RUN-06 RUN-05 --output "$r/ack"

& $py scripts/portal_compose.py --project spell-redesign-check-secure --port 19462 --slots 2 --secure $env:SPELL_TEST_TLS up
& $py scripts/qualify_portal_tls.py --credentials $env:SPELL_TEST_TLS --output "$r/secure.json"
```

Set `SPELL_TEST_TLS` to the private directory before the TLS commands. The relay discards a reply after a real simulation effect. Restore a fresh relay before a repeat. A fresh simulator may initially have its payload disabled. In that case `survey_sweep` issues ten commands including three enable/disable pairs. The runner checks the initial state and accepts only the corresponding total.

The KinD helper is tied to the isolated `obxqual2211` development cluster and its preloaded images. Check the node identifiers and image hashes in [the helper](../../../scripts/qualify_portal_kind.py) before running it. Run `python scripts/qualify_portal_kind.py deploy OUTPUT`, wait for all seven pods to become ready, then run `test` and `recover` with the same output path. Preserve `manifest.json`, `pods.json`, the process traces, `trace.json` and `restore.json`. Remove only the disposable namespace recorded for that test.

## Source tests and packages

```powershell
$env:PYTHONPATH = 'C:\projects\openbexi_spell_plugin\server\src;C:\projects\openbexi_spell_plugin\src;C:\projects\openbexi_ide\src'
$env:QT_QPA_PLATFORM = 'offscreen'
& $py -B -m pytest -q -p no:cacheprovider "--basetemp=$r/pytest-ide" tests "--junitxml=$r/windows.xml"
& $py -B -m pytest -q -p no:cacheprovider "--basetemp=$r/pytest4" tests/test_portal_missions.py tests/test_portal_redesign.py tests/test_timeline_resolver.py "--junitxml=$r/focused.xml"
& $py -m pip wheel --no-index --no-deps --no-build-isolation --wheel-dir "$r/wheels" .
& $py scripts/package_spell_offline.py "$r/wheels/openbexi_ide-1.2.2-py3-none-any.whl"
& $py -m zipfile -e dist/SPELL-portal-offline-v0.8.zip "$r/offline"
node scripts/qualify_portal_package.cjs $r
& $py ../openbexi_spell_plugin/scripts/check_v08_release.py --output "$r/release-preflight.json"
```

The package check opens the extracted files with the network disabled. It then signs in to the local simulation on port 19444 to read the procedure catalog and sign out. Supply `SPELL_SIM_PASSWORD` if the local password has changed. It makes no bookings.

The [Linux foundation runner](../../../scripts/qualify_redesign_foundation.ps1) uses a pinned image, no network, a Git archive and local workflow overlays. Run it with `-OutputDirectory "$r/linux" -BrowserWheels F:\openbexi-builds\qualification-20261122\public-launch\browser-wheels` or the equivalent approved wheel location. The driver rerun used the same environment with `python -m pytest -q -p no:cacheprovider server/tests/test_native_driver.py --junitxml=/receipts/drivers.xml`. The 23 platform checks ran in that Linux image with the IDE mounted read-only, Qt offscreen and `python -m pytest -q -p no:cacheprovider tests/test_process_pid_namespaces.py tests/test_process_reaping.py tests/test_editor_productivity.py::test_project_escape_symlink_is_not_indexed --junitxml=/receipts/platform-skips.xml`.

Run `scripts/qualify_v08_compatibility.py` from the sibling SPELL checkout. The portable subset receipt for this campaign was `.qualification/v08-compatibility/run-5aafa2e355ec4880a57b073a5a321be9/tests.xml`. The IDE working directory stores a copy as `compatibility.xml`.

## Regenerate this report

The following command reads the retained local files and updates the ledger, the 40-row table and the two screenshots. Use fresh paths and the actual available run names for another campaign. The report includes earlier failures and never grants publication approval.

```powershell
.venv\Scripts\python.exe scripts/report_portal_missions.py .qualification/mission-v08 docs/evidence/spell-maneuvers-20261212 --services ctrl1 candidate ctrl2 ack waves waves2 recovery-final waves3 targetfinal loss ack2 --browser browsers2 --earlier-browsers browsers1 browsers3 browsers4 --presence browsers5 --zoom zoom4 --pins pins3 --missions attempt3 --kind kind1
```
