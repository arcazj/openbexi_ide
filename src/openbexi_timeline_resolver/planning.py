"""Resolve half-open procedure intervals on assigned DNM services and resources."""

from collections.abc import Iterable


def resource_ids(value):
    """The resolver accepts either a single catalog identifier or a list."""
    return frozenset([value] if isinstance(value, str) else value)


def conflict(a, b):
    """Return the rule and occupied resource. Drafts acquire no resources."""
    if a.get("state") == "NOT_AUTHORIZED" or b.get("state") == "NOT_AUTHORIZED":
        return None
    if a["start"] >= b["end"] or b["start"] >= a["end"]:
        return None
    same_satellite = a["satellite"] == b["satellite"]
    services = sorted(resource_ids(a["service"]) & resource_ids(b["service"]))
    receivers = sorted(resource_ids(a["resource"]) & resource_ids(b["resource"]))
    if same_satellite and a.get("procedure") and a["procedure"] == b.get("procedure"):
        return "procedure", a["procedure"]
    if not same_satellite:
        return ("shared_service", services[0]) if services else None
    if not receivers or not (a["exclusive"] or b["exclusive"]):
        return None
    if a["type"] != b["type"]:
        return "exclusive_resource", receivers[0]
    return ("same_activity", services[0]) if services else None


def arrange(fixed: Iterable[dict], movable: Iterable[dict]):
    """Find the first legal slot in priority and acceptance order for each booking.

    Input rows are immutable. Callers decide whether to commit a complete proposal.
    A conflict response identifies the resource and interval, never the other owner.
    """
    occupied = list(fixed)
    placements, conflicts = {}, {}
    pending = sorted(movable, key=lambda r: (r["priority"], r["sequence"], r["id"]))
    ends = {r["id"]: r["end"] for r in occupied}
    while pending:
        row = next(
            (r for r in pending if not r.get("after") or r["after"] in ends), None
        )
        if row is None:
            for waiting in pending:
                conflicts[waiting["id"]] = {"rule": "unavailable_predecessor"}
            break
        pending.remove(row)
        start = max(row["requested"], row["earliest"], row.get("start", 0))
        latest = min(row["latest"], row["latest_end"] - row["duration"])
        if not row.get("auto_adjust", True):
            latest = min(latest, start)
        reason = {"rule": "outside_window"}
        if row.get("after") and ends[row["after"]] > start:
            start = ends[row["after"]]
            reason = {"rule": "predecessor", "end": start}
        while start <= latest:
            trial = dict(row, start=start, end=start + row["duration"])
            hits = [(other, conflict(trial, other)) for other in occupied]
            blocks = [(other, rule) for other, rule in hits if rule]
            if not blocks:
                placements[row["id"]] = (start, trial["end"])
                occupied.append(trial)
                ends[row["id"]] = trial["end"]
                break
            blocker, rule = max(blocks, key=lambda pair: pair[0]["end"])
            reason = dict(
                rule=rule[0],
                resource=rule[1],
                start=blocker["start"],
                end=blocker["end"],
            )
            start = blocker["end"]
        else:
            conflicts[row["id"]] = reason
    return placements, conflicts
