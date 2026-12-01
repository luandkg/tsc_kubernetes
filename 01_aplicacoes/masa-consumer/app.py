from __future__ import annotations

import json
import fcntl
import logging
import os
import secrets
import sqlite3
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import IO

from fastapi import FastAPI
from pydantic import BaseModel, Field

from db import db_connection, initialize_schema

DB_PATH = os.environ.get("DB_PATH", "/data/masa_jobs.db")
SEQUENCE_ROOT = Path(os.environ.get("SEQUENCE_ROOT", "/data/sequences"))
WORK_ROOT = Path(os.environ.get("WORK_ROOT", "/data/work.tmp"))
RESULTS_ROOT = Path(os.environ.get("RESULTS_ROOT", "/data/results"))
MASA_BINARY = os.environ.get("MASA_BINARY", "/opt/masa-openmp/masa-openmp")
WORKER_COUNT = int(os.environ.get("WORKER_COUNT", "10"))
POLL_INTERVAL_SECONDS = float(os.environ.get("POLL_INTERVAL_SECONDS", "1.5"))
MASA_TIMEOUT_SECONDS = int(os.environ.get("MASA_TIMEOUT_SECONDS", "7200"))

app = FastAPI(
    title="MASA-OpenMP Consumer",
    version="1.0.0",
    description="API de monitoramento dos workers desta instância consumidora do MASA-OpenMP.",
    openapi_tags=[{"name": "MASA-OpenMP", "description": "Estado dos workers do consumer."}],
)
worker_state: dict[str, str | None] = {}
worker_state_lock = threading.Lock()
logger = logging.getLogger("masa.consumer")
LOCK_FILENAME = ".masa-running.lock"


class ConsumerHealth(BaseModel):
    status: str = Field(description="Estado da API desta instância.")
    masa_binary: str = Field(description="Caminho configurado do executável MASA-OpenMP.")
    worker_count: int = Field(description="Quantidade configurada de workers nesta instância.")
    busy_workers: dict[str, str] = Field(description="Mapa de workers ocupados para os IDs de suas comparações.")
    free_workers: list[str] = Field(description="Nomes dos workers livres nesta instância.")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_workspace_id() -> str:
    timestamp_ms = int(time.time() * 1000) & ((1 << 48) - 1)
    random_a = secrets.randbits(12)
    random_b = secrets.randbits(62)
    value = (
        (timestamp_ms << 80)
        | (0x7 << 76)
        | (random_a << 64)
        | (0b10 << 62)
        | random_b
    )
    return str(uuid.UUID(int=value))


def recover_interrupted_jobs(conn) -> None:
    rows = conn.execute(
        "SELECT id, workspace_path FROM comparisons WHERE status = 'running'"
    ).fetchall()
    for row in rows:
        if not row["workspace_path"]:
            continue
        workspace = Path(row["workspace_path"]).resolve()
        if not workspace.is_relative_to(WORK_ROOT.resolve()):
            logger.error("Cannot recover comparison %s: workspace is outside WORK_ROOT", row["id"])
            continue
        try:
            with (workspace / LOCK_FILENAME).open("r+") as lock_file:
                try:
                    fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                conn.execute(
                    """
                    UPDATE comparisons
                    SET status = 'pending', workspace_path = NULL, started_at = NULL,
                        result_path = NULL, result_manifest_path = NULL, stdout_path = NULL,
                        stderr_path = NULL, result_summary = NULL, finished_at = NULL,
                        error_message = ?, updated_at = ?
                    WHERE id = ? AND status = 'running' AND workspace_path = ?
                    """,
                    ("Execução interrompida; comparação recolocada na fila.", now_iso(),
                     row["id"], row["workspace_path"]),
                )
                logger.warning("Recovered interrupted comparison %s", row["id"])
        except FileNotFoundError:
            logger.error(
                "Cannot recover comparison %s: workspace lock is missing; "
                "stop older consumers and resolve this comparison manually",
                row["id"],
            )


