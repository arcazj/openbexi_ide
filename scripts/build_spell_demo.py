"""Create an isolated, static portal from the bundled simulator fixtures only."""

import argparse
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from package_spell_offline import FILES, SOURCE, catalog_script

DEMO_SCRIPTS = ("playback.js", "demo.js")


def build(target):
    assets = Path(__file__).resolve().parent / "spell_demo"
    web = SOURCE / "web"
    if (web / "catalog.js").read_text(encoding="utf8") != catalog_script():
        raise ValueError("The offline catalog is stale")
    if target.exists() and any(target.iterdir()):
        raise ValueError("Use a new or empty destination")
    target.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        if name != "index.html":
            copyfile(web / name, target / name)
    for name in DEMO_SCRIPTS:
        copyfile(assets / name, target / name)
    html = (web / "index.html").read_text(encoding="utf8")
    if '<html lang="en">' not in html or "</head>" not in html:
        raise ValueError("Portal template changed")
    html = html.replace('<html lang="en">', '<html lang="en" data-spell-demo>')
    policy = (
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'none'; form-action 'none'; base-uri 'none'"
    )
    html = html.replace(
        "<head>",
        f"""<head>
    <meta http-equiv="Content-Security-Policy" content="{policy}" />
    <meta name="referrer" content="no-referrer" />
    <link rel="icon" href="data:," />""",
    ).replace(
        "</head>",
        """  <script defer src="playback.js"></script>
    <script defer src="demo.js"></script>
  </head>""",
    )
    # Keep the static page and its scripts in sync across Pages deployments.
    for name in (*FILES, *DEMO_SCRIPTS):
        if name != "index.html":
            digest = sha256((target / name).read_bytes()).hexdigest()[:12]
            html = html.replace(f'"{name}"', f'"{name}?v={digest}"')
    (target / "index.html").write_text(html, encoding="utf8", newline="\n")
    (target / ".nojekyll").touch()


def archive(target, destination):
    """Include only browser files, even if a deployment branch is in use."""
    with ZipFile(destination, "x") as bundle:
        for name in (*FILES, *DEMO_SCRIPTS):
            bundle.writestr(
                ZipInfo(name), (target / name).read_bytes(), compress_type=ZIP_DEFLATED
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("target", type=Path)
    cli.add_argument("--zip", type=Path)
    options = cli.parse_args()
    build(options.target)
    if options.zip:
        archive(options.target, options.zip)
        checksum = sha256(options.zip.read_bytes()).hexdigest()
        (options.target / "SHA256SUMS.txt").write_text(
            f"{checksum}  {options.zip.name}\n", encoding="utf8", newline="\n"
        )
