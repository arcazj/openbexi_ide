"""Guard the boundary between the static demo and the installed portal."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile


def test_standalone_demo_uses_installed_views_without_replacing_live_entry(tmp_path):
    root = Path(__file__).resolve().parents[1]
    web = root / "src/openbexi_portal/web"
    home = web / "index.html"
    original = home.read_bytes()
    target = tmp_path / "site"
    archive = target / "OpenBEXI-SPELL-demo.zip"
    subprocess.run(
        [
            sys.executable,
            root / "scripts/build_spell_demo.py",
            target,
            "--zip",
            archive,
        ],
        check=True,
    )
    assert home.read_bytes() == original
    assert b"data-spell-demo" not in original
    demo_scripts = {"demo.js", "playback.js"}
    for script in demo_scripts:
        assert script.encode() not in original and not (web / script).exists()
    page = (target / "index.html").read_text(encoding="utf8")
    assert "data-spell-demo" in page
    assert "connect-src 'none'" in page and "form-action 'none'" in page
    assets = {
        "app.css",
        "app.js",
        "catalog.js",
        "editor.js",
        "spell-parser.js",
        "support.js",
        "timeline.js",
        "workspaces.js",
    }
    for name in assets:
        assert (target / name).read_bytes() == (web / name).read_bytes()
    for name in assets | demo_scripts:
        digest = sha256((target / name).read_bytes()).hexdigest()
        assert f'"{name}?v={digest[:12]}"' in page
    with ZipFile(archive) as bundle:
        assert set(bundle.namelist()) == assets | demo_scripts | {"index.html"}
        for name in bundle.namelist():
            assert bundle.read(name) == (target / name).read_bytes()
    assert (target / "SHA256SUMS.txt").read_text(encoding="utf8") == (
        f"{sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n"
    )
