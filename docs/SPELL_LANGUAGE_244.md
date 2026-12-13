# Testing SPELL 2.4.4 in the local simulator

Use [Timeline](http://127.0.0.1:19444/workspace/timeline/) and choose **Select procedures → Test**. Filter on `lrm_`. Each procedure contains assertions and a short description. Inspect the source before scheduling. Select **Control** for procedures that require an answer or a resume. A monitor can watch the run and read its ASRUN history.

The procedures use the *SPELL Language Reference 2.4.4* dated 3 February 2015. The companion checkout supplies `docs/reference/SPELL - Language Reference - 2.4.4.pdf` and `conformance/inventory.json`. The Server Manual describes the server and its processes. The language tests use the Language Reference for procedure behavior.

## Prompt and telemetry checkouts

Search the **Test** folder for `prompt_checkout` or `telemetry_checkout`. Choose **Preview**, check the target DSS, then choose **Start now**. For an interactive procedure, select its bar on the timeline and open **Control**. Completed sessions show **Procedure output** in the Executor, Monitor and timeline ASRUN panel. The full native trace remains available below.

### Prompt checkout

[The procedure](../src/openbexi_portal/procedures/prompt_checkout.py) checks the returned value and its type for the ten prompt types in section 4.12, pages 70–72, examples 114–118. For each question choose or type the indicated answer and press **Answer prompt**. Use only the sample inputs since the report records answers.

| Steps | Input | Expected result |
| --- | --- | --- |
| P01–P04 | OK, Cancel, OK, Cancel | Single choices and both `OK_CANCEL` branches return True, False, True, False. |
| P05–P08 | Yes, No, Yes, No | Single choices and both `YES_NO` branches return True, False, True, False. |
| P09–P12 | `Orbit42`, `42`, `-3.25`, `2026/12/12 14:30:00` | Text, integer, decimal and a SPELL `TIME` value. |
| P13–P16 | Choose **Survey** each time. | Two keyed lists return `"B"` and `"2"`. The index form returns integer `1`. The label form returns `"Survey"`. |
| P17 | Choose OK at any time. | A zero timeout leaves the prompt open. |
| P18 | Wait at least three seconds, then choose OK. | With no default, the procedure still needs your answer. |
| P19 | Leave the prompt unanswered for five seconds. | The default returns `"A"` for Standby. |

Review [the example report](evidence/spell-checkouts-20261212/prompt_checkout.txt). The procedure lists mismatches and fails at the end if any check failed. The automated test verifies timeout behavior without checking audible alerts.

### Telemetry checkout

[The procedure](../src/openbexi_portal/procedures/telemetry_checkout.py) uses the portal's read-only `ReadAllTLM()` simulator helper. It takes one snapshot from the assigned DSS, checks the 22 base channels plus six pointing channels, and reports extra channels if present. `TM1` and `tm1` are separate identifiers. No commands are sent.

The [example report](evidence/spell-checkouts-20261212/telemetry_checkout.txt) shows the sample value in engineering units, the raw value when available, quality, validity and the UTC acquisition time. The timestamp belongs to the sample. A paused simulator can retain older readings. Zero, False and the empty string are valid values. The procedure lists missing, duplicate and invalid samples, prints the summary, then fails if any check failed.

The linked examples are Chrome runs on the isolated SAT-A test DSS. To repeat the two browser tests, start this dedicated simulator and wait until the workers are ready. Use a machine with Playwright, Chrome and Edge installed.

```powershell
.\.venv\Scripts\python.exe scripts/portal_compose.py --project spell-redesign-check-checkouts --port 19486 --slots 3 up
node scripts/qualify_spell_checkouts.cjs
.\.venv\Scripts\python.exe scripts/portal_compose.py --project spell-redesign-check-checkouts --port 19486 --slots 3 stop
```

## What to exercise

| Procedure | Action and expected outcome | Reference pages |
| --- | --- | --- |
| `lrm_logic` | Verify both inequality spellings and preserve quoted text. | 20–21 |
| `lrm_operators` | Verify precedence, masks, arithmetic and comparisons. | 18–21 |
| `lrm_mapping`, `lrm_sequence` | Check dictionary lookup and missing keys, empty lists, function calls and inclusive bounds. | 17–25 |
| `lrm_utc`, `lrm_formats` | Check absolute and relative time fields and six documented UTC formats. | 32–35 |
| `lrm_delta`, `lrm_rollover` | Verify positive and negative offsets, fractional seconds and the leap-day boundary. | 32–35 |
| `lrm_wait` | Wait in three formats. Each individual delay must last at least 0.95 seconds on a monotonic clock. | 56 |
| `lrm_display` | Check that the warning reaches the ASRUN report. | 68 |
| `lrm_confirm`, `lrm_decline` | Choose **Yes** for the first and **No** for the second. Check the actual Boolean result. | 70–72 |
| `lrm_list`, `lrm_index`, `lrm_value` | Choose **Coast**, **Begin** and **Coast**, respectively. Check the key `B`, integer index `0` and text `Coast`. | 71 |
| `lrm_steps`, `lrm_jump` | Inspect step titles. The jump must reach the next target and skip the intervening branch. | 75–76 |
| `lrm_pause` | Wait for **Resume required**, resume once and confirm the marker order in ASRUN. | 76 |
| `lrm_finish` | Verify successful termination before the unreachable guard. | 76 |
| `lrm_files` | Verify a two-line file in the worker's temporary directory, close it and confirm removal. | 90–92 |
| `lrm_ground`, `lrm_verify`, `lrm_recover` | Read engineering and raw data, combine conditions, test bounds and recover from a missing mnemonic. | 36–46, 59 |
| `lrm_limits`, `lrm_alarm`, `lrm_profile` | Read back warning thresholds, toggle alarms and load the normal simulator profile. | 59–67 |
| `lrm_event`, `lrm_resources` | Inspect an event and notification. Read, update and restore a declared ground resource. | 68–69 |
| `lrm_displays`, `lrm_actions` | Open and close headless simulator displays, request a workspace print and register, toggle and dismiss a user action. | 72–77 |
| `lrm_metadata`, `lrm_defaults` | Check procedure name, parent and step transitions. Change a function default and check that the interface default stays unchanged. | 26–31, 75–81 |
| `lrm_databases`, `lrm_dictionary`, `lrm_imports` | Test SCDB write protection and GDB updates. Save and reopen a user dictionary. Load a maneuver message containing `035` and `0xFF`. | 78–83 |
| `lrm_types` | Verify six data container types, an inclusive range and a list of allowed choices. | 84–85 |
| `lrm_ranging`, `lrm_calibration` | Discover virtual devices, configure a baseband, start and abort ranging or calibration, and check status. | 93–95 |
| `lrm_shared` | Create a unique scope, reject a stale conditional write, update the value and remove the scope. | 95–99 |
| `lrm_memory`, `lrm_lookup` | Compare a golden image, verify the JSON report on disk and check telemetry and command catalog entries. | 100–103 |
| `lrm_exports` | Check resolution of 70 callable names, 72 modifiers and 53 distinct constant names. This checks availability only. | 104–118 |

## What the automated run adds

The [runner](../scripts/qualify_language_244.py) submits fresh drafts to the SAT-A **test DSS** in an isolated Docker project. It requires a single dispatch, the expected revision, terminal state and ASRUN. The 28 automation-only procedures are excluded from the catalog.

* `lrm_abort` and `lrm_failure` must end as `ABORTED` and `ERROR`. The latter must contain the intended assertion.
* `lrm_command`, `lrm_arguments`, `lrm_sequence_tc` and `lrm_freshness` send six declared simulator commands in total. Each operation must have a distinct ID and the five expected acknowledgments in order. The plan tests below declare their own expected operations. Tests without declared commands must have zero sends. The freshness test uses the manual DSS clock and the driver's five-second validity window. A new packet must restore valid telemetry.
* `lrm_suite_python`, `lrm_suite_time`, `lrm_suite_data` and `lrm_suite_files` embed the companion project's original oracle modules as readable source. The four modules run 488, 168, 24 and 36 checks respectively. The time suite controls its UTC input. The data suite clears test scopes. The file controller repairs a missing fixture twice in the assigned worker before choosing **Retry**. Never run those suites in a shared operator project.
* `lrm_adjust`, `lrm_child_arguments`, `lrm_build_recover`, `lrm_prompt_text`, `lrm_prompt_number` and `lrm_prompt_date` check invalid limits, child argument rejection, lookup recovery, text, scientific notation and leap-day input. The separate child launch tests below also run approved procedures.

### Running a child procedure

The direct worker supports `StartProc` on the same satellite, test mode and DSS as its parent. At dispatch the Context pins active, approved revisions. An unambiguous satellite-specific name takes precedence over a shared name. The Context checks approval and scope again when a child opens. A draft, a retired revision or an unapproved change cannot replace the pinned code. Each child gets a native Executor inside the parent's isolated worker. The booking retains its existing controller and lease.

```python
from spell.lang.functions import StartProc

assert StartProc("lrm_logic", args=[["A", 1], ["B", 2]], HandleError=False)
assert StartProc("BUS/status_check", Automatic=False, Blocking=True, HandleError=False)
```

The second call waits for **Resume**. A procedure marked manual cannot be started automatically. Prompts and pauses use the existing session controls. `Blocking=False` lets the parent continue while the child runs. The booking stays open until the worker has collected the child's terminal result. `Visible=False` hides the live line. The audit still records the revision and outcome. The worker accepts one live child and at most 16 launches per booking. It rejects nested launches and ambiguous names.

The original five probes are `lrm_child_exec`, `lrm_child_manual`, `lrm_child_async`, `lrm_child_reopen` and `lrm_child_fault`. The failure test answers **No** to the simulated commissioning prompt, catches the child's error and opens a second child. The checker matches parent launches, pinned revisions and child ASRUNs.

Four additional `lrm_probe_child_*` cases install an approved SAT-A override in the isolated test project. The short name `pass_report` selects the SAT-A revision. The explicit paths `Test/pass_report` and `Validation/pass_report` select the shared and SAT-A revisions respectively. The tests compare these choices with actual launch records, verify numeric and string arguments, check a manual start and a nonblocking return, and handle an aborted child and a failed child before a successful launch.

### Interrupting a wait

In the test Executor, choose **Interrupt wait** while `WaitFor` is active. Select **Complete wait and pause** to let the interval expire or **Skip wait and pause** to end it early. Both choices require **Resume** before the next instruction. The [browser capture](evidence/spell-portal-coverage-20261213/chrome-wait.png) shows the available controls. The test runner checks both paths against elapsed time and the recorded sequence of controller actions.

### Scheduling and command blocks

The seven automation probes exercise grouped and blocked commands, repeated names, invalid block flags, load-only operation, time tags and recovery after a rejected delay. They use the private GENERIC simulator. Avoid running these checks on a shared timeline.

| Request | Behavior and evidence |
| --- | --- |
| `SendDelay` and `ReleaseTime` | A single command can wait for the simulator release time and then its ground delay before admission. Waiting never advances a paused DSS. |
| `Time` | The native driver carries the onboard time in the binary command. The clock test observes four acknowledgments, advances the manual DSS clock and requires the final execution receipt. |
| `LoadOnly=True` | Transport and loading must succeed. The payload state must remain unchanged. |
| `Group=True` | One uplink group prevents interleaving. Each member has its own transport receipt. The group must acknowledge closure. |
| `Block=True` | One encoded frame carries all elements. The DSS admits the complete frame in one transaction. Two ordinary members produce one shared transport and eight later receipts. Execution outcomes remain individual. There is no rollback of effects after admission. |

The simulator admits up to 16 elements per plan. The scheduled part inside the DSS is limited to ten seconds of simulated time, with a twelve-second response budget. The outer ground wait can be longer. A partial reply cannot establish success. A missing plan outcome leaves the session on hold for controller review and never causes an automatic resend.

## Runtime boundaries

On Compose startup [portal_driver.py](../scripts/portal_driver.py) applies and verifies the companion driver's integration recipes in a content-addressed directory under `.session/spell-driver`. The worker mounts the result read-only. The original native executor uses a private loopback RPC connection. The Context selects the assigned simulator and journals each command before sending it. The driver validates the catalog identity, simulator epoch, packet sequence and original acquisition time. A local projection used by a UI animation cannot refresh an old packet.

The shared-data blackboard persists per satellite, simulator destination and test mode. The Context applies conditional writes inside a database transaction and recognizes repeat deliveries. Ground resources, simulator display state, injected parameters, limits, ranging, memory images and user dictionary files are private to one worker session. Closing a procedure removes those private files. This profile has no real ground-system connection.

## Source handling

The [procedure catalog](../src/openbexi_portal/language_cases.py) and the test harness share the same source. Git and ASRUN retain the original text. At validation and execution the [language adapter](../src/openbexi_portal/language.py) converts the adjacent `<>` operator to `!=` for CPython 3.13. It leaves string contents, comments and source positions intact. Prefer `!=` in new code, as recommended on page 21.

The validator checks normal Python compilation and selected SPELL constraints before saving and again in the worker. `Step` needs a literal string identifier. A literal `Goto` must target a `Step` within the same function and loop scope. `DisplayStep` can use a dynamic label and does not define a jump destination. Dynamically determined jumps still depend on native runtime checks.

**Open interpretation.** Page 33 specifies UTC. Example 29 on page 35 associates `2006/04/02 20:32:34` with `1144002754` seconds since the Unix epoch. Interpreted as UTC, the value is `1144009954`. The two differ by 7,200 seconds. `lrm_utc` uses the UTC rule and checks the calendar fields separately. Record an authoritative resolution before claiming agreement with the example.

## Reproduce the checks

Use CPython 3.13, the IDE and SPELL plugin as sibling checkouts and the local [Docker images](SPELL_PORTAL_SIMULATION.md#launch). Use a fresh project for each campaign. The last four cases need the original shared library and create a test-only SAT-A override using two distinct simulated accounts. This review exercises the application workflow. It does not provide independent release approval.

```powershell
$stamp = Get-Date -Format yyyyMMdd-HHmmss
$run = ".qualification/language-$stamp"
$project = "spell-redesign-qa-$stamp"
$python = ".\.venv\Scripts\python.exe"
& $python scripts/portal_compose.py --project $project --port 19478 --slots 3 up
if ($LASTEXITCODE) { throw "Test project failed to start" }
try {
    & $python scripts/qualify_language_244.py --project $project --output $run
    if ($LASTEXITCODE) { throw "A native case or candidate check failed" }
    & $python scripts/check_language_244.py $run
    if ($LASTEXITCODE) { throw "Evidence verification failed" }
} finally {
    & $python scripts/portal_compose.py --project $project --port 19478 --slots 3 stop
}
```

The runner requires the pinned PDF, inventory and Docker image IDs. It checks the integrated driver directory and records the hashes of the portal's Python files before and after the run. A fresh campaign runs 141 procedures. The harness requests a zero-delay booking with 15 seconds of start tolerance for slot recycling. It checks that the scheduler honored the window. Use `--cases lrm_child_exec lrm_atomic_block` for a focused diagnostic.

The [71 additional procedures](../scripts/language_244_extension.py) run only in the qualification harness. They exercise the remaining 371 IDs. They include real packets from a manually stepped test DSS, operator choices, ordered command receipts, limits, ranging, memory operations, dictionaries and child procedures. Some tests inject errors into a private worker to verify the response. They do not change the catalog visible in a normal installation.

The [audit](../scripts/check_language_244.py) requires the complete set, checks source and report hashes and compares the command receipts with the declared operations. For disjoint sets on an identical build, use `--additional <directory>`. Duplicate procedure names and execution IDs, changed modules, absent receipts and a different driver are rejected. The audit writes `requirements.csv` and `allocation.json` and invokes the companion checkout's conformance checker unchanged. To include the four preserved delivery checks, supply `--adapter <attempt-directory>`. This verifies the image IDs, client, procedure and report hashes and each result. A normally terminated process can still contain failed checks. A failed delivery check gives the combined audit a nonzero exit code.

## What remains open

The [portal campaign](evidence/spell-portal-coverage-20261213/README.md) exercised all 763 IDs through 141 procedures. The [portal matrix](evidence/spell-portal-coverage-20261213/requirements.csv) maps each ID to its contributing procedures. The [reference revalidation](evidence/spell-portal-coverage-20261213/revalidated.json) verifies four evidence dimensions per requirement. A portal exercise can cover just one of those conditions.

1. Extend individual portal exercises to all four dimensions for command and alarm policies, UI choices, timing boundaries and exception paths. The [nine fault cases](../tests/test_portal_language_execution.py) cover incomplete replies, interruption before the second release, a failed second member and a Context exit after the DSS completed both effects. Recovery after a host failure still needs validation.
2. Test child interruption across host loss, simultaneous or nested children, additional argument types and visibility in a separate client. The direct worker currently supports one live child per parent and one level of nesting.
3. Preserve the [reference decisions](evidence/spell-compliance-20261213/README.md#language-evidence) when testing the delivered runtime. Page 99 uses `ClearSharedDataScope` in prose and `ClearSharedDataScopes` in its signatures. The appendix on page 104 lists `CompareMemoryImage` and page 101 calls `CompareMemoryImages`. The reference tests use the documented plural forms and the UTC rule above. These interpretations should be visible to anyone comparing a procedure to the manual.
4. Resolve the four [delivery failures](evidence/spell-compliance-20261213/adapter.json) for named limits, ranging, memory images and scheduled commands. Run the full positive, boundary, failure and recovery matrix through the same delivered worker and Context. Keep the original resource permissions, deadline checks and recovery requirements in force.

These tests cover a simulated GENERIC environment. Real ground-system adapters require separate validation.
