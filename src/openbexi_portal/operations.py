"""Listener operations. All state changes are authorized in the same transaction."""

import json
from . import admin_ai, dss_database, witness

from openbexi_spell_server.contracts import Fault, identifier, digest
from openbexi_spell_server.portal_schedule import Calendar, now_ms, public
from openbexi_timeline_resolver.planning import arrange
from openbexi_timeline_resolver.scenarios import fixture_rows, scenarios

from .storage import (
    BUILTIN_ADMIN,
    LIVE,
    admin,
    allows,
    audit,
    authenticated,
    booking,
    bookings,
    check,
    effective_user,
    event,
    get,
    preferences,
    put,
    records,
    redact,
    require,
    revision,
    save,
    save_preference,
    scoped,
    token_hash,
    transaction,
    uid,
)


def may_view(user, r):
    return scoped(user, r["satellite"]) and (
        allows(user, "developer", "engineer")
        if r.get("test")
        else allows(user, "controller", "monitor")
    )


def participants(db, r):
    return {
        v[0]
        for v in db.execute(
            "SELECT account FROM seats WHERE booking=? AND expires>?",
            (r["id"], now_ms()),
        )
    }


def present(db, user, r):
    item = public(r)
    for k in (
        "binding",
        "pending",
        "nonce",
        "worker",
        "worker_boot",
        "answer",
        "channel",
        "outputs",
        "command_observation",
        "confirmed",
        "pending_effect",
    ):
        item.pop(k, None)
    item["monitors"] = len(participants(db, r))
    item["monitoring"] = user["id"] in participants(db, r)
    item["connected"] = r.get("lease", 0) > now_ms()
    item["requested_control"] = bool(
        r.get("claim")
        and r["claim"]["actor"] == user["id"]
        and r["claim"]["expires"] > now_ms()
    )
    if r.get("controller") != user["id"]:
        item.pop("claim", None)
        if not item["monitoring"] and r["state"] in LIVE:
            for field in (
                "line",
                "prompt",
                "choices",
                "last_command",
                "command_result",
            ):
                item.pop(field, None)
    elif item.get("claim"):
        item["claim"] = redact(item["claim"])
    return item


def revision_access(user, rev):
    return (rev["sat"] == "*" or scoped(user, rev["sat"])) and (
        rev["status"] == "Approved" or allows(user, "engineer", "developer")
    )


def catalog(db, user):
    return [r for r in records(db, "revision").values() if revision_access(user, r)]


def review(db, path, user, action, p):
    require(user, "engineer" if action == "review" else "developer", "engineer")
    actor = user["id"]
    if action == "save":
        sat = p["sat"]
        check(
            sat in records(db, "satellite") and scoped(user, sat),
            "Satellite denied",
            403,
        )
        parent = p.get("parent")
        if parent:
            check(
                revision_access(user, get(db, "revision", parent)), "Source denied", 403
            )
            previous = get(db, "revision", parent)
            if previous["author"] == actor and previous["status"] == "Pending":
                put(
                    db,
                    "revision",
                    parent,
                    dict(previous, status="Superseded"),
                    actor,
                    "New draft replaces pending review",
                )
        return revision(
            db,
            path,
            actor,
            p["name"],
            p["folder"],
            p.get("mode", "automatic"),
            p["source"],
            sat,
            p["summary"][:240] or "Edit",
            parent=parent,
        )
    r = get(db, "revision", p["revision"])
    check(revision_access(user, r), "Revision denied", 403)
    check(r["version"] == p["version"], "Revision changed")
    note = p["note"].strip()[:240]
    check(note, "Enter a review note")
    if action == "submit":
        check(
            r["author"] == actor and r["status"] == "Draft",
            "Only the author can submit a draft",
            403,
        )
        tests = [
            v
            for v in bookings(db)
            if v.get("test")
            and v["source_revision"] == r["id"]
            and v["state"] == "FINISHED"
        ]
        check(tests, "Complete a DSS test for this revision first")
        r.update(status="Pending", evidence=tests[-1]["id"])
    else:
        check(
            r["author"] != actor and r["status"] == "Pending",
            "A different engineer must review",
            403,
        )
        check(type(p["approve"]) is bool, "Choose approve or reject")
        r.update(
            status="Approved" if p["approve"] else "Rejected",
            reviewer=actor,
            active=p["approve"],
        )
        if r["active"]:
            for old in records(db, "revision").values():
                if (
                    old["sat"] == r["sat"]
                    and old["name"] == r["name"]
                    and old["active"]
                ):
                    put(
                        db,
                        "revision",
                        old["id"],
                        dict(old, active=False),
                        actor,
                        "Superseded",
                    )
    r.update(note=note)
    return put(db, "revision", r["id"], r, actor, note)


