from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


class Database:
    def __init__(self, path: Path):
        self.path = path
        self._init_schema()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS patients (
                    patient_id TEXT PRIMARY KEY,
                    mrn TEXT UNIQUE,
                    first_name TEXT,
                    last_name TEXT,
                    gender TEXT,
                    birth_date TEXT,
                    phone TEXT,
                    address TEXT,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS encounters (
                    encounter_id TEXT PRIMARY KEY,
                    patient_id TEXT NOT NULL,
                    admit_type TEXT,
                    location TEXT,
                    attending_provider TEXT,
                    status TEXT,
                    admitted_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(patient_id) REFERENCES patients(patient_id)
                );

                CREATE TABLE IF NOT EXISTS lab_results (
                    lab_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    patient_id TEXT NOT NULL,
                    encounter_id TEXT,
                    loinc_code TEXT,
                    test_name TEXT,
                    result_value TEXT,
                    units TEXT,
                    abnormal_flag TEXT,
                    resulted_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(patient_id) REFERENCES patients(patient_id)
                );

                CREATE TABLE IF NOT EXISTS messages (
                    message_id TEXT PRIMARY KEY,
                    source TEXT,
                    message_type TEXT,
                    status TEXT,
                    patient_id TEXT,
                    validation_score INTEGER,
                    errors TEXT,
                    raw_payload TEXT,
                    received_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS quarantine_messages (
                    quarantine_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    correlation_id TEXT,
                    source TEXT,
                    message_type TEXT,
                    reason TEXT,
                    raw_payload TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS pipeline_runs (
                    run_id TEXT PRIMARY KEY,
                    source TEXT,
                    status TEXT,
                    records_loaded INTEGER,
                    records_rejected INTEGER,
                    started_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    finished_at TEXT
                );
                """
            )

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        with self.connect() as conn:
            conn.execute(sql, params)

    def execute_count(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        with self.connect() as conn:
            cursor = conn.execute(sql, params)
            return cursor.rowcount

    def query(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def scalar(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        with self.connect() as conn:
            return conn.execute(sql, params).fetchone()[0]
