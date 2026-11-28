import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from uuid import uuid4

DB_PATH = Path(os.getenv("STACKFORGE_DB_PATH", str(Path(__file__).resolve().parents[1] / "stackforge.db")))
_lock = RLock()

SEED_RESOURCES = {
    "workspaces": [
        ("ws_neural", "Neural-Sync-X", "syncing", "US-EAST-1", {"utilization": 92, "template": "ETL Pipeline"}),
        ("ws_ledger", "Quantum-Ledger-V4", "active", "EU-WEST-1", {"utilization": 45, "template": "Streaming"}),
        ("ws_customer", "Customer Intelligence", "review", "US-WEST-2", {"utilization": 68, "template": "ML Ops"}),
    ],
    "sources": [
        ("src_postgres", "PostgreSQL-Primary", "connected", "US-EAST-1", {"latency": "12ms", "schemas": 24, "type": "PostgreSQL"}),
        ("src_salesforce", "Salesforce-CRM", "syncing", "GLOBAL", {"records": "1.8M", "type": "Salesforce"}),
        ("src_kafka", "Kafka-Events", "streaming", "US-EAST-1", {"topics": 32, "throughput": "1.2 GB/s", "type": "Kafka"}),
    ],
    "sinks": [
        ("sink_kafka", "Apache-Kafka-Prod", "connected", "US-EAST-1", {"latency": "8ms", "throughput": "1.2 GB/s", "type": "Kafka"}),
        ("sink_minio", "MinIO-Object-Store", "syncing", "EU-WEST-1", {"replicas": "3/3", "used": "4.8 PB", "type": "MinIO"}),
        ("sink_postgres", "PostgreSQL-Cluster", "idle", "US-EAST-1", {"connections": 142, "index_hit": "99.2%", "type": "PostgreSQL"}),
        ("sink_clickhouse", "ClickHouse-OLAP", "alarm", "US-WEST-2", {"io_wait": "12.5s", "partitions": "8.4k", "type": "ClickHouse"}),
    ],
    "pipelines": [
        ("pipe_ingest", "Ingest_Main_Logstream", "running", "US-EAST-1", {"type": "Batch / ETL", "last_run": "12m ago", "visibility": "PUBLIC"}),
        ("pipe_telemetry", "Realtime_User_Telemetry", "stable", "US-EAST-1", {"type": "Streaming", "last_run": "Active", "visibility": "PRIVATE"}),
        ("pipe_feature", "ML_Feature_Store_Sync", "paused", "EU-WEST-1", {"type": "dbt / Transform", "last_run": "2h ago", "visibility": "PUBLIC"}),
    ],
    "alerts": [
        ("alert_latency", "High Latency - Neural-Sync-X", "critical", "Production-West", {"category": "Infrastructure", "detail": "P99 exceeds 450ms threshold"}),
        ("alert_source", "Source Connection Failed", "warning", "Analytics-ETL", {"category": "Pipeline", "detail": "JDBC endpoint timeout"}),
        ("alert_access", "Unusual Access Pattern", "critical", "User-Portal", {"category": "Security", "detail": "Login from unrecognized IP"}),
    ],
    "environments": [
        ("env_prod", "Production", "healthy", "US-EAST-1", {"utilization": 42, "code": "ENV-01"}),
        ("env_stage", "Staging", "scaling", "EU-CENTRAL-1", {"utilization": 89, "code": "ENV-02"}),
        ("env_qa", "QA Testing", "maintenance", "AP-SOUTHEAST-2", {"utilization": 12, "code": "ENV-03"}),
        ("env_dev", "Development", "healthy", "US-WEST-2", {"utilization": 52, "code": "ENV-04"}),
    ],
    "connectors": [
        ("mcp_postgres", "PostgreSQL Cluster-A", "connected", "US-EAST-1", {"permissions": "Read-Only / Structure Map", "auth": "JWT / RSA-256"}),
        ("mcp_drive", "Shared Workspace G-Drive", "idle", "GLOBAL", {"permissions": "Full Context Access", "auth": "OAuth 2.0"}),
        ("mcp_edge", "Edge Node SSD-04", "error", "LOCAL", {"permissions": "File System", "auth": "mTLS"}),
    ],
    "deployments": [
        ("dep_ingestion", "data-ingestion-v2", "healthy", "Production", {"version": "v2.4.1", "provider": "Coolify", "progress": 100}),
        ("dep_transform", "transform-worker", "deploying", "Staging", {"version": "v3.1.0-rc2", "provider": "Coolify", "progress": 68}),
        ("dep_catalog", "catalog-api", "paused", "Development", {"version": "v1.8.4", "provider": "Docker", "progress": 100}),
    ],
    "tools": [
        ("tool_dbt", "dbt Core", "installed", "GLOBAL", {"category": "Transformation", "version": "1.9"}),
        ("tool_airflow", "Apache Airflow", "installed", "GLOBAL", {"category": "Orchestration", "version": "2.10"}),
        ("tool_superset", "Apache Superset", "available", "GLOBAL", {"category": "Insights", "version": "4.1"}),
    ],
}


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _lock, connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS resources (
          id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, status TEXT NOT NULL,
          region TEXT NOT NULL, metadata TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_resources_kind ON resources(kind);
        CREATE TABLE IF NOT EXISTS activities (
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, agent TEXT NOT NULL,
          environment TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tasks (
          id TEXT PRIMARY KEY, prompt TEXT NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL,
          summary TEXT NOT NULL, steps TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        """)
        count = db.execute("SELECT COUNT(*) FROM resources").fetchone()[0]
        now = datetime.now(UTC).isoformat()
        for kind, resources in SEED_RESOURCES.items():
            db.executemany(
                "INSERT OR IGNORE INTO resources VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(rid, kind, name, status, region, json.dumps(metadata), now, now) for rid, name, status, region, metadata in resources],
            )
        if count == 0:
            db.executemany(
                "INSERT INTO activities(title, agent, environment, status, created_at) VALUES (?, ?, ?, ?, ?)",
                [
                    ("Customer 360 pipeline completed", "Pipeline agent", "Production", "success", now),
                    ("dbt Core deployed to Analytics", "Deployment agent", "Staging", "success", now),
                    ("Schema changes synced to repository", "Repository agent", "Main", "running", now),
                    ("Freshness threshold approaching", "Quality agent", "Review", "review", now),
                ],
            )
            db.executemany("INSERT INTO settings VALUES (?, ?)", [("mode", '"ai-native"'), ("retention_active", "true"), ("auto_export", "true")])


def row_to_resource(row: sqlite3.Row) -> dict:
    item = dict(row)
    item["metadata"] = json.loads(item["metadata"])
    return item


def list_resources(kind: str) -> list[dict]:
    with connect() as db:
        return [row_to_resource(row) for row in db.execute("SELECT * FROM resources WHERE kind=? ORDER BY created_at", (kind,))]


def get_resource(kind: str, resource_id: str) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM resources WHERE kind=? AND id=?", (kind, resource_id)).fetchone()
        return row_to_resource(row) if row else None


def create_resource(kind: str, name: str, region: str, status: str, metadata: dict) -> dict:
    now = datetime.now(UTC).isoformat()
    resource_id = f"{kind[:3]}_{uuid4().hex[:10]}"
    with _lock, connect() as db:
        db.execute("INSERT INTO resources VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (resource_id, kind, name, status, region, json.dumps(metadata), now, now))
    add_activity(f"{name} created", f"{kind.title()} agent", region, "success")
    return get_resource(kind, resource_id)  # type: ignore[return-value]


def update_resource(kind: str, resource_id: str, updates: dict) -> dict | None:
    current = get_resource(kind, resource_id)
    if not current:
        return None
    values = {**current, **{key: value for key, value in updates.items() if value is not None}}
    now = datetime.now(UTC).isoformat()
    with _lock, connect() as db:
        db.execute("UPDATE resources SET name=?, status=?, region=?, metadata=?, updated_at=? WHERE kind=? AND id=?", (values["name"], values["status"], values["region"], json.dumps(values["metadata"]), now, kind, resource_id))
    return get_resource(kind, resource_id)


def delete_resource(kind: str, resource_id: str) -> bool:
    with _lock, connect() as db:
        cursor = db.execute("DELETE FROM resources WHERE kind=? AND id=?", (kind, resource_id))
        return cursor.rowcount > 0


def add_activity(title: str, agent: str, environment: str, status: str) -> None:
    with _lock, connect() as db:
        db.execute("INSERT INTO activities(title, agent, environment, status, created_at) VALUES (?, ?, ?, ?, ?)", (title, agent, environment, status, datetime.now(UTC).isoformat()))


def list_activities(limit: int = 20) -> list[dict]:
    with connect() as db:
        return [dict(row) for row in db.execute("SELECT * FROM activities ORDER BY id DESC LIMIT ?", (limit,))]


def get_settings() -> dict:
    with connect() as db:
        return {row["key"]: json.loads(row["value"]) for row in db.execute("SELECT * FROM settings")}


def save_settings(updates: dict) -> dict:
    with _lock, connect() as db:
        for key, value in updates.items():
            db.execute("INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, json.dumps(value)))
    return get_settings()


def create_task(task_id: str, prompt: str, mode: str, status: str, summary: str, steps: list[str]) -> None:
    now = datetime.now(UTC).isoformat()
    with _lock, connect() as db:
        db.execute("INSERT INTO tasks VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (task_id, prompt, mode, status, summary, json.dumps(steps), now, now))


def update_task(task_id: str, status: str) -> dict | None:
    with _lock, connect() as db:
        db.execute("UPDATE tasks SET status=?, updated_at=? WHERE id=?", (status, datetime.now(UTC).isoformat(), task_id))
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        item["steps"] = json.loads(item["steps"])
        return item