class Schedule(Calendar):
    """Use the shipped Calendar's validation and conflict rules for both workspaces."""

    def __init__(self, db, sat, test):
        self.profile = sat
        self.context = ("test:" if test else "ops:") + sat["id"]
        self.is_test = test
        self.destination = sat["test" if test else "dss"]
        self.profile = {**sat, "satellite": sat["id"]}
        self.db = db

    def rows(self, db, *, local=False):
        return [
            r
            for r in bookings(db)
            if (r["test"] == self.is_test or r["destination"] == self.destination)
            and (not local or r["context"] == self.context)
        ]

    @staticmethod
    def allows_mode(default, selected):
        # A booking can require a controller even if its revision starts automatically.
        return selected == default or (default == "automatic" and selected == "manual")


def plan(db, user, action, p):
    test = p.get("test", False)
    check(type(test) is bool, "Invalid workspace")
    if test:
        require(user, "developer", "engineer")
    else:
        require(user, "controller")
    actor = user["id"]
    sat = get(db, "satellite", p["sat"])
    check(scoped(user, sat["id"]), "Satellite denied", 403)
    cal = Schedule(db, sat, test)
    if action == "cancel":
        r = cal.mutable(db, actor, p)
        r.update(state="Cancelled")
        cal.save(db, r, "Cancelled")
        event(db, r, "Cancelled", "Booking withdrawn", actor)
        return public(r)
    check(sat["enabled"], "Satellite is draining")
    ready = db.execute(
        "SELECT heartbeat FROM instances WHERE sat=?", (sat["id"],)
    ).fetchone()
    check(
        ready and ready[0] > now_ms() - 6000, "Context is starting or unavailable", 503
    )
    source = get(db, "revision", p["revision_id"])
    check(
        source["sat"] in ("*", sat["id"]) and revision_access(user, source),
        "Wrong revision for target",
        403,
    )
    check(
        test or (source["active"] and source["status"] == "Approved"),
        "An approved revision is required",
        403,
    )
    key = identifier(p["key"])
    hashed = digest(p)
    old = db.execute(
        "SELECT hash,result FROM requests WHERE context=? AND subject=? AND key=?",
        (cal.context, actor, key),
    ).fetchone()
    if old and action == "book":
        check(hashed == old[0], "Booking key already used")
        return json.loads(old[1])
    clock = now_ms()
    timing = dict(p["plan"], procedure=source["name"], source_revision=source["id"])
    previous_mode = source["mode"]
    if p.get("id"):
        r = cal.mutable(db, actor, p)
        check(r["source_revision"] == source["id"], "Booking revision is pinned")
        check(
            not r.get("execution_id")
            and not r.get("dispatched")
            and not r.get("actual_start"),
            "This session has already started",
        )
        previous_mode = r["execution_mode"]
    else:
        seq = db.execute("SELECT coalesce(max(seq),0)+1 FROM bookings").fetchone()[0]
        r = dict(
            id=uid(),
            revision=0,
            sequence=seq,
            owner=actor,
            execution_id=None,
            actual_start=None,
            actual_end=None,
            satellite=sat["id"],
            context=cal.context,
            test=test,
            destination=cal.destination,
        )
    mode = timing.pop("execution_mode", previous_mode)
    check(mode in ("automatic", "manual"), "Invalid execution mode", 400)
    check(
        cal.allows_mode(source["mode"], mode),
        "This procedure requires a manual start",
        403,
    )
    values = cal.inputs(timing, clock)
    if values.get("after"):
        check(values["after"] != r["id"], "Self dependency")
        cal.get(db, values["after"])
    r.update(
        values,
        state="Booked",
        auto_latest_end=timing["latest_end"] is None,
        execution_mode=mode,
        reason="",
        controller=None,
        alert=None,
    )
    changes, issue = cal.propose(db, r, clock)
    if not issue and r["mode"] == "now":
        workers = witness.boots()
        free = sum(
            1
            for x in db.execute(
                "SELECT * FROM slots WHERE job IS NULL AND heartbeat>?",
                (clock - 5000,),
            )
            if witness.available(workers, x)
        )
        queued = sum(
            item["state"] == "Booked"
            and item["start"] <= clock
            and item["id"] != r["id"]
            for item in bookings(db)
        )
        if queued >= free:
            changes, issue = (
                [],
                {"rule": "No ready worker. Wait for capacity or book a later time."},
            )
    placements = [
        dict(id=v["id"], start=v["start"], end=v["end"])
        for v in changes
        if scoped(user, v["satellite"])
    ]
    preview = dict(
        requested=r["requested"],
        earliest=r["earliest"],
        latest=min(r["latest"], r["latest_end"] - r["duration"]),
        execution_mode=mode,
        proposed=next((v["start"] for v in changes if v["id"] == r["id"]), None),
        adjustments=placements,
        conflict=issue,
    )
    if action == "preview" or issue:
        return preview
    if p.get("expected") and values["mode"] == "at":
        check(p["expected"] == preview["proposed"], "Schedule changed. Preview again.")
    for item in changes:
        cal.save(
            db, item, "Booking" if item["id"] == r["id"] else "Resource adjustment"
        )
        event(db, item, "Scheduled", str(item["start"]), actor)
        if item["id"] == r["id"]:
            if mode != previous_mode:
                event(db, item, "Execution mode", f"{previous_mode} → {mode}", actor)
            result = public(item)
    db.execute(
        "INSERT INTO requests VALUES(?,?,?,?,?)",
        (cal.context, actor, key, hashed, json.dumps(result)),
    )
    return result


