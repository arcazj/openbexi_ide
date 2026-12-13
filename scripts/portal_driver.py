"""Compose the companion checkout's GENERIC driver in an isolated build tree."""

import hashlib
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT.parent / "openbexi_spell_plugin"
SITE = "/usr/local/lib/python3.13/site-packages"


def fingerprint(tree):
    digest = hashlib.sha256()
    for path in sorted(tree.rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(tree).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def prepare():
    if not __debug__:
        raise RuntimeError("Driver composition requires assertions")
    source = PLUGIN / "driver_plugin/src"
    sys.path[:0] = [str(PLUGIN / "source_port"), str(source)]
    try:
        from integrated_patches import apply_driver_tree, recipe_hashes
        from openbexi_dss_proxy.provenance import PREFIX, verify
    finally:
        del sys.path[:2]
    cache = ROOT / ".session/spell-driver"
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as work:
        site = Path(work) / "site"
        for name in ("openbexi_dss_proxy", "openbexi_spell_dss"):
            shutil.copytree(
                source / name,
                site / name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
        apply_driver_tree(site, site / PREFIX)
        verify(lambda name: (site / name).read_bytes(), recipe_hashes())
        # The worker only needs the GENERIC catalog and binary packet codecs.
        for name in (
            "__init__.py",
            "packets.py",
            "catalog.py",
            "data/satellite_database.json",
        ):
            target = site / "dss" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(PLUGIN / "src/dss" / name, target)
        key = fingerprint(site)
        target = cache / key
        if not target.exists():
            site.rename(target)
        if fingerprint(target) != key:
            raise ValueError("Changed simulator driver build")
        return target


def attach(config):
    build = prepare()
    mounts = [
        f"{(build / name).as_posix()}:{SITE}/{name}:ro"
        for name in ("openbexi_dss_proxy", "openbexi_spell_dss", "dss")
    ]
    for name, service in config["services"].items():
        if name.startswith("worker-"):
            service["volumes"].extend(mounts)
        elif name.startswith(("dss-", "test-dss-")):
            # Reuse the same verified binary TC codecs and planners. No DSS
            # socket or network is granted to the procedure worker.
            service["volumes"].append(
                f"{(build / 'openbexi_spell_dss').as_posix()}:/opt/portal/openbexi_spell_dss:ro"
            )
    config["services"]["portal"]["environment"]["SPELL_GENERIC_DRIVER"] = build.name
