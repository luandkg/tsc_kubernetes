# Results and comparison

The [local workload runners](../03_experimentos/README.md#running-workload-profiles) automatically collect each fully recorded run into `04_resultado/runs/<run-id>/`. This includes the configuration, submitted IDs, terminal comparisons, cluster snapshots, per-run CSVs, and a copy of the KSE scheduler output when applicable. Raw MASA input files, workspaces and results remain under `02_kubernetes/data/`; use [`collect_result.py`](../02_kubernetes/collect_result.py) to export an individual comparison.

Runs finished before automatic collection was added can be collected explicitly:

```bash
python3 04_resultado/benchmark.py collect 02_kubernetes/results/runs/<run-id>
```

Collection does not overwrite existing directories. A run interrupted before all submitted comparisons were recorded is rejected; inspect its original `submitted.jsonl`, `comparisons.jsonl` and the API. If collection itself fails, the original run remains in `02_kubernetes/results/runs/`; inspect and remove any incomplete collected directory before retrying.

## Compare experiments

After completing equivalent KSE and KEDA runs, supply the collected directories explicitly:

```bash
python3 04_resultado/benchmark.py compare \
  04_resultado/runs/<kse-run-id> \
  04_resultado/runs/<keda-run-id> \
  --output-dir 04_resultado/reports/<new-report-name>
```

Provide additional run directories to include repetitions. The output directory must not already exist. The analyzer rejects duplicate, incomplete or mismatched runs, and requires both KSE and KEDA. It checks the cluster label, profile, request count, sequence length and generation, timeout, worker count, OpenMP threads and polling interval. It does not independently verify the hardware, image contents or absence of other traffic; review the saved configuration and cluster snapshots before drawing conclusions.

The report contains:

- `runs.csv`: each run's completion and failure counts, mean latency, p50, p95, queue and execution times, batch duration, completed comparisons per second, ready replicas, and sampled consumer CPU and memory.
- `summary.csv`: arithmetic means of those per-run metrics by scheduler and KSE policy/metric, with repetition and job counts.
- `comparison.csv`: KSE and KEDA group values and relative differences, `(KEDA - KSE) / KSE * 100`; zero KSE baselines leave the relative change blank.
- `analysis.json`: input paths, workload and consumer settings, and calculation method.

Failure counts and rates are reported; failed jobs are also included in latency, queue and execution metrics. The mean p95 is the arithmetic mean of each run's p95, not a pooled percentile. Throughput uses the runner's batch wall time, which includes submission, monitoring and polling. Interrupted attempts can be retried, and the persisted start time refers to the latest attempt. These summaries are descriptive, not statistical significance tests.

Consumer CPU is the sum of sampled pod CPU in millicores and memory is the sum in MiB, averaged across available snapshots. Only snapshots containing metrics for every ready consumer pod are used; sample counts and incomplete sample counts are included. Missing metrics remain blank, not zero. CPU and memory group means use only runs with usable samples, and the report gives their count. Ready-replica averages use all snapshots and may include measurements before submission and after completion.

The existing [smoke report](reports/smoke-20261201-resource-metrics/) uses a single 1,200-base job per strategy. It validates the pipeline only and must not be interpreted as a scientific comparison.

## Standalone benchmark

`benchmark.py` also retains its original standalone mode for an already activated service:

```bash
python3 04_resultado/benchmark.py --base-url http://127.0.0.1:8082 \
  --experiment exp1-kse --requests 10 --sequence-length 1200
```

In this mode the experiment label does not switch or verify the scheduler. It writes one aggregate and one per-job CSV, and output paths can be set with `--output` and `--jobs-output`. Existing output paths are overwritten.
