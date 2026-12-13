"""Contract checks for the optional SPELL server integration and offline assets."""

import html.parser
from importlib.resources import files
import json
from pathlib import Path
import uuid

import pytest


def test_offline_package():
    root = files("openbexi_portal").joinpath("web")
    text = root.joinpath("index.html").read_text(encoding="utf8")
    assets = set()

    class Page(html.parser.HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag in {"link", "script"}:
                attrs = dict(attrs)
                assets.add(attrs.get("src", attrs.get("href")))

    Page().feed(text)
    assert assets == {
        "app.css",
        "catalog.js",
        "app.js",
        "timeline.js",
        "spell-parser.js",
        "editor.js",
        "workspaces.js",
        "support.js",
    }
    for asset in assets:
        content = root.joinpath(asset).read_text(encoding="utf8")
        if asset == "catalog.js":
            # Public SPELL examples import the simulator helper by its module name.
            content = content.replace("from openbexi_sim import ", "")
        if asset == "editor.js":
            content = content.replace('"openbexi_sim"', "")
        assert ":// " not in content and "openbexi" not in content
        assert "https://" not in content


def test_standalone_catalog_matches_all_public_procedures():
    from openbexi_portal.exercises import INITIAL

    script = (
        files("openbexi_portal")
        .joinpath("web", "catalog.js")
        .read_text(encoding="utf8")
    )
    rows = json.loads(
        script.split("const bundledProcedures = ", 1)[1].strip().removesuffix(";")
    )
    assert len(rows) == len(INITIAL) >= 51
    assert {r["name"]: (r["folder"], r["mode"], r["source"]) for r in rows} == INITIAL
    assert all(set(r) == {"name", "folder", "mode", "source", "summary"} for r in rows)


@pytest.fixture
def service(tmp_path):
    pytest.importorskip(
        "openbexi_spell_server.portal_schedule",
        reason="Requires paired SPELL 0.8 server",
    )
    from openbexi_portal import operations as api, storage as store

    path = tmp_path / "calendar.sqlite"
    targets = {
        "dss-a": "local",
        "dss-b": "local",
        "test-dss-a": "local",
        "test-dss-b": "local",
    }
    store.init(path, "local-fixture", targets)
    token = store.login(path, "openbexi", "local-fixture")

    def call(action, **data):
        return api.dispatch(path, token, action, data, targets, True)

    with store.transaction(path) as db:
        db.execute("INSERT INTO instances VALUES(?,?)", ("SAT-A", store.now_ms()))
    return call, store, path, targets


def test_editor_checks_are_read_only_and_scoped_to_development(service, monkeypatch):
    from openbexi_portal import runtime
    from openbexi_portal.context_rpc import route

    call, store, path, _ = service
    requests = []

    class Console:
        def request(self, endpoint):
            requests.append(endpoint)
            if endpoint == "/api/v1/catalog":
                return dict(
                    commands=[dict(name="CMD1", arguments=["private"])],
                    telemetry=[dict(item_id="TM.CORE.MODE")],
                )
            assert endpoint == "/api/v1/telemetry"
            return dict(
                samples=[
                    dict(item_id="TM.AOCS.STATUS", engineering="LOCKED"),
                    dict(item_id="TM.CORE.MODE"),
                ]
            )

    def resolve(db, targets, destination):
        assert destination == "test-dss-a"
        return Console()

    monkeypatch.setattr(runtime, "simulator", resolve)
    assert route(None, "editor_catalog", {"sat": "SAT-A"}) == "SAT-A"
    before = call("state")
    assert call("editor_catalog", sat="SAT-A", destination="dss-b", test=False) == dict(
        destination="test-dss-a",
        commands=["CMD1"],
        telemetry=["TM.AOCS.STATUS", "TM.CORE.MODE"],
    )
    # No import, execution, save, booking, or DSS request from compilation.
    assert call(
        "precompile",
        sat="SAT-A",
        source="import does_not_exist\nraise RuntimeError('do not run')",
    ) == {"error": None}
    assert (
        "expected"
        in call("precompile", sat="SAT-A", source="if True\n pass")["error"]["message"]
    )
    for source in (1, "é" * 16385):
        with pytest.raises(store.Fault):
            call("precompile", sat="SAT-A", source=source)
    after = call("state")
    for field in ("bookings", "revisions", "audit"):
        assert before[field] == after[field]
    for role, sat in (
        ("monitor", "SAT-A"),
        ("developer", "SAT-B"),
        ("engineer", "SAT-B"),
    ):
        with store.transaction(path) as db:
            user = store.get(db, "user", "openbexi")
            store.put(
                db,
                "user",
                "openbexi",
                dict(user, roles=[role], satellites=["SAT-A"]),
                "fixture",
                "test",
            )
        for operation in ("precompile", "editor_catalog"):
            with pytest.raises(store.Fault) as denied:
                call(operation, sat=sat, source="pass")
            assert denied.value.status == 403
    assert requests == ["/api/v1/catalog", "/api/v1/telemetry"]


def test_immutable_draft_and_independent_review(service):
    call, store, path, targets = service
    fields = dict(
        name="probe", folder="BUS", source="x=1\n", sat="SAT-A", summary="Test"
    )
    d = call("save", **fields)
    assert d["mode"] == "automatic"
    with pytest.raises(store.Fault):
        call("submit", revision=d["id"], version=1, note="No test")
    with store.transaction(path) as db:
        item = store.get(db, "revision", d["id"])
        store.put(
            db, "revision", d["id"], dict(item, status="Pending"), "fixture", "test"
        )
    with pytest.raises(store.Fault):
        call("review", revision=d["id"], version=2, approve=True, note="Self review")
    new = call("save", parent=d["id"], mode="manual", **fields)
    assert new["id"] != d["id"] and not new["active"]
    assert call("source", id=d["id"])["status"] == "Superseded"
    assert call("source", id=d["id"])["mode"] == "automatic"


def test_dispatch_boundary_and_duplicate_start(service):
    from openbexi_portal.runtime import dispatch_due

    call, store, path, targets = service
    sat = call("state")["satellites"][0]
    rev = next(p for p in call("state")["revisions"] if p["name"] == "status_check")
    start = store.now_ms() + 60000
    plan = dict(
        mode="at",
        time=start,
        priority=1,
        type="CMD",
        duration=10000,
        tolerance=0,
        latest_end=None,
        service="Antenna-1",
        resource="Receiver-A",
        exclusive=True,
    )
    data = dict(key=str(uuid.uuid4()), plan=plan, sat=sat["id"], revision_id=rev["id"])
    r = call("book", **data)
    assert call("book", **data) == r
    assert r["execution_mode"] == "manual"
    with pytest.raises(store.Fault):
        call("book", **(data | {"plan": plan | {"duration": 12000}}))
    with store.transaction(path) as db:
        db.execute("INSERT INTO slots VALUES(0,?,?,NULL)", (start, "test"))
        dispatch_due(db, sat, r, start - 1)
        assert not r["execution_id"]
        dispatch_due(db, sat, r, start)
        assert (
            r["state"] == "Preparing"
            and r["dispatched"] == start
            and not r["controller"]
        )
        assert (
            db.execute(
                "SELECT COUNT(*) FROM events WHERE kind='Dispatched'"
            ).fetchone()[0]
            == 1
        )


def test_booking_start_and_manual_override_are_session_local(service):
    from openbexi_portal.runtime import dispatch_due

    call, store, path, _ = service
    state = call("state")
    sat = next(s for s in state["satellites"] if s["id"] == "SAT-A")
    revisions = {r["name"]: r for r in state["revisions"]}
    source = revisions["lrm_logic"]
    start = store.now_ms() + 60000
    plan = dict(
        mode="at",
        time=start,
        priority=1,
        type="CMD",
        duration=10000,
        tolerance=30000,
        latest_end=None,
        service="Antenna-1",
        resource="Receiver-A",
        exclusive=True,
    )
    data = dict(sat=sat["id"], revision_id=source["id"], plan=plan)
    original = call("book", key=str(uuid.uuid4()), **data)
    assert original["execution_mode"] == "automatic"
    later = start + 3600000
    edit = dict(
        data,
        id=original["id"],
        revision=original["revision"],
        key=str(uuid.uuid4()),
        plan=dict(plan, time=later, execution_mode="manual"),
    )
    preview = call("preview", **edit)
    assert preview["execution_mode"] == "manual"
    assert preview["earliest"] == preview["proposed"] == later
    assert preview["latest"] == later + 30000
    assert call("state")["bookings"][0]["start"] == start
    saved = call("book", **edit, expected=later)
    assert saved["id"] == original["id"] and saved["start"] == later
    assert saved["auto_latest_end"] and saved["latest_end"] == later + 40000
    assert saved["execution_mode"] == "manual"
    assert call("source", id=source["id"])["mode"] == "automatic"
    with pytest.raises(store.Fault) as stale:
        call("book", **dict(edit, key=str(uuid.uuid4())))
    assert stale.value.status == 409
    # A client editing only the time must keep the previous manual override.
    update = dict(
        edit,
        key=str(uuid.uuid4()),
        revision=saved["revision"],
        plan=dict(plan, time=later + 1000, latest_end=later + 20000),
    )
    assert call("preview", **update)["latest"] == later + 10000
    saved = call("book", **update)
    assert saved["execution_mode"] == "manual"
    assert not saved["auto_latest_end"] and saved["latest_end"] == later + 20000
    with store.transaction(path) as db:
        db.execute("INSERT INTO slots VALUES(0,?,?,NULL)", (saved["start"], "worker"))
        dispatch_due(db, sat, saved, saved["start"])
        assert saved["state"] == "Preparing" and saved["execution_mode"] == "manual"
    with pytest.raises(store.Fault) as started:
        call(
            "book",
            **dict(
                update,
                key=str(uuid.uuid4()),
                revision=saved["revision"],
                plan=dict(plan, time=later + 2000, execution_mode="automatic"),
            ),
        )
    assert started.value.status == 409


def test_booking_mode_rejects_invalid_values_and_forced_automatic_start(service):
    call, store, _, _ = service
    source = next(r for r in call("state")["revisions"] if r["name"] == "status_check")
    assert source["mode"] == "manual"
    for mode, status in (("invalid", 400), ("automatic", 403)):
        with pytest.raises(store.Fault) as error:
            call(
                "book",
                key=str(uuid.uuid4()),
                sat="SAT-A",
                revision_id=source["id"],
                plan={"execution_mode": mode},
            )
        assert error.value.status == status
    assert not call("state")["bookings"]


def test_credentials_never_exported(service):
    call, store, path, targets = service
    state = call("state")
    assert "hash" not in json.dumps(state) and "local-fixture" not in json.dumps(state)
    with store.transaction(path) as db, pytest.raises(store.Fault):
        store.admin(
            db,
            state["user"],
            dict(
                kind="user",
                id="openbexi",
                version=1,
                fields={"roles": ["admin"], "password": "openbexi"},
            ),
            targets,
            False,
        )


def test_bad_input_and_stale_edits(service):
    call, store, path, targets = service
    for name in ("../bad", "openbexi_sim", "a-b"):
        with pytest.raises(store.Fault):
            call(
                "save",
                name=name,
                folder="BUS",
                sat="SAT-A",
                source="x=1",
                summary="invalid",
            )
    call("admin", kind="settings", id="limits", fields={"monitors": 1}, version=1)
    with pytest.raises(store.Fault):
        call("admin", kind="settings", id="limits", fields={"monitors": 4}, version=1)
    assert call("state")["limits"]["monitors"] == 1


def test_native_line_updates_do_not_release_an_acknowledgment_hold(service):
    from openbexi_portal.runtime import consume

    for phase in ("FAULT", "PAUSED"):
        run = dict(phase=phase, failed_tc=phase == "PAUSED", serial=4, alert="hold")
        before = run.copy()
        consume(
            None,
            run,
            {"phase": "RUNNING", "serial": 2, "fields": {"Csp": "openbexi_sim:23"}},
        )
        assert run == before


def test_timeline_feed_scopes_and_revocation(service):
    from openbexi_portal.timeline_feed import TimelineCursor

    call, store, path, _ = service
    profile = dict(roles=["monitor", "developer"], satellites=["SAT-A"])
    call(
        "admin",
        kind="user",
        id="watcher",
        version=0,
        fields=dict(profile, password="watch-test"),
    )
    token = store.login(path, "watcher", "watch-test")
    ops, test = TimelineCursor(), TimelineCursor("rev-a")

    def poll():
        with store.transaction(path, write=False) as db:
            return ops.changed(db, token), test.changed(db, token)

    def record(db, satellite="SAT-A", revision=None):
        r = dict(
            id=store.uid(),
            satellite=satellite,
            test=bool(revision),
            source_revision=revision,
        )
        db.execute(
            "INSERT INTO bookings(id,data) VALUES(?,?)", (r["id"], json.dumps(r))
        )
        store.event(db, r, "Scheduled", "Sample")
        return r

    assert poll() == (True, True)
    assert poll() == (False, False)
    with store.transaction(path) as db:
        record(db, "SAT-B")
        record(db, "SAT-B", "rev-a")
        record(db, revision="rev-b")
    assert poll() == (False, False)
    with store.transaction(path) as db:
        record(db, revision="rev-a")
        assert poll() == (False, False)  # uncommitted rows
    assert poll() == (False, True)
    with store.transaction(path) as db:
        r = record(db)
        store.event(db, r, "PAUSED", "Manual")
    assert poll() == (True, False)  # one refresh covers both events
    assert poll() == (False, False)
    with store.transaction(path) as db:
        db.execute(
            "INSERT INTO seats VALUES(?,?,?)",
            (r["id"], "observer", store.now_ms() + 60000),
        )
    assert poll() == (True, False)
    with store.transaction(path) as db:
        db.execute("UPDATE seats SET expires=expires+60000")
    assert poll() == (False, False)
    with store.transaction(path) as db:
        db.execute("UPDATE seats SET expires=0")
    assert poll() == (True, False)
    call("admin", kind="settings", id="limits", fields={"monitors": 3}, version=1)
    assert poll() == (True, True)
    call(
        "admin",
        kind="user",
        id="watcher",
        version=1,
        fields=dict(profile, enabled=False),
    )
    with pytest.raises(store.Fault) as revoked:
        poll()
    assert revoked.value.status == 401


def test_personal_timeline_style_is_separate_from_capacity(service):
    call, store, path, targets = service
    state = call("state")
    assert state["timeline"] == dict(id="timeline", version=0, style="classic")

    def choose(value, version):
        return call(
            "admin",
            kind="settings",
            id="timeline",
            fields={"style": value},
            version=version,
        )

    for v, style in enumerate(("midnight", "paper", "contrast", "classic")):
        saved = choose(style, v)
        store.init(path, "local-fixture", targets)
        assert call("state")["timeline"] == saved
        assert call("state")["limits"] == state["limits"]
        with pytest.raises(store.Fault):
            choose("classic", v)
    with pytest.raises(store.Fault):
        choose("url(external)", 4)
    assert call("state")["timeline"]["version"] == 4
    assert len([e for e in call("state")["audit"] if e["target"] == "timeline"]) == 4


def test_account_appearance_survives_restarts_and_views_are_private(service):
    from openbexi_portal import operations
    from openbexi_portal.timeline_feed import TimelineCursor

    call, store, path, targets = service
    account = "viewer"
    fields = dict(password="view-pass", satellites=["SAT-A"], roles=["monitor"])
    call("admin", kind="user", id=account, version=0, fields=fields)
    token = store.login(path, account, fields["password"])
    admin = store.login(path, "openbexi", "local-fixture")

    def viewer(action="state", **changes):
        return operations.dispatch(path, token, action, changes, targets, True)

    mine, other = TimelineCursor(), TimelineCursor()

    def refresh():
        with store.transaction(path, write=False) as db:
            return mine.changed(db, token), other.changed(db, admin)

    assert refresh() == (True, True)
    call("admin", kind="settings", id="timeline", version=0, fields=dict(style="paper"))
    assert refresh() == (False, True)
    assert viewer()["timeline"]["style"] == "classic"
    viewer("preferences", account=account, panel="timeline.left", size=390)
    viewer("preferences", account=account, panel="timeline.right", size=420)
    prefs = viewer("preferences", account=account, style="midnight", version=0)
    assert prefs["panelSizes"] == {"timeline.left": 390, "timeline.right": 420}
    assert prefs["preferenceVersion"] == 3
    assert refresh() == (True, False)
    assert refresh() == (False, False)
    assert call("state")["timeline"]["style"] == "paper"
    assert call("state")["panelSizes"] == {}
    with pytest.raises(store.Fault) as stale:
        viewer("preferences", account=account, style="classic", version=0)
    assert stale.value.status == 409
    viewer("logout")
    store.init(path, "local-fixture", targets)
    token = store.login(path, account, fields["password"])
    assert viewer()["timeline"] == prefs["timeline"]
    assert viewer()["panelSizes"] == prefs["panelSizes"]
    viewer("preferences", account=account, panel="timeline.left", size=None)
    assert viewer()["panelSizes"] == {"timeline.right": 420}
    assert viewer()["timeline"] == prefs["timeline"]
    call("admin", kind="user", id=account, version=1, delete=True)
    call("admin", kind="user", id=account, version=0, fields=fields)
    token = store.login(path, account, fields["password"])
    assert viewer()["panelSizes"] == {} and viewer()["timeline"]["style"] == "classic"


def test_preferences_use_the_session_and_only_accept_known_fields(service):
    call, store, path, _ = service
    before = call("state")
    for data in [
        dict(panel="admin.ai", size=300, account="someone-else"),
        dict(style="paper", version=0, account="someone-else"),
        dict(panel="other", size=300),
        dict(panel="admin.ai", size=-40),
        dict(panel="admin.ai", size=18000),
        dict(panel="admin.ai", size="30vw"),
        dict(panel="admin.ai", size=True),
        dict(panel="dss.log", size=300, roles=["admin"]),
        dict(style="url(external)", version=0),
        dict(style="contrast", version=False),
    ]:
        with pytest.raises(store.Fault):
            call("preferences", **({"account": "openbexi"} | data))
    s = call("state")
    assert s["panelSizes"] == before["panelSizes"] == {}
    assert s["timeline"] == before["timeline"]
    assert s["audit"] == before["audit"]
    with store.transaction(path) as db:
        store.put(
            db,
            "settings",
            "timeline",
            {"style": "paper"},
            "system",
            "Legacy installation",
        )
    assert call("state")["timeline"] == {
        "id": "timeline",
        "style": "paper",
        "version": 1,
    }
    call("preferences", account="openbexi", panel="admin.ai", size=387)
    call(
        "admin",
        kind="settings",
        id="timeline",
        fields=dict(style="contrast"),
        version=1,
    )
    assert call("state")["panelSizes"] == {"admin.ai": 387}
    assert call("state")["timeline"]["style"] == "contrast"
    with store.transaction(path, write=False) as db:
        assert store.get(db, "settings", "timeline")["style"] == "paper"


def test_account_theme_displays_and_independent_views_survive_restart(service):
    from openbexi_portal import operations

    call, store, path, targets = service

    def save(**patch):
        return call("preferences", account="openbexi", **patch)

    window = dict(start=1797102000000, span=1800000)
    values = ["status", "SAT-A", "status_check", "CMD", "FINISHED", "watch"]
    view = dict(**window, values=values)
    controls = dict(zip(store.TIMELINE_FILTERS, values, strict=True))
    controls.update(
        lockView=True,
        autoScale=False,
        mode="table",
        range=window,
        attention=False,
        filtersOpen=True,
    )
    save(theme="dark")
    save(
        style="paper",
        version=0,
        display={"inertia": False, "legend": False, "depth": True},
    )
    save(display={"overview": False, "compact": True, "nowLine": False})
    save(workspace="timeline", controls=controls)
    save(workspace="timeline", name="Watch A", view=view)
    save(workspace="test-timeline", controls={"search": "test", "autoScale": True})
    save(workspace="test-timeline", name="Watch A", view=dict(view, span=900000))
    before = call("state")
    assert (
        save(theme="light", initial=True)["preferenceVersion"]
        == before["preferenceVersion"]
    )
    save(display={"inertia": True}, initial=True)
    save(workspace="timeline", name="Watch A", view=dict(view, span=5000), initial=True)
    with pytest.raises(store.Fault):
        save(style="classic", version=0, display={"legend": True})
    store.init(path, "local-fixture", targets)
    state = call("state")
    assert state["preferenceVersion"] == before["preferenceVersion"]
    assert state["theme"] == "dark" and state["timeline"]["style"] == "paper"
    assert state["display"] == {
        key: key in ("depth", "compact") for key in store.DISPLAY_FLAGS
    }
    scopes = state["workspaces"]
    assert scopes["timeline"] == dict(
        controls=dict(controls, selectedView="Watch A"), views={"Watch A": view}
    )
    assert scopes["test-timeline"]["controls"] == dict(
        search="test", autoScale=True, selectedView="Watch A"
    )
    call(
        "admin",
        kind="user",
        id="watcher",
        version=0,
        fields=dict(password="watch-test", roles=["monitor"], satellites=["SAT-A"]),
    )
    token = store.login(path, "watcher", "watch-test")
    guest = operations.dispatch(path, token, "state", {}, targets, True)
    assert not {"theme", "display", "workspaces"}.intersection(guest)
    assert "Watch A" not in json.dumps(guest)
    save(workspace="timeline", controls=dict(search="new"))
    scopes = save(workspace="timeline", name="Watch A", view=None)["workspaces"]
    assert scopes["timeline"] == dict(controls=dict(controls, search="new"), views={})
    assert scopes["test-timeline"]["views"]["Watch A"]["span"] == 900000


def test_reject_invalid_timeline_preferences_without_partial_updates(service):
    call, store, _, _ = service
    view = dict(start=12345, span=1000000, values=["", "All", "All", "CMD", "All", ""])
    for patch in [
        dict(account="someone-else", theme="dark"),
        dict(theme="night"),
        dict(display={"compact": 1}),
        dict(display={"unknown": True}),
        dict(workspace="admin", controls={"mode": "chart"}),
        dict(workspace="timeline", name=[], view=view, initial=True),
        dict(workspace="timeline", name="  ", view=view),
        dict(workspace="timeline", name="new", view=dict(view, values=["bad"])),
        dict(workspace="timeline", name="new", view=dict(view, span=-5)),
        dict(workspace="timeline", name="new", view=None, initial=True),
        *(
            dict(workspace="timeline", controls=fields)
            for fields in [
                {"mode": "grid"},
                {"search": "a" * 257},
                {"lane": 3},
                {"stateFilter": "bad"},
                {"search": "ok", "roles": ["admin"]},
                {"range": {"start": 0, "span": False}},
                {"autoScale": True, "lockView": True},
                {"selectedView": "missing"},
            ]
        ),
    ]:
        with pytest.raises(store.Fault):
            call("preferences", **({"account": "openbexi"} | patch))
    assert call("state")["preferenceVersion"] == 0


def _admin_prompt(**updates):
    return (
        dict(
            kind="timeline",
            id="timeline",
            version=0,
            current={"style": "classic"},
            model="gpt-5.4-mini",
            effort="medium",
            budget=4096,
            apiToken="fixture-token",
            request="Use a navy style.",
        )
        | updates
    )


def _model_reply(changes):
    text = json.dumps({"summary": "Suggested draft", "changes": changes})
    return {
        "status": "completed",
        "output": [
            {"type": "reasoning"},
            {"type": "message", "content": [{"type": "output_text", "text": text}]},
        ],
        "usage": {"total_tokens": 71},
    }


def test_dss_database_versioned_edits(service, monkeypatch):
    from openbexi_portal import runtime, dss_database

    call, store, path, _ = service

    class Console:
        def request(self, route):
            if route.endswith("catalog"):
                return dict(
                    database_digest="wire",
                    database_revision="1",
                    commands=[
                        dict(
                            name="CMD1",
                            command_code=1,
                            critical=False,
                            arguments=[{"min": 0.0}],
                        ),
                        dict(name="CMD2", command_code=2),
                    ],
                    telemetry=[dict(item_id="TM1", description="Channel 1", unit="V")],
                )
            return dict(database_digest="wire", samples=[dict(item_id="TM1")])

    monkeypatch.setattr(runtime, "simulator", lambda *_: Console())
    target = dict(sat="SAT-A", test=True)
    origin = call("dss_database", **target)
    db = origin["database"]
    assert origin["editable"] and origin["version"] == 0
    native = dict(
        schema_version="openbexi.dss.satellite-database/1",
        satellite_id="GENERIC",
        simulator_only=True,
        revision="1",
        packet_apids=dict(tc=100, tm=101, ack=102),
        **Console().request("/api/v1/catalog"),
    )
    native["telemetry"][0]["description"] = "Bus voltage"
    args = dict(**target, version=0, destination="test-dss-a", database=native)
    assert (
        call("preview_database", **args)["database"]["telemetry"][0]["description"]
        == "Bus voltage"
    )
    native["commands"][0]["command_code"] = 22
    with pytest.raises(store.Fault):
        call("preview_database", **args)
    db["commands"][0].update(alias="TC.ONE", description="Named command")
    db["commands"][0]["arguments"][0]["min"] = 0
    db["telemetry"][0].update(alias="BUS.VOLTAGE", low=21, high=30)
    payload = dict(**target, version=0, destination="test-dss-a", database=db)
    assert call("preview_database", **payload)["database"] == db
    assert call("dss_database", **target)["version"] == 0
    saved = call("save_database", **payload)
    assert saved["version"] == 1
    assert call("dss_database", **target) == saved
    assert call("dss_database", sat="SAT-A", test=False)["version"] == 0
    assert call("dss_database", sat="SAT-B", test=True)["version"] == 0
    assert call("editor_catalog", sat="SAT-A")["commands"] == ["CMD1", "CMD2", "TC.ONE"]
    assert call("editor_catalog", sat="SAT-A")["telemetry"] == ["BUS.VOLTAGE", "TM1"]
    with store.transaction(path) as conn:
        assert dss_database.aliases(dss_database.saved(conn, "test-dss-a")) == {
            "commands": {"TC.ONE": "CMD1"},
            "telemetry": {"BUS.VOLTAGE": "TM1"},
        }
        assert (
            conn.execute(
                "SELECT count(*) FROM audit WHERE kind='dss_database'"
            ).fetchone()[0]
            == 1
        )
    with pytest.raises(store.Fault):
        call("save_database", **payload)
    payload["version"] = 1
    for key, value in (
        ("critical", 0),
        ("command_code", 2),
        ("alias", "TM1"),
        ("alias", "BUS.VOLTAGE"),
        ("alias", "A B"),
        ("description", "e" * 401),
    ):
        bad = json.loads(json.dumps(db))
        bad["commands"][0][key] = value
        with pytest.raises(store.Fault):
            call("save_database", **(payload | dict(database=bad)))
    db["commands"][0]["alias"] = ""
    db["commands"][1]["alias"] = "TC.ONE"
    with pytest.raises(store.Fault):
        call("save_database", **payload)
    db["commands"][1]["alias"] = ""
    db["telemetry"][0]["low"] = 30
    with pytest.raises(store.Fault):
        call("save_database", **payload)
    assert call("dss_database", **target) == saved
    with store.transaction(path) as conn:
        user = store.get(conn, "user", "openbexi")
        user.update(roles=["developer"], satellites=["SAT-A"])
        store.put(conn, "user", "openbexi", user, "test", "Read only")
    assert not call("dss_database", **target)["editable"]
    with pytest.raises(store.Fault) as denied:
        call("save_database", **payload)
    assert denied.value.status == 403
    with pytest.raises(store.Fault):
        call("dss_database", sat="SAT-B", test=True)


@pytest.mark.parametrize("page", ["development", "dss"])
def test_workspace_support_is_scoped_and_read_only(service, monkeypatch, page):
    from openbexi_portal import admin_ai

    call, store, path, _ = service
    p = dict(
        page=page,
        sat="SAT-A",
        test=page == "development",
        destination="test-dss-a" if page == "development" else "dss-a",
        context="print(1)" if page == "development" else "",
        model="gpt-5.4",
        effort="low",
        budget=1024,
        apiToken="TEST_TOKEN",
        request="Explain",
    )
    sent = []

    def reply(token, body):
        assert token == p["apiToken"] and token not in json.dumps(body)
        assert not body["store"] and "tools" not in body
        sent.append(json.loads(body["input"]))
        return _model_reply(
            {"source": "print(2)"}
            if page == "development"
            else {"recommendation": "Check quality"}
        )

    monkeypatch.setattr(admin_ai, "complete", reply)
    before = call("state")
    result = call("workspace_support", **p)
    assert result == dict(
        summary="Suggested draft",
        suggestion="print(2)" if page == "development" else "Check quality",
        tokens=71,
    )
    assert sent == [dict(workspace=page, question="Explain", attachment=p["context"])]
    after = call("state")
    for field in ("audit", "revisions", "bookings"):
        assert before[field] == after[field]
    for update in (
        {"budget": 2},
        {"context": p["apiToken"]},
        {"context": "a" * 32769},
        {"destination": "dss-b"},
        {"model": "unknown"},
        {"effort": "unknown"},
    ):
        with pytest.raises(store.Fault):
            call("workspace_support", **(p | update))
    assert len(sent) == 1

    def revoked(*args):
        with store.transaction(path) as conn:
            store.revoke_sessions(conn, "openbexi")
        return reply(*args)

    monkeypatch.setattr(admin_ai, "complete", revoked)
    with pytest.raises(store.Fault) as denied:
        call("workspace_support", **p)
    assert denied.value.status == 401


def test_admin_assistant_read_only_transport(service, monkeypatch):
    from openbexi_portal import admin_ai

    call, store, path, _ = service
    seen = []

    class Provider:
        status = 200

        def __init__(self, host, timeout):
            assert host == "api.openai.com" and timeout == 60

        def request(self, method, url, body, headers):
            assert (method, url) == ("POST", "/v1/responses")
            assert headers["Authorization"] == "Bearer fixture-token"
            assert all(
                s not in body for s in (b"fixture-token", b"local-fixture", b"openbexi")
            )
            body = json.loads(body)
            assert "password" not in body["input"]
            assert "password" not in json.dumps(body["text"]["format"]["schema"])
            assert body["store"] is False
            assert body["max_output_tokens"] == 4096
            assert body["model"] == "gpt-5.4-mini" and body["reasoning"] == {
                "effort": "medium"
            }
            assert body["text"]["format"]["strict"]
            assert json.loads(body["input"])["current"] == {"style": "classic"}
            # A normal registry read or write must be possible during generation.
            with store.transaction(path) as db:
                assert store.get(db, "settings", "limits")["monitors"] == 2
            seen.append(url)

        def getresponse(self):
            return self

        def read(self, size):
            return json.dumps(_model_reply({"style": "midnight"})).encode()

        def close(self):
            seen.append("closed")

    monkeypatch.setattr(admin_ai, "HTTPSConnection", Provider)
    before = call("state")
    result = call("admin_suggest", **_admin_prompt())
    assert result == {
        "summary": "Suggested draft",
        "changes": {"style": "midnight"},
        "tokens": 71,
    }
    assert seen == ["/v1/responses", "closed"]
    assert call("state")["timeline"] == before["timeline"]
    assert call("state")["audit"] == before["audit"]
    assert b"fixture-token" not in path.read_bytes()
    Provider.status = 401
    with pytest.raises(store.Fault) as denied:
        call("admin_suggest", **_admin_prompt())
    assert denied.value.status == 422 and "fixture-token" not in str(denied.value)


def test_admin_assistant_model_catalog_and_reasoning(service, monkeypatch):
    from openbexi_portal import admin_ai

    call, store, _, _ = service
    catalog = call("state")["assistant"]
    assert catalog["defaultModel"] == "gpt-6.2-sol"
    assert catalog["models"][:4] == [
        "gpt-6.3-astra",
        "gpt-6.2-sol",
        "gpt-6.1-terra",
        "gpt-6-luna",
    ]
    assert set(catalog["models"]) == set(catalog["effortsByModel"])
    seen = []

    def complete(token, body):
        seen.append((body["model"], body["reasoning"]["effort"]))
        return _model_reply({"style": "midnight"})

    monkeypatch.setattr(admin_ai, "complete", complete)
    for model in catalog["models"]:
        expected = ["low", "medium", "high", "xhigh"]
        if model.startswith("gpt-6"):
            expected.append("max")
        if model not in ("gpt-6.3-astra", "gpt-6.2-sol"):
            expected.insert(0, "none")
        assert catalog["effortsByModel"][model] == expected
        for effort in expected:
            call("admin_suggest", **_admin_prompt(model=model, effort=effort))
            assert seen.pop() == (model, effort)
        for effort in {"none", "max"} - set(expected):
            with pytest.raises(store.Fault) as rejected:
                call("admin_suggest", **_admin_prompt(model=model, effort=effort))
            assert rejected.value.status == 400 and not seen


def test_admin_assistant_rejects_invalid_inputs_and_unauthorized_roles(
    service, monkeypatch
):
    from openbexi_portal import admin_ai, operations

    call, store, path, targets = service
    monkeypatch.setattr(
        admin_ai, "complete", lambda *_: pytest.fail("Invalid request reached provider")
    )
    for invalid in (
        dict(kind="audit"),
        dict(model="test"),
        dict(model=[]),
        dict(effort="unknown"),
        dict(budget=1),
        dict(current={"style": "classic", "password": "private"}),
        dict(request="fixture-token"),
        dict(current={"style": "classic", "delete": True}),
        dict(version=1),
        dict(apiToken="bad\nheader"),
    ):
        with pytest.raises(store.Fault):
            call("admin_suggest", **_admin_prompt(**invalid))
    call(
        "admin",
        kind="user",
        id="observer",
        version=0,
        fields={
            "password": "observer-password",
            "roles": ["monitor"],
            "satellites": ["SAT-A"],
        },
    )
    token = store.login(path, "observer", "observer-password")
    for action, payload in [
        ("admin_suggest", _admin_prompt()),
        (
            "admin",
            dict(kind="settings", id="timeline", fields={"style": "paper"}, version=0),
        ),
    ]:
        with pytest.raises(store.Fault) as denied:
            operations.dispatch(path, token, action, payload, targets, True)
        assert denied.value.status == 403


def test_admin_assistant_limits_drafts_and_rechecks_version(service, monkeypatch):
    from openbexi_portal import admin_ai

    call, store, _, _ = service
    for bad in (
        {"style": "unknown"},
        {"style": "paper", "id": "admin"},
        {"password": "secret"},
        {"style": False},
    ):
        monkeypatch.setattr(admin_ai, "complete", lambda *_: _model_reply(bad))
        with pytest.raises(store.Fault):
            call("admin_suggest", **_admin_prompt())

    def raced(*args):
        call(
            "admin",
            kind="settings",
            id="timeline",
            fields={"style": "contrast"},
            version=0,
        )
        return _model_reply({"style": "paper"})

    monkeypatch.setattr(admin_ai, "complete", raced)
    with pytest.raises(store.Fault) as changed:
        call("admin_suggest", **_admin_prompt())
    assert changed.value.status == 409
    assert call("state")["timeline"]["style"] == "contrast"


def test_admin_assistant_drafts_per_record_type(service, monkeypatch):
    from openbexi_portal import admin_ai

    call, store, _, _ = service
    for kind, key, version, current, delta in [
        (
            "user",
            "",
            0,
            dict(id="ops", label="Guest", enabled=True, satellites=[], roles=[]),
            dict(satellites=["SAT-A"], roles=["monitor"]),
        ),
        (
            "satellite",
            "SAT-A",
            1,
            dict(
                label="SAT-A",
                enabled=True,
                dss="dss-a",
                test="test-dss-a",
                service=["Antenna-1"],
                resource=["Receiver-A"],
            ),
            dict(resource=["Receiver-A", "Receiver-C"]),
        ),
        (
            "simulator",
            "dss-a",
            1,
            dict(label="dss-a", enabled=True, endpoint="dss-a"),
            dict(label="Test"),
        ),
        ("settings", "limits", 1, dict(monitors=2), dict(monitors=5)),
    ]:
        payload = _admin_prompt(kind=kind, id=key, version=version, current=current)
        monkeypatch.setattr(
            admin_ai,
            "complete",
            lambda *_: _model_reply(dict.fromkeys(current) | delta),
        )
        assert call("admin_suggest", **payload)["changes"] == delta
    assert call("state")["limits"]["monitors"] == 2
    assert "ops" not in [x["id"] for x in call("state")["registry"]["user"]]


def test_custom_role_lifecycle_revokes_only_affected_access(service):
    from openbexi_portal import operations

    call, store, path, targets = service
    role = dict(kind="role", id="watch-team")
    rights = dict(grants=["monitor", "dss"], label="Flight watch")
    original = call("admin", **role, version=0, fields=rights, reason="Night shift")
    assert original["version"] == 1
    assert call("state")["registry"]["role"] == [original]
    user = dict(kind="user", id="night")
    scope = dict(satellites=["SAT-A"], roles=["watch-team"])
    call("admin", **user, version=0, fields=scope | {"password": "night-test"})
    account = store.login(path, "night", "night-test")

    def read(action="state", **values):
        return operations.dispatch(path, account, action, values, targets, True)

    s = read()
    assert s["user"]["permissions"] == ["dss", "monitor"]
    assert s["user"]["roles"] == ["watch-team"]
    assert "registry" not in s and [x["id"] for x in s["satellites"]] == ["SAT-A"]
    with pytest.raises(store.Fault) as error:
        read("admin", **role, version=1, fields=dict(grants=["admin"]))
    assert error.value.status == 403
    with pytest.raises(store.Fault, match="all users"):
        call("admin", **role, version=1, delete=True)
    # A display name change leaves active sessions intact.
    call("admin", **role, version=1, fields=rights | {"label": "Late shift"})
    assert read()["user"] == s["user"]
    with store.transaction(path) as db:
        db.execute(
            "INSERT INTO seats VALUES('fixture', 'night', ?)", (store.now_ms() + 30000,)
        )
    with pytest.raises(store.Fault, match="Assigned users changed"):
        call("admin", **role, version=2, fields=dict(grants=["developer"]), members=[])
    assert read()["user"] == s["user"]
    call(
        "admin", **role, version=2, fields=dict(grants=["developer"]), members=["night"]
    )
    with pytest.raises(store.Fault) as error:
        read()
    assert error.value.status == 401
    with store.transaction(path, write=False) as db:
        assert (
            db.execute("SELECT count(*) FROM seats WHERE account='night'").fetchone()[0]
            == 0
        )
    account = store.login(path, "night", "night-test")
    assert read()["user"]["permissions"] == ["developer"]
    with pytest.raises(store.Fault, match="Role changed"):
        call("admin", **user, version=1, fields=scope, roleVersions={"watch-team": 2})
    call(
        "admin",
        **user,
        version=1,
        fields=scope | {"roles": ["monitor"]},
        roleVersions={},
    )
    assert call("admin", **role, version=3, delete=True, reason="Shift ended") == {}
    result = call("state")
    assert not result["registry"]["role"]
    history = [e for e in result["audit"] if e["kind"] == "role"]
    assert len(history) == 4 and json.loads(history[0]["previous"])["grants"] == [
        "developer"
    ]
    assert all(e["actor"] == "openbexi" for e in history)
    new = call("admin", **role, version=0, fields=rights)
    assert new["version"] > 3
    with pytest.raises(store.Fault, match="Record changed"):
        call("admin", **role, version=1, delete=True)


def test_builtin_roles_and_grant_validation(service):
    call, store, path, targets = service
    for key in [*store.ROLES, "ADMIN", "Dss"]:
        for delete in (False, True):
            with pytest.raises(store.Fault):
                call(
                    "admin",
                    kind="role",
                    id=key,
                    version=0,
                    delete=delete,
                    fields=dict(grants=["developer"]),
                )
    role = dict(kind="role", id="duty", version=0)
    for grants in [[], ["unknown"], ["monitor", "monitor"], "admin", [{}], ["duty"]]:
        with pytest.raises(store.Fault):
            call("admin", **role, fields=dict(grants=grants))
    call("admin", **role, fields=dict(grants=["admin"]))
    for name in ("Duty", "shift"):
        with pytest.raises(store.Fault):
            call(
                "admin",
                kind="role",
                id=name,
                version=0,
                fields=dict(grants=["duty"] if name == "shift" else ["monitor"]),
            )
    with pytest.raises(store.Fault):
        call(
            "admin", kind="user", id="openbexi", version=1, fields=dict(roles=["duty"])
        )
    with pytest.raises(store.Fault):
        call(
            "admin",
            kind="user",
            id="openbexi",
            version=1,
            fields=dict(roles=["admin", "deleted"]),
        )
    call(
        "admin",
        kind="user",
        id="lead",
        version=0,
        fields=dict(roles=["duty", "monitor"], password="lead-test"),
    )
    token = store.login(path, "lead", "lead-test")
    with store.transaction(path, write=False) as db:
        lead = store.authenticated(db, token)
        assert store.allows(lead, "admin") and store.scoped(lead, "SAT-B")
        assert "hash" not in lead


def test_role_changes_rechecked_on_dispatch_and_handover(service):
    from openbexi_portal import operations
    from openbexi_portal.runtime import dispatch_due

    call, store, path, targets = service
    role = dict(kind="role", id="rotation")
    call("admin", **role, version=0, fields=dict(grants=["controller"]))
    call(
        "admin",
        kind="user",
        id="operator",
        version=0,
        fields=dict(roles=["rotation"], satellites=["SAT-A"], password="test-fixture"),
    )
    token = store.login(path, "operator", "test-fixture")
    s = call("state")
    sat = s["satellites"][0]
    rev = next(p for p in s["revisions"] if p["name"] == "status_check")
    start = store.now_ms() + 60000
    plan = dict(
        mode="at",
        time=start,
        priority=1,
        type="CMD",
        duration=10000,
        tolerance=0,
        latest_end=None,
        service="Antenna-1",
        resource="Receiver-A",
        exclusive=True,
    )
    req = dict(key=str(uuid.uuid4()), plan=plan, sat="SAT-A", revision_id=rev["id"])
    run = operations.dispatch(path, token, "book", req, targets, True)
    claim = dict(actor="operator", tab="test", expires=start)
    with store.transaction(path) as db:
        handover = run | dict(controller="openbexi", claim=claim)
        operations.transfer(db, handover, 2)
        assert handover["controller"] == "operator"
        dispatch_due(db, sat, run, start, available=False)
        assert run["state"] == "Waiting for resource"
    call("admin", **role, version=1, fields=dict(grants=["monitor"]))
    with store.transaction(path) as db:
        with pytest.raises(store.Fault, match="no longer authorized"):
            operations.transfer(db, run | dict(controller="openbexi", claim=claim), 2)
        dispatch_due(db, sat, run, start)
        assert run["state"] == "Revoked" and not run["execution_id"]


def test_assistant_custom_roles_are_drafts(service, monkeypatch):
    from openbexi_portal import admin_ai

    call, store, _, _ = service
    role = dict(id="shift", label="Watch", grants=["monitor"])

    def propose(kind, fields, changes):
        monkeypatch.setattr(
            admin_ai,
            "complete",
            lambda *_: _model_reply(dict.fromkeys(fields) | changes),
        )
        return call("admin_suggest", **_admin_prompt(kind=kind, id="", current=fields))[
            "changes"
        ]

    assert propose("role", role, dict(grants=["monitor", "dss"])) == {
        "grants": ["monitor", "dss"]
    }
    assert call("state")["registry"]["role"] == []
    call("admin", kind="role", id="shift", version=0, fields=role)
    user = dict(id="tester", label="Test", roles=[], satellites=[], enabled=True)
    assert propose("user", user, dict(roles=["shift"])) == {"roles": ["shift"]}
    with pytest.raises(store.Fault):
        propose("user", user, dict(roles=["missing"]))
    with pytest.raises(store.Fault):
        propose("role", role, dict(grants=["shift"]))
    assert len(call("state")["registry"]["user"]) == 1


def test_documented_40_cases():
    import re

    prompt = (
        Path(__file__).parents[1]
        / "prompts"
        / "spell-v0.8-portal-redesign-and-qualification.md"
    ).read_text(encoding="utf8")
    keys = re.findall(r"^\| ([A-Z]+-\d\d) \|", prompt, re.M)
    assert len(keys) == len(set(keys)) == 40
    scripts = Path(__file__).parents[1] / "scripts"
    probes = "\n".join(
        (scripts / k).read_text(encoding="utf8")
        for k in ("qualify_redesign.py", "qualify_redesign_browser.cjs")
    )
    assert set(keys) == set(
        re.findall(r'(?:@case|await check)\(\s*"([A-Z]+-\d\d)"', probes)
    )
