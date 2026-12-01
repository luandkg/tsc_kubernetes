from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KUBECTL = ROOT / "bin" / "kubectl"
KUBECONFIG = ROOT / "kubeconfig"
COMPOSE = ["docker", "compose", "-p", "tsc-local-kse", "-f", str(ROOT / "compose.yaml")]


def command(args: list[str], *, data: str | None = None, env: dict | None = None) -> str:
    result = subprocess.run(
        args, input=data, text=True, capture_output=True, check=True, timeout=120, env=env
    )
    return result.stdout.strip()


def kubectl(*args: str, data: str | None = None) -> str:
    return command([str(KUBECTL), "--kubeconfig", str(KUBECONFIG), *args], data=data)


def objects(*args: str) -> list[dict]:
    return json.loads(kubectl(*args, "-o", "json"))["items"]


def verify_local_cluster() -> None:
    context = kubectl("config", "current-context")
    server = kubectl("config", "view", "-o", "jsonpath={.clusters[0].cluster.server}")
    if context != "kind-tsc-local" or not server.startswith("https://127.0.0.1:"):
        raise RuntimeError("The project kubeconfig does not point to kind-tsc-local on localhost.")

    nodes = objects("get", "nodes")
    names = {node["metadata"]["name"] for node in nodes}
    if names != {"tsc-local-control-plane", "tsc-local-worker", "tsc-local-worker2"}:
        raise RuntimeError(f"Unexpected cluster nodes: {sorted(names)}")


def preflight() -> None:
    verify_local_cluster()
    workloads = objects("-n", "lab", "get", "deployments,statefulsets,daemonsets,jobs,cronjobs")
    for workload in workloads:
        if workload["kind"] != "Deployment" or workload["metadata"]["name"] != "masa-consumer":
            raise RuntimeError(f"Unexpected workload in lab: {workload['kind']}/{workload['metadata']['name']}")
    pods = objects("-n", "lab", "get", "pods")
    for pod in pods:
        if pod["metadata"].get("labels", {}).get("app") != "masa-consumer":
            raise RuntimeError(f"Unexpected pod in lab: {pod['metadata']['name']}")
        owners = pod["metadata"].get("ownerReferences", [])
        if not any(
            owner.get("controller")
            and owner.get("kind") == "ReplicaSet"
            and owner.get("name", "").startswith("masa-consumer-")
            for owner in owners
        ):
            raise RuntimeError(f"Unexpected pod owner in lab: {pod['metadata']['name']}")

    check = (
        "import json,urllib.request; b='http://127.0.0.1:8080'; "
        "p=json.load(urllib.request.urlopen(b+'/comparisons_pending')); "
        "r=json.load(urllib.request.urlopen(b+'/comparisons_running')); "
        "print(json.dumps({'pending':p['total_pending'],'running':len(r)}))"
    )
    queue = json.loads(kubectl("-n", "tsc-masa", "exec", "deploy/masa-producer", "--", "python", "-c", check))
    if queue["pending"] or queue["running"]:
        raise RuntimeError(f"Stop submissions and wait for an empty queue before switching: {queue}")


def wait_for_no_consumers() -> None:
    deadline = time.monotonic() + 120
    while objects("-n", "lab", "get", "pods", "-l", "app=masa-consumer"):
        if time.monotonic() >= deadline:
            raise TimeoutError("Consumer pods did not terminate.")
        time.sleep(1)


