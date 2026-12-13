# SPELL v0.8 architecture review

The [README diagram](diagrams/release-package/v08_server.png) defines the target. A shared Listener fronts both satellites. Each has its own Context process, driver selection, worker assignments and controller ledger. There is no separate management service. The [current process traces](evidence/spell-closure-20261212/README.md) cover Compose and single-host KinD. The [earlier campaign](evidence/spell-maneuvers-20261212/README.md) used additional native compatibility processes.

## Target and local deployment

```mermaid
flowchart TB
  subgraph target["Target · multi-host Linux"]
    B["Portal, Development, CTRL, MON, DSS and Admin"] --> G["Authenticated gateway"]
    G --> L["Shared Listener"]
    L --> A["SAT-A Context"]
    L --> C["SAT-B Context"]
    A & C <--> CAL["Shared transactional calendar"]
    A & C --> E["Isolated CPython 3.13 Executor per run"]
    E <--> API["SPELL compatibility API"]
    API <--> DR["Context-bound driver"]
    DR --> DS["Approved DSS per environment"]
    DR -. "v1.0 only" .-> GC["Individually qualified GCS"]
    W["Independent host witness"] -.-> E
    Git["Reviewed Git sources"] --> A & C
  end
  subgraph local["Local · one Docker Desktop host"]
    File["Extracted index.html"] --> Demo["Browser-only demo and drafts"]
    Tabs["Edge and Chrome"] -->|"Loopback HTTP and WS or separate HTTPS and WSS profile"| H["Listener / API edge and supervisor"]
    H <--> DB["SQLite WAL · registry, calendar, events, leases and ASRUN"]
    H <--> Repo["Bare Git volume"]
    H -->|"Authenticated Unix RPC"| P["SAT-A Context"]
    H -->|"Authenticated Unix RPC"| Q["SAT-B Context"]
    P & Q <--> DB
    P & Q <-->|"Job-scoped authenticated messages"| F["Single-use worker with private I/O"]
    Host["Host process observing Docker worker boot IDs"] -->|"Read-only snapshots"| H
    F -->|"Private loopback IPC"| N["One native CPython 3.13 SPELL Executor"]
    N -->|"openbexi_sim.Send · job and operation IDs"| F
    P & Q -->|"HTTP to selected endpoint"| SD["GENERIC DSS · operations or test"]
    P & Q -->|"Console telemetry and clock control"| SD
    SD -->|"TCP delivery stages"| Effect["Simulation state and receipts"]
  end
```

The portal container joins the edge network and all six internal simulator networks. Each simulator joins only its own network. SAT-A and SAT-B have distinct operations and development endpoints. The C pair is spare capacity. Test and operations use separate logical calendars. An audited sharing decision can bind them to the same endpoint. The portal and Contexts share a network namespace, filesystem access and database credentials. Isolation between them depends on application checks. Only the edge publishes a loopback port. The local KinD rehearsal uses dedicated worker pods with ingress and egress denied. It has two operational and two development endpoints. The rehearsal host reads pod identities during the test. Compose workers use network mode `none`. No workload mounts the Docker socket.

## Compliance matrix

Code paths below start at [the local portal package](../src/openbexi_portal/), unless qualified. [Compose definitions](../scripts/portal_compose.py) pin the worker and service images. Test IDs refer to [the case ledger](evidence/spell-maneuvers-20261212/ledger.json), including observed behavior, open criteria and receipt paths. PASS is limited to the local behavior described in that row. BLOCKED means the target remains unverified or incomplete.

