# SPELL 2.4.4 language coverage · December 13, 2026

**The integrated portal exercised 763 of 763 requirements.** All 141 procedures produced the specified result on the SAT-A test DSS. The reference checker separately accepted all 47 rebuilt reports. The [v0.8 release remains on hold](../spell-compliance-20261213/README.md).

| Question | Result | Inspect |
| --- | --- | --- |
| Which requirements did the portal exercise? | 392 in the original set and 371 additional IDs, with no overlap between sets | [Requirement, page and procedure matrix](requirements.csv) |
| Did every assigned procedure pass? | 138 finished, two aborted as expected and one deliberately returned an error | [Portal records](portal.zip) and [allocation](allocation.json) |
| Does each requirement retain four reference checks? | All 3,052 assignments matched. The checker verified 570 distinct inputs. | [Hashes and results for all 47 reports](revalidated.json) |
| Did the regression tests pass? | 222 Windows tests and 231 companion tests passed with no skips | [Portal and executor tests](windows.xml.gz) and [conformance tests](revalidation.xml.gz) |

## Portal execution

The [runner](../../../scripts/qualify_language_244.py) used three isolated Docker projects with the same image IDs, integrated driver fingerprint and portal Python source hashes. The archive preserves the 70 original procedures, 67 additional procedures and four child-library tests. Each directory contains its own `language.json`, the observed source, events, ASRUN and any command receipts. The separate approval trial for the child fixture is excluded from the 141. An earlier run spanned a source change and was excluded. The original 70 ran again on the corrected build.

The [additional procedures](../../../scripts/language_244_extension.py) exercise telemetry sampling, named limit profiles and alarms, prompt choices and timeouts, ranging, memory image operations, timed commands, error handling, dictionaries and procedure flow. Some cases create a controlled fault inside a disposable worker. The assertions check the response and any simulator effects. The audit requires every contributor when several procedures cover one requirement. It checks the requested and executed source, execution identity, dispatch window, terminal status, controller actions and receipts.

Two expected aborts cover an explicit abort and an automatic failure policy. The deliberate Python error checks that the executor reports the rejection. The four child tests verify revision selection, argument transfer, manual and nonblocking starts, an aborted child, a failed child and a successful follow-up. An early test exposed an alphabetical lookup that selected the shared revision over the satellite revision. Duplicate names now resolve through the short name pinned at dispatch. Explicit folder paths remain accessible. Ambiguous short names are rejected.

[Chrome](chrome.json) and [Edge](msedge.json) both interrupted a live wait, skipped it and resumed to completion on the test DSS. A separate native case allowed the original interval to expire before resuming.

![Interrupted test wait, highlighted source line and available controls](chrome-wait.png)

## Reference revalidation

The [renewal tool](../../../scripts/renew_language_244.py) rebuilt all 47 reports from the [existing native sequence](../spell-compliance-20261213/language.json), including its retained historical inputs. The 61 suites supplied 2,157 native checks. The sequence was reused for this revalidation. The 141 portal procedures and both regression test groups ran again.

The [comparison](../../../scripts/revalidate_language_244.py) rehashed the suite results and checked the original allocation, runtime identity and report dependencies with the companion project's unchanged checker. Forty-five rebuilt files were byte-identical to the installed versions. The command and common aggregates cite `command_display_composed.json` by its installed path. Applying that path change while preserving the dependency hash reproduced both installed digests. The checker rejected each of 47 separately altered report copies and accepted the restored set. The active allocation was left in place.

## Reproduce

Follow the [local setup and full run](../../SPELL_LANGUAGE_244.md#reproduce-the-checks). To audit the captured executions with the same checkouts, images and prepared driver, run the following from the IDE repository.

```powershell
$source = "docs/evidence/spell-portal-coverage-20261213"
$dest = ".qualification/recheck-" + (Get-Date -Format yyyyMMdd-HHmmss)
Expand-Archive -LiteralPath "$source/portal.zip" -DestinationPath $dest
.\.venv\Scripts\python.exe scripts/check_language_244.py "$dest/original" --additional "$dest/extension" --additional "$dest/children"
```

Running the audit from the extracted archive reproduced `allocation.json` and `requirements.csv` byte for byte. In separate disposable copies the audit rejected a missing named-limit procedure, omitted wait controls, a changed child revision and an altered ASRUN.

To compare another complete renewal, supply the newly staged directory and the native sequence result. The comparison requires the original producer inputs and suite logs on disk.

```powershell
.\.venv\Scripts\python.exe scripts/revalidate_language_244.py $stage $sequence --output "$dest/revalidated.json"
```

## Scope

The portal result means every reference ID has at least one verified exercise. The four dimensions per requirement belong to the native reference checker. Its historical release label is `v0.5`. The portal uses an integrated GENERIC simulator driver. The [four separate delivered-worker failures](../spell-compliance-20261213/adapter.json) for named limits, ranging, memory images and scheduled commands remain open. The tests establish no real GCS compatibility or independent release approval.
