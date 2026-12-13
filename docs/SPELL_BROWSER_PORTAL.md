# SPELL operator portal

For the password-based portal on port 19444, use the [local simulation guide](SPELL_PORTAL_SIMULATION.md). The deployment below preserves the earlier certificate-based candidate and its original rules on port 19443.

OpenBEXI SPELL 0.8.0 runs in Linux containers. Operators use Microsoft Edge or Google Chrome on their workstation. IDE 1.2.2 supplies the packaged timeline resolver. This deployment operates the independent GENERIC simulators mapped to SAT-A and SAT-B.

## Start on Windows

Place the SPELL and IDE checkouts side by side. Docker Desktop must have the three image IDs checked by the launcher. The gateway and builder are local qualification images. The runner also needs Python 3.13 on the workstation for its Docker host witness.

```powershell
cd C:\projects\openbexi_ide
$candidate = 'sha256:77579c771e97a6d523ecb8c147270b54cd3bbe1f7e3de473085a051d232b8ca2'
.\scripts\start_spell_portal.ps1 -UseImage $candidate
```

Open **https://127.0.0.1:19443/workspace/**. The gateway requires a client certificate. On a disposable operator profile, the following command installs Alice's simulation identity and CA into the current Windows user's certificate stores and opens Edge. Use Chrome by substituting `Chrome`.

```powershell
.\scripts\start_spell_portal.ps1 -UseImage $candidate -Identity alice -InstallIdentity -OpenBrowser Edge
```

Use separate Windows user profiles for separate operators. Alice can schedule, control SPELL and operate DSS. Bob can schedule, control SPELL and read DSS. Carol can monitor both satellites. Dana can monitor SAT-A. To manage certificates manually, use `scripts/export_spell_portal_identity.ps1` for the chosen identity. The deployment CA and client certificates expire after 30 days.

The launcher runs the following Compose deployment and starts `scripts/spell_portal_host.py --project openbexi-spell-operations` on the Docker host. The witness checks worker processes and freezer state before ownership transfers and terminal settlement. Operator screens and services have no Docker socket. The default port and subnet prefix are configurable with `-Port` and `-NetworkPrefix`.

To rebuild from source, check out IDE `8180b2a2cfc294f29b8327950a2e4d68b52356f0` and SPELL `07fa0bdcfcfa0091f8330b24ae506ce3263541c8` in sibling directories and run the launcher without `-UseImage`. The saved image ID identifies the local build tested in both browsers. Docker records the Compose project on new locally built images.

```powershell
$env:SPELL_PORTAL_NET = '10.231.82'
$env:SPELL_PORTAL_IMAGE = $candidate
docker compose -p openbexi-spell-operations -f compose.spell-portal.yaml -f compose.spell-portal-witness.yaml up --no-build --pull never -d
```

State, audit files, approved source and the shared calendar live in the project's named volume. The worker pool defaults to two single-use slots **per satellite for the lifetime of that deployment**. An execution consumes its slot. Choose up to ten with `-SlotsPerSatellite 10` when provisioning a fresh project. A second deployment uses its own project name, port and subnet prefix. Retain the old volume for its ASRUNs and booking history.

## Operate

1. Choose a satellite and an approved procedure. **Start now** submits an immediate booking. **Schedule** accepts a UTC timestamp or a relative delay. Enter the expected duration, resource, priority and any allowed start window. **Preview** shows the requested and proposed time. A fixed booking stays at its requested time or reports a conflict. The timeline supports dragging, form edits and cancellation with revision checks.
2. Keep the responsible controller connected to its Context. A replacement tab can use **Bind controller** before the window closes. The server launches the native Executor and issues the first Run once. A missing controller or an expired grant produces an explicit booking state. A fixed-time booking allows one second of dispatch polling latency. **History** records accepted time changes, the native start and terminal observations.
3. Select the running execution and open **SPELL – Control** or **SPELL – Monitor**. The CTRL operator can answer a prompt or issue native commands. A distinct MON identity holds one seat across tabs. A third identity sees **Monitoring full (2 of 2)**. **Leave monitoring** returns a seat immediately. An abandoned seat expires after 30 seconds. Admitted participants can read the finished ASRUN.
4. An eligible monitor can **Request control**. Once the current controller accepts, the host verifies the pause. The successor uses **Reconnect control** and **Run / Continue**. Both operators remain attached to the same execution.
5. **DSS** opens the selected simulator at any time. SAT-A has a manual clock. SAT-B also supports Resume. Each command uses the displayed epoch and revision. Refresh after a stale or uncertain response.

## Resolver rules

Intervals use half-open bounds. Two sessions may touch at one endpoint. Lower priority numbers rank first. Equal priorities preserve acceptance order. Only eligible future bookings move and the resolver preserves their durations. Already running executions hold their assigned resources through overruns. Scenario imports are drafts.

| Scope | Blocking condition |
| --- | --- |
| Same satellite and logical procedure | Intervals overlap for the same procedure |
| Same satellite and activity type | Assigned DNM services and unary resources intersect, and either session marks the shared resource exclusive |
| Same satellite and different activities | Assigned unary resources intersect and either session marks the shared resource exclusive |
| Different satellites | Assigned DNM services intersect |
| Planning dependency | A predecessor must finish before its successor starts |
| Unauthorized draft | Acquires no resources |

The resolver compares individual assigned IDs, including lists. Nominal and backup alternatives have no occupancy until assigned. Shared-resource checks cover all configured Contexts. A restricted user's conflict response shows the resource and interval. Fixture 1.4 gives the lower-ranked equal-priority activity 24 minutes to clear a 36-minute exclusive use. Fixture 7.2 gives row 14 a latest start before its shared receiver becomes available. Both produce explicit conflicts under the reconciled rules. [Upstream and vendor hashes](../src/openbexi_timeline_resolver/provenance.json)

The qualification contract traces scheduled starts to the SPELL GUI manual pp. 39–42, controller and monitor behavior to pp. 48–50, and satellite/driver binding to the Server Manual pp. 8–9. Telemetry-conditioned legacy starts remain a distinct compatibility requirement. Immediate, absolute UTC and relative-delay bookings have their own qualification cases. [Execution prompt](../prompts/prompt-spell-browser-portal-scheduling-qualification.md)
