"""Verify a private database copy under a small filesystem quota, never fill a host disk."""

import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import time


def fingerprint(db):
    material = {}
    for table in (
        "registry",
        "events",
        "bookings",
        "commands",
        "sessions",
        "reports",
        "observations",
        "audit",
        "seats",
    ):
        digest = hashlib.sha256()
        count = 0
        for row in db.execute("SELECT * FROM " + table + " ORDER BY rowid"):
            digest.update(json.dumps(row).encode())
            count += 1
        material[table] = dict(count=count, sha256=digest.hexdigest())
    return material


def probe():
    # The caller mounts the lab as a bounded tmpfs. Refuse a host-backed path.
    assert any(
        line.split()[1:3] == ["/lab", "tmpfs"]
        for line in Path("/proc/mounts").read_text().splitlines()
    )
    import os

    fs = os.statvfs("/lab")
    assert fs.f_blocks * fs.f_frsize <= 64 * 1024 * 1024
    original = sqlite3.connect("/lab/original.sqlite")
    # The last writer can close and remove the WAL sidecars while the
    # read-only volume is being opened. Retry only before obtaining the
    # snapshot. Never ignore a WAL by treating the live file as immutable.
    deadline = time.monotonic() + 8
    while True:
        source = sqlite3.connect("file:/state/portal.sqlite?mode=ro", uri=True)
        try:
            source.backup(original)
            break
        except sqlite3.OperationalError as error:
            if (
                error.sqlite_errorcode & 255
            ) != sqlite3.SQLITE_CANTOPEN or time.monotonic() >= deadline:
                raise
        finally:
            source.close()
        time.sleep(0.08)
    proof = fingerprint(original)
    r = json.loads(
        original.execute(
            "SELECT data FROM bookings WHERE id=?", (sys.argv[1],)
        ).fetchone()[0]
    )
    assert r["phase"] == "PROMPT" and r["alert"] and r["controller"] == "openbexi"
    assert original.execute(
        "SELECT result FROM commands WHERE booking=?", (r["id"],)
    ).fetchall() == [("SUCCEEDED",)]
    subprocess.run(
        [
            "git",
            "--git-dir",
            "/state/procedures.git",
            "cat-file",
            "-e",
            r["source_revision"] + "^{commit}",
        ],
        check=True,
    )
    db = sqlite3.connect("/lab/restored.sqlite")
    original.backup(db)
    original.close()
    assert proof == fingerprint(db)
    try:
        with db:
            db.execute("UPDATE bookings SET data='incomplete' WHERE id=?", (r["id"],))
            db.execute("INSERT INTO reports VALUES('disk-test',zeroblob(74000000))")
        raise AssertionError("Disk limit did not trigger")
    except sqlite3.OperationalError as error:
        assert error.sqlite_errorcode == sqlite3.SQLITE_FULL
    db.close()
    with sqlite3.connect("/lab/restored.sqlite") as reopened:
        assert reopened.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert proof == fingerprint(reopened)
        reopened.execute("INSERT INTO reports VALUES('disk-test','recovered')")
    print(
        json.dumps(
            dict(
                booking=r["id"],
                execution=r["execution_id"],
                status=r["phase"],
                fault="SQLITE_FULL",
                integrity="ok",
                continued_writes=True,
                unchanged=proof,
            )
        )
    )


if __name__ == "__main__":
    probe()
