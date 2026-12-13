"""GENERIC command plans. The Context owns admission and checks each receipt."""

import http.client
import json


STAGES = (
    ("TRANSPORT", "ACCEPTED"),
    ("LOADING", "LOADED"),
    ("RELEASE", "RELEASED"),
    ("ACKNOWLEDGEMENT", "ACKNOWLEDGED"),
    ("ONBOARD_EXECUTION", "SUCCEEDED"),
)


def verified(result, operation, mode, members, execution, procedure):
    """A block shares one TRANSPORT ACK. Its other ACKs still belong to distinct members."""
    if (
        mode not in {"single", "group", "block"}
        or not 1 <= len(members) <= 16
        or mode == "single"
        and len(members) != 1
        or result.get("operation_id") != operation
        or result.get("mode") != mode
        or result.get("outcome") != "SUCCEEDED"
        or result.get("members") != members
        or result.get("command_name") != members[0]["name"]
    ):
        return False
    expected = {}
    if mode == "block":
        expected["block-frame"] = (members[0]["name"], STAGES[:1])
    for i, member in enumerate(members):
        stages = STAGES[:2] if member["load_only"] else STAGES
        element = "command-1" if mode == "single" else "command-" + str(i)
        expected[element] = (member["name"], stages[1:] if mode == "block" else stages)
    scope = set()
    previous = -1
    digests = {}
    for row in result["receipts"]:
        key = row["element_id"]
        if key not in expected:
            return False
        name, pending = expected[key]
        if (
            not pending
            or (row["stage"], row["outcome"]) != pending[0]
            or row["command_name"] != name
            or row["operation_id"] != operation
            or row["execution_id"] != execution
            or row["procedure_id"] != procedure
            or row["satellite_id"] != "GENERIC"
            or row["ack_sequence"] <= previous
            or digests.setdefault(key, row["command_digest"]) != row["command_digest"]
        ):
            return False
        previous = row["ack_sequence"]
        scope.add((row["scenario_id"], row["satellite_epoch"], row["database_digest"]))
        expected[key] = name, pending[1:]
    if mode == "group":
        controls = result.get("control", [])
        if (
            not controls
            or controls[-1]["stage"] != "GROUP_END"
            or any(
                x["group_id"] != operation or x["outcome"] != "ACCEPTED"
                for x in controls
            )
        ):
            return False
    return len(scope) == 1 and all(not stages for _, stages in expected.values())


def submit(target, request, booking, state, operation):
    """Use only the assigned private origin. Allow the bounded DSS binary plan to finish."""
    from openbexi_spell_server.contracts import Fault

    rows, mode = request["driver_plan"], request["driver_mode"]
    members = [
        dict(name=r["name"], load_only=r["settings"].get("LoadOnly", False))
        for r in rows
    ]
    payload = dict(
        confirmed=True,
        plan=rows,
        mode=mode,
        operation_id=operation,
        expected_epoch=state["epoch"],
        expected_scenario=state["scenario_id"],
        expected_revision=state["revision"],
        procedure=booking["execution_id"],
        definition=booking["procedure"],
        token=request["driver_token"],
    )
    connection = http.client.HTTPConnection(target.host, target.port, timeout=17)
    try:
        connection.request(
            "POST",
            "/api/v1/commands",
            json.dumps(payload, allow_nan=False),
            {"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        raw = response.read(262145)
        if response.status in (400, 409):
            raise Fault(response.status, "dss_plan_rejected")
        if response.status != 200 or len(raw) > 262144:
            raise ValueError("Invalid plan reply")
        data = json.loads(raw)
        if data.get("outcome") == "SUCCEEDED":
            if not verified(
                data,
                operation,
                mode,
                members,
                booking["execution_id"],
                booking["procedure"],
            ) or any(
                r["satellite_epoch"] != state["epoch"]
                or r["scenario_id"] != state["scenario_id"]
                or r["database_digest"] != state["database_digest"]
                for r in data["receipts"]
            ):
                raise ValueError("Plan receipt binding differs")
        return data
    except (
        http.client.HTTPException,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
    ) as exc:
        raise Fault(503, "dss_plan_outcome_uncertain") from exc
    finally:
        connection.close()
