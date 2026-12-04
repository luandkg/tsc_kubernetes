from __future__ import annotations

import argparse
import fcntl
import json
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib import error

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(PROJECT / "04_resultado"))

import benchmark
import switch_experiment as local


PROFILES = {
    "low": (5, 10_000),
    "medium": (20, 300_000),
    "high": (50, 1_048_577),
}
POLL_SECONDS = 5
SNAPSHOT_SECONDS = 30


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_fasta(path: str) -> tuple[str, str, str]:
    """Le um FASTA de registro unico; retorna (sequencia, acesso, sha256)."""
    import hashlib
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].startswith(">"):
        raise ValueError(f"{path}: arquivo FASTA invalido.")
    sequence = "".join(line.strip() for line in lines[1:]).upper()
    if not sequence or set(sequence) - set("ACGTN"):
        raise ValueError(f"{path}: sequencia vazia ou com simbolos fora de ACGTN.")
    return sequence, lines[0][1:].split()[0], hashlib.sha256(sequence.encode()).hexdigest()


def append_json(path: Path, value: dict) -> None:
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(value) + "\n")


def save_info(path: Path, info: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def verify_controller(mode: str) -> None:
    deployment = json.loads(local.kubectl("-n", "lab", "get", "deployment", "masa-consumer", "-o", "json"))
    scheduler = deployment["spec"]["template"]["spec"].get("schedulerName", "default-scheduler")
    if mode == "keda":
        if scheduler != "default-scheduler":
            raise RuntimeError(f"Unexpected scheduler in KEDA mode: {scheduler}")
        scaled = json.loads(local.kubectl("-n", "lab", "get", "scaledobject", "masa-consumer-keda", "-o", "json"))
        triggers = scaled["spec"]["triggers"]
        if not any(t["type"] == "prometheus" and t["metadata"]["query"] == "max(masa_comparisons_outstanding)" for t in triggers):
            raise RuntimeError("The KEDA queue query does not match the local experiment configuration.")
        conditions = scaled.get("status", {}).get("conditions", [])
        if not any(c["type"] == "Ready" and c["status"] == "True" for c in conditions):
            raise RuntimeError("The KEDA ScaledObject is not ready.")
    else:
        if scheduler != "kse":
            raise RuntimeError(f"Unexpected scheduler in KSE mode: {scheduler}")
        container = local.command(local.COMPOSE + ["ps", "-q", "kse"])
        if not container or local.command(["docker", "inspect", "-f", "{{.State.Running}}", container]) != "true":
            raise RuntimeError("The KSE scheduler is not running.")


def snapshot(path: Path, mode: str, base_url: str) -> None:
    verify_controller(mode)
    sample = {
        "time": timestamp(),
        "deployment": json.loads(local.kubectl("-n", "lab", "get", "deployment", "masa-consumer", "-o", "json")),
        "pods": local.objects("-n", "lab", "get", "pods", "-l", "app=masa-consumer"),
        "hpas": local.objects("-n", "lab", "get", "hpa"),
        "pending": benchmark._http_json(f"{base_url}/comparisons_pending")["total_pending"],
        "running": len(benchmark._http_json(f"{base_url}/comparisons_running")),
    }
    for key, arguments in (
        ("nodes", ("top", "nodes")),
        ("consumers", ("-n", "lab", "top", "pods", "-l", "app=masa-consumer")),
    ):
        try:
            sample[f"{key}_usage"] = local.kubectl(*arguments)
        except subprocess.CalledProcessError as exc:
            message = exc.stderr or str(exc)
            sample[f"{key}_usage_error"] = message
            print(f"Warning: {key} metrics unavailable: {message}", file=sys.stderr)
    append_json(path, sample)


def start_forward(log_path: Path) -> tuple[subprocess.Popen, str]:
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [str(local.KUBECTL), "--kubeconfig", str(local.KUBECONFIG), "-n", "tsc-masa",
             "port-forward", "--address", "127.0.0.1", "svc/masa-producer", ":80"],
            stdout=log, stderr=subprocess.STDOUT,
        )
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"Port-forward exited; see {log_path}")
            match = re.search(r"Forwarding from 127\.0\.0\.1:(\d+) ->", log_path.read_text(encoding="utf-8"))
            if match:
                base_url = f"http://127.0.0.1:{match.group(1)}"
                try:
                    if benchmark._http_json(f"{base_url}/health") == {"status": "ok"}:
                        return process, base_url
                except error.URLError:
                    pass
            time.sleep(0.25)
        raise TimeoutError(f"Port-forward did not become ready; see {log_path}")
    except (OSError, RuntimeError, TimeoutError, ValueError, KeyboardInterrupt):
        stop_forward(process)
        raise


