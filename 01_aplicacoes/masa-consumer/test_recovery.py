import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
from db import db_connection, initialize_schema


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.db = str(root / "jobs.db")
        self.sequences = root / "sequences"
        self.work = root / "work"
        self.results = root / "results"
        self.sequences.mkdir()
        self.work.mkdir()
        self.results.mkdir()
        for name in ("a.fasta", "b.fasta"):
            (self.sequences / name).write_text(">sequence\nACTGACTGACTG\n", encoding="utf-8")
        self.settings = patch.multiple(
            app, DB_PATH=self.db, SEQUENCE_ROOT=self.sequences,
            WORK_ROOT=self.work, RESULTS_ROOT=self.results,
        )
        self.settings.start()
        self.addCleanup(self.settings.stop)
        initialize_schema(self.db, str(self.sequences))
        with db_connection(self.db) as conn:
            conn.execute(
                """
                INSERT INTO comparisons
                    (id, status, sequence_a_path, sequence_b_path, experiment, created_at, updated_at)
                VALUES (?, 'pending', ?, ?, 'exp1-kse', ?, ?)
                """,
                ("job-1", str(self.sequences / "a.fasta"), str(self.sequences / "b.fasta"),
                 app.now_iso(), app.now_iso()),
            )
            conn.commit()

    def test_interrupted_job_is_requeued_but_active_job_is_not(self):
        job, first_workspace, lock_file = app.reserve_pending_job("worker-1")
        self.assertIsNone(app.reserve_pending_job("worker-2"))
        lock_file.close()
        recovered, second_workspace, second_lock = app.reserve_pending_job("worker-2")
        self.addCleanup(second_lock.close)
        self.assertEqual(recovered["id"], job["id"])
        self.assertNotEqual(first_workspace, second_workspace)
        self.assertTrue(first_workspace.exists())
        with db_connection(self.db) as conn:
            row = conn.execute("SELECT status, workspace_path FROM comparisons").fetchone()
        self.assertEqual((row["status"], row["workspace_path"]), ("running", str(second_workspace)))

    def test_child_keeps_lock_after_parent_closes_descriptor(self):
        _, _, lock_file = app.reserve_pending_job("worker-1")
        child = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            pass_fds=(lock_file.fileno(),),
        )
        try:
            lock_file.close()
            self.assertIsNone(app.reserve_pending_job("worker-2"))
        finally:
            child.terminate()
            child.wait(timeout=5)
        recovered, _, new_lock = app.reserve_pending_job("worker-2")
        new_lock.close()
        self.assertEqual(recovered["id"], "job-1")

    def test_old_running_job_without_lock_is_not_requeued(self):
        workspace = self.work / "legacy"
        workspace.mkdir()
        with db_connection(self.db) as conn:
            conn.execute("UPDATE comparisons SET status = 'running', workspace_path = ?", (str(workspace),))
            conn.commit()
        with self.assertLogs("masa.consumer", level="ERROR"):
            self.assertIsNone(app.reserve_pending_job("worker-1"))
        with db_connection(self.db) as conn:
            self.assertEqual(conn.execute("SELECT status FROM comparisons").fetchone()["status"], "running")

    def test_completed_attempt_stores_results_in_its_own_directory(self):
        executable = Path(self.temp.name) / "fake-masa"
        executable.write_text("#!/bin/sh\nprintf 'success\\n'\n", encoding="utf-8")
        executable.chmod(0o755)
        job, workspace, lock_file = app.reserve_pending_job("worker-1")
        try:
            with patch.object(app, "MASA_BINARY", str(executable)):
                app.run_job("worker-1", job, workspace, lock_file)
        finally:
            lock_file.close()
        with db_connection(self.db) as conn:
            row = conn.execute("SELECT status, result_path, result_manifest_path FROM comparisons").fetchone()
        self.assertEqual(row["status"], "completed")
        self.assertEqual(Path(row["result_path"]), self.results / "job-1" / workspace.name)
        self.assertTrue(Path(row["result_manifest_path"]).is_file())
        self.assertEqual((Path(row["result_path"]) / "masa.stdout.log").read_text(), "success\n")

    @unittest.skipUnless(os.environ.get("MASA_TEST_BINARY"), "MASA_TEST_BINARY is not configured")
    def test_completed_attempt_with_real_masa(self):
        for name in ("a.fasta", "b.fasta"):
            (self.sequences / name).write_text(">sequence\n" + "ACTG" * 300 + "\n", encoding="utf-8")
        job, workspace, lock_file = app.reserve_pending_job("worker-1")
        try:
            with patch.object(app, "MASA_BINARY", os.environ["MASA_TEST_BINARY"]), patch.dict(
                os.environ, {"OMP_NUM_THREADS": "1"}
            ):
                app.run_job("worker-1", job, workspace, lock_file)
        finally:
            lock_file.close()
        with db_connection(self.db) as conn:
            row = conn.execute("SELECT status, error_message, result_manifest_path FROM comparisons").fetchone()
        self.assertEqual(row["status"], "completed", row["error_message"])
        self.assertTrue(Path(row["result_manifest_path"]).is_file())


if __name__ == "__main__":
    unittest.main()