def reserve_pending_job(worker_name: str):
    with db_connection(DB_PATH) as conn:
        conn.execute("BEGIN IMMEDIATE")
        recover_interrupted_jobs(conn)
        row = conn.execute(
            """
            SELECT id, sequence_a_path, sequence_b_path, experiment
            FROM comparisons
            WHERE status = 'pending'
            ORDER BY created_at ASC
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            conn.rollback()
            return None

        workspace = WORK_ROOT / new_workspace_id()
        workspace.mkdir(parents=True, exist_ok=False)
        lock_file = (workspace / LOCK_FILENAME).open("x")
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            lock_file.close()
            raise
        ts = now_iso()
        try:
            conn.execute(
                """
                UPDATE comparisons
                SET status = 'running',
                    workspace_path = ?,
                    started_at = ?,
                    updated_at = ?,
                    error_message = NULL
                WHERE id = ?
                """,
                (str(workspace), ts, ts, row["id"]),
            )
            conn.commit()
        except Exception:
            lock_file.close()
            raise
        return dict(row), workspace, lock_file


def finish_job(
    job_id: str,
    status: str,
    workspace: Path,
    result_dir: Path,
    manifest_path: Path,
    stdout_path: Path,
    stderr_path: Path,
    summary: str,
    error_message: str | None = None,
) -> None:
    with db_connection(DB_PATH) as conn:
        conn.execute(
            """
            UPDATE comparisons
            SET status = ?,
                result_path = ?,
                result_manifest_path = ?,
                stdout_path = ?,
                stderr_path = ?,
                result_summary = ?,
                error_message = ?,
                finished_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                status,
                str(result_dir),
                str(manifest_path) if manifest_path.exists() else None,
                str(stdout_path) if stdout_path.exists() else None,
                str(stderr_path) if stderr_path.exists() else None,
                summary,
                error_message[:4000] if error_message else None,
                now_iso(),
                now_iso(),
                job_id,
            ),
        )
        conn.commit()


def validate_sequence_path(path: str) -> Path:
    sequence_root = SEQUENCE_ROOT.resolve()
    sequence_path = Path(path).resolve()
    if not sequence_path.is_relative_to(sequence_root):
        raise ValueError(f"Arquivo de sequência fora de SEQUENCE_ROOT: {sequence_path}")
    if not sequence_path.is_file():
        raise FileNotFoundError(f"Arquivo de sequência não encontrado: {sequence_path}")
    return sequence_path


def write_result_manifest(
    job: dict,
    workspace: Path,
    result_dir: Path,
    status: str,
    return_code: int | None,
    error_message: str | None,
) -> Path:
    manifest_path = result_dir / "result-manifest.json"
    artifacts = []
    for location, root in (("workspace", workspace), ("results", result_dir)):
        for path in sorted(root.rglob("*")):
            if path.is_file() and not path.is_symlink() and path != manifest_path and path.name != LOCK_FILENAME:
                artifacts.append(
                    {
                        "location": location,
                        "path": str(path.relative_to(root)),
                        "absolute_path": str(path),
                        "size_bytes": path.stat().st_size,
                    }
                )

    manifest = {
        "comparison_id": job["id"],
        "experiment": job["experiment"],
        "status": status,
        "return_code": return_code,
        "error_message": error_message,
        "sequence_a_path": job["sequence_a_path"],
        "sequence_b_path": job["sequence_b_path"],
        "workspace_path": str(workspace),
        "result_path": str(result_dir),
        "created_at": now_iso(),
        "artifacts": artifacts,
    }
    temporary_path = manifest_path.with_suffix(".json.tmp")
    temporary_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    temporary_path.replace(manifest_path)
    return manifest_path


