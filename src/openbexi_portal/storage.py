"""Durable portal identities, configuration and versioned procedure catalog."""

from __future__ import annotations

import ast
from contextlib import contextmanager, nullcontext
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
import subprocess
import threading
import uuid

from openbexi_spell_server.contracts import Fault, identifier
from openbexi_spell_server.portal_schedule import Calendar, now_ms
from .exercises import INITIAL
from .language import executable_source, validate_source

ROLES = {"admin", "controller", "monitor", "developer", "engineer", "dss"}
BUILTIN_ADMIN = "openbexi"
TIMELINE_STYLES = ("classic", "midnight", "paper", "contrast")
DISPLAY_FLAGS = {"legend", "overview", "nowLine", "inertia", "depth", "compact"}
TIMELINE_FILTERS = (
    "search",
    "lane",
    "procFilter",
    "typeFilter",
    "stateFilter",
    "ownerFilter",
)
PANEL_KEYS = {
    "admin.ai",
    "admin.records",
    "development.library",
    "development.ai",
    "dss.database",
    "dss.ai",
    "executor.sidebar",
    "monitor.sidebar",
    "dss.telemetry",
    "dss.log",
    *(
        f"{workspace}.{panel}"
        for workspace in ("timeline", "test-timeline")
        for panel in ("left", "right", "overview")
    ),
}
LIVE = ("Preparing", "Starting", "Running", "Uncertain", "Awaiting settlement")
OPEN = LIVE + ("Booked", "Waiting for resource")


def uid():
    return str(uuid.uuid4())


def check(ok, message, status=409):
    if not ok:
        raise Fault(status, message)


def effective_user(db, user):
    """Resolve custom roles at the authorization boundary, including for queued work."""
    assigned = set(user["roles"])
    grants = assigned & ROLES
    if assigned - ROLES:
        custom = records(db, "role")
        for name in assigned - ROLES:
            grants.update(custom.get(name, {}).get("grants", []))
    return dict(redact(user), permissions=sorted(grants & ROLES))


def allows(user, *roles):
    permissions = user.get("permissions", user["roles"])
    return "admin" in permissions or bool(set(permissions).intersection(roles))


def require(user, *roles):
    check(allows(user, *roles), "Insufficient permissions", 403)


def scoped(user, satellite):
    return allows(user, "admin") or satellite in user["satellites"]


def secret(password, salt=None):
    check(
        isinstance(password, str) and 8 <= len(password) <= 256,
        "Use 8–256 characters",
        400,
    )
    salt = salt or secrets.token_hex(16)
    return (
        salt
        + ":"
        + hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1
        ).hex()
    )


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def records(db, kind):
    return {
        key: json.loads(data)
        for key, data in db.execute(
            "SELECT name,data FROM registry WHERE kind=? ORDER BY name", (kind,)
        )
    }


def get(db, kind, name):
    row = db.execute(
        "SELECT data FROM registry WHERE kind=? AND name=?", (kind, name)
    ).fetchone()
    check(row, "Unknown " + kind, 404)
    return json.loads(row[0])


def redact(record):
    return {
        k: v
        for k, v in record.items()
        if k not in ("password", "hash", "source", "tab", "proof")
    }


def audit(db, user, kind, target, note, before=None, after=None):
    db.execute(
        "INSERT INTO audit(at,actor,kind,target,note,previous,current) VALUES(?,?,?,?,?,?,?)",
        (
            now_ms(),
            user,
            kind,
            target,
            note,
            json.dumps(redact(before or {})),
            json.dumps(redact(after or {})),
        ),
    )


def put(db, kind, key, body, user, reason):
    old = records(db, kind).get(key, {})
    version = old.get("version", 0)
    if kind == "role" and not old:
        # Reusing an ID must not let an old editor silently modify the new role.
        last = db.execute(
            "SELECT previous FROM audit WHERE kind='role' AND target=? ORDER BY id DESC LIMIT 1",
            (key,),
        ).fetchone()
        if last:
            version = json.loads(last[0]).get("version", 0)
    body.update(id=key, version=version + 1)
    db.execute(
        "INSERT OR REPLACE INTO registry VALUES(?,?,?)", (kind, key, json.dumps(body))
    )
    audit(db, user, kind, key, reason, old, body)
    return redact(body)


