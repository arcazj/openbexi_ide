"""Generate repeatable local-only Docker Compose deployments with private worker I/O."""

import argparse
import json
from pathlib import Path
import subprocess
import re

ROOT = Path(__file__).resolve().parents[1]
GATEWAY = "sha256:77579c771e97a6d523ecb8c147270b54cd3bbe1f7e3de473085a051d232b8ca2"
WORKER = "sha256:489ff81aaa52ecbf09b4281499ed00f22fdd8b19e51e133a0202f2bbb6a40413"
DTA_PATH = "/usr/local/lib/python3.13/site-packages/libSPELL_DTA_v3.py"


def compose(port, slots, secure=None):
    services = {}
    volumes = {"data": {}}

    def service(image, cmd, mounts):
        return dict(
            image=image,
            pull_policy="never",
            entrypoint=cmd,
            user="10003:10003",
            read_only=True,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            init=True,
            restart="unless-stopped",
            tmpfs=["/tmp:rw,mode=1777,nosuid,nodev,size=128m"],
            volumes=mounts,
            depends_on={"initialize": {"condition": "service_completed_successfully"}},
        )

    state = ["data:/state"]
    code = [
        f"{(ROOT / 'src' / name).as_posix()}:/app/{name}:ro"
        for name in ("openbexi_portal", "openbexi_timeline_resolver")
    ]
    for n in range(slots):
        private = []
        label = f"slot{n}-recovery"
        volumes[label] = {}
        state.append(f"{label}:/recovery/{n}")
        private.append(f"{label}:/recovery")
        for side in ("in", "out"):
            label = f"slot{n}-{side}"
            volumes[label] = {}
            state.append(f"{label}:/slots/{n}/{side}")
            private.append(f"{label}:/{side}" + (":ro" if side == "in" else ""))
        worker = service(
            WORKER,
            ["python", "-I", "-B", "-u", "/app/openbexi_portal/worker.py"],
            private
            + code[:1]
            + [
                f"{(ROOT / 'src/openbexi_portal/executor_dta.py').as_posix()}:{DTA_PATH}:ro"
            ],
        )
        # One sanitized Executor, no per-job Listener, Context or GUI bridge.
        worker.update(
            network_mode="none",
            mem_limit="2g",
            memswap_limit="2g",
            pids_limit=192,
            environment={
                "SPELL_SLOT_PROTOCOL": "2",
                "SPELL_DIRECT_EXECUTOR": "1",
            },
        )
        services[f"worker-{n}"] = worker
    networks = {"edge": {}}
    for key in ("dss-a", "dss-b", "dss-c", "test-dss-a", "test-dss-b", "test-dss-c"):
        networks[key] = {"internal": True}
        volumes[key] = {}
        state.append(f"{key}:/storage/{key}")
        args = [
            "python",
            "-s",
            "-B",
            "-m",
            "mission_dss",
            "--http-listen",
            "0.0.0.0",
            "--database",
            "/state/db.sqlite",
        ]
        if key.endswith("b"):
            args.append("--automatic-clock")
        extension = ROOT / "src/openbexi_portal/mission_dss.py"
        dss = service(
            GATEWAY,
            args,
            [f"{key}:/state", f"{extension.as_posix()}:/opt/portal/mission_dss.py:ro"],
        )
        dss.update(networks=[key], working_dir="/opt/portal")
        services[key] = dss
    services["initialize"] = dict(
        image=GATEWAY,
        pull_policy="never",
        network_mode="none",
        user="0:0",
        read_only=True,
        entrypoint=["chown", "10003:10003", *[s.split(":")[-1] for s in state]],
        volumes=state,
        cap_drop=["ALL"],
        cap_add=["CHOWN"],
    )
    portal = service(
        GATEWAY,
        [
            "python",
            "-B",
            "-s",
            "-m",
            "openbexi_portal",
            *(
                ["--secure-simulation", "/run/credentials"]
                if secure
                else ["--local-simulation"]
            ),
            "--data",
            "/state",
            "--port",
            str(port),
            "--slots",
            str(slots),
        ],
        code + [s for s in state if ":/storage/" not in s and ":/recovery/" not in s],
    )
    if secure:
        for name in ("server.crt", "server.key", "bootstrap.txt"):
            file = (secure / name).resolve(strict=True)
            portal["volumes"].append(f"{file.as_posix()}:/run/credentials/{name}:ro")
    portal.update(
        working_dir="/app",
        environment={
            "SPELL_COMPOSE": "yes",
            "HOME": "/tmp",
            "SPELL_SLOT_PROTOCOL": "2",
        },
        networks=list(networks),
        ports=[f"127.0.0.1:{port}:{port}"],
    )
    services["portal"] = portal
    # Docker Desktop can exhaust its large automatic subnets on a qualification host.
    # Keep each project in its own small benchmark network, with one subnet per DSS.
    for index, network in enumerate(networks.values()):
        network["ipam"] = {
            "config": [{"subnet": f"198.19.{port % 256}.{16 * index}/28"}]
        }
    return dict(services=services, volumes=volumes, networks=networks)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project", default="spell-redesign")
    p.add_argument("--port", type=int, default=19444)
    p.add_argument(
        "--secure",
        type=Path,
        help="Separate TLS simulation deployment with production credential policy",
    )
    p.add_argument(
        "--drop-ack",
        action="store_true",
        help="Only for a dedicated RUN-05 test project",
    )
    p.add_argument("--slots", type=int, choices=range(1, 25), default=10)
    p.add_argument(
        "action", choices=["up", "stop", "restart", "ps"], default="up", nargs="?"
    )
    args = p.parse_args()
    if (
        not re.fullmatch("spell-redesign[a-z0-9-]*", args.project)
        or not 1024 <= args.port <= 65535
    ):
        p.error("Choose an isolated spell-redesign project and a local port")
    config = compose(args.port, args.slots, args.secure)
    if args.action == "up":
        import portal_driver

        portal_driver.attach(config)
    import portal_witness

    directory = portal_witness.ROOT / args.project
    directory.mkdir(exist_ok=True, parents=True)
    portal = config["services"]["portal"]
    portal["environment"]["SPELL_WITNESS"] = "/witness/snapshot"
    portal["volumes"].append(f"{directory.as_posix()}:/witness:ro")
    if args.drop_ack:
        if not args.project.startswith("spell-redesign-check-ack") or args.port in (
            19443,
            19444,
        ):
            p.error("Reply loss requires a dedicated spell-redesign-check-ack project")
        services = config["services"]
        original = services["test-dss-a"]
        services["test-origin"] = original
        relay = Path(__file__).with_name("qualify_redesign_reply.py").resolve()
        services["test-dss-a"] = dict(
            original,
            entrypoint=["python", "-I", "-B", "/relay.py"],
            volumes=[f"{relay.as_posix()}:/relay.py:ro"],
        )
    cmd = ["docker", "compose", "-p", args.project, "-f", "-", args.action]
    if args.action == "up":
        cmd += ["--pull", "never", "--no-build", "-d"]
    subprocess.run(cmd, input=json.dumps(config).encode(), check=True)
    portal_witness.manage(
        args.project, args.slots, "up" if args.action == "restart" else args.action
    )
    print(f"{'https' if args.secure else 'http'}://127.0.0.1:{args.port}/workspace/")
