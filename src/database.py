"""SQLite Event Store — Stage 5 of the ORBITSHIELD pipeline.

Persists simulation runs, timestamped telemetry, anomaly alerts, fault
injections, command gateway outcomes, and mission lifecycle events.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import json
import sqlite3
import pandas as pd

from .models import AlertRecord, CommandOutcome, TelemetryRecord


class EventStore:
    """Local SQLite persistence layer for ORBITSHIELD."""

    def __init__(self, db_path: str = "orbitshield_events.db"):
        self.db_path = db_path
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    started_at_utc TEXT NOT NULL,
                    seed INTEGER NOT NULL,
                    notes TEXT
                );

                CREATE TABLE IF NOT EXISTS telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    tick INTEGER NOT NULL,
                    timestamp_utc TEXT NOT NULL,
                    mission_elapsed_sec REAL NOT NULL,
                    orbit_number INTEGER NOT NULL,
                    orbit_phase_deg REAL NOT NULL,
                    sunlight INTEGER NOT NULL,
                    in_contact_window INTEGER NOT NULL,
                    battery_soc_pct REAL NOT NULL,
                    battery_voltage_v REAL NOT NULL,
                    temperature_c REAL NOT NULL,
                    solar_power_w REAL NOT NULL,
                    load_power_w REAL NOT NULL,
                    net_power_w REAL NOT NULL,
                    comm_status TEXT NOT NULL,
                    heartbeat_ok INTEGER NOT NULL,
                    mission_mode TEXT NOT NULL,
                    active_faults TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    timestamp_utc TEXT NOT NULL,
                    tick INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    subsystem TEXT NOT NULL,
                    title TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    metadata_json TEXT
                );
            """)

    def create_run(self, run_id: str, seed: int, notes: str = "Educational CubeSat digital twin run") -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO runs (run_id, started_at_utc, seed, notes) VALUES (?, ?, ?, ?)",
                (run_id, now, seed, notes),
            )

    def log_telemetry(self, rec: TelemetryRecord) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO telemetry (
                    run_id, tick, timestamp_utc, mission_elapsed_sec, orbit_number,
                    orbit_phase_deg, sunlight, in_contact_window, battery_soc_pct,
                    battery_voltage_v, temperature_c, solar_power_w, load_power_w,
                    net_power_w, comm_status, heartbeat_ok, mission_mode, active_faults
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec.run_id, rec.tick, rec.timestamp_utc, rec.mission_elapsed_sec,
                    rec.orbit_number, rec.orbit_phase_deg, int(rec.sunlight),
                    int(rec.in_contact_window), rec.battery_soc_pct, rec.battery_voltage_v,
                    rec.temperature_c, rec.solar_power_w, rec.load_power_w, rec.net_power_w,
                    rec.comm_status, int(rec.heartbeat_ok), rec.mission_mode,
                    ",".join(rec.active_faults),
                ),
            )

    def log_event(
        self,
        run_id: str,
        timestamp_utc: str,
        tick: int,
        event_type: str,
        severity: str,
        subsystem: str,
        title: str,
        detail: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO events (
                    run_id, timestamp_utc, tick, event_type, severity,
                    subsystem, title, detail, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id, timestamp_utc, tick, event_type, severity,
                    subsystem, title, detail, json.dumps(metadata or {}),
                ),
            )

    def log_alert(self, alert: AlertRecord) -> None:
        ev_type = "ALERT_CLEARED" if alert.status == "CLEARED" else "ALERT"
        detail = (
            f"{alert.what_changed} {alert.explanation} {alert.clear_condition}"
            if alert.status == "ACTIVE"
            else f"Alert {alert.alert_id} ({alert.rule_id}) cleared at tick {alert.cleared_tick}."
        )
        self.log_event(
            run_id=alert.run_id,
            timestamp_utc=alert.timestamp_utc,
            tick=alert.cleared_tick if alert.status == "CLEARED" and alert.cleared_tick is not None else alert.tick,
            event_type=ev_type,
            severity=alert.severity if alert.status == "ACTIVE" else "INFO",
            subsystem=alert.subsystem,
            title=f"[{alert.rule_id}] {alert.title} ({alert.status})",
            detail=detail,
            metadata={"alert_id": alert.alert_id, "rule_id": alert.rule_id, "persistence": alert.persistence_ticks},
        )

    def log_command(self, outcome: CommandOutcome, tick: int) -> None:
        status_label = "ACCEPTED" if outcome.accepted else "REJECTED"
        self.log_event(
            run_id=outcome.run_id,
            timestamp_utc=outcome.timestamp_utc,
            tick=tick,
            event_type="COMMAND",
            severity="INFO" if outcome.accepted else "WARNING",
            subsystem="Command Gateway",
            title=f"{outcome.command_type} [{status_label} — {outcome.case_label}]",
            detail=f"Role={outcome.operator_role}, Seq=#{outcome.sequence_num}, ID={outcome.command_id}. {outcome.reason}",
            metadata={
                "command_id": outcome.command_id,
                "accepted": outcome.accepted,
                "failed_gate": outcome.failed_gate,
                "case_label": outcome.case_label,
            },
        )

    def list_runs(self) -> List[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT run_id FROM runs ORDER BY started_at_utc DESC").fetchall()
        return [r["run_id"] for r in rows]

    def get_telemetry_df(self, run_id: str) -> pd.DataFrame:
        with self._connect() as conn:
            df = pd.read_sql_query(
                "SELECT * FROM telemetry WHERE run_id = ? ORDER BY tick ASC",
                conn,
                params=(run_id,),
            )
        return df

    def get_events_df(
        self, run_id: Optional[str] = None, event_types: Optional[List[str]] = None
    ) -> pd.DataFrame:
        query = "SELECT id, run_id, timestamp_utc, tick, event_type, severity, subsystem, title, detail FROM events WHERE 1=1"
        params: List[Any] = []
        if run_id and run_id != "ALL":
            query += " AND run_id = ?"
            params.append(run_id)
        if event_types:
            placeholders = ",".join(["?"] * len(event_types))
            query += f" AND event_type IN ({placeholders})"
            params.extend(event_types)
        query += " ORDER BY id DESC"
        with self._connect() as conn:
            df = pd.read_sql_query(query, conn, params=params)
        return df

    def get_summary_metrics(self, run_id: Optional[str] = None) -> Dict[str, int]:
        df = self.get_events_df(run_id=run_id)
        if df.empty:
            return {"total": 0, "faults": 0, "alerts": 0, "commands_accepted": 0, "commands_rejected": 0}
        return {
            "total": int(len(df)),
            "faults": int((df["event_type"] == "FAULT").sum()),
            "alerts": int((df["event_type"] == "ALERT").sum()),
            "commands_accepted": int(((df["event_type"] == "COMMAND") & df["title"].str.contains("ACCEPTED")).sum()),
            "commands_rejected": int(((df["event_type"] == "COMMAND") & df["title"].str.contains("REJECTED")).sum()),
        }
