"""Mission-Aware Rule Engine with Configurable Thresholds, Persistence & Hysteresis.

Detects all five repeatable fault scenarios (F-01 through F-05) with transparent,
human-readable explanations and clear recovery conditions.
"""

from typing import Dict, List, Optional, Tuple
from .config import RuleThresholds
from .models import AlertRecord, TelemetryRecord


class RuleEngine:
    """Stateful rule engine supporting persistence counters and hysteresis clearing."""

    def __init__(self, thresholds: Optional[RuleThresholds] = None):
        self.thresholds: RuleThresholds = thresholds or RuleThresholds()
        self.reset()

    def reset(self) -> None:
        self.persistence: Dict[str, int] = {
            "R-01": 0,  # Thermal Overheat
            "R-02": 0,  # Low Battery SOC
            "R-03": 0,  # Comm Dropout in Contact
            "R-04": 0,  # Excess Electrical Load
            "R-05": 0,  # Stuck Temperature Sensor
        }
        self.active_alerts: Dict[str, AlertRecord] = {}
        self._alert_counter: int = 0
        self._last_temp: Optional[float] = None
        self._stuck_count: int = 0

    def _next_alert_id(self, rule_id: str) -> str:
        self._alert_counter += 1
        return f"ALT-{rule_id}-{self._alert_counter:03d}"

    def evaluate(self, record: TelemetryRecord) -> Tuple[List[AlertRecord], List[AlertRecord]]:
        """Evaluate a telemetry tick.

        Returns:
            (new_or_updated_alerts, newly_cleared_alerts)
        """
        new_events: List[AlertRecord] = []
        cleared_events: List[AlertRecord] = []
        th = self.thresholds

        # ------------------------------------------------------------------
        # R-01: Thermal Overheat (F-01)
        # ------------------------------------------------------------------
        if record.temperature_c >= th.temp_warn_c:
            self.persistence["R-01"] += 1
            if self.persistence["R-01"] >= th.temp_persistence:
                sev = "CRITICAL" if record.temperature_c >= th.temp_crit_c else "WARNING"
                what_changed = f"Spacecraft temperature rose to {record.temperature_c:.1f} °C (limit {th.temp_warn_c:.1f} °C)."
                clear_cond = f"Clears when temperature drops below {th.temp_clear_c:.1f} °C (hysteresis)."
                if "R-01" not in self.active_alerts:
                    alert = AlertRecord(
                        alert_id=self._next_alert_id("R-01"),
                        run_id=record.run_id,
                        timestamp_utc=record.timestamp_utc,
                        tick=record.tick,
                        rule_id="R-01",
                        subsystem="Thermal",
                        severity=sev,
                        status="ACTIVE",
                        title="Thermal Overheat Detected",
                        explanation=f"Temperature exceeded {th.temp_warn_c:.1f} °C for {self.persistence['R-01']} consecutive ticks.",
                        what_changed=what_changed,
                        clear_condition=clear_cond,
                        recommendation="Disable active heater/payload, transition to SAFE_MODE, or clear F-01 thermal fault.",
                        persistence_ticks=self.persistence["R-01"],
                        triggered_tick=record.tick,
                    )
                    self.active_alerts["R-01"] = alert
                    new_events.append(alert)
                else:
                    existing = self.active_alerts["R-01"]
                    existing.persistence_ticks = self.persistence["R-01"]
                    existing.what_changed = what_changed
                    if existing.severity != sev:
                        existing.severity = sev
                        existing.tick = record.tick
                        existing.timestamp_utc = record.timestamp_utc
                        new_events.append(existing)
        elif record.temperature_c < th.temp_clear_c:
            self.persistence["R-01"] = 0
            if "R-01" in self.active_alerts:
                cleared = self.active_alerts.pop("R-01")
                cleared.status = "CLEARED"
                cleared.cleared_tick = record.tick
                cleared.timestamp_utc = record.timestamp_utc
                cleared_events.append(cleared)
        else:
            # Inside hysteresis deadband [temp_clear_c, temp_warn_c)
            if "R-01" in self.active_alerts:
                self.active_alerts["R-01"].persistence_ticks += 1
            else:
                self.persistence["R-01"] = 0

        # ------------------------------------------------------------------
        # R-02: Low Battery SOC (F-02)
        # ------------------------------------------------------------------
        if record.battery_soc_pct <= th.soc_warn_pct:
            self.persistence["R-02"] += 1
            if self.persistence["R-02"] >= th.soc_persistence:
                sev = "CRITICAL" if record.battery_soc_pct <= th.soc_crit_pct else "WARNING"
                what_changed = f"Battery SOC dropped to {record.battery_soc_pct:.1f}% (warning <= {th.soc_warn_pct:.1f}%)."
                clear_cond = f"Clears when battery SOC recovers above {th.soc_clear_pct:.1f}% (hysteresis)."
                if "R-02" not in self.active_alerts:
                    alert = AlertRecord(
                        alert_id=self._next_alert_id("R-02"),
                        run_id=record.run_id,
                        timestamp_utc=record.timestamp_utc,
                        tick=record.tick,
                        rule_id="R-02",
                        subsystem="Battery",
                        severity=sev,
                        status="ACTIVE",
                        title="Low Battery State of Charge",
                        explanation=f"Battery SOC remained <= {th.soc_warn_pct:.1f}% for {self.persistence['R-02']} consecutive ticks.",
                        what_changed=what_changed,
                        clear_condition=clear_cond,
                        recommendation="Command SET_SAFE_MODE to shed non-essential loads and allow solar recharge.",
                        persistence_ticks=self.persistence["R-02"],
                        triggered_tick=record.tick,
                    )
                    self.active_alerts["R-02"] = alert
                    new_events.append(alert)
                else:
                    existing = self.active_alerts["R-02"]
                    existing.persistence_ticks = self.persistence["R-02"]
                    existing.what_changed = what_changed
                    if existing.severity != sev:
                        existing.severity = sev
                        existing.tick = record.tick
                        existing.timestamp_utc = record.timestamp_utc
                        new_events.append(existing)
        elif record.battery_soc_pct > th.soc_clear_pct:
            self.persistence["R-02"] = 0
            if "R-02" in self.active_alerts:
                cleared = self.active_alerts.pop("R-02")
                cleared.status = "CLEARED"
                cleared.cleared_tick = record.tick
                cleared.timestamp_utc = record.timestamp_utc
                cleared_events.append(cleared)
        else:
            if "R-02" in self.active_alerts:
                self.active_alerts["R-02"].persistence_ticks += 1
            else:
                self.persistence["R-02"] = 0

        # ------------------------------------------------------------------
        # R-03: Communication Dropout in Expected Contact Window (F-03)
        # Mission-aware: only triggers during scheduled virtual contact windows!
        # ------------------------------------------------------------------
        if record.in_contact_window and not record.heartbeat_ok:
            self.persistence["R-03"] += 1
            if self.persistence["R-03"] >= th.comm_missed_samples:
                what_changed = f"Missed {self.persistence['R-03']} consecutive heartbeats during scheduled ground contact."
                clear_cond = "Clears when a valid heartbeat is received in contact or link is restored."
                if "R-03" not in self.active_alerts:
                    alert = AlertRecord(
                        alert_id=self._next_alert_id("R-03"),
                        run_id=record.run_id,
                        timestamp_utc=record.timestamp_utc,
                        tick=record.tick,
                        rule_id="R-03",
                        subsystem="Communications",
                        severity="CRITICAL",
                        status="ACTIVE",
                        title="Communication Link Dropout",
                        explanation=f"Heartbeat suppressed during scheduled contact for {self.persistence['R-03']} samples (threshold {th.comm_missed_samples}).",
                        what_changed=what_changed,
                        clear_condition=clear_cond,
                        recommendation="Verify antenna/transceiver status, clear F-03 dropout fault, or issue REBOOT_COMMS.",
                        persistence_ticks=self.persistence["R-03"],
                        triggered_tick=record.tick,
                    )
                    self.active_alerts["R-03"] = alert
                    new_events.append(alert)
                else:
                    self.active_alerts["R-03"].persistence_ticks = self.persistence["R-03"]
                    self.active_alerts["R-03"].what_changed = what_changed
        elif record.heartbeat_ok:
            self.persistence["R-03"] = 0
            if "R-03" in self.active_alerts:
                cleared = self.active_alerts.pop("R-03")
                cleared.status = "CLEARED"
                cleared.cleared_tick = record.tick
                cleared.timestamp_utc = record.timestamp_utc
                cleared_events.append(cleared)
        else:
            # Outside contact window (STANDBY): do not trigger false dropout alert
            if "R-03" not in self.active_alerts:
                self.persistence["R-03"] = 0

        # ------------------------------------------------------------------
        # R-04: Excess Electrical Load (F-04)
        # ------------------------------------------------------------------
        if record.load_power_w >= th.load_warn_w:
            self.persistence["R-04"] += 1
            if self.persistence["R-04"] >= th.load_persistence:
                sev = "CRITICAL" if record.load_power_w >= th.load_crit_w else "WARNING"
                what_changed = f"Bus load jumped to {record.load_power_w:.2f} W (warning >= {th.load_warn_w:.1f} W)."
                clear_cond = f"Clears when electrical load drops below {th.load_clear_w:.1f} W (hysteresis)."
                if "R-04" not in self.active_alerts:
                    alert = AlertRecord(
                        alert_id=self._next_alert_id("R-04"),
                        run_id=record.run_id,
                        timestamp_utc=record.timestamp_utc,
                        tick=record.tick,
                        rule_id="R-04",
                        subsystem="Power",
                        severity=sev,
                        status="ACTIVE",
                        title="Excess Electrical Load",
                        explanation=f"Load power stayed >= {th.load_warn_w:.1f} W for {self.persistence['R-04']} consecutive ticks.",
                        what_changed=what_changed,
                        clear_condition=clear_cond,
                        recommendation="Shed payload load, command SET_SAFE_MODE, or clear F-04 excess load fault.",
                        persistence_ticks=self.persistence["R-04"],
                        triggered_tick=record.tick,
                    )
                    self.active_alerts["R-04"] = alert
                    new_events.append(alert)
                else:
                    existing = self.active_alerts["R-04"]
                    existing.persistence_ticks = self.persistence["R-04"]
                    existing.what_changed = what_changed
                    if existing.severity != sev:
                        existing.severity = sev
                        existing.tick = record.tick
                        existing.timestamp_utc = record.timestamp_utc
                        new_events.append(existing)
        elif record.load_power_w < th.load_clear_w:
            self.persistence["R-04"] = 0
            if "R-04" in self.active_alerts:
                cleared = self.active_alerts.pop("R-04")
                cleared.status = "CLEARED"
                cleared.cleared_tick = record.tick
                cleared.timestamp_utc = record.timestamp_utc
                cleared_events.append(cleared)
        else:
            if "R-04" in self.active_alerts:
                self.active_alerts["R-04"].persistence_ticks += 1
            else:
                self.persistence["R-04"] = 0

        # ------------------------------------------------------------------
        # R-05: Stuck Temperature Sensor (F-05)
        # ------------------------------------------------------------------
        if self._last_temp is not None and abs(record.temperature_c - self._last_temp) <= th.stuck_epsilon:
            self._stuck_count += 1
        else:
            self._stuck_count = 0
        self._last_temp = record.temperature_c
        self.persistence["R-05"] = self._stuck_count

        if self._stuck_count >= th.stuck_samples:
            what_changed = f"Temperature telemetry frozen at exactly {record.temperature_c:.2f} °C for {self._stuck_count + 1} samples."
            clear_cond = "Clears automatically once sensor reading exhibits normal physical variation."
            if "R-05" not in self.active_alerts:
                alert = AlertRecord(
                    alert_id=self._next_alert_id("R-05"),
                    run_id=record.run_id,
                    timestamp_utc=record.timestamp_utc,
                    tick=record.tick,
                    rule_id="R-05",
                    subsystem="Sensors",
                    severity="WARNING",
                    status="ACTIVE",
                    title="Stuck Temperature Sensor",
                    explanation=f"Temperature sensor reported identical value ({record.temperature_c:.2f} °C) across {self._stuck_count + 1} consecutive ticks despite orbital thermal variation.",
                    what_changed=what_changed,
                    clear_condition=clear_cond,
                    recommendation="Mark thermal sensor suspect, cross-check power/sunlight phase, and clear F-05 stuck sensor fault.",
                    persistence_ticks=self._stuck_count,
                    triggered_tick=record.tick,
                )
                self.active_alerts["R-05"] = alert
                new_events.append(alert)
            else:
                self.active_alerts["R-05"].persistence_ticks = self._stuck_count
                self.active_alerts["R-05"].what_changed = what_changed
        elif self._stuck_count == 0 and "R-05" in self.active_alerts:
            cleared = self.active_alerts.pop("R-05")
            cleared.status = "CLEARED"
            cleared.cleared_tick = record.tick
            cleared.timestamp_utc = record.timestamp_utc
            cleared_events.append(cleared)

        return new_events, cleared_events

    def overall_health(self) -> str:
        """Compute mission-level health badge from active alerts."""
        if not self.active_alerts:
            return "NOMINAL"
        if any(a.severity == "CRITICAL" for a in self.active_alerts.values()):
            return "CRITICAL"
        return "WARNING"
