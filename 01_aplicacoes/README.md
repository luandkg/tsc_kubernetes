# MASA Queue Orchestrator

This project implements the requested architecture:

- **Producer app** (`masa-producer`): web/API portal that receives sequence comparison requests.
- **Consumer app** (`masa-consumer`): reads pending jobs from SQLite and runs `masa-openmp`.
- **Shared SQLite database**: queue and execution status.
- **File-backed sequences**: FASTA files are stored under `sequences/<comparison-id>` and only their paths are stored in SQLite.
- **Workspace-per-job**: each comparison's MASA output is retained under `work.tmp/<uuidv7>`.
- **Analysis artifacts**: stdout, stderr, and a JSON artifact manifest are stored under `results/<comparison-id>/<workspace-id>`.
- **10 workers** in the consumer process.
- **Kubernetes manifests** in [`k8s/`](/home/wsl/mestrado/tsc/01_aplicacoes/k8s).

## 1) Run with Docker Compose

The Compose stack runs the producer and consumer as separate containers, matching their separate roles. The consumer image compiles `masa-openmp`; both services share a persistent Docker volume for the SQLite database, sequences, and results.

The repository includes a local `.env` with defaults. For a fresh checkout, create it from the example before starting:

```bash
cp .env.example .env
docker compose up --build
```

For restricted networks, `PIP_INDEX_URL` and `PIP_CA_FILE` in `.env` select the Python package mirror and host CA bundle used during image builds. The CA bundle is mounted as a build secret and is not copied into the images.

Open the portal at `http://localhost:8080`. The consumer health endpoint is `http://localhost:8081/health`, and API documentation is available at `http://localhost:8080/docs`.

Useful commands:

```bash
docker compose ps
docker compose logs -f masa-producer masa-consumer
docker compose down
```

`docker compose down` stops the containers but keeps the named data volume. The settings in `.env` control the published ports, worker count, polling interval, maximum sequence size, MASA timeout, default experiment label, and volume name.

## 2) Local execution

## Requirements

- Python 3.10+
- `masa-openmp` binary compiled in [`masa-openmp/`](/home/wsl/mestrado/tsc/01_aplicacoes/masa-openmp)

The binary was validated with:

```bash
cd 01_aplicacoes/masa-openmp
./configure
make -j"$(nproc)"
./masa-openmp --help
```

### Start producer

```bash
cd 01_aplicacoes/masa-producer
python3 -m pip install --user -r requirements.txt
DB_PATH=/tmp/masa_jobs.db \
SEQUENCE_ROOT=/tmp/masa-data/sequences \
uvicorn app:app --host 0.0.0.0 --port 8080
```

### Start consumer

```bash
cd 01_aplicacoes/masa-consumer
python3 -m pip install --user -r requirements.txt
DB_PATH=/tmp/masa_jobs.db \
SEQUENCE_ROOT=/tmp/masa-data/sequences \
WORK_ROOT=/tmp/masa-data/work.tmp \
RESULTS_ROOT=/tmp/masa-data/results \
MASA_BINARY=/home/wsl/mestrado/tsc/01_aplicacoes/masa-openmp/masa-openmp \
WORKER_COUNT=10 \
uvicorn app:app --host 0.0.0.0 --port 8081
```

Then open `http://localhost:8080` and submit jobs.

Health endpoints:

- Producer: `GET /health`
- Consumer: `GET /health`

### Comparison API

- `POST /comparison_publish`: submit `{"sequence_a": "...", "sequence_b": "...", "experiment": "exp1-kse"}`. The experiment is optional.
- `GET /comparisons_list?page=1`: list comparisons newest first. `page` is required and starts at 1. The response has `page`, `page_size` (50), `total_comparisons`, `total_pages`, and `items`. An empty database has zero pages; an out-of-range page has an empty `items` list.
- `GET /comparisons_pending`: return the oldest 50 pending comparisons in `items` and the full count in `total_pending`.
- `GET /comparisons_running`: return an array of all comparisons marked `running` in the shared database, across all consumers.
- `GET /comparisons_ready`: return the most recently completed successful comparison, including its result paths, or JSON `null` if none exists. Failed comparisons are excluded.
- `GET /comparisons/{id}`: retrieve one comparison and its status.
- `GET /metrics`: expose the total number of pending and running comparisons for Prometheus.

The former `POST /comparisons` and `GET /comparisons?limit=...` routes have been removed. Use the routes above instead. Interactive API documentation is available at `/docs`.

## 3) Stored input and output data

The producer writes each submitted sequence as a wrapped FASTA file:

- `SEQUENCE_ROOT/<comparison-id>/sequence_a.fasta`
- `SEQUENCE_ROOT/<comparison-id>/sequence_b.fasta`

The `comparisons` table stores `sequence_a_path` and `sequence_b_path`; the consumer passes those files directly to `masa-openmp`. Existing databases containing inline sequences are migrated to files at producer/consumer startup.

All MASA-generated files remain in `WORK_ROOT/<uuidv7>`. The consumer also saves `masa.stdout.log`, `masa.stderr.log`, and `result-manifest.json` under `RESULTS_ROOT/<comparison-id>/<uuidv7>`. Each retry uses a new workspace and result directory; previous attempts remain on disk. The manifest lists the saved artifact paths and sizes. The comparison API response includes the sequence paths, and `GET /comparisons/{id}` returns the current workspace and result paths.

Consumers use a per-workspace file lock to detect interrupted attempts and return them to the queue. The MASA process inherits that lock, so a surviving process must exit before another consumer retries its job. A running job created by an older consumer without a lock cannot be recovered automatically: stop all old consumers and resolve that job manually before upgrading. Never run old and new consumers together.

With Kubernetes, retrieve a completed result bundle from a consumer pod:

```bash
kubectl cp -n tsc-masa <consumer-pod>:/data/work.tmp/<uuidv7-from-workspace_path> ./masa-work
kubectl cp -n tsc-masa <consumer-pod>:/data/results/<comparison-id> ./masa-results
```

## 4) Kubernetes deployment

All manifests are in [`k8s/`](/home/wsl/mestrado/tsc/01_aplicacoes/k8s):

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/pvc.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/producer-deployment.yaml
kubectl apply -f k8s/producer-service.yaml
kubectl apply -f k8s/consumer-deployment.yaml
kubectl apply -f k8s/consumer-service.yaml
```

> Update image names in the deployment manifests before applying (`ghcr.io/your-user/...`).
> The shared PVC uses `ReadWriteMany`, so the cluster's storage class must support SQLite-compatible file locking **and cross-node `flock` semantics**, including lock recovery after node failure. SQLite uses its rollback journal mode on this shared volume. Verify these properties on the actual storage before running multiple consumers; they have not been verified on the unavailable cluster.

## 5) Experiment status

The local integration in [`../02_kubernetes/`](../02_kubernetes/) uses the original KSE algorithms and a KEDA configuration combining CPU with a Prometheus queue metric. It is not a complete MAPE-K implementation or a validated full-scale comparison. Recovery locking was tested across the local kind nodes; node-failure recovery still needs validation.

See the source references and limitations in [`../03_experimentos/README.md`](../03_experimentos/README.md).
