"""Generate a Compose override for a fixed, single-use SPELL worker pool."""

import argparse
import copy
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def volume(target, subpath, read_only):
    return dict(
        type="volume",
        source="deployment",
        target=target,
        read_only=read_only,
        volume={"subpath": subpath},
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--slots", type=int, choices=range(2, 11), required=True)
    p.add_argument("--qualification-procedures", action="store_true")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    config = json.loads(
        subprocess.check_output(
            [
                "docker",
                "compose",
                "-f",
                str(ROOT / "compose.spell-portal.yaml"),
                "-f",
                str(ROOT / "compose.spell-portal-witness.yaml"),
                "config",
                "--format",
                "json",
            ],
            text=True,
        )
    )
    services = {
        "provision": {
            "environment": {
                "WORKER_COUNT": str(args.slots),
                "QUALIFICATION_CATALOG": "1" if args.qualification_procedures else "0",
            }
        }
    }
    for sat in ("a", "b"):
        audits, controls = [], []
        for i in range(3, args.slots + 1):
            slot = f"slot-{i}"
            name = f"worker-{sat}-{slot}"
            worker = copy.deepcopy(config["services"][f"worker-{sat}-one"])
            worker["volumes"] = [
                volume("/credentials", name, True),
                volume("/source", "source", True),
                volume("/audit", f"audit-{sat}-{slot}", False),
                volume("/control", f"control-{sat}-{slot}", True),
            ]
            services[name] = worker
            audits.append(volume("/audits/" + slot, f"audit-{sat}-{slot}", True))
            controls.append(volume("/control/" + slot, f"control-{sat}-{slot}", False))
        if audits:
            services["context-" + sat] = {"volumes": audits}
            services["witness-" + sat] = {"volumes": controls}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps({"services": services}, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
