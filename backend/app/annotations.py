"""Annotations (regions drawn on a slide), stored in a SQLite database."""
import json
import sqlite3
from datetime import datetime, timezone

from pydantic import BaseModel

from . import config


class AnnotationIn(BaseModel):
    label: str
    geometry: dict      # GeoJSON polygon in level-0 pixel coordinates
    area_mm2: float


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS annotations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slide_id TEXT NOT NULL,
                label TEXT NOT NULL,
                geometry TEXT NOT NULL,
                area_mm2 REAL NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_slide ON annotations (slide_id)")


def _row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "slide_id": row["slide_id"],
        "label": row["label"],
        "geometry": json.loads(row["geometry"]),
        "area_mm2": row["area_mm2"],
        "created_at": row["created_at"],
    }


def list_for_slide(slide_id: str) -> list:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM annotations WHERE slide_id = ? ORDER BY id", (slide_id,)
        ).fetchall()
    finally:
        conn.close()
    return [_row_to_dict(r) for r in rows]


def create(slide_id: str, annotation: AnnotationIn) -> dict:
    conn = _connect()
    try:
        cursor = conn.execute(
            "INSERT INTO annotations (slide_id, label, geometry, area_mm2, created_at) VALUES (?, ?, ?, ?, ?)",
            (
                slide_id,
                annotation.label,
                json.dumps(annotation.geometry),
                annotation.area_mm2,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM annotations WHERE id = ?", (cursor.lastrowid,)).fetchone()
    finally:
        conn.close()
    return _row_to_dict(row)


def delete(annotation_id: int) -> bool:
    conn = _connect()
    try:
        cursor = conn.execute("DELETE FROM annotations WHERE id = ?", (annotation_id,))
        conn.commit()
    finally:
        conn.close()
    return cursor.rowcount > 0
