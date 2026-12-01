import argparse
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import URLError

import experiment


def arguments(profile="low", requests=1, length=None):
    return argparse.Namespace(
        profile=profile, scheduler="keda", policy="GreedyLB", metric="cpu",
        requests=requests, sequence_length=length,
    )


def comparison(job_id):
    return {
        "id": job_id, "status": "completed", "created_at": "2026-01-01T00:00:00Z",
        "started_at": "2026-01-01T00:00:01Z", "finished_at": "2026-01-01T00:00:02Z",
    }


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.root_patch = patch.object(experiment, "ROOT", self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def setup_cluster(self):
        config = json.dumps({"data": {"MASA_TIMEOUT_SECONDS": "7200"}})
        calls = [
            "1200000", config, json.dumps({"data": {}}), json.dumps({"spec": {}}),
        ]
        patches = [
            patch.object(experiment.local, "preflight"),
            patch.object(experiment.local, "kubectl", side_effect=calls),
            patch.object(experiment.local, "objects", return_value=[]),
            patch.object(experiment.local, "switch", return_value=None),
            patch.object(experiment, "verify_controller"),
            patch.object(experiment, "snapshot"),
            patch.object(experiment, "start_forward", return_value=(Mock(poll=lambda: None), "http://local")),
            patch.object(experiment, "stop_forward"),
            patch.object(experiment.benchmark, "collect_run", return_value=self.root / "collected"),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def test_high_load_submits_sequences_over_one_mib_and_saves_results(self):
        self.setup_cluster()
        with patch.object(experiment.benchmark, "submit_job", return_value="job-1") as submit, \
             patch.object(experiment.benchmark, "_http_json", return_value=comparison("job-1")):
            directory = experiment.execute(arguments("high"))
        seq_a, seq_b = submit.call_args.args[2:]
        self.assertGreater(len(seq_a.encode()), 1_048_576)
        self.assertGreater(len(seq_b.encode()), 1_048_576)
        self.assertEqual(json.loads((directory / "submitted.jsonl").read_text())["id"], "job-1")
        self.assertEqual(json.loads((directory / "run_info.json").read_text())["status"], "completed")
        self.assertTrue((directory / "job_metrics.csv").is_file())
        self.assertTrue((directory / "metrics.csv").is_file())

    def test_submission_failure_preserves_accepted_ids(self):
        self.setup_cluster()
        with patch.object(experiment.benchmark, "submit_job", side_effect=["job-1", URLError("unavailable")]):
            with self.assertRaises(URLError):
                experiment.execute(arguments(requests=2, length=100))
        directory = next((self.root / "results" / "runs").iterdir())
        self.assertEqual(json.loads((directory / "submitted.jsonl").read_text())["id"], "job-1")
        self.assertEqual(json.loads((directory / "run_info.json").read_text())["status"], "failed")

    def test_failed_comparison_is_reported_and_saved(self):
        self.setup_cluster()
        failed = {**comparison("job-1"), "status": "failed", "error_message": "MASA timed out"}
        with patch.object(experiment.benchmark, "submit_job", return_value="job-1"), \
             patch.object(experiment.benchmark, "_http_json", return_value=failed):
            with self.assertRaisesRegex(RuntimeError, "1 of 1 comparisons failed"):
                experiment.execute(arguments())
        directory = next((self.root / "results" / "runs").iterdir())
        self.assertIn("MASA timed out", (directory / "job_metrics.csv").read_text())
        self.assertEqual(json.loads((directory / "run_info.json").read_text())["status"], "failed")

    def test_high_load_rejects_small_sequences_before_switching(self):
        with patch.object(experiment.local, "switch") as switch:
            with self.assertRaisesRegex(ValueError, "more than 1 MiB"):
                experiment.execute(arguments("high", length=1_048_576))
        switch.assert_not_called()

    def test_keda_rejects_wrong_queue_query(self):
        deployment = {"spec": {"template": {"spec": {"schedulerName": "default-scheduler"}}}}
        scaled = {"spec": {"triggers": [{"type": "prometheus", "metadata": {"query": "vector(21)"}}]}}
        with patch.object(experiment.local, "kubectl", side_effect=[json.dumps(deployment), json.dumps(scaled)]):
            with self.assertRaisesRegex(RuntimeError, "queue query"):
                experiment.verify_controller("keda")


if __name__ == "__main__":
    unittest.main()