def bind(r, actor, tab):
    # A request is addressed to the owner, not to a particular tab lease.
    # Only the newly bound owner can act on it, with the new epoch.
    now = now_ms()
    claim = r.get("claim")
    if r.get("controller") != actor or (claim and claim["expires"] <= now):
        claim = None
    r.update(
        controller=actor,
        binding=tab,
        lease=now + 15000,
        epoch=r.get("epoch", 0) + 1,
        claim=claim,
    )


def transfer(db, r, limit):
    old = r["controller"]
    request = r["claim"]
    check(request and request["expires"] > now_ms(), "Control request expired")
    target = effective_user(db, get(db, "user", request["actor"]))
    check(
        target["enabled"]
        and scoped(target, r["satellite"])
        and allows(target, "controller"),
        "Requester no longer authorized",
    )
    db.execute(
        "DELETE FROM seats WHERE booking=? AND account=?", (r["id"], target["id"])
    )
    if len(participants(db, r)) < limit:
        db.execute(
            "INSERT OR REPLACE INTO seats VALUES(?,?,?)",
            (r["id"], old, now_ms() + 30000),
        )
    bind(r, target["id"], request["tab"])
    r.update(lease=0, binding=None)
    event(db, r, "Control transferred", old + " → " + target["id"], old)


def operate(db, user, p, token):
    r = booking(db, p["id"])
    actor = user["id"]
    check(may_view(user, r), "Satellite denied", 403)
    check(r["state"] in LIVE, "Execution unavailable")
    op = p["op"]
    tab = token_hash(token + ":" + identifier(p["tab"]))
    key = r["id"]
    limit = get(db, "settings", "limits")["monitors"]
    if op in ("monitor", "leave"):
        if op == "leave":
            db.execute("DELETE FROM seats WHERE booking=? AND account=?", (key, actor))
        else:
            check(actor != r["controller"], "You hold control")
            seats = participants(db, r)
            check(
                actor in seats or len(seats) < limit,
                f"Monitoring full ({len(seats)} of {limit})",
            )
            db.execute(
                "INSERT OR REPLACE INTO seats VALUES(?,?,?)",
                (key, actor, now_ms() + 30000),
            )
        return present(db, user, r)
    if not r["test"]:
        require(user, "controller")
    if op not in ("disconnect", "reject", "abort"):
        check(r["state"] != "Uncertain", "Reconcile the worker outcome first")
        witness.require_current(r)
    now = now_ms()
    if op == "bind":
        check(
            r["controller"] in (None, actor), "Request control from the current owner"
        )
        check(
            not r.get("binding") or r["binding"] == tab or r.get("lease", 0) <= now,
            "Another tab holds control",
        )
        if r.get("binding") != tab or r.get("lease", 0) <= now:
            bind(r, actor, tab)
            db.execute("DELETE FROM seats WHERE booking=? AND account=?", (key, actor))
            event(db, r, "Control bound", "Connected", actor)
        else:
            r["lease"] = now + 15000
    elif op == "claim":
        check(r["controller"] and actor != r["controller"], "No other owner")
        check(not r.get("claim") or r["claim"]["expires"] <= now, "Request pending")
        r["claim"] = dict(actor=actor, tab=tab, expires=now + 60000, id=uid())
        event(db, r, "Control requested", actor, actor)
    else:
        check(
            r["controller"] == actor
            and r.get("binding") == tab
            and r["lease"] > now
            and p.get("epoch") == r["epoch"],
            "Controller binding expired",
            403,
        )
        if op == "disconnect":
            r.update(binding=None, lease=0, claim=None)
        elif op in ("accept", "reject"):
            check(
                r.get("claim")
                and r["claim"]["id"] == p["claim"]
                and r["claim"]["expires"] > now,
                "Request expired",
            )
            if op == "reject":
                r["claim"] = None
            else:
                check(
                    r.get("phase") in ("PAUSED", "PROMPT") and not r.get("pending"),
                    "Pause and verify the native run before transfer",
                )
                transfer(db, r, limit)
        else:
            check(r["state"] != "Uncertain", "Reconcile the worker outcome first")
            check(
                r.get("serial") == p.get("serial") and not r.get("pending"),
                "Run changed. Check its latest state.",
            )
            phase = r.get("phase")
            permitted = {
                "run": {"PAUSED"},
                "step": {"PAUSED"},
                "pause": {"RUNNING"},
                "answer": {"PROMPT"},
                "abort": {"PAUSED", "PROMPT", "RUNNING", "WAITING", "FAULT"},
                "ack": {"FAULT"},
            }
            if r.get("test"):
                permitted.update(
                    interrupt={"WAITING"},
                    skip_wait={"INTERRUPTED"},
                    user_action={"PAUSED"},
                )
                permitted["step"].add("INTERRUPTED")
                permitted["abort"].add("INTERRUPTED")
            check(phase in permitted.get(op, set()), "Action unavailable in this state")
            check(
                not r.get("failed_tc") or op in ("run", "abort"),
                "Resume or abort after acknowledgment",
            )
            check(
                not r.get("uncertain") or op == "abort",
                "Uncertain command requires reconciliation",
            )
            value = p.get("answer", "")
            check(isinstance(value, str) and len(value) <= 512, "Invalid answer")
            if op == "answer" and r.get("choices"):
                options = r["choices"].split("\x04")
                check(
                    value in [str(i) for i in range(len(options))],
                    "Select a valid answer",
                )
            r["serial"] += 1
            r["pending"] = dict(op=op, answer=value, serial=r["serial"])
        event(db, r, "Controller action", op, actor)
    save(db, r)
    return present(db, user, r)


