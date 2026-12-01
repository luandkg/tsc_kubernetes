from __future__ import annotations

import os
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Path as PathParam, Query
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, Field

from db import db_connection, initialize_schema

DB_PATH = os.environ.get("DB_PATH", "/data/masa_jobs.db")
SEQUENCE_ROOT = Path(os.environ.get("SEQUENCE_ROOT", "/data/sequences"))
DEFAULT_EXPERIMENT = os.environ.get("DEFAULT_EXPERIMENT", "exp1-kse")
MAX_SEQUENCE_LENGTH = int(os.environ.get("MAX_SEQUENCE_LENGTH", "1200000"))
PAGE_SIZE = 50

COMPARISON_FIELDS = """
    id, status, experiment, sequence_a_path, sequence_b_path,
    workspace_path, result_path, result_manifest_path, stdout_path, stderr_path,
    result_summary, error_message, created_at, started_at, finished_at, updated_at
"""

API_TAG = "MASA-OpenMP"
app = FastAPI(
    title="MASA-OpenMP",
    version="1.0.0",
    description=(
        "API para submeter e acompanhar comparações de sequências executadas "
        "pelo MASA-OpenMP. Os arquivos de entrada e saída são armazenados no "
        "volume compartilhado; os caminhos retornados não são URLs de download."
    ),
    openapi_tags=[{"name": API_TAG, "description": "Submissão e acompanhamento de comparações."}],
)


class ComparisonRequest(BaseModel):
    sequence_a: str = Field(
        min_length=10,
        description=(
            "Primeira sequência como texto ou FASTA. Linhas de cabeçalho iniciadas por > "
            "são ignoradas; os caracteres alfabéticos restantes são convertidos em maiúsculas. "
            f"O texto enviado deve ter pelo menos 10 caracteres e a sequência normalizada "
            f"não pode exceder {MAX_SEQUENCE_LENGTH} caracteres."
        ),
        examples=["ACTGACTGACTGACTG"],
    )
    sequence_b: str = Field(
        min_length=10,
        description=(
            "Segunda sequência como texto ou FASTA; aplicam-se as mesmas regras de "
            "normalização e limites da primeira sequência."
        ),
        examples=["ACTGACTAACTGACTG"],
    )
    experiment: Literal["exp1-kse", "exp2-keda"] = Field(
        default=DEFAULT_EXPERIMENT,
        description="Rótulo associado à comparação; por si só, não ativa KSE ou KEDA.",
    )


class ComparisonPublished(BaseModel):
    id: str = Field(description="Identificador da comparação.")
    status: Literal["pending"] = Field(description="Estado inicial após a submissão.")
    sequence_a_path: str = Field(description="Caminho do arquivo FASTA da primeira sequência no volume compartilhado.")
    sequence_b_path: str = Field(description="Caminho do arquivo FASTA da segunda sequência no volume compartilhado.")


class Comparison(BaseModel):
    id: str = Field(description="Identificador único da comparação.")
    status: Literal["pending", "running", "completed", "failed"] = Field(
        description="Estado da tarefa: pendente, em execução, concluída com sucesso ou falha."
    )
    experiment: str = Field(description="Rótulo de experimento informado na submissão.")
    sequence_a_path: str = Field(description="Caminho do FASTA da primeira sequência no volume compartilhado.")
    sequence_b_path: str = Field(description="Caminho do FASTA da segunda sequência no volume compartilhado.")
    workspace_path: str | None = Field(description="Diretório de trabalho do MASA, definido ao iniciar a tarefa.")
    result_path: str | None = Field(description="Diretório dos arquivos de resultado e logs.")
    result_manifest_path: str | None = Field(description="Caminho do manifesto JSON dos artefatos produzidos.")
    stdout_path: str | None = Field(description="Caminho do log de saída padrão do MASA.")
    stderr_path: str | None = Field(description="Caminho do log de erros do MASA.")
    result_summary: str | None = Field(description="Resumo da execução registrado pelo consumer.")
    error_message: str | None = Field(description="Motivo da falha, quando disponível.")
    created_at: str = Field(description="Data e hora de submissão em ISO 8601.")
    started_at: str | None = Field(description="Data e hora de início em ISO 8601, quando disponível.")
    finished_at: str | None = Field(description="Data e hora de término em ISO 8601, quando disponível.")
    updated_at: str = Field(description="Data e hora da última atualização em ISO 8601.")