def run_job(worker_name: str, job: dict, workspace: Path, lock_file: IO) -> None:
    result_dir = RESULTS_ROOT / job["id"] / workspace.name
    manifest_path = result_dir / "result-manifest.json"
    stdout_path = result_dir / "masa.stdout.log"
    stderr_path = result_dir / "masa.stderr.log"
    workspace.mkdir(parents=True, exist_ok=True)
    result_dir.mkdir(parents=True, exist_ok=True)

    status = "failed"
    return_code = None
    error_message = None
    try:
        sequence_a_path = validate_sequence_path(job["sequence_a_path"])
        sequence_b_path = validate_sequence_path(job["sequence_b_path"])
        cmd = [
            MASA_BINARY,
            "--work-dir",
            str(workspace),
            "--clear",
            str(sequence_a_path),
            str(sequence_b_path),
        ]
        with stdout_path.open("w", encoding="utf-8") as stdout_file:
            with stderr_path.open("w", encoding="utf-8") as stderr_file:
                result = subprocess.run(
                    cmd,
                    stdout=stdout_file,
                    stderr=stderr_file,
                    timeout=MASA_TIMEOUT_SECONDS,
                    check=False,
                    pass_fds=(lock_file.fileno(),),
                )
        return_code = result.returncode
        if return_code == 0:
            status = "completed"
        else:
            error_message = f"MASA terminou com código de saída {return_code}."
    except subprocess.TimeoutExpired:
        error_message = "Tempo limite excedido na execução do MASA."
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        error_message = f"Falha ao executar a comparação: {exc}"

    try:
        manifest_path = write_result_manifest(
            job, workspace, result_dir, status, return_code, error_message
        )
    except OSError as exc:
        error_message = f"{error_message}; falha ao salvar o manifesto de resultados: {exc}" if error_message else (
            f"Falha ao salvar o manifesto de resultados: {exc}"
        )
        status = "failed"

    summary = (
        f"worker={worker_name} experiment={job['experiment']} "
        f"returncode={return_code} artifacts_saved={manifest_path.exists()}"
    )
    finish_job(
        job["id"],
        status,
        workspace,
        result_dir,
        manifest_path,
        stdout_path,
        stderr_path,
        summary,
        error_message,
    )


def worker_loop(worker_name: str) -> None:
    while True:
        try:
            job_bundle = reserve_pending_job(worker_name)
        except (OSError, sqlite3.Error):
            logger.exception("Could not reserve or recover a comparison")
            time.sleep(POLL_INTERVAL_SECONDS)
            continue
        if job_bundle is None:
            with worker_state_lock:
                worker_state[worker_name] = None
            time.sleep(POLL_INTERVAL_SECONDS)
            continue

        job, workspace, lock_file = job_bundle
        with worker_state_lock:
            worker_state[worker_name] = job["id"]
        try:
            run_job(worker_name, job, workspace, lock_file)
        except Exception:
            logger.exception("Unexpected error processing comparison %s; it will be retried", job["id"])
        finally:
            lock_file.close()
            with worker_state_lock:
                worker_state[worker_name] = None


@app.on_event("startup")
def startup_event() -> None:
    SEQUENCE_ROOT.mkdir(parents=True, exist_ok=True)
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    RESULTS_ROOT.mkdir(parents=True, exist_ok=True)
    initialize_schema(DB_PATH, str(SEQUENCE_ROOT))
    for i in range(WORKER_COUNT):
        worker_name = f"worker-{i+1:02d}"
        with worker_state_lock:
            worker_state[worker_name] = None
        thread = threading.Thread(target=worker_loop, args=(worker_name,), daemon=True)
        thread.start()


@app.get(
    "/health",
    tags=["MASA-OpenMP"],
    summary="Consultar estado dos workers",
    description=(
        "Informa os workers livres e ocupados nesta instância consumidora, bem como "
        "o executável configurado. Para consultar tarefas em execução em todas as "
        "instâncias, use `/comparisons_running` na API do produtor. "
        "A resposta não verifica se o executável está disponível ou se os workers estão ativos."
    ),
    response_model=ConsumerHealth,
    response_description="Estado do serviço e dos workers locais.",
)
def health() -> dict:
    with worker_state_lock:
        busy = {name: job_id for name, job_id in worker_state.items() if job_id}
        free = [name for name, job_id in worker_state.items() if not job_id]
    return {
        "status": "ok",
        "masa_binary": MASA_BINARY,
        "worker_count": WORKER_COUNT,
        "busy_workers": busy,
        "free_workers": free,
    }
