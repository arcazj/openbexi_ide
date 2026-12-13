# SPELL 2.4.4 language results for the local v0.8 simulator

**Qualification remains open.** The December 12, 2026 run in New York finished on December 13 UTC. Every one of 58 native procedures produced the expected result. They cover part of the reference. The [requirement matrix](requirements.csv) includes all 763 IDs, page references, linked tests and historical evidence status. The [run summary](summary.json) records the build, inputs, result hashes, changed dependencies, procedure outcomes and operation IDs.

## Native results

| Check | Observed |
| --- | --- |
| Procedure outcomes | 56 finished, one intentional abort, one deliberate assertion error |
| Published catalog | 42 examples in the Test folder |
| Original contract modules | Python 488, time 168, shared data 24, files 36. All 716 checks passed within four of the 58 procedures. |
| Simulator effects | Six declared commands. Each produced five ordered receipts. All other tests had no commands. |
| Telemetry | The native driver accepted a fresh sample, rejected an expired sample and recovered with a new packet. |
| File repair | The controller repaired the missing test file on both prompts. The native procedure retried and read the expected content. |
| Separate portable compatibility suite | 241 passed. These are preparation and RPC tests in the companion checkout. |
| IDE regression tests | 140 passed. The focused run added 14 bridge cases and repeated four evidence tests. |
| Browser package | Chrome and Edge each loaded eight offline pages without errors and found the published language catalog. |

A successful test can verify just one part of a requirement. For example, the only `StartProc` test rejects malformed input before launch. The Python suite includes migration checks for earlier spellings. Separate procedures test `<>` in a procedure, `has_key` on a SPELL database, and `035` as a database integer. The exported-name check does not contribute additional requirement IDs.

| Category | Probed | Inventory | Without a direct probe |
| --- | ---: | ---: | ---: |
| Commands | 7 | 66 | 59 |
| Common behavior | 22 | 66 | 44 |
| Data | 58 | 94 | 36 |
| Files and resources | 44 | 45 | 1 |
| Procedure flow | 11 | 51 | 40 |
| Limits | 21 | 70 | 49 |
| Observation and waiting | 18 | 104 | 86 |
| Python | 122 | 122 | 0 |
| Ranging, memory and lookup | 19 | 43 | 24 |
| Time | 42 | 42 | 0 |
| User interaction | 16 | 60 | 44 |
| **Total** | **380** | **763** | **383** |

## Evidence and release decision

The [runner](../../../scripts/qualify_language_244.py) issued 52 procedures on `spell-redesign-check-language` and six additional procedures on `spell-redesign-check-suites`. Both projects used the same Docker image IDs, driver fingerprint and portal Python source hashes. The six additional procedures covered limit adjustment, invalid child arguments, command lookup recovery, and text, numeric and date input. Execution IDs and operation IDs are unique. Earlier diagnostic attempts are excluded.

The [audit](../../../scripts/check_language_244.py) accepted those procedure records and rejected the inherited allocation. All 47 reports have changed inputs affecting 763 entries. The upstream check stopped at `source_port/legacy_compare_syntax.py`. Historical checks remain separate from the new simulation evidence. The release still needs fresh positive, boundary, failure and recovery evidence on one candidate and the other release gates.

Raw ASRUN records remain in the local `.qualification/language244/full` and `supplement` directories. The [language guide](../../SPELL_LANGUAGE_244.md) describes how to reproduce the campaign as a single run. To audit these existing records from the IDE checkout, run

```powershell
.\.venv\Scripts\python.exe scripts/check_language_244.py .qualification/language244/full --additional .qualification/language244/supplement
```

The current audit returns exit code 1 for the stale evidence. No real spacecraft or external ground adapter was involved.
