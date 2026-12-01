from __future__ import annotations

import argparse
import csv
import json
import math
import re
import shutil
import statistics
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib import request


@dataclass
class JobMetric:
    experiment: str
    job_id: str
    status: str
    sequence_length: int
    created_at: str
    started_at: str
    finished_at: str
    queue_seconds: float
    execution_seconds: float
    latency_seconds: float
    workspace_path: str
    result_path: str
    result_manifest_path: str
    error_message: str


@dataclass
class BenchmarkResult:
    experiment: str
    requests: int
    completed: int
    failed: int
    sequence_length: int
    batch_wall_seconds: float
    avg_latency_seconds: float
    p50_latency_seconds: float
    p95_latency_seconds: float
    avg_queue_seconds: float
    avg_execution_seconds: float


def _http_json(url: str, method: str = "GET", data: bytes | None = None):
    headers = {"Content-Type": "application/json"}
    req = request.Request(url=url, method=method, data=data, headers=headers)
    with request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def submit_job(base_url: str, experiment: str, seq_a: str, seq_b: str) -> str:
    payload = json.dumps(
        {"sequence_a": seq_a, "sequence_b": seq_b, "experiment": experiment}
    ).encode("utf-8")
    response = _http_json(f"{base_url}/comparison_publish", method="POST", data=payload)
    return response["id"]


def wait_done(base_url: str, job_id: str) -> dict:
    while True:
        comparison = _http_json(f"{base_url}/comparisons/{job_id}")
        if comparison["status"] in {"completed", "failed"}:
            return comparison
        time.sleep(0.25)


def _timestamp_seconds(value: str) -> float:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def _percentile_95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * 0.95) - 1)]


def run_benchmark(
    base_url: str,
    experiment: str,
    requests_count: int,
    sequence_length: int,
) -> tuple[BenchmarkResult, list[JobMetric]]:
    repeats = math.ceil(sequence_length / 4)
    seq_a = ("ACTG" * repeats)[:sequence_length]
    seq_b = ("ACTA" * repeats)[:sequence_length]

    batch_started = time.monotonic()
    job_ids = [
        submit_job(base_url, experiment, seq_a, seq_b)
        for _ in range(requests_count)
    ]
    comparisons = [wait_done(base_url, job_id) for job_id in job_ids]
    batch_wall_seconds = time.monotonic() - batch_started
    return calculate_metrics(experiment, sequence_length, batch_wall_seconds, comparisons)


def calculate_metrics(
    experiment: str,
    sequence_length: int,
    batch_wall_seconds: float,
    comparisons: list[dict],
) -> tuple[BenchmarkResult, list[JobMetric]]:
    job_metrics = []
    for comparison in comparisons:
        created_at = comparison["created_at"]
        started_at = comparison["started_at"] or created_at
        finished_at = comparison["finished_at"] or comparison["updated_at"]
        created = _timestamp_seconds(created_at)
        started = _timestamp_seconds(started_at)
        finished = _timestamp_seconds(finished_at)
        job_metrics.append(
            JobMetric(
                experiment=experiment,
                job_id=comparison["id"],
                status=comparison["status"],
                sequence_length=sequence_length,
                created_at=created_at,
                started_at=started_at,
                finished_at=finished_at,
                queue_seconds=max(0.0, started - created),
                execution_seconds=max(0.0, finished - started),
                latency_seconds=max(0.0, finished - created),
                workspace_path=comparison.get("workspace_path") or "",
                result_path=comparison.get("result_path") or "",
                result_manifest_path=comparison.get("result_manifest_path") or "",
                error_message=comparison.get("error_message") or "",
            )
        )

    latencies = [job.latency_seconds for job in job_metrics]
    queue_times = [job.queue_seconds for job in job_metrics]
    execution_times = [job.execution_seconds for job in job_metrics]
    result = BenchmarkResult(
        experiment=experiment,
        requests=len(comparisons),
        completed=sum(job.status == "completed" for job in job_metrics),
        failed=sum(job.status == "failed" for job in job_metrics),
        sequence_length=sequence_length,
        batch_wall_seconds=batch_wall_seconds,
        avg_latency_seconds=statistics.mean(latencies),
        p50_latency_seconds=statistics.median(latencies),
        p95_latency_seconds=_percentile_95(latencies),
        avg_queue_seconds=statistics.mean(queue_times),
        avg_execution_seconds=statistics.mean(execution_times),
    )
    return result, job_metrics


def save_metrics(path: str, rows: list[BenchmarkResult]) -> None:
    fields = list(BenchmarkResult.__dataclass_fields__)
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["timestamp", *fields])
        writer.writeheader()
        timestamp = datetime.now(timezone.utc).isoformat()
        for row in rows:
            writer.writerow({"timestamp": timestamp, **row.__dict__})


