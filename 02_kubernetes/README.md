# Local Kubernetes experiment environment

This directory contains an isolated kind cluster configuration for the MASA experiments. Never use a corporate kubeconfig or context. The cluster has one control-plane node and two worker nodes, all running in the local Docker daemon.

The kubeconfig, downloaded tools, upstream checkout, shared data, monitoring data and results are under this directory and excluded by `.gitignore`. Docker itself stores images and node containers in its configured data directory.

## Set up

Requirements: Linux, Docker with Compose, Python 3, Git, curl and sufficient CPU, memory and disk. For a fresh installation:

```bash
cp 02_kubernetes/.env.example 02_kubernetes/.env
sh 02_kubernetes/setup.sh
```

Set `PIP_INDEX_URL` and `PIP_CA_FILE` in `02_kubernetes/.env` if the default package index is unavailable. The application images also use the settings in `01_aplicacoes/.env`. The setup downloads pinned local tools and KSE sources, creates the cluster if absent, builds and loads images, and installs Metrics Server, KEDA, Prometheus and MASA. It refuses to replace an already deployed application.

The Metrics Server image is built from its official v0.7.2 release binary. Kubelet TLS verification is disabled **only for this isolated kind cluster** because its kubelet certificates are not issued for the local node addresses.

All commands below run from the project root:

```bash
02_kubernetes/bin/kubectl --kubeconfig 02_kubernetes/kubeconfig get nodes
02_kubernetes/bin/kubectl --kubeconfig 02_kubernetes/kubeconfig get pods -A
```

To access the local portal and API at `http://127.0.0.1:8082`, keep this command running in a terminal:

```bash
02_kubernetes/bin/kubectl --kubeconfig 02_kubernetes/kubeconfig \
  -n tsc-masa port-forward --address 127.0.0.1 svc/masa-producer 8082:80
```

Open `http://127.0.0.1:8082/docs` for the interactive API documentation.
The existing Docker Compose application at port 8080 uses a different database and is not the Kubernetes experiment.

## Switch experiments

Stop submitting comparisons and wait for both the pending queue and running comparisons to become empty before switching. The switch command checks the project kubeconfig, local node names, queue state and the contents of `lab`. It stops the other controller and recreates the consumer pods:

```bash
python3 02_kubernetes/switch_experiment.py kse --policy GreedyLB --metric cpu
# Alternative original policy:
python3 02_kubernetes/switch_experiment.py kse --policy RefineLB --metric cpu
# Switch to KEDA and restore the default Kubernetes scheduler:
python3 02_kubernetes/switch_experiment.py keda
```

For an intentionally imbalanced KSE smoke test, add `--initial-placement packed`; the default `spread` places initial consumers across both workers. The original KSE scans **all** pods in the `lab` namespace and can evict them: do not add other workloads there. Initial placement is performed by the local switch tool; later KSE migrations use the original scheduler. If a consumer is unexpectedly recreated while KSE is not active, it can remain pending and require manual recovery.

The KSE source is pinned to commit `def0b81b37953535213fc1b3d1bf04649a353b72`. The recorded [`kse-misfire.patch`](kse-misfire.patch) adjusts APScheduler's missed-run tolerance and keeps the scheduler running beyond the original ten-minute experiment; the balancing algorithms are unchanged. Each invocation saves the scheduler log, configuration and CSV snapshots under `results/kse/<run-id>/`.

KEDA uses CPU and Prometheus queue triggers, with initial thresholds of 65% CPU and ten outstanding comparisons per consumer replica. These values require calibration. This is a MASA adaptation of the paper's hardware/event approach, not the original Hubs configuration or a complete MAPE-K controller.

## Storage and measurement

The kind nodes bind-mount the same `02_kubernetes/data/` directory. Two local-only `hostPath` PVs refer to that one directory, allowing the producer and consumers in different namespaces to share SQLite and result files. Their declared capacities are not disk quotas. Prometheus stores its local time series under `data/prometheus/`.

If this project directory was renamed after cluster creation, Docker can retain the old bind-mount source path even while the running nodes still access the moved data. Verify the mounts before restarting the nodes; rebuilding the cluster requires a separate data-preservation plan and must not be done while jobs are active.

Verify cross-node file and SQLite locking on the actual local cluster before experiments:

```bash
python3 02_kubernetes/test_storage.py
```

The test requires the producer and a consumer to be running on different workers. This local bind-mount arrangement is not a general multi-host RWX storage solution.

To copy a finished comparison's workspace, results and metadata to a readable local directory:

```bash
python3 02_kubernetes/collect_result.py <comparison-id>
```

The destination is `02_kubernetes/results/comparisons/<comparison-id>/<workspace-id>/`. The command requires both saved directories and does not overwrite an existing export.

The following optional infrastructure smoke tests are not scientific experiments. Stop submissions and wait for an empty queue first:

```bash
# Requires KEDA mode and exactly one default-scheduled consumer replica.
python3 02_kubernetes/test_keda_scaling.py
# Uses a separate namespace and database, a fake executor, and force-deletes its test pod.
python3 02_kubernetes/test_recovery_local.py
```

The KEDA test temporarily replaces the queue query with the synthetic value `vector(21)`, waits for three ready replicas, and restores the original query. KEDA may retain extra replicas temporarily due to scale-down stabilization. The recovery test checks retry in a new workspace, not a real MASA execution. Both save reports under `02_kubernetes/results/smoke/`.

Use the [workload runners](../03_experimentos/README.md#running-workload-profiles) to switch and verify the controller automatically and save per-run results:

```bash
02_kubernetes/run/low.sh --scheduler kse
02_kubernetes/run/medium.sh --scheduler keda
02_kubernetes/run/high.sh --scheduler keda
```

They manage their own port-forward and collect finished run records for the [comparison benchmark](../04_resultado/README.md). The high profile is resource-intensive and has not been validated at full size; review the linked instructions before starting it.

Alternatively, with a separate port-forward running, `python3 04_resultado/benchmark.py --base-url http://127.0.0.1:8082 --experiment exp1-kse` measures an already activated strategy. Its label does not switch or verify the scheduler. Preserve the CSVs, KSE snapshots, Prometheus data and applied configuration for each run. Smoke tests are not the requested full-size comparative experiments.
