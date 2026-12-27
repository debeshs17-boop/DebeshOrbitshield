"""Telemetry Validator — Stage 3 of the ORBITSHIELD pipeline.

Validates schema completeness, physical ranges, and units before telemetry
enters the mission-aware rule engine.
"""

from typing import List, Tuple
from .models import TelemetryRecord


def validate_telemetry(record: TelemetryRecord) -> Tuple[bool, List[str]]:
    """Validate canonical telemetry record ranges and consistency."""
    issues: List[str] = []

    if not (0.0 <= record.orbit_phase_deg < 360.0):
        issues.append(f"orbit_phase_deg out of [0, 360): {record.orbit_phase_deg}")
    if not (0.0 <= record.battery_soc_pct <= 100.0):
        issues.append(f"battery_soc_pct out of [0, 100]: {record.battery_soc_pct}")
    if not (5.5 <= record.battery_voltage_v <= 9.0):
        issues.append(f"battery_voltage_v out of [5.5, 9.0] V: {record.battery_voltage_v}")
    if not (-40.0 <= record.temperature_c <= 110.0):
        issues.append(f"temperature_c out of [-40, 110] °C: {record.temperature_c}")
    if not (0.0 <= record.solar_power_w <= 35.0):
        issues.append(f"solar_power_w out of [0, 35] W: {record.solar_power_w}")
    if not (0.0 <= record.load_power_w <= 40.0):
        issues.append(f"load_power_w out of [0, 40] W: {record.load_power_w}")
    if record.comm_status not in {"NOMINAL", "STANDBY", "DROPOUT"}:
        issues.append(f"invalid comm_status: {record.comm_status}")
    if record.mission_mode not in {"NOMINAL", "SAFE_MODE"}:
        issues.append(f"invalid mission_mode: {record.mission_mode}")

    record.validation_ok = len(issues) == 0
    record.validation_notes = "; ".join(issues) if issues else "OK"
    return record.validation_ok, issues
