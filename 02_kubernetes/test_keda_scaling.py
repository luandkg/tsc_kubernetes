from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import switch_experiment as local


def patch_query(query: str) -> None:
    patch = [{"op": "replace", "path": "/spec/triggers/1/metadata/query", "value": query}]
    local.kubectl(
        "-n", "lab", "patch", "scaledobject", "masa-consumer-keda",
        "--type=json", "-p", json.dumps(patch),
    )


def main() -> None:
    local.preflight()
    deployment = json.loads(local.kubectl("-n", "lab", "get", "deployment", "masa-consumer", "-o", "json"))
    if deployment["spec"].get("replicas") != 1 or deployment["spec"]["template"]["spec"].get("schedulerName") != "default-scheduler":
        raise RuntimeError("The test requires KEDA mode with exactly one default-scheduled replica.")
    scaled = json.loads(local.kubectl("-n", "lab", "get", "scaledobject", "masa-consumer-keda", "-o", "json"))
    triggers = scaled["spec"]["triggers"]
    if len(triggers) != 2 or triggers[1]["type"] != "prometheus" or triggers[1]["metadata"]["threshold"] != "10":
        raise RuntimeError("Unexpected ScaledObject triggers or threshold.")
    original_query = triggers[1]["metadata"]["query"]
    records = []
    try:
        patch_query("vector(21)")
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            hpa = json.loads(local.kubectl("-n", "lab", "get", "hpa", "keda-hpa-masa-consumer-keda", "-o", "json"))
            deployment = json.loads(local.kubectl("-n", "lab", "get", "deployment", "masa-consumer", "-o", "json"))
            entry = {
                "time": datetime.now(timezone.utc).isoformat(),
                "desired": hpa["status"].get("desiredReplicas"),
                "ready": deployment["status"].get("readyReplicas", 0),
                "current_metrics": hpa["status"].get("currentMetrics", []),
            }
            records.append(entry)
            if entry["desired"] == 3 and entry["ready"] >= 3:
                print("KEDA scaled from one to three ready replicas for the synthetic value 21.")
                break
            time.sleep(5)
        else:
            raise TimeoutError("KEDA did not reach three ready replicas for vector(21).")
    finally:
        patch_query(original_query)
        directory = Path(__file__).resolve().parent / "results" / "smoke"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"keda-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}.json"
        path.write_text(json.dumps({
            "test": "synthetic-prometheus-scaler",
            "synthetic_query": "vector(21)",
            "restored_query": original_query,
            "observations": records,
        }, indent=2) + "\n", encoding="utf-8")
        print(f"Observations saved: {path}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, TimeoutError, subprocess.SubprocessError) as exc:
        print(f"KEDA smoke test failed: {exc}", file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr, file=sys.stderr)
        sys.exit(1)
