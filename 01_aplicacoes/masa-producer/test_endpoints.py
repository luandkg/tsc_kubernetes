import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class ComparisonEndpointsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.temp.name) / "jobs.db"
        cls.sequence_root = Path(cls.temp.name) / "sequences"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        cls.base_url = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env.update(DB_PATH=str(cls.db_path), SEQUENCE_ROOT=str(cls.sequence_root))
        cls.server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=Path(__file__).parent,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 15
            while True:
                try:
                    cls.request("/health")
                    break
                except (URLError, TimeoutError):
                    if cls.server.poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError("Producer test server failed to start")
                    time.sleep(0.1)
        except Exception:
            cls.server.terminate()
            cls.server.wait(timeout=10)
            cls.temp.cleanup()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(timeout=10)
        cls.temp.cleanup()

    @classmethod
    def request(cls, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(cls.base_url + path, data=data, headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=5) as response:
            return json.load(response)

    def setUp(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM comparisons")

    def insert(self, job_id, status, created_at, finished_at=None):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO comparisons
                    (id, status, sequence_a_path, sequence_b_path, created_at,
                     updated_at, started_at, finished_at, result_path)
                VALUES (?, ?, 'a.fasta', 'b.fasta', ?, ?, ?, ?, ?)
                """,
                (job_id, status, created_at, created_at, created_at, finished_at,
                 "/results/" + job_id if status == "completed" else None),
            )

    def test_publish_and_removed_legacy_routes(self):
        payload = {"sequence_a": "ACTGACTGACTG", "sequence_b": "ACTGACTAACTG"}
        result = self.request("/comparison_publish", payload)
        self.assertEqual(result["status"], "pending")
        self.assertTrue(Path(result["sequence_a_path"]).is_file())
        self.assertEqual(self.request("/comparisons/" + result["id"])["id"], result["id"])
        for data in (None, payload):
            with self.assertRaises(HTTPError) as error:
                self.request("/comparisons", data)
            self.assertEqual(error.exception.code, 404)

    def test_publish_high_profile_sequences(self):
        length = 1_048_577
        sequence = ("ACTG" * ((length + 3) // 4))[:length]
        result = self.request("/comparison_publish", {
            "sequence_a": sequence, "sequence_b": sequence, "experiment": "exp2-keda",
        })
        for key in ("sequence_a_path", "sequence_b_path"):
            lines = Path(result[key]).read_text(encoding="utf-8").splitlines()
            self.assertEqual(len("".join(lines[1:])), length)

    def test_prometheus_metric_counts_only_outstanding_comparisons(self):
        created = "2026-01-01T00:00:00+00:00"
        for job_id, status in (
            ("pending-1", "pending"), ("pending-2", "pending"),
            ("running-1", "running"), ("done", "completed"), ("failed", "failed"),
        ):
            self.insert(job_id, status, created)
        with urlopen(self.base_url + "/metrics", timeout=5) as response:
            self.assertTrue(response.headers["Content-Type"].startswith("text/plain"))
            metrics = response.read().decode("utf-8")
        self.assertIn("masa_comparisons_outstanding 3\n", metrics)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM comparisons")
        with urlopen(self.base_url + "/metrics", timeout=5) as response:
            self.assertIn("masa_comparisons_outstanding 0\n", response.read().decode("utf-8"))

    def test_openapi_documents_endpoints_and_response_models(self):
        spec = self.request("/openapi.json")
        self.assertEqual(spec["info"]["title"], "MASA-OpenMP")
        self.assertNotIn("/comparisons", spec["paths"])
        self.assertNotIn("/", spec["paths"])
        for path, method in (
            ("/health", "get"),
            ("/comparison_publish", "post"),
            ("/comparisons_list", "get"),
            ("/comparisons_pending", "get"),
            ("/comparisons_running", "get"),
            ("/comparisons_ready", "get"),
            ("/comparisons/{comparison_id}", "get"),
        ):
            operation = spec["paths"][path][method]
            self.assertEqual(operation["tags"], ["MASA-OpenMP"])
            self.assertTrue(operation["summary"])
            self.assertTrue(operation["description"])
            self.assertIn("content", operation["responses"]["200"])
        self.assertIn("description", spec["components"]["schemas"]["ComparisonRequest"]["properties"]["sequence_a"])
        self.assertIn("description", spec["components"]["schemas"]["Comparison"]["properties"]["status"])

    def test_pagination_requires_page_and_returns_total_pages(self):
        for path in ("/comparisons_list", "/comparisons_list?page=0"):
            with self.assertRaises(HTTPError) as error:
                self.request(path)
            self.assertEqual(error.exception.code, 422)

        empty = self.request("/comparisons_list?page=1")
        self.assertEqual((empty["page_size"], empty["total_pages"], empty["items"]), (50, 0, []))
        for i in range(101):
            self.insert(f"job-{i:03}", "pending", f"2026-01-01T00:00:{i:03}")
        first = self.request("/comparisons_list?page=1")
        last = self.request("/comparisons_list?page=3")
        self.assertEqual((first["total_comparisons"], first["total_pages"], len(first["items"])), (101, 3, 50))
        self.assertEqual(first["items"][0]["id"], "job-100")
        self.assertEqual([item["id"] for item in last["items"]], ["job-000"])
        self.assertEqual(self.request("/comparisons_list?page=4")["items"], [])

    def test_pending_count_and_running_across_all_workers(self):
        for i in range(53):
            self.insert(f"pending-{i:03}", "pending", f"2026-01-01T00:00:{i:03}")
        for i in range(55):
            self.insert(f"running-{i:03}", "running", f"2026-01-01T00:00:{i:03}")
        pending = self.request("/comparisons_pending")
        self.assertEqual((pending["total_pending"], len(pending["items"])), (53, 50))
        self.assertEqual(pending["items"][0]["id"], "pending-000")
        running = self.request("/comparisons_running")
        self.assertEqual(len(running), 55)
        self.assertTrue(all(item["status"] == "running" for item in running))

    def test_latest_successful_result_and_empty_case(self):
        self.assertIsNone(self.request("/comparisons_ready"))
        self.insert("older", "completed", "2026-01-01", "2026-01-02")
        self.insert("newer", "completed", "2026-01-01", "2026-01-03")
        self.insert("failed", "failed", "2026-01-01", "2026-01-04")
        ready = self.request("/comparisons_ready")
        self.assertEqual((ready["id"], ready["result_path"]), ("newer", "/results/newer"))


if __name__ == "__main__":
    unittest.main()