class ComparisonPage(BaseModel):
    page: int = Field(description="Número da página solicitada, começando em 1.")
    page_size: int = Field(description="Tamanho máximo da página: 50 comparações.")
    total_comparisons: int = Field(description="Número total de comparações em todos os estados.")
    total_pages: int = Field(description="Número de páginas disponíveis; zero quando não há comparações.")
    items: list[Comparison] = Field(description="Comparações da página, da mais recente para a mais antiga.")


class PendingComparisons(BaseModel):
    total_pending: int = Field(description="Número total de comparações pendentes, incluindo as não exibidas.")
    items: list[Comparison] = Field(description="Até 50 comparações pendentes, começando pelas mais antigas.")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sanitize_sequence(sequence: str) -> str:
    sequence_lines = (line for line in sequence.splitlines() if not line.lstrip().startswith(">"))
    cleaned = "".join(ch for line in sequence_lines for ch in line.upper() if ch.isalpha())
    if not cleaned:
        raise HTTPException(status_code=400, detail="A sequência não pode ser vazia.")
    if len(cleaned) > MAX_SEQUENCE_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"Sequência excede o limite de {MAX_SEQUENCE_LENGTH} bases.",
        )
    return cleaned


@app.on_event("startup")
def startup_event() -> None:
    SEQUENCE_ROOT.mkdir(parents=True, exist_ok=True)
    initialize_schema(DB_PATH, str(SEQUENCE_ROOT))


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home() -> str:
    return """
<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <title>MASA Producer</title>
  <style>
    body { font-family: Arial, sans-serif; margin: 2rem auto; max-width: 1000px; }
    textarea { width: 100%; min-height: 120px; }
    button { margin-top: 1rem; padding: 0.6rem 1rem; }
    table { width: 100%; border-collapse: collapse; margin-top: 1.5rem; }
    th, td { border: 1px solid #ddd; padding: 0.5rem; text-align: left; }
    th { background: #f5f5f5; }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }
  </style>
</head>
<body>
  <h1>Portal de Comparação MASA-OpenMP</h1>
  <div class="row">
    <div>
      <label for="seqA">Sequência A (DNA)</label>
      <textarea id="seqA" placeholder="ACTG..."></textarea>
    </div>
    <div>
      <label for="seqB">Sequência B (DNA)</label>
      <textarea id="seqB" placeholder="ACTG..."></textarea>
    </div>
  </div>
  <label for="experiment">Experimento</label>
  <select id="experiment">
    <option value="exp1-kse">exp1-kse</option>
    <option value="exp2-keda">exp2-keda</option>
  </select>
  <br />
  <button onclick="submitJob()">Enviar comparação</button>
  <h2>Comparações</h2>
  <button onclick="loadJobs()">Atualizar lista</button>
  <button id="previousPage" onclick="changePage(-1)">Página anterior</button>
  <span id="pageInfo"></span>
  <button id="nextPage" onclick="changePage(1)">Próxima página</button>
  <table>
    <thead><tr><th>ID</th><th>Status</th><th>Experimento</th><th>Criado em</th><th>Resumo</th></tr></thead>
    <tbody id="jobs"></tbody>
  </table>
  <script>
    let currentPage = 1;
    let totalPages = 0;

    async function submitJob() {
      const payload = {
        sequence_a: document.getElementById('seqA').value,
        sequence_b: document.getElementById('seqB').value,
        experiment: document.getElementById('experiment').value
      };
      const res = await fetch('/comparison_publish', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (!res.ok) {
        alert(data.detail || 'Erro ao criar comparação');
        return;
      }
      alert('Comparação criada: ' + data.id);
      currentPage = 1;
      loadJobs();
    }

    function changePage(delta) {
      currentPage += delta;
      loadJobs();
    }

    async function loadJobs() {
      const res = await fetch(`/comparisons_list?page=${currentPage}`);
      if (!res.ok) {
        alert('Erro ao carregar comparações');
        return;
      }
      const data = await res.json();
      totalPages = data.total_pages;
      document.getElementById('pageInfo').textContent =
        `Página ${currentPage} de ${totalPages} (${data.total_comparisons} comparações)`;
      document.getElementById('previousPage').disabled = currentPage <= 1;
      document.getElementById('nextPage').disabled = currentPage >= totalPages;
      const tbody = document.getElementById('jobs');
      tbody.innerHTML = '';
      data.items.forEach(job => {
        const tr = document.createElement('tr');
        [job.id, job.status, job.experiment, job.created_at, job.result_summary || ''].forEach(value => {
          const td = document.createElement('td');
          td.textContent = value;
          tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });
    }
    loadJobs();
  </script>
</body>
</html>
"""


