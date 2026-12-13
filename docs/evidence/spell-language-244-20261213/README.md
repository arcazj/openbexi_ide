# SPELL 2.4.4 simulator evidence, 13 December 2026

**v0.8 remains unqualified.** The portal completed all 70 planned native procedures on a private GENERIC test DSS. They exercised 392 of 763 reference items in 11 categories. The separate rebuild has renewed 17 of 47 inherited reports. The two runs use different installed runtimes and their coverage counts cannot be added.

## What ran on the portal

The [summary](summary.json) binds the manual, inventory, images, driver, worker modules, sources, executions and ASRUNs to the saved run. The [matrix](requirements.csv) lists all 763 reference items and identifies the 371 without a direct probe. Its historical input column describes the original reports in the companion checkout. The [renewal manifest](renewal.json) tracks the separate staging area.

| Test | Observed result |
| --- | --- |
| 42 published examples and 28 additional procedures | 68 finished, `lrm_abort` aborted and `lrm_failure` raised the expected error. All 70 matched their expected outcome in one run. |
| Five new child cases | A parent launched an approved child, waited for manual resume, collected a nonblocking child, reopened a child and recovered after a child failed. The checks match child revisions and recorded outcomes. |
| Seven new command cases | Group, atomic block, repeated name, invalid block recovery, load only, time tag and delay recovery. A two-member block had one shared transport receipt and eight member receipts. The corresponding group had ten member receipts. |
| All simulator operations | 14 operations produced 84 stage receipts. The checker verified identities, order and completion. A load-only operation stopped after two receipts. |
| Six additional fault cases | After an actual two-member DSS execution over local TCP, drop the HTTP reply, omit the second member's receipts or interrupt the Context before recording the result. For both group and block, later delivery attempts left one uncertain entry, required acknowledgment and did not retransmit. |
| Partial execution | The test interrupted a block between members. Both were loaded, the first executed and the second remained pending. Two other cases rejected the second release in a group and a block. The journal preserved the first success, recorded the second failure and allowed a fresh operation. |
| Regressions | 160 tests across the portal and timeline, nine additional fault cases and four renewal guard tests passed. The 21-test execution rerun includes 12 cases from the 160. |
| Development editor | Chrome and Edge checked 51 bundled and 51 live revisions, highlighted corrections beside errors, direct and button application, undo, narrow layouts and offline editing. |

The two earlier runs each had two unexpected outcomes. In the first, `lrm_imports` and `lrm_block_repeat` missed their booking windows. The second missed `lrm_steps` and rejected the operation count or order for `lrm_command`. The final test scheduled zero delay with a 15-second start tolerance. It used fresh bookings and retained all result checks. See `raw_reports` in the summary for all three hashes and failure messages.

[Execution details and limits](../../SPELL_LANGUAGE_244.md) include one active child per parent, no nesting, up to 16 launches per booking and up to 16 command elements per plan. The simulator limits the admitted schedule to ten seconds. Atomicity covers admission of the frame. Individual member outcomes can differ and already executed effects cannot be rolled back.

## Independent evidence renewal

A [later checkpoint](renewal-progress.json) includes 49 verified suites, 23 renewed reports and 265 items that met all four dimensions. The original run and counts below remain the record of the first snapshot. The later checkpoint uses the same reference runtime. Neither snapshot qualifies the new DSS or Development panels.

The historical checker rejected the original 47 reports because their source inputs have changed. [The renewal script](../../../scripts/renew_language_244.py) validates each fresh native report against the runner, log, installed image, source and original contract allocation. It writes new files under `openbexi_spell_plugin/.qualification/language-renewals/`. The companion checker's four dimensions are positive, boundary, failure and recovery. The original reports stay in place.

At this snapshot, 39 native suites supplied fresh results. **198 of 763** items met all four dimensions on the rebuilt reference image and **565 remain open**. The [manifest](renewal.json) names every staged report, its digest, missing suites or previous captures, and failed attempts. The image combines a rebuilt 0.6.0 native source wheel with a 0.8.0 driver wheel. It differs from the portal worker image recorded in [the summary](summary.json). This evidence cannot certify the deployed worker.

* The original runner passed 40 Context startups and 40 prompt startups. Independent case reviews passed all 95 checks across scheduling (30), the command catalog (11), groups (19) and displays (35). The combined review requires its historical command baseline. The 12 send-completion checks and focused child, checkpoint and identity recovery cases also passed.
* Two send-verification attempts passed only five of 18 checks. The first uncertain result occurred at `retries-override:boundary` after 3.722 and 2.871 seconds. The follow-up passed all 18 checks and the same call took 0.041 seconds. This variability remains unresolved.
* The first clean native build succeeded. A second clean build and its retry failed the live Executor reconnect test after a Context crash. The retry also failed the native controller scenario. Running the reconnect test alone reproduced the forced shutdown twice. A closed connection did not establish that the process exited cleanly.
* Twelve original negative captures for six reviews are missing. The database-format and command/display reviews require additional historical files. The two archived child-argument captures matched their original SHA-256 digests. No historical success was used as a new run.
* A full, uninterrupted native regression sequence and independently verified builds are still required by the aggregate checks. Multi-host recovery and an independent security review also remain open for the release. No real ground-system adapter was tested.

## Recheck this snapshot

The local raw run is under `.qualification/language-next/window-run`. While the two background campaigns run, `.qualification/language-next/renewal-progress.json` lists completed suites and points to the latest verified manifest. The portal [run instructions](../../SPELL_LANGUAGE_244.md) create fresh bookings in an isolated Compose project. To recheck the saved run and stage a new snapshot from the original runner's completed work, run the following from the IDE checkout.

```powershell
$q = ".qualification/language-next"
.\.venv\Scripts\python.exe scripts/check_language_244.py "$q/window-run"
$build = (Resolve-Path "$q/images/*/result.json").Path
$folders = 'renewed','direct','uplink','recovery','verify-retry','send-complete','verify-isolated','composition'
$sessions = foreach ($folder in $folders) {
    Get-ChildItem "$q/$folder/*/result.json" -File -ErrorAction SilentlyContinue |
        ForEach-Object { $_.FullName }
}
.\.venv\Scripts\python.exe scripts/renew_language_244.py --build $build $sessions
```

Both commands return nonzero while their respective gates remain open. A new snapshot may include more completed suites than this dated record. Use `--retained <directory>` for original negative captures relocated to files named `<sha256>.json`. Use `--native-pair <path>` only with independently verified native build results. The upstream producers recheck their inputs. An incomplete run cannot serve as a complete sequence.
