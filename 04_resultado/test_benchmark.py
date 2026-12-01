import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import benchmark


class BenchmarkCliTests(unittest.TestCase):
    def test_runs_only_the_selected_experiment(self):
        result = benchmark.BenchmarkResult(
            experiment="exp2-keda",
            requests=1,
            completed=1,
            failed=0,
            sequence_length=10,
            batch_wall_seconds=1,
            avg_latency_seconds=1,
            p50_latency_seconds=1,
            p95_latency_seconds=1,
            avg_queue_seconds=0,
            avg_execution_seconds=1,
        )
        with tempfile.TemporaryDirectory() as directory:
            aggregate = Path(directory) / "aggregate.csv"
            jobs = Path(directory) / "jobs.csv"
            arguments = [
                "benchmark.py", "--experiment", "exp2-keda", "--requests", "1",
                "--sequence-length", "10", "--output", str(aggregate),
                "--jobs-output", str(jobs),
            ]
            with patch.object(sys, "argv", arguments), patch.object(
                benchmark, "run_benchmark", return_value=(result, [])
            ) as run, contextlib.redirect_stdout(io.StringIO()):
                benchmark.main()
            run.assert_called_once_with("http://localhost:8080", "exp2-keda", 1, 10)
            with aggregate.open(newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual([row["experiment"] for row in rows], ["exp2-keda"])
            self.assertTrue(jobs.is_file())

    def test_requires_an_explicit_experiment(self):
        with patch.object(sys, "argv", ["benchmark.py"]), patch.object(
            benchmark, "run_benchmark"
        ) as run, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                benchmark.main()
        self.assertNotEqual(error.exception.code, 0)
        run.assert_not_called()


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def create_run(self, name, scheduler, seconds, *, length=100, status="completed"):
        directory = self.root / name
        directory.mkdir()
        label = "exp1-kse" if scheduler == "kse" else "exp2-keda"
        info = {
            "status": "failed" if status == "failed" else "completed",
            "scheduler": scheduler, "policy": "GreedyLB" if scheduler == "kse" else None,
            "metric": "cpu" if scheduler == "kse" else None, "profile": "low",
            "cluster": "kind-tsc-local", "requests": 1, "sequence_length_bases_each": length, "sequences": "same",
            "consumer_timeout_seconds": 7200,
        }
        comparison = {
            "id": name, "status": status, "experiment": label,
            "created_at": "2026-01-01T00:00:00+00:00",
            "started_at": "2026-01-01T00:00:01+00:00",
            "finished_at": f"2026-01-01T00:00:{seconds:02}+00:00",
        }
        (directory / "run_info.json").write_text(json.dumps(info))
        (directory / "submitted.jsonl").write_text(json.dumps({"id": name}) + "\n")
        (directory / "comparisons.jsonl").write_text(json.dumps(comparison) + "\n")
        (directory / "configuration.json").write_text(json.dumps({"consumer_config": {"data": {
            "WORKER_COUNT": "10", "OMP_NUM_THREADS": "1", "POLL_INTERVAL_SECONDS": "1.5",
        }}}))
        (directory / "cluster.jsonl").write_text(json.dumps({
            "pods": [{"metadata": {"name": "consumer"}, "status": {
                "phase": "Running", "conditions": [{"type": "Ready", "status": "True"}],
            }}],
            "consumers_usage": "NAME CPU(cores) MEMORY(bytes)\nconsumer 100m 32Mi",
        }) + "\n")
        aggregate, jobs = benchmark.calculate_metrics(label, length, seconds, [comparison])
        benchmark.save_metrics(str(directory / "metrics.csv"), [aggregate])
        benchmark.save_job_metrics(str(directory / "job_metrics.csv"), jobs)
        return directory

    def test_collection_and_comparison_report_actual_values(self):
        kse = self.create_run("kse", "kse", 10)
        keda = self.create_run("keda", "keda", 5)
        # KEDA runs do not need a scheduler-specific artifact directory.
        collected = benchmark.collect_run(keda, self.root / "collected")
        self.assertTrue((collected / "comparisons.jsonl").is_file())
        output = self.root / "report"
        benchmark.compare_runs([kse, collected], output)
        with (output / "comparison.csv").open(newline="") as file:
            row = next(csv.DictReader(file))
        self.assertEqual(float(row["keda_vs_kse_avg_latency_seconds_change_pct"]), -50)
        self.assertEqual(float(row["keda_vs_kse_throughput_completed_per_second_change_pct"]), 100)
        self.assertEqual(row["keda_vs_kse_failure_percent_change_pct"], "")
        self.assertEqual(float(row["kse_mean_avg_consumer_cpu_millicores"]), 100)
        self.assertEqual(float(row["keda_mean_avg_consumer_memory_mib"]), 32)

    def test_missing_resource_samples_are_reported_without_zero_fallback(self):
        kse = self.create_run("kse", "kse", 10)
        keda = self.create_run("keda", "keda", 5)
        (keda / "cluster.jsonl").write_text(json.dumps({
            "pods": [], "consumers_usage_error": "metrics not available yet",
        }) + "\n")
        report = self.root / "report"
        benchmark.compare_runs([kse, keda], report)
        with (report / "runs.csv").open(newline="") as file:
            row = next(row for row in csv.DictReader(file) if row["scheduler"] == "keda")
        self.assertEqual(row["consumer_usage_samples"], "0")
        self.assertEqual(row["avg_consumer_cpu_millicores"], "")

    def test_rejects_mismatched_workloads_and_incomplete_runs(self):
        kse = self.create_run("kse", "kse", 10)
        keda = self.create_run("keda", "keda", 5, length=101)
        with self.assertRaisesRegex(ValueError, "different profiles"):
            benchmark.compare_runs([kse, keda], self.root / "report")
        (keda / "comparisons.jsonl").write_text("")
        with self.assertRaisesRegex(ValueError, "IDs do not match"):
            benchmark.load_run(keda)

    def test_rejects_duplicate_and_missing_strategy(self):
        keda = self.create_run("keda", "keda", 5)
        with self.assertRaisesRegex(ValueError, "more than once"):
            benchmark.compare_runs([keda, keda], self.root / "duplicate")
        with self.assertRaisesRegex(ValueError, "one KSE"):
            benchmark.compare_runs([keda], self.root / "single")

    def test_rejects_different_worker_configuration(self):
        kse = self.create_run("kse", "kse", 10)
        keda = self.create_run("keda", "keda", 5)
        path = keda / "configuration.json"
        config = json.loads(path.read_text())
        config["consumer_config"]["data"]["WORKER_COUNT"] = "5"
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError, "different consumer"):
            benchmark.compare_runs([kse, keda], self.root / "report")

    def test_failed_comparisons_are_included_and_counted(self):
        failed = self.create_run("failed", "keda", 5, status="failed")
        _, metrics = benchmark.load_run(failed)
        self.assertEqual((metrics.completed, metrics.failed), (0, 1))


if __name__ == "__main__":
    unittest.main()
