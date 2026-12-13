"""Local, single-node KinD rehearsal. Deploy only to a new, private test namespace."""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import time

from portal_compose import ROOT, DTA_PATH, compose

NODE = "obxqual2211-worker2"
KUBECTL = [
    "docker",
    "exec",
    "-i",
    "obxqual2211-control-plane",
    "kubectl",
    "--kubeconfig=/etc/kubernetes/admin.conf",
]
IMAGE = "docker.io/library/openbexi-spell-portal:0.8.0-candidate"
WORKER = "docker.io/library/openbexi-assigned-worker-updated:47e0cb376dac"


def k(*args, body=None):
    return subprocess.run(
        KUBECTL + list(args),
        input=body.encode() if body else None,
        stdout=subprocess.PIPE,
        check=True,
        timeout=60,
    ).stdout.decode()


def resources():
    config = compose(19461, 2)
    src = ROOT / "src"
    files = [
        p
        for p in (src / "openbexi_portal").rglob("*")
        if p.is_file() and p.suffix in (".py", ".js", ".css", ".html", "")
    ]
    files.extend((src / "openbexi_timeline_resolver").glob("*.py"))
    files.append(src / "openbexi_timeline_resolver/upstream/scenario/scenario.json")
    files.sort()
    yield dict(
        apiVersion="v1",
        kind="ConfigMap",
        metadata=dict(name="code"),
        data={str(i): file.read_text(encoding="utf8") for i, file in enumerate(files)},
    )
    services = [
        "portal",
        "worker-0",
        "worker-1",
        "dss-a",
        "dss-b",
        "test-dss-a",
        "test-dss-b",
    ]
    volumes = {
        "data",
        *(n for n in config["volumes"] if n.startswith("slot") or n in services),
    }
    for name in sorted(volumes):
        yield dict(
            apiVersion="v1",
            kind="PersistentVolumeClaim",
            metadata=dict(name=name),
            spec=dict(
                accessModes=["ReadWriteOnce"],
                resources=dict(requests=dict(storage="128Mi")),
            ),
        )
    for role in ("portal", "dss", "worker"):
        policy = dict(
            podSelector=dict(matchLabels=dict(role=role)),
            policyTypes=["Ingress", "Egress"],
            ingress=[],
            egress=[],
        )
        if role == "portal":
            policy.update(
                egress=[
                    {
                        "to": [dict(podSelector=dict(matchLabels=dict(role="dss")))],
                        "ports": [dict(protocol="TCP", port=8085)],
                    },
                    {
                        "to": [
                            dict(
                                namespaceSelector=dict(
                                    matchLabels={
                                        "kubernetes.io/metadata.name": "kube-system"
                                    }
                                )
                            )
                        ],
                        "ports": [dict(protocol=x, port=53) for x in ["TCP", "UDP"]],
                    },
                ]
            )
        if role == "dss":
            policy.update(
                ingress=[
                    {
                        "from": [
                            dict(podSelector=dict(matchLabels=dict(role="portal")))
                        ],
                        "ports": [dict(protocol="TCP", port=8085)],
                    }
                ]
            )
        yield dict(
            apiVersion="networking.k8s.io/v1",
            kind="NetworkPolicy",
            metadata=dict(name=role),
            spec=policy,
        )
    for name in services:
        c = config["services"][name]
        role = "dss" if "dss" in name else name.split("-")[0]
        if role == "dss":
            yield dict(
                apiVersion="v1",
                kind="Service",
                metadata=dict(name=name),
                spec=dict(
                    selector=dict(app=name), ports=[dict(port=8085, targetPort=8085)]
                ),
            )
        mounts = [
            dict(name="code", mountPath="/app", readOnly=True),
            dict(name="temp", mountPath="/tmp"),
        ]
        podvols = [
            dict(
                name="code",
                configMap=dict(
                    name="code",
                    defaultMode=365,
                    items=[
                        dict(key=str(i), path=f.relative_to(src).as_posix())
                        for i, f in enumerate(files)
                    ],
                ),
            ),
            dict(name="temp", emptyDir=dict(sizeLimit="128Mi")),
        ]
        for item in c["volumes"]:
            label, _, path = item.partition(":")
            if label not in volumes:
                continue
            podvols.append(
                dict(name=label, persistentVolumeClaim=dict(claimName=label))
            )
            mounts.append(
                dict(
                    name=label,
                    mountPath=path.split(":")[0],
                    readOnly=path.endswith(":ro"),
                )
            )
        env = c.get("environment", {}).copy()
        if role == "portal":
            env.update(SPELL_WITNESS="/tmp/witness")
        if role == "worker":
            mounts.append(
                dict(
                    name="code",
                    subPath="openbexi_portal/executor_dta.py",
                    mountPath=DTA_PATH,
                    readOnly=True,
                )
            )
        if role == "dss":
            mounts.append(
                dict(
                    name="code",
                    subPath="openbexi_portal/mission_dss.py",
                    mountPath="/opt/portal/mission_dss.py",
                    readOnly=True,
                )
            )
        container = dict(
            name=role,
            image=WORKER if role == "worker" else IMAGE,
            imagePullPolicy="Never",
            command=c["entrypoint"],
            workingDir=c.get("working_dir", "/app"),
            env=[dict(name=key, value=value) for key, value in env.items()],
            volumeMounts=mounts,
            securityContext=dict(
                readOnlyRootFilesystem=True,
                allowPrivilegeEscalation=False,
                capabilities=dict(drop=["ALL"]),
            ),
            resources=dict(limits=dict(memory="2Gi" if role == "worker" else "320Mi")),
        )
        yield dict(
            apiVersion="v1",
            kind="Pod",
            metadata=dict(name=name, labels=dict(role=role, app=name)),
            spec=dict(
                nodeSelector={"kubernetes.io/hostname": NODE},
                automountServiceAccountToken=False,
                terminationGracePeriodSeconds=3,
                securityContext=dict(
                    runAsUser=10003, runAsGroup=10003, fsGroup=10003, runAsNonRoot=True
                ),
                volumes=podvols,
                containers=[container],
            ),
        )


