from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import switch_experiment as local


def main() -> None:
    local.preflight()
    run_id = uuid.uuid4().hex
    namespace = f"tsc-smoke-{run_id[:12]}"
    relative_root = f"recovery-smoke/{run_id}"
    container_root = f"/data/{relative_root}"
    db_path = local.ROOT / "data" / relative_root / "jobs.db"
    job_id = str(uuid.uuid4())
    image = "01_projeto-masa-consumer:latest"
    manifest = {
        "apiVersion": "v1",
        "kind": "List",
        "items": [
            {"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": namespace}},
            {
                "apiVersion": "v1", "kind": "ConfigMap",
                "metadata": {"name": "fake-masa", "namespace": namespace},
                "data": {"masa": "#!/bin/sh\nsleep 20\nprintf 'recovery smoke test only\\n'\n"},
            },
            {
                "apiVersion": "apps/v1", "kind": "Deployment",
                "metadata": {"name": "smoke-consumer", "namespace": namespace},
                "spec": {
                    "replicas": 1,
                    "selector": {"matchLabels": {"app": "smoke-consumer"}},
                    "template": {
                        "metadata": {"labels": {"app": "smoke-consumer"}},
                        "spec": {
                            "containers": [{
                                "name": "consumer", "image": image, "imagePullPolicy": "Never",
                                "env": [
                                    {"name": key, "value": value}
                                    for key, value in {
                                        "DB_PATH": f"{container_root}/jobs.db",
                                        "SEQUENCE_ROOT": f"{container_root}/sequences",
                                        "WORK_ROOT": f"{container_root}/work",
                                        "RESULTS_ROOT": f"{container_root}/results",
                                        "MASA_BINARY": "/fake/masa",
                                        "WORKER_COUNT": "1",
                                        "POLL_INTERVAL_SECONDS": "0.5",
                                    }.items()
                                ],
                                "volumeMounts": [
                                    {"name": "data", "mountPath": "/data"},
                                    {"name": "fake", "mountPath": "/fake"},
                                ],
                            }],
                            "volumes": [
                                {"name": "data", "hostPath": {"path": "/var/tsc-data", "type": "Directory"}},
                                {"name": "fake", "configMap": {"name": "fake-masa", "defaultMode": 493}},
                            ],
                        },
                    },
                },
            },
        ],
    }
    initial_workspace = None
    try:
        local.kubectl("apply", "-f", "-", data=json.dumps(manifest))
        local.kubectl("-n", namespace, "rollout", "status", "deployment/smoke-consumer", "--timeout=90s")
        seed = (
            "from pathlib import Path; from datetime import datetime,timezone; from db import db_connection; "
            f"root=Path({container_root!r}); seq=root/'sequences'; seq.mkdir(parents=True,exist_ok=True); "
            "(seq/'a.fasta').write_text('>a\\nACTGACTGACTG\\n'); "
            "(seq/'b.fasta').write_text('>b\\nACTGACTGACTG\\n'); "
            "ts=datetime.now(timezone.utc).isoformat(); "
            f"c=db_connection({str(container_root + '/jobs.db')!r}); conn=c.__enter__(); "
            "conn.execute(\"INSERT INTO comparisons (id,status,sequence_a_path,sequence_b_path,experiment,created_at,updated_at) "
            "VALUES (?, 'pending', ?, ?, 'exp2-keda', ?, ?)\", "
            f"({job_id!r},str(seq/'a.fasta'),str(seq/'b.fasta'),ts,ts)); conn.commit(); c.__exit__(None,None,None)"
        )
        local.kubectl("-n", namespace, "exec", "deploy/smoke-consumer", "--", "python3", "-c", seed)
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
                row = conn.execute("SELECT status, workspace_path FROM comparisons WHERE id=?", (job_id,)).fetchone()
            if row and row[0] == "running":
                initial_workspace = row[1]
                break
            time.sleep(0.25)
        if not initial_workspace:
            raise TimeoutError("The isolated smoke job did not start.")
        pods = local.objects("-n", namespace, "get", "pods", "-l", "app=smoke-consumer")
        pod_name = next(p["metadata"]["name"] for p in pods if p["status"]["phase"] == "Running")
        local.kubectl("-n", namespace, "delete", "pod", pod_name, "--force", "--grace-period=0", "--wait=true")
        while time.monotonic() < deadline:
            with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
                row = conn.execute(
                    "SELECT status, workspace_path, result_path, error_message FROM comparisons WHERE id=?", (job_id,)
                ).fetchone()
            if row and row[0] in ("completed", "failed"):
                if row[0] != "completed" or row[1] == initial_workspace:
                    raise RuntimeError(f"Recovery did not complete in a new workspace: {row}")
                report_dir = local.ROOT / "results" / "smoke"
                report_dir.mkdir(parents=True, exist_ok=True)
                report = report_dir / f"recovery-{run_id}.json"
                report.write_text(json.dumps({
                    "test": "isolated-fake-executor-recovery",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "job_id": job_id,
                    "first_workspace": initial_workspace,
                    "retried_workspace": row[1],
                    "result_path": row[2],
                    "local_data_directory": str(local.ROOT / "data" / relative_root),
                }, indent=2) + "\n", encoding="utf-8")
                print(f"Interrupted comparison retried successfully in a new workspace. Report: {report}")
                return
            time.sleep(1)
        raise TimeoutError("The interrupted smoke job did not complete after retry.")
    finally:
        local.kubectl("delete", "namespace", namespace, "--ignore-not-found", "--timeout=90s")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, TimeoutError, sqlite3.Error, subprocess.SubprocessError, StopIteration) as exc:
        print(f"Recovery smoke test failed: {exc}", file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr, file=sys.stderr)
        sys.exit(1)