@app.get(
    "/health", tags=[API_TAG], summary="Consultar disponibilidade do produtor",
    description="Confirma que o processo HTTP do produtor está respondendo. Não verifica o estado dos workers.",
    response_description="Estado do serviço produtor.",
)
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post(
    "/comparison_publish",
    tags=[API_TAG],
    summary="Submeter comparação de sequências",
    description=(
        "Salva as duas sequências em arquivos FASTA e registra a tarefa como `pending`. "
        "A execução é assíncrona: a resposta não indica que o MASA terminou. "
        "Use o identificador retornado para consultar `GET /comparisons/{comparison_id}`. "
        "Os caminhos informados são internos ao volume compartilhado."
    ),
    response_model=ComparisonPublished,
    response_description="Identificador, estado inicial e caminhos dos arquivos de entrada.",
    responses={
        400: {"description": "Sequência vazia após normalização ou acima do limite configurado."},
        422: {"description": "Corpo inválido, sequência com menos de 10 caracteres ou experimento inválido."},
        500: {"description": "Falha ao salvar os arquivos de entrada ou registrar a tarefa."},
    },
)
def create_comparison(payload: ComparisonRequest) -> dict[str, str]:
    sequence_a = sanitize_sequence(payload.sequence_a)
    sequence_b = sanitize_sequence(payload.sequence_b)
    comparison_id = str(uuid.uuid4())
    ts = now_iso()
    sequence_dir = SEQUENCE_ROOT / comparison_id
    staging_dir = SEQUENCE_ROOT / f".{comparison_id}.tmp"
    sequence_a_path = sequence_dir / "sequence_a.fasta"
    sequence_b_path = sequence_dir / "sequence_b.fasta"

    try:
        staging_dir.mkdir()
        for path, label, sequence in (
            (staging_dir / sequence_a_path.name, "sequence_a", sequence_a),
            (staging_dir / sequence_b_path.name, "sequence_b", sequence_b),
        ):
            with path.open("w", encoding="utf-8") as file:
                file.write(f">{comparison_id}_{label}\n")
                for offset in range(0, len(sequence), 80):
                    file.write(sequence[offset : offset + 80] + "\n")
        staging_dir.rename(sequence_dir)
    except OSError as exc:
        if staging_dir.exists():
            shutil.rmtree(staging_dir)
        raise HTTPException(status_code=500, detail=f"Não foi possível salvar as sequências: {exc}") from exc

    try:
        with db_connection(DB_PATH) as conn:
            conn.execute(
                """
                INSERT INTO comparisons (
                    id, status, sequence_a_path, sequence_b_path, experiment, created_at, updated_at
                ) VALUES (?, 'pending', ?, ?, ?, ?, ?)
                """,
                (
                    comparison_id,
                    str(sequence_a_path),
                    str(sequence_b_path),
                    payload.experiment,
                    ts,
                    ts,
                ),
            )
            conn.commit()
    except sqlite3.Error as exc:
        shutil.rmtree(sequence_dir)
        raise HTTPException(status_code=500, detail=f"Não foi possível registrar a comparação: {exc}") from exc

    return {
        "id": comparison_id,
        "status": "pending",
        "sequence_a_path": str(sequence_a_path),
        "sequence_b_path": str(sequence_b_path),
    }


@app.get(
    "/metrics",
    tags=[API_TAG],
    summary="Consultar métricas da fila para Prometheus",
    description=(
        "Expõe o número de comparações pendentes ou em execução no banco compartilhado. "
        "O valor inclui todos os rótulos de experimento e pode ser usado pelo KEDA; "
        "não verifica nem ativa um escalonador."
    ),
    response_class=PlainTextResponse,
)
def metrics() -> PlainTextResponse:
    with db_connection(DB_PATH) as conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM comparisons WHERE status IN ('pending', 'running')"
        ).fetchone()[0]
    return PlainTextResponse(
        "# HELP masa_comparisons_outstanding Comparisons pending or running.\n"
        "# TYPE masa_comparisons_outstanding gauge\n"
        f"masa_comparisons_outstanding {total}\n",
        media_type="text/plain; version=0.0.4",
    )