def deploy(out):
    out.mkdir(parents=True)
    ns = "spell-v08-local-" + secrets.token_hex(4)
    manifest = dict(apiVersion="v1", kind="List", items=list(resources()))
    (out / "manifest.json").write_text(json.dumps(manifest))
    k("create", "namespace", ns)
    (out / "namespace").write_text(ns)
    print(ns, flush=True)
    k("-n", ns, "create", "-f", "-", body=json.dumps(manifest))
    print(k("-n", ns, "get", "pods", "-o", "wide"))


def test(out, recover=False):
    import concurrent.futures
    import re
    import threading

    ns = (out / "namespace").read_text()
    assert re.fullmatch(r"spell-v08-local-[a-f0-9]{8}", ns)

    def run(*args, body=None):
        return k("-n", ns, *args, body=body)

    def inside(pod, source):
        return run("exec", "-i", pod, "--", "python", "-B", "-s", "-", body=source)

    def sample():
        items = json.loads(run("get", "pods", "-l", "role=worker", "-o", "json"))[
            "items"
        ]
        boots = {}
        for item in items:
            s = item["status"]["containerStatuses"][0]
            if "running" not in s["state"]:
                continue
            started = s["state"]["running"]["startedAt"]
            boots[item["metadata"]["name"].split("-")[1]] = dict(
                boot=hashlib.sha256((s["containerID"] + started).encode()).hexdigest(),
                start=datetime.fromisoformat(started).timestamp(),
            )
        data = json.dumps(dict(workers=boots, time=time.time()))
        inside(
            "portal",
            f"from pathlib import Path\np=Path('/tmp/witness.tmp');p.write_text({data!r});p.replace('/tmp/witness')",
        )

    def watch():
        while not stop.wait(1):
            sample()

    stop = threading.Event()
    sample()
    if recover:
        client = (
            Path(__file__)
            .with_name("portal_kind_client.py")
            .read_text()
            .split("if __name__")[0]
        )
        manifest = json.loads((out / "manifest.json").read_text())["items"]
        portal = next(
            v
            for v in manifest
            if v["kind"] == "Pod" and v["metadata"]["name"] == "portal"
        )
        assert (
            json.loads(run("get", "pod", "portal", "-o", "json"))["spec"]["nodeName"]
            == NODE
        )
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            task = pool.submit(watch)
            try:
                before = json.loads(inside("portal", client + '\nrun("start")'))
            finally:
                stop.set()
                task.result()
                stop.clear()
        try:
            run("label", "pod", "test-dss-a", "role=cut", "--overwrite")
            time.sleep(2)
            inside("portal", client + '\nrun("cut")')
        finally:
            run("label", "pod", "test-dss-a", "role=dss", "--overwrite")
        probe = "restore-" + secrets.token_hex(3)
        pod = dict(
            apiVersion="v1",
            kind="Pod",
            metadata=dict(name=probe, labels=dict(role="worker")),
            spec=dict(
                nodeSelector={"kubernetes.io/hostname": NODE},
                automountServiceAccountToken=False,
                restartPolicy="Never",
                containers=[
                    dict(
                        name="probe",
                        image=IMAGE,
                        imagePullPolicy="Never",
                        command=[
                            "python",
                            "-B",
                            "-c",
                            Path(__file__)
                            .with_name("portal_storage_probe.py")
                            .read_text(),
                            before["id"],
                        ],
                        volumeMounts=[
                            dict(name="data", mountPath="/state", readOnly=True),
                            dict(name="lab", mountPath="/lab"),
                        ],
                        securityContext=portal["spec"]["containers"][0][
                            "securityContext"
                        ],
                    )
                ],
                securityContext=portal["spec"]["securityContext"],
                volumes=[
                    dict(
                        name="data",
                        persistentVolumeClaim=dict(claimName="data", readOnly=True),
                    ),
                    dict(name="lab", emptyDir=dict(medium="Memory", sizeLimit="48Mi")),
                ],
            ),
        )
        run("create", "-f", "-", body=json.dumps(pod))
        run(
            "wait",
            "--for=jsonpath={.status.phase}=Succeeded",
            f"pod/{probe}",
            "--timeout=20s",
        )
        storage = json.loads(run("logs", probe))
        run("delete", "pod", probe)
        run("delete", "pod", "portal", "--timeout=20s")
        run("create", "-f", "-", body=json.dumps(portal))
        run("wait", "--for=condition=Ready", "pod/portal", "--timeout=35s")
        time.sleep(2)
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            task = pool.submit(watch)
            try:
                sample()
                after = json.loads(
                    inside("portal", client + f'\nrun("finish",{before["id"]!r})')
                )
            finally:
                stop.set()
                task.result()
        assert all(before[x] == after[x] for x in ["command", "execution", "id"])
        (out / "restore.json").write_text(
            json.dumps(
                dict(before=before, after=after, storage=storage, network_cut=True),
                indent=2,
            )
        )
        print(before, after)
        return
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        task = pool.submit(watch)
        try:
            print(run("get", "pods", "-o", "wide"))
            (out / "pods.json").write_text(run("get", "pods", "-o", "json"))
            ip = run("get", "pod", "dss-a", "-o", "jsonpath={.status.podIP}")
            assert (
                inside(
                    "portal",
                    f'import socket;socket.create_connection(("{ip}",8085),2);print("reachable")',
                ).strip()
                == "reachable"
            )
            for slot in ["worker-0", "worker-1"]:
                assert (
                    inside(
                        slot,
                        f'import socket\ns=socket.socket();s.settimeout(1);print(s.connect_ex(("{ip}",8085)))',
                    ).strip()
                    != "0"
                )
            client = Path(__file__).with_name("portal_kind_client.py").read_text()
            trace = pool.submit(inside, "portal", client)
            time.sleep(6)
            for pod in ["portal", "worker-0", "worker-1", "dss-a", "dss-b"]:
                data = inside(
                    pod,
                    "from pathlib import Path\nfor f in Path('/proc').glob('[0-9]*/cmdline'):\n try: print(f.parent.name,f.read_bytes().replace(b'\\0',b' ').decode()[:320])\n except OSError: pass",
                )
                (out / (pod + ".txt")).write_text(data)
            report = json.loads(trace.result())
            report.update(
                namespace=ns,
                node=NODE,
                worker_network_denied=True,
                portal_network_allowed=True,
            )
            (out / "trace.json").write_text(json.dumps(report, indent=2))
            print(report)
        finally:
            stop.set()
            task.result()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["deploy", "test", "recover"])
    parser.add_argument("directory", type=Path)
    arg = parser.parse_args()
    if arg.action == "deploy":
        deploy(arg.directory)
    else:
        test(arg.directory, arg.action == "recover")