def recover_owner(db, user, p):
    """An unavailable owner can only be released by a separate, audited Admin action."""
    require(user, "admin")
    r = booking(db, p["id"])
    witness.require_current(r)
    reason = p["reason"].strip()[:240]
    check(
        reason
        and r.get("controller")
        and r["controller"] == p["owner"]
        and r["epoch"] == p["epoch"],
        "Check the current owner, epoch and recovery reason",
    )
    previous = get(db, "user", r["controller"])
    check(
        not previous["enabled"] and r["lease"] <= now_ms(),
        "Disable the unavailable account and wait for its control lease to expire",
    )
    check(
        r["state"] == "Running"
        and r["phase"] in ("PAUSED", "PROMPT")
        and not r.get("pending")
        and now_ms() - r["last_seen"] < 5000,
        "Recovery requires a confirmed live native pause",
    )
    audit(
        db,
        user["id"],
        "owner recovery",
        r["id"],
        reason,
        {"owner": previous["id"]},
        {"owner": None},
    )
    event(db, r, "Owner released", previous["id"] + " · " + reason, user["id"])
    r.update(controller=None, binding=None, lease=0, claim=None, epoch=r["epoch"] + 1)
    save(db, r)
    return present(db, user, r)


def settle(db, user, p):
    """Reclaim a failed worker only with positive evidence of a new boot."""
    from .runtime import read, slot_dir
    from .telemetry import interrupt

    require(user, "admin")
    r = booking(db, p["id"])
    reason = p["reason"].strip()[:240]
    check(
        reason
        and scoped(user, r["satellite"])
        and r["state"] == "Uncertain"
        and p["execution"] == r["execution_id"],
        "Review this uncertain execution first",
    )
    ready = read(slot_dir(r["slot"]) / "out" / "ready")
    boot = witness.replacement(r, ready)
    check(
        boot,
        "A fresh, independently witnessed replacement worker is required",
    )
    check(
        not r.get("uncertain")
        and not db.execute(
            "SELECT 1 FROM commands WHERE booking=? AND result NOT IN ('SUCCEEDED','Rejected')",
            (r["id"],),
        ).fetchone(),
        "Resolve outstanding simulator outcomes first",
    )
    check(
        db.execute(
            "UPDATE slots SET job=NULL,heartbeat=0 WHERE slot=? AND job=?",
            (r["slot"], r["id"]),
        ).rowcount
        == 1,
        "Reservation changed",
    )
    interrupt(db, r)
    db.execute("DELETE FROM seats WHERE booking=?", (r["id"],))
    r.update(
        state="ERROR",
        phase="ERROR",
        alert=None,
        controller=None,
        binding=None,
        lease=0,
        claim=None,
        pending=None,
        epoch=r["epoch"] + 1,
        reason="Worker lost · native terminal report unavailable",
        settled_at=now_ms(),
    )
    Calendar.save(db, r, "Lost worker reconciled")
    event(db, r, "Worker loss reconciled", reason + " · native ASRUN gap", user["id"])
    audit(
        db,
        user["id"],
        "worker loss",
        r["id"],
        reason,
        {"boot": r["worker_boot"]},
        {"boot": boot},
    )
    return present(db, user, r)


