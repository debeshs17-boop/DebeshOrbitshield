"""Secure Command Gateway — 6-Gate Local Educational Command Processor.

Implements the six independent checks specified in ORBITSHIELD_Project.pdf (Page 4):
1. Integrity / authentication (HMAC-SHA256 via hmac.compare_digest)
2. Freshness (reject expired timestamps)
3. Anti-replay (monotonic sequence number + unique command ID)
4. Authorization (role-based permission matrix)
5. Safety interlocks (mission & subsystem bounds)
6. Audit + apply (update virtual spacecraft state ONLY if all gates pass)

Note: Local educational simulation only. Does NOT connect to real spacecraft or RF links.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set
import hashlib
import hmac
import json

from .config import (
    COMMAND_FRESHNESS_WINDOW_SEC,
    DEMO_HMAC_SECRET,
    ROLE_PERMISSIONS,
)
from .models import CommandOutcome, GateResult
from .simulation import CubeSatSimulator


def compute_hmac_signature(payload: Dict[str, Any], secret: str = DEMO_HMAC_SECRET) -> str:
    """Compute canonical HMAC-SHA256 hex digest over sorted JSON payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


class SecureCommandGateway:
    """Validates and executes simulated local operator commands."""

    def __init__(self, secret: str = DEMO_HMAC_SECRET):
        self.secret: str = secret
        self.reset()

    def reset(self) -> None:
        self.last_accepted_seq: int = 0
        self.seen_command_ids: Set[str] = set()
        self._cmd_counter: int = 0
        self.last_valid_envelope: Optional[Dict[str, Any]] = None

    def next_sequence(self) -> int:
        return self.last_accepted_seq + 1

    def build_signed_envelope(
        self,
        command_type: str,
        operator_role: str,
        parameters: Optional[Dict[str, Any]] = None,
        sequence_num: Optional[int] = None,
        command_id: Optional[str] = None,
        issued_at: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """Create a properly signed command envelope."""
        self._cmd_counter += 1
        seq = sequence_num if sequence_num is not None else self.next_sequence()
        cid = command_id or f"CMD-{seq:04d}-{self._cmd_counter:03d}"
        ts = (issued_at or datetime.now(timezone.utc)).isoformat()
        payload = {
            "command_id": cid,
            "sequence_num": seq,
            "timestamp_utc": ts,
            "operator_role": operator_role,
            "command_type": command_type,
            "parameters": parameters or {},
        }
        sig = compute_hmac_signature(payload, self.secret)
        return {"payload": payload, "signature": sig}

    def process_command(
        self,
        envelope: Dict[str, Any],
        sim: CubeSatSimulator,
        case_label: str = "MANUAL",
        now_utc: Optional[datetime] = None,
    ) -> CommandOutcome:
        """Run all 6 independent security & safety gates on a command envelope."""
        now = now_utc or datetime.now(timezone.utc)
        payload = envelope.get("payload", {})
        provided_sig = str(envelope.get("signature", ""))

        cid = str(payload.get("command_id", "UNKNOWN"))
        seq = int(payload.get("sequence_num", 0))
        role = str(payload.get("operator_role", "VIEWER"))
        cmd_type = str(payload.get("command_type", "UNKNOWN"))
        params = payload.get("parameters", {}) or {}
        cmd_ts_str = str(payload.get("timestamp_utc", ""))

        gates: List[GateResult] = []
        failed_gate: Optional[str] = None
        reason: str = ""

        # --- Gate 1: Integrity / Authentication (HMAC-SHA256) ---
        expected_sig = compute_hmac_signature(payload, self.secret)
        g1_ok = hmac.compare_digest(provided_sig, expected_sig)
        gates.append(GateResult(
            1, "Integrity / Auth (HMAC-SHA256)", g1_ok,
            "HMAC-SHA256 signature verified." if g1_ok else "HMAC mismatch: command body was altered after signing."
        ))
        if not g1_ok and failed_gate is None:
            failed_gate = "Gate 1: Integrity / Auth"
            reason = "Rejected: HMAC-SHA256 signature verification failed. The command body was altered or signed with an invalid key."

        # --- Gate 2: Freshness ---
        g2_ok = False
        g2_detail = "Invalid timestamp format."
        try:
            cmd_dt = datetime.fromisoformat(cmd_ts_str)
            if cmd_dt.tzinfo is None:
                cmd_dt = cmd_dt.replace(tzinfo=timezone.utc)
            age_sec = (now - cmd_dt).total_seconds()
            if -10.0 <= age_sec <= COMMAND_FRESHNESS_WINDOW_SEC:
                g2_ok = True
                g2_detail = f"Timestamp fresh (age {age_sec:.1f}s <= {COMMAND_FRESHNESS_WINDOW_SEC}s)."
            elif age_sec > COMMAND_FRESHNESS_WINDOW_SEC:
                g2_detail = f"Command expired (age {age_sec:.1f}s > {COMMAND_FRESHNESS_WINDOW_SEC}s freshness window)."
            else:
                g2_detail = f"Command timestamp is too far in the future ({age_sec:.1f}s)."
        except Exception:
            g2_ok = False

        gates.append(GateResult(2, "Freshness Check", g2_ok, g2_detail))
        if not g2_ok and failed_gate is None:
            failed_gate = "Gate 2: Freshness"
            reason = f"Rejected: {g2_detail}"

        # --- Gate 3: Anti-Replay ---
        id_reused = cid in self.seen_command_ids
        seq_invalid = seq <= self.last_accepted_seq
        g3_ok = (not id_reused) and (not seq_invalid)
        if g3_ok:
            g3_detail = f"Unique command ID ({cid}) and monotonic sequence #{seq} > #{self.last_accepted_seq}."
        elif id_reused:
            g3_detail = f"Replay detected: command ID '{cid}' was already processed."
        else:
            g3_detail = f"Replay detected: sequence #{seq} is not greater than last accepted #{self.last_accepted_seq}."
        gates.append(GateResult(3, "Anti-Replay (Seq & ID)", g3_ok, g3_detail))
        if not g3_ok and failed_gate is None:
            failed_gate = "Gate 3: Anti-Replay"
            reason = f"Rejected: {g3_detail}"

        # --- Gate 4: Authorization ---
        allowed_cmds = ROLE_PERMISSIONS.get(role, [])
        g4_ok = cmd_type in allowed_cmds
        g4_detail = (
            f"Role '{role}' is authorized for '{cmd_type}'."
            if g4_ok
            else f"Role '{role}' does NOT have permission to execute '{cmd_type}'."
        )
        gates.append(GateResult(4, "Role Authorization", g4_ok, g4_detail))
        if not g4_ok and failed_gate is None:
            failed_gate = "Gate 4: Authorization"
            reason = f"Rejected: {g4_detail}"

        # --- Gate 5: Safety Interlocks ---
        g5_ok, g5_detail = self._check_safety_interlocks(cmd_type, params, sim)
        gates.append(GateResult(5, "Safety Interlocks", g5_ok, g5_detail))
        if not g5_ok and failed_gate is None:
            failed_gate = "Gate 5: Safety Interlocks"
            reason = f"Rejected: {g5_detail}"

        # --- Gate 6: Audit + Apply ---
        all_passed = all(g.passed for g in gates)
        if all_passed:
            self.last_accepted_seq = seq
            self.seen_command_ids.add(cid)
            self.last_valid_envelope = envelope
            state_effect = self._apply_to_simulator(cmd_type, params, sim)
            reason = f"Accepted: All 5 verification gates passed. {state_effect}"
            gates.append(GateResult(6, "Audit + Apply", True, f"Recorded to audit log and applied: {state_effect}"))
        else:
            state_effect = "No spacecraft state change (blocked by security/safety gate)."
            gates.append(GateResult(6, "Audit + Apply", False, "Recorded rejection to audit log; virtual state unchanged."))

        return CommandOutcome(
            command_id=cid,
            run_id=sim.run_id,
            timestamp_utc=now.isoformat(),
            sequence_num=seq,
            operator_role=role,
            command_type=cmd_type,
            parameters=params,
            case_label=case_label,
            accepted=all_passed,
            failed_gate=failed_gate,
            reason=reason,
            state_effect=state_effect,
            gates=gates,
        )

    def _check_safety_interlocks(
        self, cmd_type: str, params: Dict[str, Any], sim: CubeSatSimulator
    ) -> tuple:
        if cmd_type == "TOGGLE_PAYLOAD" and params.get("enable", True):
            if sim.battery_soc_pct < 40.0:
                return False, f"Safety interlock: cannot enable high-power payload while battery SOC is {sim.battery_soc_pct:.1f}% (< 40%)."
            if sim.reported_temperature_c > 42.0:
                return False, f"Safety interlock: cannot enable payload during thermal overheat ({sim.reported_temperature_c:.1f} °C > 42 °C)."
            if sim.mission_mode == "SAFE_MODE":
                return False, "Safety interlock: payload activation is blocked while spacecraft is in SAFE_MODE."
        elif cmd_type == "TOGGLE_HEATER" and params.get("enable", True):
            if sim.reported_temperature_c > 35.0:
                return False, f"Safety interlock: cannot enable thermal heater while temperature is {sim.reported_temperature_c:.1f} °C (> 35 °C)."
        elif cmd_type == "ADJUST_THERMAL_TARGET":
            offset = float(params.get("offset_c", 0.0))
            if not (-15.0 <= offset <= 10.0):
                return False, f"Safety interlock: thermal target offset {offset:+.1f} °C violates safe operating envelope [-15, +10] °C."
        elif cmd_type == "SET_NOMINAL_MODE":
            if sim.battery_soc_pct < 30.0:
                return False, f"Safety interlock: cannot exit SAFE_MODE while battery SOC is critical ({sim.battery_soc_pct:.1f}% < 30%)."

        return True, "Within mission phase and subsystem safety bounds."

    def _apply_to_simulator(self, cmd_type: str, params: Dict[str, Any], sim: CubeSatSimulator) -> str:
        if cmd_type == "SET_SAFE_MODE":
            sim.mission_mode = "SAFE_MODE"
            sim.payload_active = False
            return "Spacecraft transitioned to SAFE_MODE (payload shed, bus load reduced)."
        elif cmd_type == "SET_NOMINAL_MODE":
            sim.mission_mode = "NOMINAL"
            return "Spacecraft transitioned to NOMINAL operations mode."
        elif cmd_type == "TOGGLE_PAYLOAD":
            enable = bool(params.get("enable", not sim.payload_active))
            sim.payload_active = enable
            return f"Science payload set to {'ENABLED' if enable else 'DISABLED'}."
        elif cmd_type == "TOGGLE_HEATER":
            enable = bool(params.get("enable", not sim.heater_active))
            sim.heater_active = enable
            return f"Thermal heater set to {'ENABLED' if enable else 'DISABLED'}."
        elif cmd_type == "REBOOT_COMMS":
            if "F-03" in sim.active_faults:
                sim.clear_fault("F-03")
                return "Communications transceiver rebooted and F-03 dropout cleared."
            return "Communications transceiver soft-rebooted (link nominal)."
        elif cmd_type == "ADJUST_THERMAL_TARGET":
            offset = float(params.get("offset_c", 0.0))
            sim.thermal_target_offset_c = offset
            return f"Thermal controller target offset adjusted to {offset:+.1f} °C."
        elif cmd_type == "CLEAR_FAULTS":
            cleared = sim.clear_all_faults()
            return f"Cleared active faults: {', '.join(cleared) if cleared else 'none active'}."
        return f"Executed {cmd_type}."

    # ------------------------------------------------------------------
    # Prebuilt Demonstration Cases (All 6 required by prompt + PDF)
    # ------------------------------------------------------------------
    def run_demo_case(self, case_name: str, sim: CubeSatSimulator) -> CommandOutcome:
        """Execute one of the 6 prebuilt demonstration command cases."""
        now = datetime.now(timezone.utc)

        if case_name == "ACCEPTED":
            env = self.build_signed_envelope(
                command_type="SET_SAFE_MODE",
                operator_role="OPERATOR",
                parameters={"reason": "Routine safe-mode transition"},
                issued_at=now,
            )
            return self.process_command(env, sim, case_label="ACCEPTED", now_utc=now)

        elif case_name == "EXPIRED":
            stale_time = now - timedelta(seconds=COMMAND_FRESHNESS_WINDOW_SEC + 185)
            env = self.build_signed_envelope(
                command_type="SET_SAFE_MODE",
                operator_role="OPERATOR",
                parameters={"reason": "Delayed uplink packet"},
                issued_at=stale_time,
            )
            return self.process_command(env, sim, case_label="EXPIRED", now_utc=now)

        elif case_name == "ALTERED":
            # F-06 Tampered command: alter command body AFTER signing
            env = self.build_signed_envelope(
                command_type="SET_SAFE_MODE",
                operator_role="OPERATOR",
                parameters={"reason": "Legitimate safe mode"},
                issued_at=now,
            )
            # Tamper payload without re-signing
            env["payload"]["command_type"] = "CLEAR_FAULTS"
            env["payload"]["operator_role"] = "FLIGHT_DIRECTOR"
            return self.process_command(env, sim, case_label="ALTERED (F-06)", now_utc=now)

        elif case_name == "REPEATED":
            # F-07 Replay command: resend a previously accepted command
            if self.last_valid_envelope is None:
                # Seed one valid command first or reuse seq 0
                replay_env = self.build_signed_envelope(
                    command_type="SET_SAFE_MODE",
                    operator_role="OPERATOR",
                    sequence_num=max(0, self.last_accepted_seq),
                    command_id="CMD-REPLAY-0001",
                    issued_at=now,
                )
                self.seen_command_ids.add("CMD-REPLAY-0001")
                return self.process_command(replay_env, sim, case_label="REPEATED (F-07)", now_utc=now)
            else:
                return self.process_command(self.last_valid_envelope, sim, case_label="REPEATED (F-07)", now_utc=now)

        elif case_name == "UNAUTHORIZED":
            env = self.build_signed_envelope(
                command_type="CLEAR_FAULTS",
                operator_role="VIEWER",
                parameters={},
                issued_at=now,
            )
            return self.process_command(env, sim, case_label="UNAUTHORIZED", now_utc=now)

        elif case_name == "UNSAFE":
            env = self.build_signed_envelope(
                command_type="ADJUST_THERMAL_TARGET",
                operator_role="FLIGHT_DIRECTOR",
                parameters={"offset_c": 45.0},
                issued_at=now,
            )
            return self.process_command(env, sim, case_label="UNSAFE", now_utc=now)

        raise ValueError(f"Unknown demo case: {case_name}")
