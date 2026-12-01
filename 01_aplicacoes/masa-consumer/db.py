from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def db_connection(db_path: str):
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=DELETE")
    conn.execute("PRAGMA busy_timeout=10000")
    try:
        yield conn
    finally:
        conn.close()


def _create_comparisons_table(conn: sqlite3.Connection, table_name: str = "comparisons") -> None:
    conn.execute(
        f"""
        CREATE TABLE {table_name} (
            id TEXT PRIMARY KEY,
            status TEXT NOT NULL CHECK (status IN ('pending', 'running', 'completed', 'failed')),
            sequence_a_path TEXT NOT NULL,
            sequence_b_path TEXT NOT NULL,
            experiment TEXT NOT NULL DEFAULT 'exp1-kse',
            workspace_path TEXT,
            result_path TEXT,
            result_manifest_path TEXT,
            stdout_path TEXT,
            stderr_path TEXT,
            result_summary TEXT,
            error_message TEXT,
            created_at TEXT NOT NULL,
            started_at TEXT,
            finished_at TEXT,
            updated_at TEXT NOT NULL
        )
        """
    )


def _legacy_sequence_file(sequence_root: Path, comparison_id: str, suffix: str, sequence: str) -> Path:
    try:
        directory_name = str(uuid.UUID(comparison_id))
    except ValueError:
        directory_name = str(uuid.uuid5(uuid.NAMESPACE_URL, comparison_id))

    directory = sequence_root / directory_name
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{suffix}.fasta"
    temporary_path = path.with_suffix(".fasta.tmp")
    with temporary_path.open("w", encoding="utf-8") as file:
        file.write(f">{comparison_id}_{suffix.upper()}\n")
        for offset in range(0, len(sequence), 80):
            file.write(sequence[offset : offset + 80] + "\n")
    temporary_path.replace(path)
    return path


def initialize_schema(db_path: str, sequence_root: str) -> None:
    sequences_dir = Path(sequence_root)
    with db_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing_table = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'comparisons'"
        ).fetchone()

        if existing_table is None:
            _create_comparisons_table(conn)
        else:
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(comparisons)")}
            if {"sequence_a_path", "sequence_b_path"}.issubset(columns):
                for column in ("result_path", "result_manifest_path"):
                    if column not in columns:
                        conn.execute(f"ALTER TABLE comparisons ADD COLUMN {column} TEXT")
            elif {"sequence_a", "sequence_b"}.issubset(columns):
                conn.execute("DROP TABLE IF EXISTS comparisons_migrated")
                _create_comparisons_table(conn, "comparisons_migrated")
                rows = conn.execute("SELECT * FROM comparisons")
                for row in rows:
                    old = dict(row)
                    job_id = old["id"]
                    sequence_a_path = _legacy_sequence_file(
                        sequences_dir, job_id, "sequence_a", old["sequence_a"] or ""
                    )
                    sequence_b_path = _legacy_sequence_file(
                        sequences_dir, job_id, "sequence_b", old["sequence_b"] or ""
                    )
                    conn.execute(
                        """
                        INSERT INTO comparisons_migrated (
                            id, status, sequence_a_path, sequence_b_path, experiment,
                            workspace_path, stdout_path, stderr_path, result_summary,
                            error_message, created_at, started_at, finished_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            job_id,
                            old["status"],
                            str(sequence_a_path),
                            str(sequence_b_path),
                            old.get("experiment", "exp1-kse"),
                            old.get("workspace_path"),
                            old.get("stdout_path"),
                            old.get("stderr_path"),
                            old.get("result_summary"),
                            old.get("error_message"),
                            old["created_at"],
                            old.get("started_at"),
                            old.get("finished_at"),
                            old["updated_at"],
                        ),
                    )
                conn.execute("DROP TABLE comparisons")
                conn.execute("ALTER TABLE comparisons_migrated RENAME TO comparisons")
            else:
                raise RuntimeError(f"Unrecognized comparisons table schema: {sorted(columns)}")

        conn.execute("CREATE INDEX IF NOT EXISTS idx_comparisons_status ON comparisons(status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_comparisons_created_at ON comparisons(created_at)")
        conn.commit()