def notices(db, user, runs):
    # Global event numbers are stable across reconnects. Do not publish the
    # potentially sensitive event detail, prompt text or another user's reads.
    kinds = {
        "Scheduled": "Starting soon",
        "Waiting": "Resource conflict or delay",
        "Control requested": "Control requested",
        "PAUSED": "Resume required",
        "PROMPT": "Answer required",
        "Command Rejected": "Command rejected",
        "Command Uncertain": "Command outcome uncertain",
        "Reconciled": "Effect reconciled",
        "Missed": "Missed start",
        "ERROR": "Execution failed",
        "Uncertain": "Outcome uncertain",
        "Revoked": "Authorization revoked",
        "Acknowledged": "Resume required",
    }
    visible = {r["id"]: r for r in runs}
    if not visible:
        return []
    result, scheduled = [], set()
    clock = now_ms()
    for e in db.execute(
        "SELECT e.seq,e.kind,e.booking,e.at,n.at AS seen FROM events e "
        "LEFT JOIN notice_reads n ON n.seq=e.seq AND n.account=? ORDER BY e.seq DESC",
        (user["id"],),
    ):
        r, kind = visible.get(e["booking"]), e["kind"]
        if r is None or kind not in kinds:
            continue
        if kind == "Scheduled":
            if (
                r["id"] in scheduled
                or r["state"] != "Booked"
                or not 0 <= r["start"] - clock <= 900000
            ):
                continue
            scheduled.add(r["id"])
        if kind == "Control requested" and user["id"] != r["controller"]:
            continue
        result.append(
            dict(
                id=e["seq"],
                booking=e["booking"],
                at=e["at"],
                label=kinds[kind],
                read=e["seen"] is not None,
            )
        )
    return result


