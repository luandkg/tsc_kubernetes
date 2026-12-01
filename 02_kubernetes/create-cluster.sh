#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
kind="$root/bin/kind"
kubeconfig="$root/kubeconfig"

if [ ! -x "$kind" ]; then
    echo "Missing $kind; install kind v0.27.0 in 02_kubernetes/bin first." >&2
    exit 1
fi
if "$kind" get clusters | grep -Fxq tsc-local; then
    echo "Cluster tsc-local already exists; refusing to replace it." >&2
    exit 1
fi

mkdir -p "$root/data" "$root/runtime"
python3 - "$root/data" > "$root/runtime/kind.json" <<'PY'
import json
import os
import sys

shared = os.path.realpath(sys.argv[1])
mount = {"hostPath": shared, "containerPath": "/var/tsc-data"}
nodes = [
    {"role": role, "extraMounts": [mount]}
    for role in ("control-plane", "worker", "worker")
]
print(json.dumps({"kind": "Cluster", "apiVersion": "kind.x-k8s.io/v1alpha4", "nodes": nodes}))
PY

"$kind" create cluster --name tsc-local --config "$root/runtime/kind.json" \
    --kubeconfig "$kubeconfig" --wait 180s
chmod 600 "$kubeconfig"
