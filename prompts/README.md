# OpenBEXI project prompts

Start with [Redesign the SPELL portal and qualify v0.8](spell-v0.8-portal-redesign-and-qualification.md). It specifies the proposed behavior and tests. For the currently deployed version, see the [operator guide](../docs/SPELL_BROWSER_PORTAL.md) and [qualification status](../docs/CURRENT_STATUS.md).

| Review the proposed changes | Open |
| --- | --- |
| Server design and v1.0 GCS boundary | [Architecture and deployment](spell-v0.8-portal-redesign-and-qualification.md#architecture-and-deployment) |
| Automatic starts, manual pauses and session warnings | [Execution rules](spell-v0.8-portal-redesign-and-qualification.md#scheduling-execution-and-controller-presence) · [Timeline preview](references/timeline-inspector.png) |
| Operator, simulator, recovery and deployment tests | [Deep qualification cases](spell-v0.8-portal-redesign-and-qualification.md#8-run-the-deep-qualification-tests) |

## Earlier instructions

| Prompt | Scope |
| --- | --- |
| [Browser portal and scheduling](prompt-spell-browser-portal-scheduling-qualification.md) | The original two-satellite workflow, scheduling rules, control transfers and browser acceptance cases |
| [November 22 joint qualification](prompt-ide-spell-qualification-2026-11-22.md) | Candidate selection, native execution and compatibility evidence |
| [IDE 1.2.1 and SPELL v0.8](prompt4ide-v1.2.1-full-spell-v0.8-qualification.md) | Published baseline and full qualification procedure |
| [SPELL v0.8 qualification continuation](prompt4v0.8-qualification.md) | Earlier checkpoints, archive recovery and evidence locations |
| [IDE engineering master prompt](openbexi_ide_master_prompt.md) | Original project requirements and development handoff |

The earlier prompts describe their own versions and working directories. Resolve IDE prompt filenames in this directory. Run project commands from the repository specified in each prompt.