def snapshot(db, user):
    satellites = [s for s in records(db, "satellite").values() if scoped(user, s["id"])]
    all_runs = bookings(db)
    runs = [present(db, user, r) for r in all_runs if may_view(user, r)]
    uncertain = {r["id"] for r in all_runs if r["state"] == "Uncertain"}
    slots = list(db.execute("SELECT * FROM slots"))
    workers = witness.boots()
    threshold = now_ms() - 5000
    dictionaries = records(db, dss_database.TABLE)
    for sat in satellites:
        sat["testDatabaseVersion"] = dictionaries.get(sat["test"], {}).get("version", 0)
        row = db.execute(
            "SELECT heartbeat FROM instances WHERE sat=?", (sat["id"],)
        ).fetchone()
        sat["healthy"] = bool(row and row[0] > now_ms() - 6000)
    result = dict(
        user=user,
        satellites=satellites,
        bookings=runs,
        notices=notices(db, user, runs),
        clock=now_ms(),
        revisions=[
            {k: v for k, v in r.items() if k != "source"} for r in catalog(db, user)
        ],
        limits=get(db, "settings", "limits"),
        **preferences(db, user["id"]),
        unavailable=sum(
            x["job"] in uncertain
            or not witness.available(workers, x)
            or (not x["job"] and x["heartbeat"] <= threshold)
            for x in slots
        ),
        queued=sum(
            r["state"] == "Waiting for resource"
            or (r["state"] == "Booked" and r["start"] <= now_ms())
            for r in runs
        ),
        slots=[
            dict(slot=x["slot"], busy=bool(x["job"]))
            for x in slots
            if (x["heartbeat"] > threshold and witness.available(workers, x))
            or x["job"]
        ],
    )
    result["assistant"] = admin_ai.OPTIONS
    if allows(user, "admin"):
        result["builtinAdmin"] = BUILTIN_ADMIN
        result["registry"] = {
            k: [redact(v) for v in records(db, k).values()]
            for k in ("user", "role", "satellite", "simulator")
        }
        result["audit"] = [
            dict(r)
            for r in db.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 250")
        ]
    return result


def editor_check(path, token, action, p, targets):
    """Resolve the development binding under authorization, then release SQLite."""
    from .language import precompile

    with transaction(path, write=False) as db:
        user = authenticated(db, token)
        require(user, "developer", "engineer")
        check(scoped(user, p["sat"]), "Satellite denied", 403)
        sat = get(db, "satellite", p["sat"])
        if action == "editor_catalog":
            from .runtime import simulator

            check(sat["enabled"], "Satellite disabled", 503)
            console = simulator(db, targets, sat["test"])
            db_record = dss_database.saved(db, sat["test"])
    if action == "precompile":
        source = p["source"]
        check(
            isinstance(source, str) and len(source.encode()) <= 32768,
            "Invalid source length",
        )
        return dict(error=precompile(source))

    # The static database does not list the supplemental pointing channels.
    # Only expose names, never telemetry values or command arguments.
    catalog = console.request("/api/v1/catalog")
    packet = console.request("/api/v1/telemetry")
    commands = {row["name"] for row in catalog["commands"]}
    telemetry = {row["item_id"] for row in catalog["telemetry"]}
    check(commands and telemetry, "Incomplete DSS database", 503)
    telemetry.update(row["item_id"] for row in packet["samples"])
    check(
        not db_record or catalog.get("database_digest") == db_record["digest"],
        "Database changed",
    )
    names = dss_database.aliases(db_record)
    commands.update(names["commands"])
    telemetry.update(names["telemetry"])
    return dict(
        destination=sat["test"],
        commands=sorted(commands),
        telemetry=sorted(telemetry),
    )


