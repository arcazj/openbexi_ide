"""Versioned, per-simulator command and telemetry dictionaries for SPELL."""

import math
import re

from .storage import (
    allows,
    authenticated,
    check,
    get,
    put,
    records,
    require,
    scoped,
    transaction,
)

TABLE = "dss_database"
SCHEMA = "spell.dss/1"
KEYS = {"commands": "name", "telemetry": "item_id"}


def binding(db, token, params, write=False):
    user = authenticated(db, token)
    require(user, "monitor", "controller", "dss", "developer", "engineer")
    check(type(params.get("test")) is bool, "Choose an environment", 400)
    if params["test"]:
        require(user, "developer", "engineer")
    if write:
        require(user, "dss")
    check(scoped(user, params["sat"]), "Satellite denied", 403)
    sat = get(db, "satellite", params["sat"])
    check(sat["enabled"], "Satellite disabled", 403)
    dest = sat["test" if params["test"] else "dss"]
    check(get(db, "simulator", dest)["enabled"], "Simulator disabled", 403)
    return user, dest


def saved(db, dest):
    return records(db, TABLE).get(dest, {})


def aliases(record):
    return {
        section: {
            row["alias"]: key
            for key, row in record.get(section, {}).items()
            if row["alias"]
        }
        for section in KEYS
    }


def dictionary(catalog, packet, record):
    digest = catalog["database_digest"]
    check(
        packet["database_digest"] == digest and record.get("digest", digest) == digest,
        "Simulator catalog changed. Review the database binding.",
        409,
    )
    content = dict(schema=SCHEMA, digest=digest, revision=catalog["database_revision"])
    for section, field in KEYS.items():
        definitions = list(catalog[section])
        if section == "telemetry":
            identifiers = {row[field] for row in definitions}
            for sample in packet["samples"]:
                if sample["item_id"] not in identifiers and sample.get("derived"):
                    definitions.append(
                        dict(
                            item_id=sample["item_id"],
                            unit=sample["unit"],
                            engineering_type=sample["engineering"]["type"],
                            derived=True,
                        )
                    )
        content[section] = []
        for item in definitions:
            base = dict(item, alias="", description=item.get("description", ""))
            if section == "telemetry":
                base.update(low=None, high=None)
            base.update(record.get(section, {}).get(item[field], {}))
            content[section].append(base)
    return content


def same_definition(value, base):
    # A JavaScript JSON round trip turns 1.0 into 1. Booleans remain distinct.
    if type(base) in (float, int):
        return type(value) in (float, int) and value == base
    if type(value) is not type(base):
        return False
    if isinstance(base, dict):
        return base.keys() == value.keys() and all(
            same_definition(value[k], v) for k, v in base.items()
        )
    if isinstance(base, list):
        return len(base) == len(value) and all(
            same_definition(a, b) for a, b in zip(value, base)
        )
    return value == base


def import_definitions(content, incoming):
    """Read the two definition tables from a matching native GENERIC database.

    Packet layout, dynamics and initial simulator state are never imported.
    A definition file may omit the portal-only labels and warning limits.
    """
    check(
        incoming.get("satellite_id") == "GENERIC"
        and incoming.get("simulator_only") is True
        and incoming.get("revision") == content["revision"]
        and same_definition(
            incoming.get("packet_apids"), {"tc": 100, "tm": 101, "ack": 102}
        ),
        "Load a compatible GENERIC database for this simulator",
        400,
    )
    result = content.copy()
    for group, key in KEYS.items():
        originals = {row[key]: row for row in content[group] if not row.get("derived")}
        rows = incoming.get(group)
        check(
            type(rows) is list and len(rows) == len(originals),
            "Incomplete " + group,
            400,
        )
        result[group] = [row for row in content[group] if row.get("derived")]
        for row in rows:
            check(
                type(row) is dict
                and type(row.get(key)) is str
                and row[key] in originals,
                "Unknown or duplicate database entry",
                400,
            )
            base = originals.pop(row[key])
            defaults = {
                k: base[k] for k in ("alias", "description", "low", "high") if k in base
            }
            result[group].append(defaults | row)
    return result