def event(db, run, kind, detail, actor="context"):
    db.execute(
        "INSERT INTO events(booking,at,kind,detail,actor) VALUES(?,?,?,?,?)",
        (run["id"], now_ms(), kind, str(detail)[:2000], actor),
    )


def bookings(db):
    return [
        json.loads(x[0]) for x in db.execute("SELECT data FROM bookings ORDER BY seq")
    ]


def booking(db, key):
    row = db.execute(
        "SELECT data FROM bookings WHERE id=?", (identifier(key),)
    ).fetchone()
    check(row, "Unknown session", 404)
    return json.loads(row[0])


def save(db, r):
    db.execute("UPDATE bookings SET data=? WHERE id=?", (json.dumps(r), r["id"]))


# Queue local writers before they enter SQLite. Repeated short admission
# transactions must not overtake a scheduler sleeping in SQLite's busy handler.
_writer = threading.Lock()


@contextmanager
def transaction(path, *, write=True):
    with _writer if write else nullcontext():
        db = sqlite3.connect(path, timeout=8, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        finally:
            db.close()


def production_password(password, account):
    check(
        isinstance(password, str)
        and 16 <= len(password) <= 256
        and password.strip().casefold() not in ("openbexi", account.casefold()),
        "Use a unique credential of at least 16 characters",
        400,
    )


def init(path, password, targets, *, local=True):
    if not local:
        production_password(password, BUILTIN_ADMIN)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Calendar(path, "bootstrap", {})
    with sqlite3.connect(path) as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS registry(kind TEXT,name TEXT,data TEXT,PRIMARY KEY(kind,name));
        CREATE TABLE IF NOT EXISTS blackboards(target TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS deployment(id INTEGER PRIMARY KEY,profile TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,account TEXT,expires INTEGER);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,at INTEGER,actor TEXT,kind TEXT,target TEXT,note TEXT,previous TEXT,current TEXT);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,booking TEXT,at INTEGER,kind TEXT,detail TEXT,actor TEXT);
        CREATE INDEX IF NOT EXISTS event_booking ON events(booking,seq);
        CREATE TABLE IF NOT EXISTS history_sizes(booking TEXT PRIMARY KEY, total INTEGER NOT NULL);
        INSERT OR IGNORE INTO history_sizes SELECT booking,count(*) FROM events GROUP BY booking;
        CREATE TRIGGER IF NOT EXISTS count_history AFTER INSERT ON events BEGIN
            INSERT INTO history_sizes VALUES (new.booking,1)
            ON CONFLICT(booking) DO UPDATE SET total=total+1;
        END;
        CREATE TABLE IF NOT EXISTS notice_reads(account TEXT,seq INTEGER,at INTEGER,PRIMARY KEY(account,seq));
        CREATE TABLE IF NOT EXISTS seats(booking TEXT,account TEXT,expires INTEGER,PRIMARY KEY(booking,account));
        CREATE TABLE IF NOT EXISTS reports(booking TEXT PRIMARY KEY,text TEXT);
        CREATE TABLE IF NOT EXISTS observations(id TEXT PRIMARY KEY,booking TEXT,record TEXT);
        CREATE INDEX IF NOT EXISTS observation_booking ON observations(booking);
        CREATE TABLE IF NOT EXISTS commands(id TEXT PRIMARY KEY,booking TEXT,sat TEXT,dss TEXT,proc TEXT,execution TEXT,command TEXT,at INTEGER,result TEXT,latency INTEGER,receipt TEXT);
        CREATE TABLE IF NOT EXISTS instances(sat TEXT PRIMARY KEY,heartbeat INTEGER);
        CREATE TABLE IF NOT EXISTS slots(slot INTEGER PRIMARY KEY,heartbeat INTEGER,incarnation TEXT,job TEXT);
        """)
    with transaction(path) as db:
        profile = "local" if local else "secure"
        prior = db.execute("SELECT profile FROM deployment WHERE id=1").fetchone()
        check(
            (prior and prior[0] == profile)
            or (not prior and (local or not records(db, "user"))),
            "Use a separate data volume for this credential profile",
        )
        db.execute("INSERT OR IGNORE INTO deployment VALUES(1,?)", (profile,))
        if records(db, "user"):
            names = {v["name"] for v in records(db, "revision").values()}
            for name, (folder, mode, source) in INITIAL.items():
                if name not in names:
                    revision(
                        db,
                        path,
                        "system",
                        name,
                        folder,
                        mode,
                        source,
                        "*",
                        ast.get_docstring(ast.parse(executable_source(source)))
                        or "Delivered simulator exercise",
                        seed=True,
                    )
            return
        put(
            db,
            "user",
            BUILTIN_ADMIN,
            dict(roles=["admin"], satellites=[], enabled=True, hash=secret(password)),
            "system",
            "Provision",
        )
        put(db, "settings", "limits", dict(monitors=2), "system", "Defaults")
        for name in targets:
            put(
                db,
                "simulator",
                name,
                dict(label=name, endpoint=name, enabled=True),
                "system",
                "Provision",
            )
        for sat, dest in (("SAT-A", "dss-a"), ("SAT-B", "dss-b")):
            put(
                db,
                "satellite",
                sat,
                dict(
                    label=sat,
                    dss=dest,
                    test="test-" + dest,
                    enabled=True,
                    service=["Antenna-1", "Antenna-2"],
                    resource=["Receiver-A", "Receiver-B"],
                    shared=False,
                ),
                "system",
                "Provision",
            )
        for name, (folder, mode, source) in INITIAL.items():
            revision(
                db,
                path,
                "system",
                name,
                folder,
                mode,
                source,
                "*",
                ast.get_docstring(ast.parse(executable_source(source)))
                or "Delivered simulator example",
                seed=True,
            )


def revision(
    db, path, user, name, folder, mode, source, sat, summary, seed=False, parent=None
):
    identifier(name, maximum=64)
    check(
        name.isidentifier() and name not in ("openbexi_sim", "_slot_protocol"),
        "Choose a Python module name",
    )
    identifier(folder, maximum=48)
    check(mode in ("automatic", "manual"), "Invalid mode")
    check(
        isinstance(source, str) and 1 <= len(source.encode()) <= 32768,
        "Invalid source length",
    )
    try:
        validate_source(source)
    except (SyntaxError, ValueError) as error:
        raise Fault(
            400,
            f"Syntax error on line {getattr(error, 'lineno', 1)}. {getattr(error, 'msg', 'Invalid source')}",
        ) from error
    # Only data enters Git. Never check out or load user code in the web process.
    repo = Path(path).parent / "procedures.git"
    if not repo.exists():
        subprocess.run(
            ["git", "init", "--quiet", "--bare", str(repo)], check=True, timeout=10
        )

    def git(*args, raw=b""):
        return (
            subprocess.run(
                [
                    "git",
                    "--git-dir",
                    str(repo),
                    "-c",
                    "user.name=SPELL",
                    "-c",
                    "user.email=portal@localhost",
                    *args,
                ],
                input=raw,
                capture_output=True,
                check=True,
                timeout=6,
            )
            .stdout.decode()
            .strip()
        )

    blob = git("hash-object", "-w", "--stdin", raw=source.encode())
    meta = git(
        "hash-object",
        "-w",
        "--stdin",
        raw=json.dumps([user, folder, mode, sat, uid()]).encode(),
    )
    tree = git(
        "mktree",
        raw=f"100644 blob {blob}\t{name}.py\n100644 blob {meta}\tmetadata.json\n".encode(),
    )
    sha = git("commit-tree", tree, *(["-p", parent] if parent else []), "-m", summary)
    git("update-ref", "refs/revisions/" + sha, sha)
    return put(
        db,
        "revision",
        sha,
        dict(
            name=name,
            folder=folder,
            mode=mode,
            source=source,
            author=user,
            sat=sat,
            status="Approved" if seed else "Draft",
            summary=summary,
            parent=parent,
            created=now_ms(),
            reviewer="distribution" if seed else None,
            active=seed,
        ),
        user,
        "Revision saved",
    )


def login(path, account, password):
    with transaction(path, write=False) as db:
        users = records(db, "user")
        person = users.get(account)
        expected = (person or next(iter(users.values())))["hash"]
    supplied = secret(password, expected.split(":")[0])
    check(
        person and person["enabled"] and hmac.compare_digest(expected, supplied),
        "Incorrect login or password",
        403,
    )
    token = secrets.token_urlsafe(32)
    with transaction(path) as db:
        check(get(db, "user", account) == person, "Identity changed", 403)
        db.execute("DELETE FROM sessions WHERE expires<=?", (now_ms(),))
        db.execute(
            "INSERT INTO sessions VALUES(?,?,?)",
            (token_hash(token), account, now_ms() + 28800000),
        )
    return token


def authenticated(db, token):
    session = db.execute(
        "SELECT account FROM sessions WHERE token=? AND expires>?",
        (token_hash(token), now_ms()),
    ).fetchone()
    check(session, "Sign in required", 401)
    u = get(db, "user", session[0])
    check(u["enabled"], "Account disabled", 403)
    return effective_user(db, u)


def revoke_sessions(db, account):
    db.execute("DELETE FROM sessions WHERE account=?", (account,))
    db.execute("DELETE FROM seats WHERE account=?", (account,))


def preferences(db, account):
    row = db.execute(
        "SELECT data FROM registry WHERE kind='preferences' AND name=?", (account,)
    ).fetchone()
    if row:
        return json.loads(row[0])
    # Preserve the existing installation's appearance until each user chooses their own.
    default = records(db, "settings").get(
        "timeline", {"id": "timeline", "style": "classic", "version": 0}
    )
    return dict(preferenceVersion=0, panelSizes={}, timeline=default)


def valid_window(window):
    return (
        isinstance(window, dict)
        and set(window) == {"start", "span"}
        and type(window["start"]) is int
        and type(window["span"]) is int
        and 1000 <= window["span"] <= 8 * 10**13
        and -6 * 10**13 <= window["start"] <= 12 * 10**13 - window["span"]
    )


def valid_filter(key, value):
    if not isinstance(value, str) or len(value) > 256:
        return False
    if key == "typeFilter":
        return value in ("All", "CMD", "RNG", "INFO")
    if key == "stateFilter":
        return value in (
            "All",
            "Booked",
            "Running",
            "PAUSED",
            "PROMPT",
            "FAULT",
            "FINISHED",
            "ABORTED",
            "ERROR",
            "Cancelled",
            "Missed",
            "Uncertain",
            "Revoked",
        )
    return True


def update_workspace(prefs, patch):
    name = patch.get("workspace")
    check(name in ("timeline", "test-timeline"), "Unknown timeline", 400)
    workspace = prefs.setdefault("workspaces", {}).setdefault(name, {})
    controls = workspace.setdefault("controls", {})
    if set(patch) == {"account", "workspace", "controls"}:
        fields = patch["controls"]
        check(type(fields) is dict and fields, "Choose timeline controls", 400)
        for key, value in fields.items():
            if key in TIMELINE_FILTERS:
                check(valid_filter(key, value), "Invalid filter value", 400)
            elif key in ("lockView", "autoScale", "filtersOpen", "attention"):
                check(type(value) is bool, "Invalid timeline option", 400)
            elif key == "mode":
                check(value in ("chart", "list", "table"), "Unknown display", 400)
            elif key == "range":
                check(value is None or valid_window(value), "Invalid time range", 400)
            elif key == "selectedView":
                check(
                    isinstance(value, str)
                    and (not value or value in workspace.get("views", {})),
                    "Unknown view",
                    400,
                )
            else:
                raise Fault(400, "Unknown timeline control")
        controls.update(fields)
        check(
            not (controls.get("lockView") and controls.get("autoScale")),
            "Unlock the timeline before using auto scale.",
        )
        return
    check(
        set(patch) == {"account", "workspace", "name", "view"},
        "Invalid view update",
        400,
    )
    key, view = patch["name"], patch["view"]
    views = workspace.setdefault("views", {})
    check(
        isinstance(key, str)
        and 0 < len(key) <= 80
        and key.strip() == key
        and key.isprintable(),
        "Use a view name of 1–80 characters",
        400,
    )
    if view is None:
        views.pop(key, None)
        if controls.get("selectedView") == key:
            controls.pop("selectedView")
        return
    check(
        isinstance(view, dict)
        and set(view) == {"start", "span", "values"}
        and valid_window({"start": view["start"], "span": view["span"]}),
        "Invalid saved range",
        400,
    )
    values = view["values"]
    check(
        isinstance(values, list)
        and len(values) == len(TIMELINE_FILTERS)
        and all(
            valid_filter(k, v) for k, v in zip(TIMELINE_FILTERS, values, strict=True)
        ),
        "Invalid saved filters",
        400,
    )
    check(
        key in views or len(views) < 100,
        "This timeline already has 100 views. Delete one before adding another.",
    )
    views[key] = view
    controls["selectedView"] = key


def save_preference(db, user, changes):
    """Merge one change under the signed-in identity in the current write transaction."""
    account = user["id"]
    check(changes.get("account") == account, "Sign-in changed. Reopen this page.", 403)
    prefs = preferences(db, account)
    # Legacy browser migration can race another login from the same account.
    # Never overwrite a setting or a named view that already exists.
    if changes.get("initial") is True:
        changes = {k: v for k, v in changes.items() if k != "initial"}
        if set(changes) in ({"account", "theme"}, {"account", "display"}):
            if ("theme" in changes and "theme" in prefs) or (
                "display" in changes and "display" in prefs
            ):
                return prefs
        elif (
            set(changes) == {"account", "workspace", "name", "view"}
            and isinstance(changes["workspace"], str)
            and isinstance(changes["name"], str)
            and changes["view"] is not None
        ):
            previous = prefs.get("workspaces", {}).get(changes["workspace"], {})
            if changes["name"] in previous.get("views", {}):
                return prefs
        else:
            raise Fault(400, "Invalid preference import")
    if set(changes) == {"account", "theme"}:
        check(changes["theme"] in ("light", "dark"), "Unknown theme", 400)
        prefs["theme"] = changes["theme"]
    elif "workspace" in changes:
        update_workspace(prefs, changes)
    elif set(changes) == {"account", "panel", "size"}:
        panel, size = changes["panel"], changes["size"]
        check(isinstance(panel, str) and panel in PANEL_KEYS, "Unknown panel", 400)
        if size is None:
            prefs["panelSizes"].pop(panel, None)
        else:
            check(type(size) is int and 24 <= size <= 16384, "Invalid panel size", 400)
            prefs["panelSizes"][panel] = size
    elif set(changes) in (
        {"account", "display"},
        {"account", "style", "version"},
        {"account", "style", "version", "display"},
    ):
        if "display" in changes:
            flags = changes["display"]
            check(
                type(flags) is dict
                and flags
                and flags.keys() <= DISPLAY_FLAGS
                and all(type(v) is bool for v in flags.values()),
                "Invalid display settings",
                400,
            )
            prefs.setdefault("display", {}).update(flags)
        if "style" in changes:
            update_style(prefs, changes)
    else:
        raise Fault(400, "Unknown preference")
    prefs["preferenceVersion"] += 1
    db.execute(
        "INSERT OR REPLACE INTO registry VALUES('preferences',?,?)",
        (account, json.dumps(prefs)),
    )
    return prefs


def update_style(prefs, changes):
    style, version = changes["style"], changes["version"]
    check(style in TIMELINE_STYLES, "Choose a timeline style", 400)
    check(
        type(version) is int and version == prefs["timeline"]["version"],
        "Timeline style changed. Reopen settings before saving.",
    )
    prefs["timeline"] = dict(id="timeline", style=style, version=version + 1)


def valid_roles(names, allowed):
    return (
        isinstance(names, list)
        and bool(names)
        and all(isinstance(name, str) and name in allowed for name in names)
        and len(names) == len(set(names))
    )


def edit_role(db, key, old, fields, delete, actor, reason, expected_members):
    check(key.casefold() not in ROLES, "Built-in roles are protected", 400)
    members = [
        name for name, entry in records(db, "user").items() if key in entry["roles"]
    ]
    if delete:
        check(old, "Unknown role", 404)
        check(not members, "Remove this role from all users before deleting it.")
        db.execute("DELETE FROM registry WHERE kind='role' AND name=?", (key,))
        audit(db, actor, "role", key, "Delete " + reason, old)
        return {}
    grants = fields.get("grants")
    check(valid_roles(grants, ROLES), "Select one or more built-in permissions", 400)
    label = (fields.get("label") or "").strip() or key
    check(
        len(label) <= 100 and label.casefold() not in ROLES,
        "Choose a distinct role name",
        400,
    )
    check(
        all(
            name == key or name.casefold() != key.casefold()
            for name in records(db, "role")
        ),
        "Role ID already in use",
    )
    if old and set(old["grants"]) != set(grants):
        check(
            expected_members is None or members == expected_members,
            "Assigned users changed. Review the list and save again.",
        )
        for account in members:
            revoke_sessions(db, account)
    return put(db, "role", key, dict(label=label, grants=sorted(grants)), actor, reason)


def admin(db, user, data, targets, local):
    require(user, "admin")
    kind, key = data["kind"], identifier(data["id"], maximum=64)
    check(
        kind in ("user", "role", "satellite", "simulator", "settings"),
        "Unknown resource",
    )
    if kind == "settings" and key == "timeline":
        check(not data.get("delete"), "Choose a timeline style", 400)
        actor = user["id"]
        old = preferences(db, actor)["timeline"]
        saved = save_preference(
            db,
            user,
            dict(
                account=data.get("account", actor),
                style=data["fields"].get("style"),
                version=data["version"],
            ),
        )["timeline"]
        audit(
            db,
            actor,
            "appearance",
            key,
            data.get("reason", "")[:240] or "Personal timeline style",
            old,
            saved,
        )
        return saved
    old = records(db, kind).get(key, {})
    check(
        old.get("version", 0) == data["version"],
        "Record changed. Reload before saving.",
    )
    actor = user["id"]
    delete = data.get("delete", False)
    fields = data.get("fields", {})
    reason = data.get("reason", "")[:240] or ("Delete" if delete else "Save")
    if kind == "role":
        return edit_role(
            db, key, old, fields, delete, actor, reason, data.get("members")
        )
    if kind == "settings":
        limit = fields["monitors"]
        check(
            not delete and key == "limits" and type(limit) is int and 1 <= limit <= 128,
            "Choose 1–128 monitors",
        )
        return put(db, kind, key, dict(monitors=limit), actor, reason)
    enabled = bool(fields.get("enabled", True))
    body = dict(enabled=enabled, label=str(fields.get("label") or key)[:100])
    if kind == "user":
        roles = fields.get("roles", [])
        if not delete:
            custom = records(db, "role")
            check(valid_roles(roles, ROLES | custom.keys()), "Select valid roles")
            if "roleVersions" in data:
                check(
                    data["roleVersions"]
                    == {
                        name: custom[name]["version"]
                        for name in roles
                        if name in custom
                    },
                    "Role changed. Reopen the user and review permissions before saving.",
                )
            scopes = fields.get("satellites", [])
            check(set(scopes) <= records(db, "satellite").keys(), "Unknown satellite")
            password = fields.get("password")
            if not local and password:
                production_password(password, key)
                for other in records(db, "user").values():
                    digest = other["hash"]
                    check(
                        not hmac.compare_digest(
                            digest, secret(password, digest.split(":")[0])
                        ),
                        "Choose a unique password",
                        400,
                    )
            check(local or password != "openbexi", "Simulator password not allowed")
            check(password or old, "Password required")
            body.update(
                roles=roles,
                satellites=scopes,
                hash=secret(password) if password else old["hash"],
            )
        if delete or "admin" not in roles or not enabled:
            check(key != BUILTIN_ADMIN, "Keep the built-in administrator enabled")
            check(
                any(
                    k != key and v["enabled"] and "admin" in v["roles"]
                    for k, v in records(db, "user").items()
                ),
                "Keep one enabled administrator",
            )
        if delete:
            check(
                not any(
                    key in (row["owner"], row.get("controller")) for row in bookings(db)
                ),
                "Account referenced by a booking. Deactivate instead.",
            )
            check(
                not any(
                    key in (v["author"], v.get("reviewer"))
                    for v in records(db, "revision").values()
                ),
                "Account referenced by a revision. Deactivate instead.",
            )
        revoke_sessions(db, key)
    if kind == "simulator":
        check(
            not any(
                key in (s["dss"], s["test"]) for s in records(db, "satellite").values()
            )
            or (
                not delete and enabled and fields.get("endpoint") == old.get("endpoint")
            ),
            "Simulator is assigned",
        )
        if not delete:
            endpoint = fields["endpoint"]
            check(endpoint in targets, "Use a provisioned simulator endpoint")
            check(
                not any(
                    k != key and v["endpoint"] == endpoint
                    for k, v in records(db, kind).items()
                ),
                "Endpoint already registered",
            )
            body.update(endpoint=endpoint)
    if kind == "satellite":
        held = any(r["satellite"] == key and r["state"] in OPEN for r in bookings(db))
        if delete:
            check(
                not any(r["satellite"] == key for r in bookings(db)),
                "History exists. Retire this satellite instead.",
            )
            check(
                not any(
                    key in entry["satellites"] for entry in records(db, "user").values()
                ),
                "Satellite is assigned to an account",
            )
        check(
            not held
            or (
                not delete and all(fields.get(k) == old.get(k) for k in ("dss", "test"))
            ),
            "Drain existing sessions first",
        )
        if not delete:
            for name in ("test", "dss"):
                body[name] = identifier(fields[name])
                check(get(db, "simulator", body[name])["enabled"], "Simulator disabled")
            for other in records(db, "satellite").values():
                if other["id"] != key:
                    check(
                        not {body["dss"], body["test"]}.intersection(
                            {other["dss"], other["test"]}
                        ),
                        "Simulator belongs to another satellite",
                    )
            share = body["dss"] == body["test"]
            check(
                not share
                or (fields.get("shared") is True and data.get("reason", "").strip()),
                "Explicit sharing approval and reason required",
            )
            body.update(
                shared=share,
                approved_by=actor if share else None,
                reason=reason if share else "",
            )
            for k, default in (
                ("service", ["Antenna-1", "Antenna-2"]),
                ("resource", ["Receiver-A", "Receiver-B"]),
            ):
                values = fields.get(k, default)
                check(
                    isinstance(values, list) and 1 <= len(values) <= 32,
                    "Resources required",
                )
                check(not held or values == old[k], "Drain before changing resources")
                body[k] = [identifier(v) for v in values]
    if delete:
        check(old and key != BUILTIN_ADMIN, "Cannot remove this record")
        db.execute("DELETE FROM registry WHERE kind=? AND name=?", (kind, key))
        if kind == "user":
            db.execute(
                "DELETE FROM registry WHERE kind='preferences' AND name=?", (key,)
            )
        if kind == "satellite":
            db.execute("DELETE FROM instances WHERE sat=?", (key,))
        audit(db, actor, kind, key, "Delete " + reason, old)
        return {}
    return put(db, kind, key, body, actor, reason)