def dispatch(path, token, action, p, targets, local):
    if action in ("dss_database", "preview_database", "save_database"):
        return dss_database.handle(path, token, action, p, targets)
    if action == "workspace_support":
        return admin_ai.support(path, token, p)
    if action in ("precompile", "editor_catalog"):
        return editor_check(path, token, action, p, targets)
    if action == "admin_suggest":
        # An external request must never hold a calendar transaction open.
        return admin_ai.suggest(path, token, p, targets)
    with transaction(
        path,
        write=action
        not in ("state", "source", "detail", "changes", "dss", "scenarios"),
    ) as db:
        user = authenticated(db, token)
        if action == "logout":
            db.execute("DELETE FROM sessions WHERE token=?", (token_hash(token),))
            return {}
        if action == "state":
            return snapshot(db, user)
        if action == "preferences":
            return save_preference(db, user, p)
        if action == "read_notice":
            row = booking(db, p["booking"])
            check(
                may_view(user, row)
                and type(p["id"]) is int
                and any(n["id"] == p["id"] for n in notices(db, user, [row])),
                "Notice unavailable",
                404,
            )
            db.execute(
                "INSERT OR IGNORE INTO notice_reads VALUES(?,?,?)",
                (user["id"], p["id"], now_ms()),
            )
            return {}
        if action == "admin":
            return admin(db, user, p, targets, local)
        if action == "recover":
            return recover_owner(db, user, p)
        if action == "settle":
            return settle(db, user, p)
        if action in ("save", "submit", "review"):
            return review(db, path, user, action, p)
        if action == "source":
            rev = get(db, "revision", p["id"])
            check(revision_access(user, rev), "Source denied", 403)
            return rev
        if action in ("preview", "book", "cancel"):
            return plan(db, user, action, p)
        if action == "operate":
            return operate(db, user, p, token)
        if action in ("detail", "changes"):
            r = booking(db, p["id"])
            check(may_view(user, r), "Unknown session", 404)
            allowed = (
                r["state"] not in LIVE
                or user["id"] == r.get("controller")
                or user["id"] in participants(db, r)
            )
            check(allowed, "Join the session first", 403)
            if action == "changes":
                # A watch cannot reserve seats, refresh a lease or claim control.
                # Only send change markers. Data access is checked again on refresh.
                last = db.execute(
                    "SELECT seq,kind FROM events WHERE booking=? ORDER BY seq DESC LIMIT 1",
                    (r["id"],),
                ).fetchone()
                observed = db.execute(
                    "SELECT record FROM observations WHERE booking=? ORDER BY rowid DESC LIMIT 1",
                    (r["id"],),
                ).fetchone()
                t = json.loads(observed[0]) if observed else {}
                return dict(
                    id=r["id"],
                    state=r["state"],
                    epoch=r.get("epoch"),
                    phase=r.get("phase"),
                    event=last["seq"] if last else None,
                    kind=last["kind"] if last else None,
                    count=t.get("count"),
                    observation=t.get("id"),
                    closed=r["state"] not in LIVE,
                )
            report = db.execute(
                "SELECT text FROM reports WHERE booking=?", (r["id"],)
            ).fetchone()
            return dict(
                booking=present(db, user, r),
                history_size=db.execute(
                    "SELECT total FROM history_sizes WHERE booking=?", (r["id"],)
                ).fetchone()[0],
                source=get(db, "revision", r["source_revision"])["source"],
                observations=[
                    json.loads(x[0])
                    for x in db.execute(
                        "SELECT record FROM observations WHERE booking=? ORDER BY rowid",
                        (r["id"],),
                    )
                ],
                commands=[
                    dict(v)
                    for v in db.execute(
                        "SELECT * FROM commands WHERE booking=? ORDER BY at", (r["id"],)
                    )
                ],
                events=[
                    dict(v)
                    for v in db.execute(
                        "SELECT * FROM events WHERE booking=? ORDER BY seq", (r["id"],)
                    )
                ],
                report=report[0] if report else "",
            )
        if action == "scenarios":
            choices = scenarios()
            if not p.get("name"):
                return list(choices)
            rows = fixture_rows(choices[p["name"]], now_ms())
            placements, conflicts = arrange([], rows)
            return dict(drafts=rows, placements=placements, conflicts=conflicts)
        if action in ("dss", "clock"):
            from .runtime import simulator

            require(user, "monitor", "controller", "dss", "developer", "engineer")
            sat = get(db, "satellite", p["sat"])
            check(scoped(user, p["sat"]), "Satellite denied", 403)
            if p.get("test"):
                require(user, "developer", "engineer")
            dest = sat["test" if p.get("test") else "dss"]
            console = simulator(db, targets, dest)
            if action == "clock":
                require(user, "dss")
                check(dest == p["destination"], "Target changed")
                receipt = console.control(p["request"])
                if receipt.get("tick") is None:
                    receipt["tick"] = console.request("/api/v1/state")["core"]["tick"]
                audit(db, user["id"], "clock", dest, p["request"]["action"])
                return receipt
            commands = [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM commands WHERE sat=? AND dss=? ORDER BY at DESC LIMIT 100",
                    (p["sat"], dest),
                )
            ]
            return dict(
                state=console.state(),
                commands=commands,
                destination=dest,
                database_version=dss_database.saved(db, dest).get("version", 0),
                sampled_at=now_ms(),
                satellite=sat["id"],
            )
        raise Fault(404, "Unknown operation")
