# Experiments

The two papers study different mechanisms: KSE rebalances pods between nodes, whereas KEDA adjusts the number of replicas. A local integration is available in [`../02_kubernetes/`](../02_kubernetes/), but a full-size comparative experiment has not yet been validated.

## Local cluster

The intended environment is an isolated local kind cluster, not any corporate Kubernetes context. Its tools and kubeconfig are kept under [`../02_kubernetes/`](../02_kubernetes/); use the kubeconfig explicitly rather than changing the default context:

```bash
02_kubernetes/bin/kubectl --kubeconfig 02_kubernetes/kubeconfig get nodes
```

Creating the cluster alone does not install KEDA, Prometheus, Metrics Server or shared storage, or integrate KSE.

## Running workload profiles

The local runners in [`../02_kubernetes/run/`](../02_kubernetes/run/) activate the chosen controller, submit one batch, wait for terminal results and save measurements. Run them from the project root:

```bash
02_kubernetes/run/low.sh --scheduler kse
02_kubernetes/run/medium.sh --scheduler keda
02_kubernetes/run/high.sh --scheduler kse --policy RefineLB
```

| Profile | Comparisons per batch | Bases in each of the two sequences |
| --- | ---: | ---: |
| low | 5 | 10,000 |
| medium | 20 | 300,000 |
| high | 50 | 1,048,577 |

Sequences are synthetic, deterministic repetitions of `ACTG` and `ACTA`. Each ASCII base occupies one byte, so each high-profile sequence exceeds 1 MiB. The producer's current default limit is 1,200,000 bases per sequence. `--requests` and `--sequence-length` override the profile values, but the high profile still requires more than 1 MiB per sequence. For example, a small infrastructure smoke test is:

```bash
02_kubernetes/run/low.sh --scheduler keda --requests 1 --sequence-length 1200
```

KSE defaults to `GreedyLB` and CPU metrics; `--policy RefineLB` and `--metric memory` are alternatives. Use the same profile and parameters for both strategies, run repetitions separately, and preserve each run's outputs. The requests are submitted sequentially as quickly as the API accepts them; the profile is a batch size, not a controlled requests-per-second rate.

The runner refuses to switch when work is pending or running, and locks against other instances of this runner. Do not submit jobs through other clients during a run: they share the queue and can affect measurements. The runner starts and closes its own port-forward and checks controller health while polling. Stopping the runner does **not** cancel submitted jobs; allow the queue to drain before changing modes. If a submission fails after the server accepted it but before the response reaches the runner, its ID may not be recorded: check the API before retrying.

Each run gets a unique directory under `02_kubernetes/results/runs/`: `run_info.json`, `configuration.json`, `submitted.jsonl`, completed `comparisons.jsonl`, periodic `cluster.jsonl`, and aggregate and per-job CSV files. The cluster snapshots include pod placement, HPA state, queue counts and available CPU/memory metrics; unavailable metrics are reported explicitly. KSE's own logs and CSVs remain in the `kse_results` directory referenced by `run_info.json`. Raw inputs, workspaces and output artifacts remain under `02_kubernetes/data/`; use [`collect_result.py`](../02_kubernetes/collect_result.py) to copy an individual finished comparison. If a run fails or is interrupted, its recorded IDs and completed comparisons remain available even if final CSVs were not produced.