@app.get(
    "/comparisons_list",
    tags=[API_TAG],
    summary="Listar comparações por página",
    description=(
        "Retorna comparações de todos os estados, ordenadas por data de criação "
        "decrescente e identificador como desempate. Cada página contém no máximo 50 itens. "
        "Uma página além da última retorna uma lista vazia; se não houver tarefas, "
        "`total_pages` será zero."
    ),
    response_model=ComparisonPage,
    response_description="Página solicitada, totais e comparações.",
)
def comparisons_list(
    page: int = Query(
        ..., ge=1, le=184467440737095516,
        description="Número obrigatório da página, começando em 1.",
        examples=[1],
    ),
) -> dict:
    with db_connection(DB_PATH) as conn:
        conn.execute("BEGIN")
        total = conn.execute("SELECT COUNT(*) FROM comparisons").fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT {COMPARISON_FIELDS}
            FROM comparisons
            ORDER BY created_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            (PAGE_SIZE, (page - 1) * PAGE_SIZE),
        ).fetchall()
    return {
        "page": page,
        "page_size": PAGE_SIZE,
        "total_comparisons": total,
        "total_pages": (total + PAGE_SIZE - 1) // PAGE_SIZE,
        "items": [dict(row) for row in rows],
    }


@app.get(
    "/comparisons_pending",
    tags=[API_TAG],
    summary="Listar comparações pendentes",
    description=(
        "Retorna até 50 tarefas em estado `pending`, da mais antiga para a mais recente. "
        "`total_pending` informa o total na fila, mesmo quando superior a 50."
    ),
    response_model=PendingComparisons,
    response_description="Total de pendências e até 50 itens da fila.",
)
def comparisons_pending() -> dict:
    with db_connection(DB_PATH) as conn:
        conn.execute("BEGIN")
        total = conn.execute(
            "SELECT COUNT(*) FROM comparisons WHERE status = 'pending'"
        ).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT {COMPARISON_FIELDS}
            FROM comparisons
            WHERE status = 'pending'
            ORDER BY created_at ASC, id ASC
            LIMIT ?
            """,
            (PAGE_SIZE,),
        ).fetchall()
    return {"total_pending": total, "items": [dict(row) for row in rows]}


@app.get(
    "/comparisons_running",
    tags=[API_TAG],
    summary="Listar comparações em execução",
    description=(
        "Retorna todas as tarefas registradas como `running` no banco compartilhado, "
        "independentemente do worker ou da instância consumidora. "
        "A lista é vazia quando não houver tarefas nesse estado."
    ),
    response_model=list[Comparison],
    response_description="Lista completa das tarefas em execução.",
)
def comparisons_running() -> list[dict]:
    with db_connection(DB_PATH) as conn:
        rows = conn.execute(
            f"""
            SELECT {COMPARISON_FIELDS}
            FROM comparisons
            WHERE status = 'running'
            ORDER BY started_at ASC, id ASC
            """
        ).fetchall()
    return [dict(row) for row in rows]


@app.get(
    "/comparisons_ready",
    tags=[API_TAG],
    summary="Consultar a última comparação concluída",
    description=(
        "Retorna a comparação em estado `completed` com data de término mais recente, "
        "incluindo os caminhos dos resultados. Tarefas com falha são excluídas. "
        "Retorna JSON `null` quando não houver comparação concluída com sucesso."
    ),
    response_model=Comparison | None,
    response_description="Última comparação concluída com sucesso ou null.",
)
def comparisons_ready() -> dict | None:
    with db_connection(DB_PATH) as conn:
        row = conn.execute(
            f"""
            SELECT {COMPARISON_FIELDS}
            FROM comparisons
            WHERE status = 'completed' AND finished_at IS NOT NULL
            ORDER BY finished_at DESC, id DESC
            LIMIT 1
            """
        ).fetchone()
    return dict(row) if row is not None else None


@app.get(
    "/comparisons/{comparison_id}",
    tags=[API_TAG],
    summary="Consultar uma comparação pelo identificador",
    description=(
        "Retorna o estado, datas, caminhos de entrada e resultados de uma tarefa específica. "
        "Pode ser usado para acompanhar comparações pendentes, em execução, concluídas ou com falha."
    ),
    response_model=Comparison,
    response_description="Detalhes da comparação solicitada.",
    responses={404: {"description": "Nenhuma comparação encontrada para o identificador informado."}},
)
def get_comparison(
    comparison_id: str = PathParam(..., description="Identificador retornado na submissão da comparação."),
) -> dict:
    with db_connection(DB_PATH) as conn:
        row = conn.execute(
            """
            SELECT id, status, experiment, sequence_a_path, sequence_b_path,
                   workspace_path, result_path, result_manifest_path, stdout_path, stderr_path,
                   result_summary, error_message, created_at, started_at, finished_at, updated_at
            FROM comparisons
            WHERE id = ?
            """,
            (comparison_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Comparação {escape(comparison_id)} não encontrada.")
    return dict(row)