def validate(content, incoming, record):
    """Rebuild editable fields. Reject changed packet definitions, even in an import."""
    if (
        type(incoming) is dict
        and incoming.get("schema_version") == "openbexi.dss.satellite-database/1"
    ):
        incoming = import_definitions(content, incoming)
    check(
        type(incoming) is dict
        and incoming.keys() == content.keys()
        and all(incoming[k] == content[k] for k in ("schema", "digest", "revision")),
        "Load a matching SPELL DSS database export",
        400,
    )
    reserved = {row[key] for group, key in KEYS.items() for row in content[group]}
    owners = record.get("owners", {}).copy()
    update = dict(digest=content["digest"], owners=owners)
    for group, key in KEYS.items():
        rows = incoming[group]
        expected = {row[key]: row for row in content[group]}
        check(
            isinstance(rows, list) and len(rows) == len(expected),
            "Incomplete " + group,
            400,
        )
        editable = {"alias", "description"}
        if group == "telemetry":
            editable |= {"low", "high"}
        update[group] = {}
        for row in rows:
            check(
                type(row) is dict
                and type(row.get(key)) is str
                and row[key] in expected,
                "Unknown or duplicate database entry",
                400,
            )
            name = row[key]
            base = expected.pop(name)
            check(
                row.keys() == base.keys()
                and all(
                    same_definition(value, base[k])
                    for k, value in row.items()
                    if k not in editable
                ),
                "Packet definition changed for " + name,
                400,
            )
            alias, description = row["alias"], row["description"]
            check(
                type(description) is str
                and len(description) <= 400
                and "\x00" not in description,
                "Invalid description for " + name,
                400,
            )
            check(
                type(alias) is str
                and (not alias or re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,63}", alias)),
                "Invalid alias for " + name,
                400,
            )
            if alias:
                owner = group + "/" + name
                check(
                    alias not in reserved and owners.setdefault(alias, owner) == owner,
                    "Duplicate or reserved alias " + alias,
                    400,
                )
                reserved.add(alias)
            if group == "telemetry":
                low, high = row["low"], row["high"]
                check(
                    row.get("engineering_type") not in ("STRING", "BOOLEAN")
                    or (low is None and high is None),
                    "Warnings require a numeric channel",
                    400,
                )
                check(
                    all(
                        v is None
                        or (
                            type(v) in (int, float)
                            and abs(v) <= 1e100
                            and math.isfinite(v)
                        )
                        for v in (low, high)
                    )
                    and (low is None or high is None or low < high),
                    "Invalid warning range for " + name,
                    400,
                )
            update[group][name] = {k: row[k] for k in editable}
    return update


def handle(path, token, action, params, targets):
    from .runtime import simulator

    modifying = action != "dss_database"
    with transaction(path, write=False) as db:
        user, dest = binding(db, token, params, modifying)
        console = simulator(db, targets, dest)
    catalog = console.request("/api/v1/catalog")
    packet = console.request("/api/v1/telemetry")
    with transaction(path, write=action == "save_database") as db:
        current, target = binding(db, token, params, modifying)
        check(current["id"] == user["id"] and target == dest, "Simulator changed")
        old = saved(db, dest)
        content = dictionary(catalog, packet, old)
        if modifying:
            check(
                params.get("destination") == dest
                and type(params.get("version")) is int
                and params["version"] == old.get("version", 0),
                "Database changed. Reload before saving.",
            )
            update = validate(content, params.get("database"), old)
            if action == "save_database":
                old = put(
                    db,
                    TABLE,
                    dest,
                    update,
                    user["id"],
                    "Updated command and telemetry database",
                )
            content = dictionary(catalog, packet, update)
        return dict(
            destination=dest,
            version=old.get("version", 0),
            editable=allows(current, "dss"),
            database=content,
        )
