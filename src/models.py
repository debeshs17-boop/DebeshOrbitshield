"""Canonical data models for ORBITSHIELD telemetry, faults, alerts, and commands."""

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional


@dataclass
class TelemetryRecord:
    run_id: str
    tick: int
    timestamp_utc: str
    mission_elapsed_sec: float
    orbit_number: int
    orbit_phase_deg: float
    sunlight: bool
    in_contact_window: bool
    battery_soc_pct: float
    battery_voltage_v: float
    temperature_c: float
    solar_power_w: float
    load_power_w: float
    net_power_w: float
    comm_status: str           # "NOMINAL", "STANDBY", "DROPOUT"
    heartbeat_ok: bool
    mission_mode: str          # "NOMINAL", "SAFE_MODE"
    payload_active: bool
    heater_active: bool
    active_faults: List[str] = field(default_factory=list)
    validation_ok: bool = True
    validation_notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AlertRecord:
    alert_id: str
    run_id: str
    timestamp_utc: str
    tick: int
    rule_id: str               # e.g., R-01, R-02, R-03, R-04, R-05
    subsystem: str             # "Thermal", "Battery", "Communications", "Power", "Sensors"
    severity: str              # "WARNING", "CRITICAL"
    status: str                # "ACTIVE", "CLEARED"
    title: str
    explanation: str
    what_changed: str
    clear_condition: str
    recommendation: str
    persistence_ticks: int
    triggered_tick: int
    cleared_tick: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class GateResult:
    gate_number: int
    gate_name: str
    passed: bool
    detail: str


@dataclass
class CommandOutcome:
    command_id: str
    run_id: str
    timestamp_utc: str
    sequence_num: int
    operator_role: str
    command_type: str
    parameters: Dict[str, Any]
    case_label: str            # e.g., "ACCEPTED", "EXPIRED", "ALTERED", "REPEATED", "UNAUTHORIZED", "UNSAFE", "MANUAL"
    accepted: bool
    failed_gate: Optional[str]
    reason: str
    state_effect: str
    gates: List[GateResult] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return d
