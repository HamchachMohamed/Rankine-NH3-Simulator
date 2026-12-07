"""SQLite database layer for saving projects, flowsheets, and scenario comparisons."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from flowsheet.presets import ALL_PRESETS
from flowsheet.schema import FlowsheetDocument

DEFAULT_DB_PATH = os.environ.get(
    "RANKINE_DB_PATH",
    str(Path(__file__).resolve().parent.parent / "data" / "rankine.db"),
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    path = db_path or DEFAULT_DB_PATH
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | None = None) -> None:
    """Create tables if missing and seed default Rankine cycle projects."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                flowsheet_json TEXT NOT NULL,
                last_result_json TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scenarios (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                name TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                flowsheet_json TEXT NOT NULL,
                result_json TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
            """
        )
        count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        if count == 0:
            now = _utc_now()
            for preset_fn in ALL_PRESETS:
                doc = preset_fn()
                pid = doc.project_id or str(uuid.uuid4())
                conn.execute(
                    """
                    INSERT INTO projects (id, name, description, flowsheet_json, last_result_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, NULL, ?, ?)
                    """,
                    (pid, doc.name, doc.description, doc.model_dump_json(), now, now),
                )
        conn.commit()


def list_projects(db_path: str | None = None) -> list[dict[str, Any]]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT id, name, description, created_at, updated_at FROM projects ORDER BY updated_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_project(project_id: str, db_path: str | None = None) -> dict[str, Any] | None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"],
            "flowsheet": json.loads(row["flowsheet_json"]),
            "last_result": json.loads(row["last_result_json"]) if row["last_result_json"] else None,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }


def save_project(
    name: str,
    description: str,
    flowsheet: FlowsheetDocument,
    project_id: str | None = None,
    last_result: dict[str, Any] | None = None,
    db_path: str | None = None,
) -> dict[str, Any]:
    init_db(db_path)
    pid = project_id or flowsheet.project_id or str(uuid.uuid4())
    doc_copy = flowsheet.model_copy(update={"project_id": pid, "name": name, "description": description})
    now = _utc_now()
    with get_connection(db_path) as conn:
        existing = conn.execute("SELECT id, created_at FROM projects WHERE id = ?", (pid,)).fetchone()
        res_json = json.dumps(last_result) if last_result is not None else None
        if existing:
            conn.execute(
                """
                UPDATE projects
                SET name = ?, description = ?, flowsheet_json = ?,
                    last_result_json = COALESCE(?, last_result_json),
                    updated_at = ?
                WHERE id = ?
                """,
                (name, description, doc_copy.model_dump_json(), res_json, now, pid),
            )
        else:
            conn.execute(
                """
                INSERT INTO projects (id, name, description, flowsheet_json, last_result_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (pid, name, description, doc_copy.model_dump_json(), res_json, now, now),
            )
        conn.commit()
    return get_project(pid, db_path)  # type: ignore[return-value]


def delete_project(project_id: str, db_path: str | None = None) -> bool:
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.execute("DELETE FROM scenarios WHERE project_id = ?", (project_id,))
        conn.commit()
        return cur.rowcount > 0


def list_scenarios(project_id: str, db_path: str | None = None) -> list[dict[str, Any]]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM scenarios WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "project_id": r["project_id"],
                "name": r["name"],
                "notes": r["notes"],
                "flowsheet": json.loads(r["flowsheet_json"]),
                "result": json.loads(r["result_json"]) if r["result_json"] else None,
                "created_at": r["created_at"],
            }
            for r in rows
        ]


def save_scenario(
    project_id: str,
    name: str,
    notes: str,
    flowsheet: FlowsheetDocument,
    result: dict[str, Any] | None,
    db_path: str | None = None,
) -> dict[str, Any]:
    init_db(db_path)
    sid = str(uuid.uuid4())
    now = _utc_now()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO scenarios (id, project_id, name, notes, flowsheet_json, result_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sid,
                project_id,
                name,
                notes,
                flowsheet.model_dump_json(),
                json.dumps(result) if result is not None else None,
                now,
            ),
        )
        conn.commit()
    return {
        "id": sid,
        "project_id": project_id,
        "name": name,
        "notes": notes,
        "flowsheet": flowsheet.model_dump(),
        "result": result,
        "created_at": now,
    }


def delete_scenario(scenario_id: str, db_path: str | None = None) -> bool:
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM scenarios WHERE id = ?", (scenario_id,))
        conn.commit()
        return cur.rowcount > 0