def save_job_metrics(path: str, rows: list[JobMetric]) -> None:
    fields = list(JobMetric.__dataclass_fields__)
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["timestamp", *fields])
        writer.writeheader()
        timestamp = datetime.now(timezone.utc).isoformat()
        for row in rows:
            writer.writerow({"timestamp": timestamp, **row.__dict__})


def _read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def load_run(directory: Path) -> tuple[dict, BenchmarkResult]:
    info = json.loads((directory / "run_info.json").read_text(encoding="utf-8"))
    if info["status"] not in ("completed", "failed"):
        raise ValueError(f"{directory}: run is not finished.")
    if info["scheduler"] not in ("kse", "keda"):
        raise ValueError(f"{directory}: unknown scheduler.")
    if info["requests"] < 1:
        raise ValueError(f"{directory}: the run has no requests.")
    if info["scheduler"] == "kse" and (not info.get("policy") or not info.get("metric")):
        raise ValueError(f"{directory}: missing KSE policy or metric.")
    submitted = _read_jsonl(directory / "submitted.jsonl")
    comparisons = _read_jsonl(directory / "comparisons.jsonl")
    submitted_ids = [item["id"] for item in submitted]
    comparison_ids = [item["id"] for item in comparisons]
    if (
        len(submitted_ids) != info["requests"] or len(set(submitted_ids)) != len(submitted_ids)
        or len(comparison_ids) != len(set(comparison_ids))
        or set(submitted_ids) != set(comparison_ids)
    ):
        raise ValueError(f"{directory}: submitted and finished comparison IDs do not match.")
    expected_label = "exp1-kse" if info["scheduler"] == "kse" else "exp2-keda"
    if any(c["status"] not in ("completed", "failed") or c["experiment"] != expected_label for c in comparisons):
        raise ValueError(f"{directory}: invalid comparison status or experiment label.")
    with (directory / "metrics.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if len(rows) != 1:
        raise ValueError(f"{directory}: expected one aggregate metrics row.")
    row = rows[0]
    elapsed = float(row["batch_wall_seconds"])
    if not math.isfinite(elapsed) or elapsed <= 0:
        raise ValueError(f"{directory}: invalid batch duration.")
    result, _ = calculate_metrics(expected_label, info["sequence_length_bases_each"], elapsed, comparisons)
    if (
        int(row["requests"]) != result.requests or int(row["completed"]) != result.completed
        or int(row["failed"]) != result.failed or row["experiment"] != expected_label
        or int(row["sequence_length"]) != info["sequence_length_bases_each"]
        or (info["status"] == "completed") != (result.failed == 0)
    ):
        raise ValueError(f"{directory}: aggregate metrics do not match the recorded comparisons.")
    return info, result


def collect_run(directory: Path, destination_root: Path | None = None) -> Path:
    directory = directory.resolve(strict=True)
    info, _ = load_run(directory)
    root = destination_root or Path(__file__).resolve().parent / "runs"
    root.mkdir(parents=True, exist_ok=True)
    destination = root / directory.name
    files = ("run_info.json", "configuration.json", "submitted.jsonl", "comparisons.jsonl",
             "cluster.jsonl", "metrics.csv", "job_metrics.csv")
    for name in files:
        if not (directory / name).is_file():
            raise FileNotFoundError(f"Missing run artifact: {directory / name}")
    kse_directory = None
    if info["scheduler"] == "kse":
        saved_path = info.get("kse_results")
        if not saved_path:
            raise ValueError(f"{directory}: missing KSE results directory.")
        kse_root = Path(__file__).resolve().parent.parent / "02_kubernetes" / "results" / "kse"
        kse_directory = kse_root / Path(saved_path).name
        if not kse_directory.is_dir():
            raise FileNotFoundError(f"Missing local KSE results: {kse_directory}")
    destination.mkdir(exist_ok=False)
    for name in files:
        shutil.copy2(directory / name, destination / name)
    if kse_directory is not None:
        shutil.copytree(kse_directory, destination / "kse")
    return destination


def _quantity(value: str, units: dict[str, float]) -> float:
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([A-Za-z]*)", value)
    if not match or match.group(2) not in units:
        raise ValueError(f"Unrecognized Kubernetes resource quantity: {value}")
    return float(match.group(1)) * units[match.group(2)]


def resource_metrics(directory: Path) -> dict:
    samples = _read_jsonl(directory / "cluster.jsonl")
    cpu = []
    memory = []
    ready_counts = []
    incomplete = 0
    for sample in samples:
        pods = sample["pods"]
        ready_pods = {
            pod["metadata"]["name"] for pod in pods
            if not pod["metadata"].get("deletionTimestamp")
            and pod["status"].get("phase") == "Running"
            and any(condition["type"] == "Ready" and condition["status"] == "True"
                    for condition in pod["status"].get("conditions", []))
        }
        ready_counts.append(len(ready_pods))
        if "consumers_usage" not in sample:
            if "consumers_usage_error" not in sample:
                raise ValueError(f"{directory}: consumer usage is missing without an error.")
            continue
        lines = sample["consumers_usage"].splitlines()
        if not lines or not lines[0].startswith("NAME"):
            raise ValueError(f"{directory}: unexpected kubectl top output.")
        values = [line.split() for line in lines[1:] if line.strip()]
        if not values or any(len(value) != 3 for value in values):
            raise ValueError(f"{directory}: unexpected consumer resource metrics.")
        if {value[0] for value in values} != ready_pods:
            incomplete += 1
            continue
        cpu.append(sum(_quantity(value[1], {"": 1000, "m": 1}) for value in values))
        memory.append(sum(_quantity(value[2], {
            "": 1, "Ki": 1024, "Mi": 1024**2, "Gi": 1024**3, "Ti": 1024**4,
        }) for value in values) / 1024**2)
    if not samples:
        raise ValueError(f"{directory}: no cluster snapshots.")
    return {
        "cluster_samples": len(samples),
        "consumer_usage_samples": len(cpu),
        "consumer_usage_incomplete_samples": incomplete,
        "avg_ready_replicas": statistics.mean(ready_counts),
        "avg_consumer_cpu_millicores": statistics.mean(cpu) if cpu else None,
        "avg_consumer_memory_mib": statistics.mean(memory) if memory else None,
    }


def compare_runs(directories: list[Path], output: Path) -> None:
    if len({directory.resolve() for directory in directories}) != len(directories):
        raise ValueError("The same run was provided more than once.")
    runs = [(directory, *load_run(directory)) for directory in directories]
    if {info["scheduler"] for _, info, _ in runs} != {"kse", "keda"}:
        raise ValueError("Select at least one KSE run and one KEDA run.")
    keys = ("cluster", "profile", "requests", "sequence_length_bases_each", "sequences", "consumer_timeout_seconds")
    first = tuple(runs[0][1][key] for key in keys)
    if any(tuple(info[key] for key in keys) != first for _, info, _ in runs[1:]):
        raise ValueError("Runs have different profiles, workloads, input sequences or consumer timeouts.")
    config_keys = ("WORKER_COUNT", "OMP_NUM_THREADS", "POLL_INTERVAL_SECONDS")
    configs = [
        json.loads((directory / "configuration.json").read_text(encoding="utf-8"))["consumer_config"]["data"]
        for directory, _, _ in runs
    ]
    consumer_settings = {key: configs[0][key] for key in config_keys}
    if any({key: config[key] for key in config_keys} != consumer_settings for config in configs[1:]):
        raise ValueError("Runs have different consumer worker, OpenMP or polling settings.")

    fields = ("avg_latency_seconds", "p50_latency_seconds", "p95_latency_seconds",
              "avg_queue_seconds", "avg_execution_seconds", "batch_wall_seconds")
    run_rows = []
    grouped: dict[tuple[str, str, str], list[dict]] = {}
    for directory, info, result in runs:
        strategy = (info["scheduler"], info.get("policy") or "", info.get("metric") or "")
        row = {
            "run": directory.name, "scheduler": strategy[0], "policy": strategy[1], "metric": strategy[2],
            "requests": result.requests, "completed": result.completed, "failed": result.failed,
            "failure_percent": 100 * result.failed / result.requests,
            "throughput_completed_per_second": result.completed / result.batch_wall_seconds,
            **{field: getattr(result, field) for field in fields},
            **resource_metrics(directory),
        }
        run_rows.append(row)
        grouped.setdefault(strategy, []).append(row)
    summary_rows = []
    mean_fields = ("failure_percent", "throughput_completed_per_second", *fields,
                   "avg_ready_replicas", "avg_consumer_cpu_millicores", "avg_consumer_memory_mib")
    for (scheduler, policy, metric), rows in sorted(grouped.items()):
        summary_rows.append({
            "scheduler": scheduler, "policy": policy, "metric": metric, "repetitions": len(rows),
            "requests_total": sum(row["requests"] for row in rows),
            "completed_total": sum(row["completed"] for row in rows),
            "failed_total": sum(row["failed"] for row in rows),
            **{
                f"mean_{field}": statistics.mean(values) if values else None
                for field in mean_fields
                for values in ([row[field] for row in rows if row[field] is not None],)
            },
            "runs_with_consumer_usage": sum(row["consumer_usage_samples"] > 0 for row in rows),
        })
    keda = next(row for row in summary_rows if row["scheduler"] == "keda")
    comparison_rows = []
    for kse in (row for row in summary_rows if row["scheduler"] == "kse"):
        row = {"kse_policy": kse["policy"], "kse_metric": kse["metric"]}
        for field in mean_fields:
            key = f"mean_{field}"
            baseline = kse[key]
            row[f"kse_{key}"] = baseline
            row[f"keda_{key}"] = keda[key]
            row[f"keda_vs_kse_{field}_change_pct"] = (
                (keda[key] - baseline) * 100 / baseline
                if baseline and keda[key] is not None else ""
            )
        comparison_rows.append(row)
    output.mkdir(parents=True, exist_ok=False)
    for name, rows in (("runs.csv", run_rows), ("summary.csv", summary_rows), ("comparison.csv", comparison_rows)):
        with (output / name).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    (output / "analysis.json").write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "workload": dict(zip(keys, first)),
        "consumer_settings": consumer_settings,
        "input_runs": [str(directory.resolve()) for directory, _, _ in runs],
        "method": (
            "Arithmetic mean of per-run metrics; failed jobs are included in latency and queue metrics. "
            "Resource usage is the total across consumer pods, averaged over available snapshots. "
            "Percent differences are (KEDA - KSE) / KSE * 100; missing and zero baselines are left blank."
        ),
    }, indent=2) + "\n", encoding="utf-8")