Once all comparisons in a batch reach a terminal state, its measurement records are automatically copied to `04_resultado/runs/<run-id>/`. Use [`benchmark.py compare`](../04_resultado/README.md#compare-experiments) after running equivalent KSE and KEDA batches. This collection does not duplicate the potentially large MASA workspaces.

**Resource caution:** the high profile submits over 100 MiB of input sequence data alone, before MASA's workspaces and results. Its CPU, memory, disk use and duration may be much larger, and the local consumer currently limits each attempt to 7,200 seconds. Check available resources before running it; successful completion at that size has not yet been validated. These synthetic profiles and thresholds require calibration and are not, by themselves, validated scientific results.

## Experiment 1: KSE

The [KSE paper](https://doi.org/10.5753/wscad.2023.235073) describes a framework and the GreedyLB and RefineLB algorithms. The user identified the [dynamic-scheduler repository](https://github.com/pedromoritz/dynamic-scheduler), which contains implementations named for both algorithms and KSE experiment outputs. The inspected revision is [`def0b81b37953535213fc1b3d1bf04649a353b72`](https://github.com/pedromoritz/dynamic-scheduler/tree/def0b81b37953535213fc1b3d1bf04649a353b72).

- [GreedyLB.py](https://github.com/pedromoritz/dynamic-scheduler/blob/def0b81b37953535213fc1b3d1bf04649a353b72/GreedyLB.py) and [RefineLB.py](https://github.com/pedromoritz/dynamic-scheduler/blob/def0b81b37953535213fc1b3d1bf04649a353b72/RefineLB.py) run the two scheduling policies.
- [kse.py](https://github.com/pedromoritz/dynamic-scheduler/blob/def0b81b37953535213fc1b3d1bf04649a353b72/kse.py) obtains Kubernetes metrics and carries out pod eviction and binding.

The repository targets stateless pods without attached volumes, while MASA consumers use a shared volume and execute long-running jobs. Its implementation uses the hard-coded namespace `lab`, loads a kubeconfig and evicts pods. The local integration isolates consumers in `lab`, keeps the producer elsewhere, and binds initial consumer pods separately. The original experiment script deletes the `lab` namespace and is not used. No repository license was identified; the user confirmed authorization to use and adapt the code.

[`exp1/kse-overrides.yaml`](exp1/kse-overrides.yaml) contains Kubernetes topology-spread and anti-affinity preferences only. It is an incomplete Deployment patch, **not** KSE, and is not used by the local KSE integration.

## Experiment 2: AdaptScale and KEDA

The [AdaptScale paper](https://doi.org/10.5753/sbrc.2025.5933) identifies the [LABORA-INF-UFG/AdaptScale repository](https://github.com/LABORA-INF-UFG/AdaptScale). The inspected revision is [`69ddb9a5bdb383bd7ece5316b3ee4c968b287ed0`](https://github.com/LABORA-INF-UFG/AdaptScale/tree/69ddb9a5bdb383bd7ece5316b3ee4c968b287ed0).

The repository includes datasets, analysis scripts and KEDA `ScaledObject` configurations for Hubs VR, including:

- [Hardware-only HAProxy configuration](https://github.com/LABORA-INF-UFG/AdaptScale/blob/69ddb9a5bdb383bd7ece5316b3ee4c968b287ed0/keda/escalabilidade/experimentos_hardware/haproxy.yaml), using a Prometheus CPU query.
- [Combined hardware and event HAProxy configuration](https://github.com/LABORA-INF-UFG/AdaptScale/blob/69ddb9a5bdb383bd7ece5316b3ee4c968b287ed0/keda/escalabilidade/experimentos_eventos_hardware/haproxy.yaml), using Prometheus CPU and request-rate queries.
- [Combined hardware and event Dialog configuration](https://github.com/LABORA-INF-UFG/AdaptScale/blob/69ddb9a5bdb383bd7ece5316b3ee4c968b287ed0/keda/escalabilidade/experimentos_eventos_hardware/dialog.yaml), using network traffic and request rate.

These queries, thresholds and services are specific to Hubs VR and must not be presented as a validated MASA configuration. The paper states that the continuous MAPE-K loop and predictive models were future work; the repository must not be represented as a complete implemented MAPE-K controller. No root license was identified in the repository; the user confirmed authorization to use and adapt its code.

[`exp2/keda-scaledobject.yaml`](exp2/keda-scaledobject.yaml) combines KEDA CPU utilization and a Prometheus query for outstanding MASA comparisons. This is a MASA-specific adaptation of the combined hardware/event approach, not the original Hubs configuration or a MAPE-K loop. The CPU request of one core, the 65% CPU trigger, and the target of 10 outstanding comparisons per replica are initial experiment parameters, not validated thresholds.
The isolated local cluster uses [`../02_kubernetes/keda-scaledobject.yaml`](../02_kubernetes/keda-scaledobject.yaml), which targets the `lab` namespace. The file in `exp2` has the same local configuration.

Before deploying in a dedicated test cluster:

1. Verify the shared storage and interruption-recovery requirements below, publish the current producer and consumer images, and deploy the application manifests.
2. Install compatible KEDA, Metrics Server and Prometheus. Configure Prometheus to scrape the producer's `/metrics` endpoint; the producer pod has scrape annotations, but Prometheus must be configured to honor them.
3. Set `serverAddress` in the ScaledObject to the actual Prometheus service URL. Confirm Prometheus returns the `masa_comparisons_outstanding` series, including zero when the queue is empty.
4. Calibrate CPU requests and both thresholds for the workload; the event target should reflect the configured consumer worker count. Apply the ScaledObject only after these checks.
5. Run the KEDA benchmark separately from any other experiment and save the applied manifests and metrics. The experiment label alone does not activate or verify KEDA.

The gauge counts pending and running jobs across all experiment labels in the shared database. The Prometheus query uses `max` so multiple producers scraping the same database do not multiply the count. KEDA chooses the largest desired replica count from its triggers; downscaling can interrupt work and cause retries. The default replica range is one to five. Metrics-server and Prometheus errors must be resolved rather than interpreted as an empty queue.

## Prerequisites and safety

Do not run either experiment against production or shared clusters. Use the local cluster and follow the [local instructions](../02_kubernetes/README.md). The full-scale experiment still requires reproducible inputs, calibrated resource requests and thresholds, and independent validation of its measurements.

Pod eviction or downscaling can interrupt an active MASA process. Consumers retry interrupted tasks using per-workspace file locks. Cross-node locking was tested with the local kind bind mounts; behavior after node failure still needs validation. Stop old consumers before upgrading; tasks started by old consumers without a lock require manual resolution. See the [application documentation](../01_aplicacoes/README.md).

The [smoke comparison report](../04_resultado/reports/smoke-20261201-resource-metrics/) validates the pipeline only, not a scientific comparison.
