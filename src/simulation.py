"""Deterministic 500 km LEO CubeSat Simulation Engine.

Models:
- Idealized 500 km circular orbit (period = 94.62 min)
- Zero-beta cylindrical shadow (58.86 min sunlight / 35.75 min eclipse)
- Lumped power & battery SOC balance
- First-order thermal dynamics with sunlight/eclipse equilibrium and heater/fault heating
- Scheduled virtual ground-station contact windows with heartbeat telemetry
- Five repeatable fault scenarios (F-01 through F-05)
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Set, Tuple
import math
import numpy as np

from .config import (
    BATTERY_CAPACITY_WH,
    CONTACT_WINDOWS_DEG,
    DEFAULT_DT_SEC,
    DEFAULT_SEED,
    ECLIPSE_END_DEG,
    ECLIPSE_START_DEG,
    ECLIPSE_EQUILIBRIUM_TEMP_C,
    HEATER_EXTRA_LOAD_W,
    INITIAL_BATTERY_SOC_PCT,
    INITIAL_TEMP_C,
    NOMINAL_BASE_LOAD_W,
    NOMINAL_SOLAR_PEAK_W,
    ORBITAL_PERIOD_SEC,
    PAYLOAD_EXTRA_LOAD_W,
    SAFE_MODE_LOAD_W,
    SUNLIGHT_EQUILIBRIUM_TEMP_C,
    THERMAL_TIME_CONSTANT_SEC,
)
from .models import TelemetryRecord


FAULT_CATALOG: Dict[str, Dict[str, str]] = {
    "F-01": {
        "name": "Overheat",
        "subsystem": "Thermal",
        "summary": "Raises internal thermal target (+40°C heat-dissipation fault) so temperature climbs past warning and critical limits.",
    },
    "F-02": {
        "name": "Low Battery",
        "subsystem": "Battery",
        "summary": "Degrades solar charging efficiency to 15% and drains battery state of charge toward low-energy thresholds.",
    },
    "F-03": {
        "name": "Comm Dropout",
        "subsystem": "Communications",
        "summary": "Suppresses telemetry heartbeat during expected virtual ground-station contact windows.",
    },
    "F-04": {
        "name": "Excess Load",
        "subsystem": "Power",
        "summary": "Injects a persistent +9.5 W electrical load spike (bus short / runaway draw) above nominal power bounds.",
    },
    "F-05": {
        "name": "Stuck Sensor",
        "subsystem": "Sensors",
        "summary": "Freezes the reported temperature sensor reading at its current value while true spacecraft thermal stimulus changes.",
    },
}


class CubeSatSimulator:
    """Deterministic local digital twin of a 3U CubeSat in 500 km circular LEO."""

    def __init__(self, run_id: str, seed: int = DEFAULT_SEED, start_time: Optional[datetime] = None):
        self.run_id: str = run_id
        self.seed: int = seed
        self.rng = np.random.default_rng(seed)
        self.start_time: datetime = start_time or datetime(2026, 11, 12, 10, 0, 0, tzinfo=timezone.utc)

        # Simulation clock & orbit state
        self.tick: int = 0
        self.mission_elapsed_sec: float = 0.0
        # Start at 24 deg (inside Sunlight & Ground Contact Window A for immediate rich demo)
        self.initial_phase_deg: float = 24.0
        self.orbit_phase_deg: float = self.initial_phase_deg
        self.orbit_number: int = 1

        # Subsystem physical state
        self.battery_soc_pct: float = INITIAL_BATTERY_SOC_PCT
        self.true_temperature_c: float = INITIAL_TEMP_C
        self.reported_temperature_c: float = INITIAL_TEMP_C
        self.thermal_target_offset_c: float = 0.0

        # Operational state (modifiable by validated commands)
        self.mission_mode: str = "NOMINAL"     # "NOMINAL" or "SAFE_MODE"
        self.payload_active: bool = False
        self.heater_active: bool = False

        # Active fault injections
        self.active_faults: Set[str] = set()
        self.stuck_temp_value: Optional[float] = None
        self.fault_injected_ticks: Dict[str, int] = {}

        # Latest telemetry snapshot
        self.last_record: Optional[TelemetryRecord] = None

    def reset_baseline(self, new_run_id: str) -> TelemetryRecord:
        """Restore a known, repeatable baseline state for demo reset."""
        self.__init__(run_id=new_run_id, seed=self.seed)
        return self.generate_snapshot()

    def is_in_sunlight(self, phase_deg: float) -> bool:
        p = phase_deg % 360.0
        return not (ECLIPSE_START_DEG <= p <= ECLIPSE_END_DEG)

    def is_in_contact_window(self, phase_deg: float) -> bool:
        p = phase_deg % 360.0
        for start_d, end_d in CONTACT_WINDOWS_DEG:
            if start_d <= p <= end_d:
                return True
        return False

    def next_event_countdowns(self) -> Dict[str, float]:
        """Compute minutes until next eclipse transition and next contact window."""
        p = self.orbit_phase_deg % 360.0
        deg_per_min = 360.0 / (ORBITAL_PERIOD_SEC / 60.0)

        if self.is_in_sunlight(p):
            delta_eclipse = (ECLIPSE_START_DEG - p) % 360.0
            next_solar_label = "Next Eclipse"
        else:
            delta_eclipse = (ECLIPSE_END_DEG - p) % 360.0
            next_solar_label = "Next Sunlight"

        if self.is_in_contact_window(p):
            # Find end of current window
            delta_contact = 0.0
            for s, e in CONTACT_WINDOWS_DEG:
                if s <= p <= e:
                    delta_contact = (e - p) % 360.0
                    break
            next_contact_label = "Contact Ends In"
        else:
            deltas = [(s - p) % 360.0 for s, _ in CONTACT_WINDOWS_DEG]
            delta_contact = min(deltas)
            next_contact_label = "Next Contact Window"

        return {
            "solar_label": next_solar_label,
            "solar_min": round(delta_eclipse / deg_per_min, 1),
            "contact_label": next_contact_label,
            "contact_min": round(delta_contact / deg_per_min, 1),
        }

    def inject_fault(self, fault_id: str) -> Tuple[bool, str]:
        if fault_id not in FAULT_CATALOG:
            return False, f"Unknown fault ID: {fault_id}"
        if fault_id in self.active_faults:
            return False, f"{fault_id} ({FAULT_CATALOG[fault_id]['name']}) is already active."

        self.active_faults.add(fault_id)
        self.fault_injected_ticks[fault_id] = self.tick

        if fault_id == "F-02":
            # Immediate partial drop + ongoing solar degradation for clear repeatable demo
            self.battery_soc_pct = min(self.battery_soc_pct, 36.0)
        elif fault_id == "F-05":
            self.stuck_temp_value = round(self.true_temperature_c, 2)

        return True, f"Injected {fault_id}: {FAULT_CATALOG[fault_id]['name']}."

    def clear_fault(self, fault_id: str) -> Tuple[bool, str]:
        if fault_id not in self.active_faults:
            return False, f"{fault_id} is not currently active."
        self.active_faults.remove(fault_id)
        if fault_id == "F-05":
            self.stuck_temp_value = None
        return True, f"Cleared {fault_id}: {FAULT_CATALOG[fault_id]['name']}."

    def clear_all_faults(self) -> List[str]:
        cleared = sorted(list(self.active_faults))
        self.active_faults.clear()
        self.stuck_temp_value = None
        return cleared

    def _compute_solar_power(self, phase_deg: float, sunlight: bool) -> float:
        if not sunlight:
            return 0.0
        # Smooth cosine incidence factor peaking at sub-solar point (0 deg)
        rad = math.radians(phase_deg)
        incidence = max(0.35, 0.72 + 0.28 * math.cos(rad))
        solar_w = NOMINAL_SOLAR_PEAK_W * incidence
        if "F-02" in self.active_faults:
            solar_w *= 0.15  # Degraded solar array output
        noise = float(self.rng.normal(0.0, 0.12))
        return round(max(0.0, solar_w + noise), 2)

    def _compute_load_power(self) -> float:
        if self.mission_mode == "SAFE_MODE":
            load = SAFE_MODE_LOAD_W
        else:
            load = NOMINAL_BASE_LOAD_W
            if self.payload_active:
                load += PAYLOAD_EXTRA_LOAD_W
        if self.heater_active:
            load += HEATER_EXTRA_LOAD_W
        if "F-04" in self.active_faults:
            load += 9.5  # Persistent excess electrical load
        noise = float(self.rng.normal(0.0, 0.08))
        return round(max(1.0, load + noise), 2)

    def generate_snapshot(self) -> TelemetryRecord:
        """Build a telemetry record for the current state (used at tick 0 baseline)."""
        sunlight = self.is_in_sunlight(self.orbit_phase_deg)
        in_contact = self.is_in_contact_window(self.orbit_phase_deg)
        solar_w = self._compute_solar_power(self.orbit_phase_deg, sunlight)
        load_w = self._compute_load_power()
        net_w = round(solar_w - load_w, 2)

        heartbeat_ok = in_contact and ("F-03" not in self.active_faults)
        if not in_contact:
            comm_status = "STANDBY"
        elif heartbeat_ok:
            comm_status = "NOMINAL"
        else:
            comm_status = "DROPOUT"

        # 2S Li-Ion pack illustrative voltage curve (6.4 V empty -> 8.4 V full)
        voltage_v = round(6.4 + 2.0 * (self.battery_soc_pct / 100.0), 3)
        ts = (self.start_time + timedelta(seconds=self.mission_elapsed_sec)).isoformat()

        record = TelemetryRecord(
            run_id=self.run_id,
            tick=self.tick,
            timestamp_utc=ts,
            mission_elapsed_sec=round(self.mission_elapsed_sec, 1),
            orbit_number=self.orbit_number,
            orbit_phase_deg=round(self.orbit_phase_deg, 2),
            sunlight=sunlight,
            in_contact_window=in_contact,
            battery_soc_pct=round(self.battery_soc_pct, 2),
            battery_voltage_v=voltage_v,
            temperature_c=round(self.reported_temperature_c, 2),
            solar_power_w=solar_w,
            load_power_w=load_w,
            net_power_w=net_w,
            comm_status=comm_status,
            heartbeat_ok=heartbeat_ok,
            mission_mode=self.mission_mode,
            payload_active=self.payload_active,
            heater_active=self.heater_active,
            active_faults=sorted(list(self.active_faults)),
        )
        self.last_record = record
        return record

    def step(self, dt_sec: float = DEFAULT_DT_SEC) -> TelemetryRecord:
        """Advance the digital twin by dt_sec and return the new telemetry record."""
        self.tick += 1
        self.mission_elapsed_sec += dt_sec

        # 1. Orbit progression (idealized 500 km circular LEO)
        total_deg = self.initial_phase_deg + (self.mission_elapsed_sec / ORBITAL_PERIOD_SEC) * 360.0
        self.orbit_number = int(total_deg // 360.0) + 1
        self.orbit_phase_deg = total_deg % 360.0

        sunlight = self.is_in_sunlight(self.orbit_phase_deg)
        in_contact = self.is_in_contact_window(self.orbit_phase_deg)

        # 2. Power & battery SOC balance
        solar_w = self._compute_solar_power(self.orbit_phase_deg, sunlight)
        load_w = self._compute_load_power()
        net_w = solar_w - load_w

        # Extra drain under F-02 Low Battery so the fault clearly progresses even in sunlight
        extra_drain_w = 14.0 if "F-02" in self.active_faults else 0.0
        effective_net_w = net_w - extra_drain_w

        delta_wh = effective_net_w * (dt_sec / 3600.0)
        delta_soc = (delta_wh / BATTERY_CAPACITY_WH) * 100.0
        # Slight scaling for responsive educational demonstration
        self.battery_soc_pct = float(np.clip(self.battery_soc_pct + delta_soc * 2.2, 5.0, 100.0))

        # 3. First-order thermal model
        base_target_c = SUNLIGHT_EQUILIBRIUM_TEMP_C if sunlight else ECLIPSE_EQUILIBRIUM_TEMP_C
        target_c = base_target_c + self.thermal_target_offset_c
        if self.heater_active:
            target_c += 10.0
        if self.payload_active and self.mission_mode == "NOMINAL":
            target_c += 4.5
        if "F-04" in self.active_faults:
            target_c += 8.0
        if "F-01" in self.active_faults:
            # Overheat fault raises target strongly so alert triggers reliably within a few ticks
            target_c += 42.0

        tau = 260.0 if "F-01" in self.active_faults else THERMAL_TIME_CONSTANT_SEC
        alpha = 1.0 - math.exp(-dt_sec / tau)
        temp_noise = float(self.rng.normal(0.0, 0.15))
        self.true_temperature_c = float(
            np.clip(self.true_temperature_c + alpha * (target_c - self.true_temperature_c) + temp_noise, -25.0, 95.0)
        )

        # Stuck sensor fault freezes reported temperature while true thermal state moves
        if "F-05" in self.active_faults:
            if self.stuck_temp_value is None:
                self.stuck_temp_value = round(self.true_temperature_c, 2)
            self.reported_temperature_c = self.stuck_temp_value
        else:
            self.reported_temperature_c = self.true_temperature_c

        # 4. Communications heartbeat
        heartbeat_ok = in_contact and ("F-03" not in self.active_faults)
        if not in_contact:
            comm_status = "STANDBY"
        elif heartbeat_ok:
            comm_status = "NOMINAL"
        else:
            comm_status = "DROPOUT"

        voltage_v = round(6.4 + 2.0 * (self.battery_soc_pct / 100.0), 3)
        ts = (self.start_time + timedelta(seconds=self.mission_elapsed_sec)).isoformat()

        record = TelemetryRecord(
            run_id=self.run_id,
            tick=self.tick,
            timestamp_utc=ts,
            mission_elapsed_sec=round(self.mission_elapsed_sec, 1),
            orbit_number=self.orbit_number,
            orbit_phase_deg=round(self.orbit_phase_deg, 2),
            sunlight=sunlight,
            in_contact_window=in_contact,
            battery_soc_pct=round(self.battery_soc_pct, 2),
            battery_voltage_v=voltage_v,
            temperature_c=round(self.reported_temperature_c, 2),
            solar_power_w=solar_w,
            load_power_w=load_w,
            net_power_w=round(net_w, 2),
            comm_status=comm_status,
            heartbeat_ok=heartbeat_ok,
            mission_mode=self.mission_mode,
            payload_active=self.payload_active,
            heater_active=self.heater_active,
            active_faults=sorted(list(self.active_faults)),
        )
        self.last_record = record
        return record