def analysis_cli(arguments: list[str]) -> None:
    parser = argparse.ArgumentParser(description="Collect and compare finished local experiment runs.")
    subparsers = parser.add_subparsers(dest="action", required=True)
    collect = subparsers.add_parser("collect", help="Copy finished run records into 04_resultado/runs.")
    collect.add_argument("runs", type=Path, nargs="+")
    compare = subparsers.add_parser("compare", help="Compare runs with identical workloads.")
    compare.add_argument("runs", type=Path, nargs="+")
    compare.add_argument("--output-dir", type=Path, required=True, help="New directory for the comparison report.")
    args = parser.parse_args(arguments)
    try:
        if args.action == "collect":
            for directory in args.runs:
                print(f"Collected: {collect_run(directory)}")
        else:
            compare_runs(args.runs, args.output_dir)
            print(f"Comparison saved: {args.output_dir}")
    except (OSError, ValueError, KeyError, TypeError, csv.Error, json.JSONDecodeError) as exc:
        parser.exit(1, f"Analysis failed: {exc}\n")


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] in ("collect", "compare"):
        analysis_cli(sys.argv[1:])
        return
    parser = argparse.ArgumentParser(
        description=(
            "Measure one externally configured MASA experiment. "
            "The experiment label does not activate or verify a scheduler. "
            "Use 'collect --help' or 'compare --help' to analyze saved runs."
        )
    )
    parser.add_argument("--base-url", default="http://localhost:8080")
    parser.add_argument(
        "--experiment",
        required=True,
        choices=("exp1-kse", "exp2-keda"),
        help="Label of the externally configured experiment; does not activate it.",
    )
    parser.add_argument("--requests", type=int, default=10)
    parser.add_argument("--sequence-length", type=int, default=1200)
    parser.add_argument("--output", help="Aggregate CSV path (default: <experiment>-metrics.csv).")
    parser.add_argument("--jobs-output", help="Per-job CSV path (default: <experiment>-job_metrics.csv).")
    args = parser.parse_args()
    if args.requests < 1:
        parser.error("--requests must be greater than zero")
    if args.sequence_length < 10:
        parser.error("--sequence-length must be at least 10")

    output = args.output or f"{args.experiment}-metrics.csv"
    jobs_output = args.jobs_output or f"{args.experiment}-job_metrics.csv"
    print("Warning: the experiment label does not activate or verify the scheduler.")
    aggregate, jobs = run_benchmark(
        args.base_url, args.experiment, args.requests, args.sequence_length
    )
    print(
        f"{args.experiment}: completed={aggregate.completed}/{aggregate.requests}, "
        f"failed={aggregate.failed}, avg_latency={aggregate.avg_latency_seconds:.3f}s"
    )

    save_metrics(output, [aggregate])
    save_job_metrics(jobs_output, jobs)
    print(f"Saved aggregate metrics to {output}")
    print(f"Saved per-job metrics to {jobs_output}")


if __name__ == "__main__":
    main()
