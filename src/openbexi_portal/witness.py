"""Host boot observations are read-only and inaccessible to native workers."""

import json
import os
from pathlib import Path
import time
import uuid

from .storage import check


def boots():
    location = os.environ.get("SPELL_WITNESS")
    if not location:
        return None
    try:
        data = json.loads(Path(location).read_bytes())
        if abs(time.time() - data["time"]) < 5:
            for item in data["workers"].values():
                item["observed"] = data["time"]
            return data["workers"]
    except (ValueError, KeyError, OSError, TypeError):
        pass
    return {}


def available(workers, slot):
    if workers is None:
        return True
    witness = workers.get(str(slot["slot"]))
    return witness and slot["heartbeat"] >= int(witness["start"] * 1000)


def replacement(r, ready):
    """A worker's own heartbeat alone cannot establish that its predecessor died."""
    boot = (boots() or {}).get(str(r["slot"]))
    if (
        boot
        and r.get("worker_boot")
        and boot["boot"] != r["worker_boot"]
        and boot["start"] * 1000 > r["dispatched"]
        and ready.get("incarnation")
        and ready["incarnation"] != r["worker"]
        and not ready.get("job")
        and ready.get("time", 0) >= boot["start"]
        and boot["observed"] >= ready.get("born", 0) >= boot["start"]
        and abs(time.time() - ready["time"]) < 5
    ):
        try:
            if str(uuid.UUID(ready["incarnation"])) == ready["incarnation"]:
                return boot["boot"]
        except (ValueError, TypeError, AttributeError):
            pass
    return None


def require_current(r):
    workers = boots()
    if workers is not None:
        item = workers.get(str(r["slot"]))
        check(
            item and item["boot"] == r.get("worker_boot"),
            "Worker identity unavailable. Control held.",
            503,
        )