| Intended boundary | Actual process, transport and authority | Checks | Verdict and next action |
| --- | --- | --- | --- |
| Public pages, standalone demo | `web/index.html` and four adjacent assets load via local files or `__main__.Handler`. Browser storage holds drafts. Demo actions do not call the API. | UI-01, UI-02, UI-07 | PASS for direct local pages. UI-05 exercised native 200% zoom, keyboard navigation and contrast in both browsers. |
| Controller, monitor, developer, engineer, DSS and administrator | The edge authenticates each request. The selected Context checks session validity, satellite scope and permissions again. The TLS profile requires a separate volume and unique bootstrap password. | UI-03, UI-04, ADM-01 | PASS for the local and secure simulation policies. The production security review remains open. |
| Shared Listener | `__main__.Handler` authenticates REST and WebSocket requests. `runtime.supervise` discovers, spawns and restarts Contexts. `context_rpc` derives a distinct key per satellite and uses nonce-bound authenticated JSON over Unix sockets. No automatic retry on an ambiguous result. | RUN-07, ADM-02, OPS-03 | PASS for local routing. Independent machine isolation and stale registry cases remain open. |
| Context per satellite | Each `ContextServer` handles its own schedule, claims, transfer, settlement, history, simulator selection and telemetry. The edge still lists calendars, serves archived reports for retired satellites, and handles catalog, account and administration requests. | RUN-07, ADM-02, OPS-03 | PASS for local process separation and live provisioning. Processes share a UID, database and network namespace. |
| Shared calendar and resource resolver | `operations.Schedule` extends the installed SPELL `portal_schedule.Calendar`. `openbexi_timeline_resolver` handles placements. SQLite write transactions serialize bookings and due decisions. | RUN-01, RUN-07–10, CTRL-06 | PASS for the 100-request race and repeated ten-worker waves. Partition and restore interleavings remain unverified. |
| Git and independent release approval | `storage.revision` stores local Git objects. `operations.review` requires test evidence and a distinct reviewer. The booking pins the Git ID and mode. | DEV-01–03 | PASS for local Git, rollback review and pinned runs. Remote signing and the complete alias race suite remain open. |
| Controller ownership and observer fanout | `operations.operate` checks owner, tab binding, lease, epoch and action serial. HTTP and the read-only `/api/monitor` WebSocket share the seat table. A monitor identity uses one seat across tabs. | CTRL-01–05, CTRL-09 | The requested change permits an administrator to vary the two-monitor default. A lower limit preserves existing seats. One controller remains mandatory for operator actions. See current transport results in the ledger. |
| Context blackboard, warnings and subscriptions | The satellite Context updates the booking, events and observation tables keyed by execution. Subscriptions emit event and claim change markers to admitted clients. Each refresh rechecks the role and seat. Browsers also poll for reconnect. | RUN-04–06, CTRL-08 | Local session state and telemetry replay verified. Generic legacy blackboard compatibility and subscriber backpressure still need qualification. |
| Live timeline | The Listener watches committed changes in the shared SQLite database every 100 ms while a timeline is connected. `/api/timeline` covers operations and `/api/timeline/<revision>` covers a DSS test revision. Each WebSocket sends only `refresh` and `heartbeat` signals. The browser reads authorized data through `/api/state` and reconciles after reconnecting. | [Live browser check](../scripts/qualify_timeline_live.cjs) | A timeline consumes no monitor seat. A burst can produce a single snapshot of the latest state. Use ASRUN for the full history. |
| Executor lifecycle and capacity | The Context reserves an eligible worker at dispatch. Immediate acceptance and dispatch commit separately. Each Context uses up to four threads for reconciliation outside the scheduler. Each job gets a fresh capability for authenticated I/O and a new native process. The worker checks serial and epoch. On exit Compose starts a fresh incarnation. | RUN-02–04, CTRL-06–07 | Ten local slots and two concurrent cold starts. There is no automatic expansion beyond the configured pool. The job and its local adapter share a trust boundary. |
| Interrupted procedure | The Context renews the control epoch and requests a pause on a surviving Executor. After a witnessed worker replacement it reassigns the same execution, source, destination and slot. The worker verifies its native checkpoint, ASRUN, driver journal, child frames and effect records. The controller resumes the restored execution. | [Crash probes](../scripts/qualify_portal_recovery.py) and [recovery tests](../tests/test_portal_recovery.py) | The slot has a second private volume for verified copies at stable stops. Both copies share a Docker host. Recovery also requires the portal database, compatible runtime and host observer. |
| Native compatibility API | `worker.py` validates the procedure and `executor_session.py` starts the installed `SPELL-Executor` directly on a private loopback connection. `executor_dta.py` binds the extension to the running sanitized library. The Context retains authority in the job spool. `spell.lang` handles prompts. `openbexi_sim` provides separate simulator operations. | RUN-02, RUN-04, DEV-03, OPS-04, [2.4.4 probes](SPELL_LANGUAGE_244.md) | Both observed worker topologies contained one native Executor per active slot. The complete inherited API and first-instruction timing remain unverified. The first observed run timestamp records a status change. |
| Driver and simulator effects | In the Compose profile, native SPELL uses `native_driver.ContextDispatcher` over worker-private loopback. It and `sim_driver.Send` use the same signed mailbox. `runtime.send_once` records intent, issues a single HTTP command, and reconciles by operation ID against GENERIC DSS evidence. If the reply is lost, the Context checks for late receipts from the same operation, scenario and epoch. It never resends the command. The simulator records five TCP stages. | DSS-01, DSS-03, RUN-05, OPS-04 | PASS for the measured local command path. The local [language checks](SPELL_LANGUAGE_244.md) cover ordered sends to the test DSS. The operational driver proxy and original concurrent deadline workloads require separate proof. |
| Simulator display, access and separation | `web/workspaces.js` polls `SimulatorConsole` through the Listener. `dss.local` retains a database per endpoint. Normal test traffic never selects an operations target. | DEV-03–04, DSS-01–04 | Local approval is scoped to a named binding. Physical cross-satellite isolation and full alarm/limit feeds remain unverified. |
| Real GCS boundary | The allowlist contains only local simulators. `scripts/probe_redesign_adapter.py` uses faults against a disposable endpoint. | DSS-03 | BLOCKED for live use by design. For v1.0 qualify vendor authentication, transport, command dictionaries, units, indication ordering, timeouts and reconciliation for each adapter. |
| Independent host witness | `scripts/portal_witness.py` inspects worker identity, boot time, running status and network mode on the Docker host. Only the Listener mounts the read-only snapshot. Observations expire after five seconds. The Context requires a new boot before assigning a replacement. A blocked job retains its reservation for audited settlement. | CTRL-07, OPS-01 | PASS for local capacity loss, witness interruption, fenced transfer and audited settlement. Docker Desktop and the witness share one failure domain. |
| Compose and Kubernetes | Pinned local images with read-only source mounts or a ConfigMap. The KinD rehearsal uses local persistent volumes and NetworkPolicies. | OPS-01–04 | Local disk-full, snapshot restore, pod recreation, network isolation and both satellite traces were exercised. Representative host loss, independent restore, drain and upgrade rollback remain open. |

## Qualification constraints

Each Compose worker has a 2 GiB memory limit with an equal memory-plus-swap limit. The direct launcher retains the image's sanitizer configuration. A sanitizer diagnostic, an unexpected exit or an unconfirmed result prevents a successful terminal report. The local exercises do not establish the original 45-, 300- or 3,600-second qualification gates.

Worker processes can execute developer-supplied Python. Restrict this profile to trusted local developers and simulation data. The older certificate gateway, its deployed workers, data, trust configuration and historical evidence remain separate. See [operation, role permissions, backup and rollback](SPELL_PORTAL_SIMULATION.md).
