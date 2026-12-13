"""Reconstruct only the recorded qualification inputs from the local object archive."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import importlib._bootstrap_external as pyc
import json
from pathlib import Path, PureWindowsPath
import sys
import zipfile

INDEX_SHA256 = "745e775d5200b358e2e747e6fbd8c3702379f7d51fbf79cd2647ebe1a08270e9"


def checked_write(path, data, size, digest):
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Checksum or length mismatch for {path}")
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("xb") as stream:
        stream.write(data)


def restore(archive, destination):
    blob = Path(__file__).with_name("capture-index.json.gz").read_bytes()
    if hashlib.sha256(blob).hexdigest() != INDEX_SHA256:
        raise ValueError("Capture index changed")
    if sys.version_info[:2] != (3, 13):
        raise ValueError("Use CPython 3.13 for the retained bytecode checks")
    data = json.loads(gzip.decompress(blob))
    destination.mkdir(parents=True, exist_ok=False)
    historical = destination / "historical"
    shards = defaultdict(list)
    regenerated = []
    for name, item in data["historical"].items():
        parts = PureWindowsPath(name).parts
        if parts[2] != ".qualification" or ".." in parts:
            raise ValueError(name)
        dest = historical.joinpath(*parts[1:])
        if not dest.resolve().is_relative_to(historical.resolve()):
            raise ValueError(name)
        if "reconstructed" in item:
            regenerated.append((dest, item))
        else:
            shards[item.pop("shard")].append((item["sha256"], item["bytes"], dest))
    for digest, item in data["retained"].items():
        target = destination / "retained" / (digest + ".json")
        shards[item["shard"]].append((digest, item["bytes"], target))
    for shard, inputs in sorted(shards.items()):
        with zipfile.ZipFile(archive / "objects" / shard) as objects:
            for digest, size, target in inputs:
                if objects.getinfo(digest).file_size != size:
                    raise ValueError(digest)
                checked_write(target, objects.read(digest), size, digest)
    # The original Docker tar used /workspace and timestamp zero. Compile
    # the retained source without executing it. Accept only an exact byte match.
    for target, item in regenerated:
        source = target.parent.parent / (target.name.split(".cpython-")[0] + ".py")
        raw = source.read_bytes()
        path = "/" + "/".join(source.parts[source.parts.index("workspace"):])
        code = compile(raw, path, "exec", dont_inherit=True, optimize=0)
        body = pyc._code_to_timestamp_pyc(code, 0, len(raw))
        checked_write(target, body, item["bytes"], item["sha256"])
    (historical / "captures.json").write_text(
        json.dumps(data["historical"], indent=2), encoding="utf8", newline="\n"
    )
    print(len(data["historical"]), "workspace files and", len(data["retained"]), "negative captures verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    restore(args.archive, args.destination)