def stop_forward(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


def execute(args: argparse.Namespace) -> Path:
    requests, length = PROFILES[args.profile]
    requests = args.requests if args.requests is not None else requests
    length = args.sequence_length if args.sequence_length is not None else length
    seq_a = seq_b = lengths = None
    sequences = "repeated ACTG and ACTA; synthetic, deterministic"
    fasta_a, fasta_b = getattr(args, "fasta_a", None), getattr(args, "fasta_b", None)
    if fasta_a or fasta_b:
        if not (fasta_a and fasta_b):
            raise ValueError("Use --fasta-a e --fasta-b em conjunto.")
        if args.sequence_length is not None:
            raise ValueError("--sequence-length nao se aplica a sequencias FASTA.")
        seq_a, acc_a, sha_a = read_fasta(fasta_a)
        seq_b, acc_b, sha_b = read_fasta(fasta_b)
        length = max(len(seq_a), len(seq_b))
        lengths = {"a": len(seq_a), "b": len(seq_b)}
        sequences = (f"real FASTA: {acc_a} ({len(seq_a)} bp, sha256 {sha_a}) x "
                     f"{acc_b} ({len(seq_b)} bp, sha256 {sha_b})")
    if requests < 1 or length < 10:
        raise ValueError("Requests must be positive and sequence length must be at least 10.")
    if args.profile == "high" and length <= 1_048_576:
        raise ValueError("Each high-load sequence must contain more than 1 MiB of ASCII bases.")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8]
    directory = ROOT / "results" / "runs" / run_id
    directory.mkdir(parents=True, exist_ok=False)
    info_path = directory / "run_info.json"
    info = {
        "started_at": timestamp(), "status": "starting", "profile": args.profile,
        "scheduler": args.scheduler, "policy": args.policy if args.scheduler == "kse" else None,
        "metric": args.metric if args.scheduler == "kse" else None,
        "requests": requests, "sequence_length_bases_each": length,
        "sequences": sequences, "sequence_lengths_bases": lengths,
        "cluster": "kind-tsc-local", "consumer_timeout_seconds": None,
        "kse_results": None,
    }
    save_info(info_path, info)
    print(f"Run directory: {directory}", flush=True)
    lock_path = ROOT / "runtime" / "experiment.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    process = None
    try:
        with lock_path.open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError("Another local experiment runner is already active.") from exc
            local.preflight()
            max_length = int(local.kubectl(
                "-n", "tsc-masa", "exec", "deploy/masa-producer", "--",
                "python", "-c", "import app; print(app.MAX_SEQUENCE_LENGTH)",
            ))
            if length > max_length:
                raise ValueError(f"Sequence length {length} exceeds the producer limit {max_length}.")
            config = json.loads(local.kubectl("-n", "lab", "get", "configmap", "masa-config", "-o", "json"))
            info["consumer_timeout_seconds"] = int(config["data"]["MASA_TIMEOUT_SECONDS"])
            kse_results = local.switch(args.scheduler, args.policy, args.metric)
            info["kse_results"] = str(kse_results) if kse_results else None
            info["status"] = "running"
            save_info(info_path, info)
            verify_controller(args.scheduler)
            configuration = {
                "consumer_config": config,
                "producer_config": json.loads(local.kubectl("-n", "tsc-masa", "get", "configmap", "masa-config", "-o", "json")),
                "nodes": local.objects("get", "nodes"),
                "scaledobject": json.loads(local.kubectl("-n", "lab", "get", "scaledobject", "masa-consumer-keda", "-o", "json")) if args.scheduler == "keda" else None,
            }
            (directory / "configuration.json").write_text(json.dumps(configuration, indent=2) + "\n", encoding="utf-8")
            process, base_url = start_forward(directory / "port-forward.log")
            label = "exp1-kse" if args.scheduler == "kse" else "exp2-keda"
            repeats = (length + 3) // 4
            if seq_a is None:
                seq_a, seq_b = ("ACTG" * repeats)[:length], ("ACTA" * repeats)[:length]
            started = time.monotonic()
            pending = set()
            comparisons = []
            next_snapshot = 0.0
            for number in range(requests):
                if time.monotonic() >= next_snapshot:
                    snapshot(directory / "cluster.jsonl", args.scheduler, base_url)
                    next_snapshot = time.monotonic() + SNAPSHOT_SECONDS
                job_id = benchmark.submit_job(base_url, label, seq_a, seq_b)
                pending.add(job_id)
                append_json(directory / "submitted.jsonl", {"time": timestamp(), "id": job_id})
                print(f"Submitted {number + 1}/{requests}: {job_id}", flush=True)
            while pending:
                if process.poll() is not None:
                    raise RuntimeError("Port-forward stopped while comparisons were running.")
                if time.monotonic() >= next_snapshot:
                    snapshot(directory / "cluster.jsonl", args.scheduler, base_url)
                    next_snapshot = time.monotonic() + SNAPSHOT_SECONDS
                for job_id in sorted(pending):
                    comparison = benchmark._http_json(f"{base_url}/comparisons/{job_id}")
                    if comparison["status"] in {"completed", "failed"}:
                        append_json(directory / "comparisons.jsonl", comparison)
                        comparisons.append(comparison)
                        pending.remove(job_id)
                        print(f"{job_id}: {comparison['status']} ({len(pending)} remaining)", flush=True)
                if pending:
                    time.sleep(POLL_SECONDS)
            batch_wall_seconds = time.monotonic() - started
            snapshot(directory / "cluster.jsonl", args.scheduler, base_url)
            aggregate, jobs = benchmark.calculate_metrics(label, length, batch_wall_seconds, comparisons)
            benchmark.save_metrics(str(directory / "metrics.csv"), [aggregate])
            benchmark.save_job_metrics(str(directory / "job_metrics.csv"), jobs)
            info["status"] = "failed" if aggregate.failed else "completed"
    except (OSError, RuntimeError, TimeoutError, ValueError, KeyError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        info["status"] = "interrupted" if isinstance(exc, KeyboardInterrupt) else "failed"
        info["error"] = str(exc) or type(exc).__name__
        raise
    finally:
        if process is not None:
            stop_forward(process)
        info["finished_at"] = timestamp()
        save_info(info_path, info)
    collected = benchmark.collect_run(directory)
    print(f"Collected for analysis: {collected}")
    if aggregate.failed:
        raise RuntimeError(f"{aggregate.failed} of {requests} comparisons failed; see job_metrics.csv.")
    return directory


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one workload against the isolated local Kubernetes cluster.")
    parser.add_argument("profile", choices=PROFILES)
    parser.add_argument("--scheduler", required=True, choices=("kse", "keda"))
    parser.add_argument("--policy", choices=("GreedyLB", "RefineLB"), default="GreedyLB")
    parser.add_argument("--metric", choices=("cpu", "memory"), default="cpu")
    parser.add_argument("--requests", type=int)
    parser.add_argument("--sequence-length", type=int)
    parser.add_argument("--fasta-a", help="FASTA real da sequencia A (substitui a sintetica).")
    parser.add_argument("--fasta-b", help="FASTA real da sequencia B (substitui a sintetica).")
    args = parser.parse_args()
    try:
        directory = execute(args)
    except (OSError, RuntimeError, TimeoutError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"Experiment failed: {exc}", file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr, file=sys.stderr)
        print("Already submitted jobs continue in Kubernetes; inspect submitted.jsonl and the API.", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("Interrupted. Already submitted jobs continue in Kubernetes; inspect submitted.jsonl and the API.", file=sys.stderr)
        sys.exit(130)
    print(f"Experiment completed: {directory}")


if __name__ == "__main__":
    main()
