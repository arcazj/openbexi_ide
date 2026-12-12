"""Translate the archived resolver's relative clock and assigned resources to drafts."""

import json
import re
from importlib.resources import files


def scenarios():
    material = files(__package__).joinpath("upstream", "scenario", "scenario.json")
    groups = {}
    for item in json.loads(material.read_text(encoding="utf-8")):
        if isinstance(item, str):
            name = item.split("-", 1)[0].strip()
            groups[name] = []
        else:
            groups[name].append(item)
    return groups


def fixture_rows(sessions, origin_ms=0):
    rows = []
    for position, source in enumerate(sessions):
        match = re.fullmatch(
            r"current_time\s*\+\s*(\d+):(\d\d):(\d\d)", source["startTime"]
        )
        hours, minutes, seconds = map(int, match.groups())
        requested = origin_ms + ((hours * 60 + minutes) * 60 + seconds) * 1000
        duration = source["durationMinutes"] * 60_000
        latest = requested + source["toleranceMinutes"] * 60_000
        rows.append(
            dict(
                id=str(position),
                sequence=position,
                satellite=source["satelliteIdentifier"],
                type=source["type"],
                service=source["DNMService"],
                resource=source["unaryResource"],
                exclusive=source["unaryResourceCompatibility"],
                priority=source["priorityLevel"],
                state=source["state"],
                requested=requested,
                earliest=requested,
                start=requested,
                end=requested + duration,
                latest=latest,
                latest_end=latest + duration,
                duration=duration,
            )
        )
    return rows