def bind_initial_consumers(count: int, placement: str) -> None:
    nodes = objects("get", "nodes")
    workers = sorted(
        node["metadata"]["name"]
        for node in nodes
        if "node-role.kubernetes.io/control-plane" not in node["metadata"].get("labels", {})
        and any(c["type"] == "Ready" and c["status"] == "True" for c in node["status"]["conditions"])
    )
    if len(workers) < 2:
        raise RuntimeError("KSE requires at least two ready local worker nodes.")

    deadline = time.monotonic() + 120
    assigned: set[str] = set()
    while len(assigned) < count:
        pods = objects("-n", "lab", "get", "pods", "-l", "app=masa-consumer")
        for pod in sorted(pods, key=lambda item: item["metadata"]["name"]):
            name = pod["metadata"]["name"]
            if name in assigned or pod["metadata"].get("deletionTimestamp"):
                continue
            spec = pod["spec"]
            if spec.get("schedulerName") != "kse":
                raise RuntimeError(f"Unexpected scheduler for {name}: {spec.get('schedulerName')}")
            if spec.get("nodeName"):
                assigned.add(name)
                continue
            binding = {
                "apiVersion": "v1",
                "kind": "Binding",
                "metadata": {"name": name},
                "target": {
                    "apiVersion": "v1", "kind": "Node",
                    "name": workers[0 if placement == "packed" else len(assigned) % len(workers)],
                },
            }
            kubectl(
                "create", "--raw", f"/api/v1/namespaces/lab/pods/{name}/binding",
                "-f", "-", data=json.dumps(binding),
            )
            assigned.add(name)
        if time.monotonic() >= deadline:
            raise TimeoutError("Could not bind the initial KSE consumers.")
        if len(assigned) < count:
            time.sleep(1)


def switch(mode: str, policy: str, metric: str, placement: str = "spread") -> Path | None:
    preflight()
    command(COMPOSE + ["stop", "kse"])
    kubectl("-n", "lab", "delete", "scaledobject", "masa-consumer-keda", "--ignore-not-found", "--wait=true")
    kubectl("-n", "lab", "scale", "deployment/masa-consumer", "--replicas=0")
    wait_for_no_consumers()
    scheduler = "kse" if mode == "kse" else "default-scheduler"
    patch = json.dumps({"spec": {"template": {"spec": {"schedulerName": scheduler}}}})
    kubectl("-n", "lab", "patch", "deployment", "masa-consumer", "--type=merge", "-p", patch)
    kubectl("-n", "lab", "scale", "deployment/masa-consumer", f"--replicas={2 if mode == 'kse' else 1}")

    if mode == "kse":
        bind_initial_consumers(2, placement)
    kubectl("-n", "lab", "rollout", "status", "deployment/masa-consumer", "--timeout=120s")

    if mode == "keda":
        kubectl("apply", "-f", str(ROOT / "keda-scaledobject.yaml"))
        kubectl("-n", "lab", "wait", "--for=condition=Ready", "scaledobject/masa-consumer-keda", "--timeout=120s")
        print("KEDA active; the full MAPE-K loop is not implemented.")
        return None

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    results = ROOT / "results" / "kse" / run_id
    results.mkdir(parents=True, exist_ok=False)
    (results / "run_info.json").write_text(json.dumps({
        "started_at": datetime.now(timezone.utc).isoformat(),
        "algorithm": policy,
        "metric": metric,
        "initial_placement": placement,
        "source_revision": "def0b81b37953535213fc1b3d1bf04649a353b72",
        "scheduler_patch": "30-second misfire grace, coalescing, and continuous scheduler loop",
        "cluster": "kind-tsc-local",
    }, indent=2) + "\n", encoding="utf-8")
    env = os.environ.copy()
    env.update(KSE_POLICY=policy, KSE_METRIC=metric, KSE_RUN_ID=run_id)
    command(COMPOSE + ["up", "-d", "--no-build", "kse"], env=env)
    container_id = command(COMPOSE + ["ps", "-q", "kse"], env=env)
    time.sleep(3)
    running = command(["docker", "inspect", "-f", "{{.State.Running}}", container_id])
    if running != "true":
        log_file = results / "scheduler.log"
        logs = log_file.read_text(encoding="utf-8") if log_file.exists() else command(["docker", "logs", container_id])
        raise RuntimeError(f"KSE exited during startup: {logs}")
    print(f"KSE {policy} started. Results: {results}")
    print("The scheduler runs continuously until the experiment is switched.")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Switch isolated local experiments after draining the queue.")
    parser.add_argument("mode", choices=("kse", "keda"))
    parser.add_argument("--policy", choices=("GreedyLB", "RefineLB"), default="GreedyLB")
    parser.add_argument("--metric", choices=("cpu", "memory"), default="cpu")
    parser.add_argument("--initial-placement", choices=("spread", "packed"), default="spread")
    args = parser.parse_args()
    try:
        switch(args.mode, args.policy, args.metric, args.initial_placement)
    except (OSError, RuntimeError, TimeoutError, subprocess.SubprocessError) as exc:
        print(f"Experiment switch failed: {exc}", file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
