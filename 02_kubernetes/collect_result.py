from __future__ import annotations

import argparse
import json
import subprocess
import sys
import uuid
from pathlib import PurePosixPath

import switch_experiment as local


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy a completed local comparison to the project results folder.")
    parser.add_argument("comparison_id")
    args = parser.parse_args()
    comparison_id = str(uuid.UUID(args.comparison_id))
    local.verify_local_cluster()
    code = (
        "import urllib.request; "
        f"print(urllib.request.urlopen('http://127.0.0.1:8080/comparisons/{comparison_id}').read().decode())"
    )
    comparison = json.loads(local.kubectl("-n", "tsc-masa", "exec", "deploy/masa-producer", "--", "python", "-c", code))
    if comparison["status"] not in ("completed", "failed"):
        raise RuntimeError("The comparison has not finished.")
    if not comparison["workspace_path"] or not comparison["result_path"]:
        raise RuntimeError("The comparison does not have a workspace and result directory.")
    workspace = PurePosixPath(comparison["workspace_path"])
    results = PurePosixPath(comparison["result_path"])
    if (
        workspace.parent != PurePosixPath("/data/work.tmp")
        or not results.is_relative_to(PurePosixPath("/data/results") / comparison_id)
        or ".." in workspace.parts
        or ".." in results.parts
    ):
        raise RuntimeError("The saved paths are outside the expected comparison directories.")
    pods = local.objects("-n", "tsc-masa", "get", "pods", "-l", "app=masa-producer")
    producer = next(
        pod["metadata"]["name"] for pod in pods
        if pod["status"]["phase"] == "Running"
        and any(c["type"] == "Ready" and c["status"] == "True" for c in pod["status"].get("conditions", []))
    )
    destination = local.ROOT / "results" / "comparisons" / comparison_id / workspace.name
    destination.mkdir(parents=True, exist_ok=False)
    for source, name in ((workspace, "workspace"), (results, "results")):
        local.kubectl("-n", "tsc-masa", "cp", f"{producer}:{source}", str(destination / name))
    (destination / "comparison.json").write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
    print(f"Copied comparison artifacts to {destination}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, StopIteration) as exc:
        print(f"Result collection failed: {exc}", file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr, file=sys.stderr)
        sys.exit(1)
