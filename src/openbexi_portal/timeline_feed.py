"""Read-only change notifications for the two timeline workspaces."""

from contextlib import closing
import json
import select
import sqlite3
import time

from .operations import may_view, revision_access
from .storage import Fault, authenticated, now_ms, scoped


class TimelineCursor:
    """Tail committed Context events without replaying history or holding a read lock."""

    def __init__(self, revision=None):
        self.revision = revision
        self.seq = None
        self.seats = set()
        self.config = None
        self.appearance = None

    def visible(self, user, data):
        row = json.loads(data)
        if bool(row["test"]) != (self.revision is not None):
            return False
        if self.revision is not None and row["source_revision"] != self.revision:
            return False
        return may_view(user, row)

    def changed(self, db, token):
        user = authenticated(db, token)
        seq = db.execute("SELECT coalesce(max(seq),0) FROM events").fetchone()[0]
        # The first notification closes the gap between loading the page and
        # subscribing. Each subsequent notification covers the entire batch.
        changed = self.seq is None
        # Preferences belong to one account. A resize never refreshes another user's feed.
        appearance = db.execute(
            "SELECT data FROM registry WHERE kind='preferences' AND name=?",
            (user["id"],),
        ).fetchone()
        current_appearance = appearance[0] if appearance else None
        if current_appearance != self.appearance:
            self.appearance = current_appearance
            changed = True
        if not changed and seq > self.seq:
            changed = any(
                self.visible(user, data)
                for (data,) in db.execute(
                    "SELECT b.data FROM events e JOIN bookings b ON b.id=e.booking "
                    "WHERE e.seq>? AND e.seq<=?",
                    (self.seq, seq),
                )
            )
        self.seq = seq
        # A monitor may join, leave or expire without changing execution phase.
        seats = {
            (run, account)
            for run, account, data in db.execute(
                "SELECT s.booking,s.account,b.data FROM seats s "
                "JOIN bookings b ON b.id=s.booking WHERE s.expires>?",
                (now_ms(),),
            )
            if self.visible(user, data)
        }
        config = db.execute("SELECT coalesce(max(id),0) FROM audit").fetchone()[0]
        if self.config is not None and config > self.config:
            for kind, target, current in db.execute(
                "SELECT kind,target,current FROM audit WHERE id>? AND id<=?",
                (self.config, config),
            ):
                if (
                    kind == "settings"
                    or (kind == "satellite" and scoped(user, target))
                    or (
                        kind == "revision"
                        and revision_access(user, json.loads(current))
                    )
                ):
                    changed = True
                    break
        dirty = changed or self.seats != seats
        self.seats, self.config = seats, config
        return dirty


def stream(handler, ws, token, revision):
    """Send invalidations only. /api/state remains the authority for all data."""
    from wsproto.events import CloseConnection, Ping, TextMessage

    cursor = TimelineCursor(revision)
    heartbeat = 0
    version = None
    with closing(sqlite3.connect(handler.server.db, isolation_level=None)) as db:
        db.execute("PRAGMA query_only=ON")
        while True:
            now = time.monotonic()
            current = db.execute("PRAGMA data_version").fetchone()[0]
            if version != current or now >= heartbeat:
                try:
                    # Every Context writes the shared WAL. A short snapshot sees
                    # only committed events, including changes from other processes.
                    db.execute("BEGIN")
                    changed = cursor.changed(db, token)
                    db.commit()
                except Fault:
                    handler.wfile.write(ws.send(CloseConnection(code=1008)))
                    return
                version = current
                if changed or now >= heartbeat:
                    kind = "refresh" if changed else "heartbeat"
                    handler.wfile.write(ws.send(TextMessage(data=kind)))
                    heartbeat = now + 3
            if not select.select([handler.connection], [], [], 0.1)[0]:
                continue
            chunk = handler.rfile.read1(4096)
            if not chunk:
                return
            ws.receive_data(chunk)
            for message in ws.events():
                if isinstance(message, (Ping, CloseConnection)):
                    handler.wfile.write(ws.send(message.response()))
                    if isinstance(message, CloseConnection):
                        return
                else:
                    # The timeline channel never accepts commands or joins a run.
                    handler.wfile.write(ws.send(CloseConnection(code=1008)))
                    return
