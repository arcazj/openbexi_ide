"""A second, verified copy of a quiescent native session, private to one slot."""

import hashlib
import json
import os
import shutil
import sqlite3
import stat


def sync_directory(path):
    if os.name == "posix":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def remove_tree(folder):
    if folder.is_symlink() or folder.is_file():
        folder.unlink()
    elif folder.exists():
        shutil.rmtree(folder)


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(folder, *, primary=False):
    result = {}
    for item in folder.rglob("*"):
        mode = item.lstat().st_mode
        if stat.S_ISDIR(mode):
            continue
        if not stat.S_ISREG(mode):
            raise ValueError("Unexpected resource in checkpoint")
        key = item.relative_to(folder).as_posix()
        if key != "driver.sqlite-shm" and (primary or key != "driver.sqlite-wal"):
            result[key] = fingerprint(item)
    return result


def copy_session(source, target):
    # Never traverse a procedure-created link. Use SQLite's consistent backup
    # API for the live driver instead of copying a changing WAL and its index.
    target.mkdir(mode=0o700)
    for item in source.rglob("*"):
        key = item.relative_to(source)
        dest = target / key
        mode = item.lstat().st_mode
        if stat.S_ISDIR(mode):
            dest.mkdir(mode=0o700)
        elif not stat.S_ISREG(mode):
            raise ValueError("Unexpected resource in checkpoint")
        elif key.as_posix() == "driver.sqlite":
            db = sqlite3.connect(item.as_uri() + "?mode=ro", uri=True, timeout=2)
            backup = sqlite3.connect(dest)
            try:
                db.backup(backup)
                if backup.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise ValueError("Invalid driver journal")
            finally:
                backup.close()
                db.close()
        elif key.as_posix() in {"driver.sqlite-wal", "driver.sqlite-shm"}:
            continue
        else:
            shutil.copyfile(item, dest)
        if dest.is_file():
            # Windows requires a writable descriptor for FlushFileBuffers.
            with dest.open("r+b") as stream:
                os.fsync(stream.fileno())
    for folder in reversed(list(target.rglob("*"))):
        if folder.is_dir():
            sync_directory(folder)
    sync_directory(target)


class Standby:
    """A seal is valid only while execution cannot advance without a controller."""

    def __init__(self, root, volume):
        self.root = root
        self.volume = volume
        self.marker = volume / "sealed.json"
        self.data = volume / "session"

    def invalidate(self):
        # Commit invalidation BEFORE releasing an answer, run, step or abort.
        if self.marker.exists():
            self.marker.unlink()
            sync_directory(self.volume)

    def clear(self):
        self.invalidate()
        remove_tree(self.data)

    def seal(self, identity, store):
        self.volume.mkdir(exist_ok=True, mode=0o700)
        self.clear()
        copy_session(self.root, self.data)
        store(
            self.marker,
            dict(
                identity=identity,
                primary=inventory(self.root, primary=True),
                files=inventory(self.data),
            ),
        )

    def repair(self, identity):
        if not self.marker.exists():
            return False
        seal = json.loads(self.marker.read_bytes())
        if seal["identity"] != identity:
            raise ValueError("Standby assignment differs")
        if self.root.is_dir() and inventory(self.root, primary=True) == seal["primary"]:
            return False
        if inventory(self.data) != seal["files"]:
            raise ValueError("Both checkpoint copies failed verification")
        # A killed repair can safely start over from the still-sealed copy.
        remove_tree(self.root)
        shutil.copytree(self.data, self.root)
        if inventory(self.root) != seal["files"]:
            raise ValueError("Standby verification failed after copy")
        return True
