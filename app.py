"""ORBITSHIELD — Smart CubeSat Digital Twin & Mission Control.

Interactive mission-control console and guided faculty presentation built on
Python 3.11, Streamlit, NumPy, Pandas, Plotly, SQLite, and an embedded
Three.js 3D CubeSat digital twin.

EDUCATIONAL SIMULATION ONLY — Not flight software.
"""

from datetime import datetime, timezone
from typing import Dict, List
import uuid

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import streamlit.components.v1 as components

from src.command_gateway import SecureCommandGateway
from src.config import (
    CONTACT_WINDOWS_DEG,
    DEFAULT_DT_SEC,
    DEFAULT_SEED,
    ECLIPSE_DURATION_MIN,
    ECLIPSE_END_DEG,
    ECLIPSE_START_DEG,
    ORBIT_ALTITUDE_KM,
    ORBITAL_PERIOD_MIN,
    PROJECT_INFO,
    ROLE_PERMISSIONS,
    RuleThresholds,
    SUNLIGHT_INTERVAL_MIN,
)
from src.database import EventStore
from src.rule_engine import RuleEngine
from src.scene_3d import build_threejs_scene_html
from src.simulation import CubeSatSimulator, FAULT_CATALOG
from src.styles import get_mission_control_css
from src.validator import validate_telemetry


# ---------------------------------------------------------------------------
# Page Setup
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="ORBITSHIELD — Satellite Digital Twin & Mission Control",
    page_icon="🛰️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

VIEWS = [
    "1. Mission Overview",
    "2. Live Telemetry",
    "3. Orbit Simulator",
    "4. Fault Lab",
    "5. Command Center",
    "6. Event History",
]

PRESENTATION_STEPS = [
    {
        "step": 1,
        "title": "Start Mission",
        "view": "1. Mission Overview",
        "caption": (
            "Begin the deterministic 500 km circular LEO digital twin. Start the mission clock "
            "or step forward to generate timestamped subsystem telemetry."
        ),
        "action_label": "▶ Start Mission & Advance 3 Baseline Ticks",
        "action_key": "pres_step_1",
        "hint": "Drag the 3D CubeSat with your mouse to inspect the spacecraft while the mission runs.",
    },
    {
        "step": 2,
        "title": "Observe Baseline",
        "view": "2. Live Telemetry",
        "caption": (
            "Verify nominal baseline telemetry: Battery SOC (~82%), nominal temperature (~22–28 °C), "
            "sunlight solar power generation, steady bus load, and active ground-contact heartbeat."
        ),
        "action_label": "⏩ Advance 4 Nominal Ticks",
        "action_key": "pres_step_2",
        "hint": "Hover over the Plotly charts to inspect exact values and verify zero active alerts.",
    },
    {
        "step": 3,
        "title": "Inject Fault (F-01 Overheat)",
        "view": "4. Fault Lab",
        "caption": (
            "Introduce a repeatable F-01 Thermal Overheat fault. Watch the temperature climb past "
            "the warning/critical threshold and persist until the mission-aware rule engine triggers."
        ),
        "action_label": "🔥 Inject F-01 Overheat & Advance 4 Ticks",
        "action_key": "pres_step_3",
        "hint": "Notice the rule engine waits for configured persistence ticks before raising the alert.",
    },
    {
        "step": 4,
        "title": "Inspect Alert & Subsystem",
        "view": "1. Mission Overview",
        "caption": (
            "Review the active Thermal Overheat alert, see what changed, how long it persisted, "
            "and click the Thermal hotspot in the 3D CubeSat cutaway to inspect the affected subsystem."
        ),
        "action_label": "🔍 Focus Thermal Alert Details",
        "action_key": "pres_step_4",
        "hint": "Click 'Thermal' or toggle 'Illustrative Cutaway' inside the 3D viewport below.",
    },
    {
        "step": 5,
        "title": "Review Simulated Command Outcome",
        "view": "5. Command Center",
        "caption": (
            "Test the 6-gate HMAC-SHA256 Secure Command Gateway. Run a tampered command (F-06) "
            "to see cryptographic rejection, then send an accepted SET_SAFE_MODE command."
        ),
        "action_label": "🛡️ Run Tampered (F-06) + Accepted Safe Mode Demo",
        "action_key": "pres_step_5",
        "hint": "Every command is checked independently across Integrity, Freshness, Anti-Replay, Role, and Safety.",
    },
    {
        "step": 6,
        "title": "Review Event History",
        "view": "6. Event History",
        "caption": (
            "Inspect the complete SQLite audit trail: mission start, F-01 fault injection, "
            "R-01 overheat alert, rejected/accepted command outcomes, and exportable CSV evidence."
        ),
        "action_label": "📋 Refresh & Filter Current Run Evidence",
        "action_key": "pres_step_6",
        "hint": "Use Export CSV to download traceable evidence for faculty evaluation.",
    },
]


# ---------------------------------------------------------------------------
# Unified Shared State Initialization
# ---------------------------------------------------------------------------
def _new_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    short = uuid.uuid4().hex[:4].upper()
    return f"RUN-{stamp}-{short}"


def init_app_state() -> None:
    if "initialized" in st.session_state:
        return

    store = EventStore("orbitshield_events.db")
    run_id = _new_run_id()
    sim = CubeSatSimulator(run_id=run_id, seed=DEFAULT_SEED)
    thresholds = RuleThresholds()
    rules = RuleEngine(thresholds=thresholds)
    gateway = SecureCommandGateway()

    store.create_run(run_id, seed=DEFAULT_SEED)
    snap = sim.generate_snapshot()
    validate_telemetry(snap)
    store.log_telemetry(snap)
    store.log_event(
        run_id=run_id,
        timestamp_utc=snap.timestamp_utc,
        tick=0,
        event_type="MISSION",
        severity="INFO",
        subsystem="Mission Control",
        title="Baseline Mission Initialized",
        detail="500 km circular LEO digital twin initialized at known repeatable baseline.",
    )

    st.session_state.initialized = True
    st.session_state.store = store
    st.session_state.sim = sim
    st.session_state.thresholds = thresholds
    st.session_state.rules = rules
    st.session_state.gateway = gateway

    st.session_state.screen = "opening"          # "opening" or "console"
    st.session_state.active_view = VIEWS[0]
    st.session_state.presentation_mode = False
    st.session_state.presentation_step = 0       # 0-indexed into PRESENTATION_STEPS
    st.session_state.fullscreen_mode = False

    st.session_state.sim_running = False
    st.session_state.sim_speed = 1.0             # 1x, 2x, 4x, 8x
    st.session_state.last_command_outcome = None
    st.session_state.scene_revision = 0          # Bumped only on explicit state/fault changes


def advance_simulation(n_ticks: int = 1) -> None:
    """Advance shared digital twin state, validate, evaluate rules, and persist to SQLite."""
    sim: CubeSatSimulator = st.session_state.sim
    rules: RuleEngine = st.session_state.rules
    store: EventStore = st.session_state.store

    dt_sec = DEFAULT_DT_SEC * float(st.session_state.sim_speed)
    for _ in range(n_ticks):
        rec = sim.step(dt_sec=dt_sec)
        validate_telemetry(rec)
        store.log_telemetry(rec)
        new_alerts, cleared_alerts = rules.evaluate(rec)
        for a in new_alerts:
            store.log_alert(a)
        for c in cleared_alerts:
            store.log_alert(c)


def reset_to_baseline(note: str = "Demo baseline restored") -> None:
    """Restore a known, repeatable baseline run without losing prior SQLite runs."""
    run_id = _new_run_id()
    sim: CubeSatSimulator = st.session_state.sim
    rules: RuleEngine = st.session_state.rules
    gateway: SecureCommandGateway = st.session_state.gateway
    store: EventStore = st.session_state.store

    snap = sim.reset_baseline(run_id)
    rules.reset()
    gateway.reset()
    st.session_state.sim_running = False
    st.session_state.last_command_outcome = None
    st.session_state.scene_revision += 1

    store.create_run(run_id, seed=sim.seed, notes=note)
    validate_telemetry(snap)
    store.log_telemetry(snap)
    store.log_event(
        run_id=run_id,
        timestamp_utc=snap.timestamp_utc,
        tick=0,
        event_type="MISSION",
        severity="INFO",
        subsystem="Mission Control",
        title="Demo Reset — Baseline Restored",
        detail=f"{note}. Seed={sim.seed}, SOC={snap.battery_soc_pct}%, Temp={snap.temperature_c}°C.",
    )


def inject_fault_and_log(fault_id: str) -> str:
    sim: CubeSatSimulator = st.session_state.sim
    store: EventStore = st.session_state.store
    ok, msg = sim.inject_fault(fault_id)
    if ok:
        rec = sim.last_record or sim.generate_snapshot()
        store.log_event(
            run_id=sim.run_id,
            timestamp_utc=rec.timestamp_utc,
            tick=sim.tick,
            event_type="FAULT",
            severity="WARNING",
            subsystem=FAULT_CATALOG[fault_id]["subsystem"],
            title=f"Fault Injected: {fault_id} {FAULT_CATALOG[fault_id]['name']}",
            detail=FAULT_CATALOG[fault_id]["summary"],
            metadata={"fault_id": fault_id},
        )
        st.session_state.scene_revision += 1
    return msg


def clear_fault_and_log(fault_id: str) -> str:
    sim: CubeSatSimulator = st.session_state.sim
    store: EventStore = st.session_state.store
    ok, msg = sim.clear_fault(fault_id)
    if ok:
        rec = sim.last_record or sim.generate_snapshot()
        store.log_event(
            run_id=sim.run_id,
            timestamp_utc=rec.timestamp_utc,
            tick=sim.tick,
            event_type="FAULT",
            severity="INFO",
            subsystem=FAULT_CATALOG[fault_id]["subsystem"],
            title=f"Fault Cleared: {fault_id} {FAULT_CATALOG[fault_id]['name']}",
            detail=f"Operator cleared {fault_id}. Alert will clear once hysteresis condition is met.",
            metadata={"fault_id": fault_id},
        )
        st.session_state.scene_revision += 1
    return msg


def format_met(seconds: float) -> str:
    total = int(seconds)
    hrs = total // 3600
    mins = (total % 3600) // 60
    secs = total % 60
    return f"T+{hrs:02d}:{mins:02d}:{secs:02d}"


def health_badge_html(health: str) -> str:
    cls = {"NOMINAL": "badge-ok", "WARNING": "badge-warn", "CRITICAL": "badge-crit"}.get(health, "badge-cyan")
    return f'<span class="badge {cls}">{health}</span>'


# ---------------------------------------------------------------------------
# Keyboard Navigation Helper for Presentation Mode
# ---------------------------------------------------------------------------
def inject_presentation_keyboard_listener() -> None:
    """Allow ArrowLeft / ArrowRight navigation in Presentation Mode."""
    components.html(
        """
        <script>
        (function() {
            const doc = window.parent.document;
            if (doc._orbitshieldKeyBound) return;
            doc._orbitshieldKeyBound = true;
            doc.addEventListener('keydown', function(e) {
                if (e.target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
                const btns = Array.from(doc.querySelectorAll('button'));
                if (e.key === 'ArrowRight') {
                    const nextBtn = btns.find(b => b.innerText && b.innerText.includes('Next →'));
                    if (nextBtn && !nextBtn.disabled) nextBtn.click();
                } else if (e.key === 'ArrowLeft') {
                    const prevBtn = btns.find(b => b.innerText && b.innerText.includes('← Previous'));
                    if (prevBtn && !prevBtn.disabled) prevBtn.click();
                }
            });
        })();
        </script>
        """,
        height=0,
    )


# ---------------------------------------------------------------------------
# OPENING SCENE
# ---------------------------------------------------------------------------
def render_opening_scene() -> None:
    sim: CubeSatSimulator = st.session_state.sim
    rec = sim.last_record or sim.generate_snapshot()

    st.markdown(
        f"""
        <div class="opening-hero-box">
            <div class="os-disclaimer-pill" style="display:inline-block;margin-bottom:10px;">
                {PROJECT_INFO["disclaimer"]}
            </div>
            <div class="opening-title">{PROJECT_INFO["name"]}</div>
            <div class="opening-sub">{PROJECT_INFO["subtitle"]}</div>
            <div class="opening-project-line">{PROJECT_INFO["full_title"]}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c_pad1, c_act1, c_act2, c_pad2 = st.columns([1.4, 1.5, 1.5, 1.4])
    with c_act1:
        if st.button("▶ Start guided presentation", type="primary", use_container_width=True):
            st.session_state.screen = "console"
            st.session_state.presentation_mode = True
            st.session_state.presentation_step = 0
            st.session_state.active_view = PRESENTATION_STEPS[0]["view"]
            st.rerun()
    with c_act2:
        if st.button("🛰️ Open mission console", use_container_width=True):
            st.session_state.screen = "console"
            st.session_state.presentation_mode = False
            st.session_state.active_view = VIEWS[0]
            st.rerun()

    # Full-width cinematic 3D Earth + Orbit + CubeSat scene
    html_3d = build_threejs_scene_html(
        telemetry=rec.to_dict(),
        active_alerts=[],
        mode="opening",
        default_preset="orbit",
        sim_running=True,
        sim_speed=1.0,
        height_px=490,
    )
    components.html(html_3d, height=495)

    # Compact Project Credits Footer
    guide = PROJECT_INFO["faculty_guide"]
    team_names = " · ".join(m["name"] for m in PROJECT_INFO["team"])
    st.markdown(
        f"""
        <div class="os-card" style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;padding:12px 18px;">
            <div>
                <span class="os-card-label" style="margin-right:8px;">Faculty Guide:</span>
                <strong>{guide["name"]}</strong> ({guide["department"]}, {guide["email"]})
            </div>
            <div style="font-size:0.86rem;color:#CBD5E1;">
                <span class="os-card-label" style="margin-right:8px;">Project Team:</span>{team_names}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# TOP HEADER & PRESENTATION BAR
# ---------------------------------------------------------------------------
def render_top_chrome() -> None:
    sim: CubeSatSimulator = st.session_state.sim
    rules: RuleEngine = st.session_state.rules
    health = rules.overall_health()

    st.markdown(
        f"""
        <div class="os-topbar">
            <div class="os-brand">
                <span class="os-brand-title">ORBITSHIELD</span>
                <span class="os-brand-sub">Satellite Digital Twin & Mission Control</span>
                {health_badge_html(health)}
            </div>
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                <span class="badge badge-cyan">RUN: {sim.run_id}</span>
                <span class="os-disclaimer-pill">EDUCATIONAL SIMULATION — NOT FLIGHT SOFTWARE</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Navigation + Global Mode Controls
    nav_cols = st.columns([5.2, 1.35, 1.25, 1.15, 0.95])
    with nav_cols[0]:
        selected = st.radio(
            "Operator Views",
            VIEWS,
            index=VIEWS.index(st.session_state.active_view),
            horizontal=True,
            label_visibility="collapsed",
        )
        if selected != st.session_state.active_view:
            st.session_state.active_view = selected
            st.rerun()
    with nav_cols[1]:
        if st.session_state.presentation_mode:
            if st.button("Free Exploration", use_container_width=True, help="Exit guided mode without resetting mission"):
                st.session_state.presentation_mode = False
                st.rerun()
        else:
            if st.button("Guided Walkthrough", use_container_width=True):
                st.session_state.presentation_mode = True
                st.session_state.active_view = PRESENTATION_STEPS[st.session_state.presentation_step]["view"]
                st.rerun()
    with nav_cols[2]:
        fs_label = "Exit Full-Screen" if st.session_state.fullscreen_mode else "Full-Screen"
        if st.button(fs_label, use_container_width=True):
            st.session_state.fullscreen_mode = not st.session_state.fullscreen_mode
            st.rerun()
    with nav_cols[3]:
        if st.button("Demo Reset", use_container_width=True, help="Restore known repeatable baseline"):
            reset_to_baseline("Manual Demo Reset triggered")
            st.rerun()
    with nav_cols[4]:
        if st.button("Opening", use_container_width=True, help="Return to cinematic opening scene"):
            st.session_state.screen = "opening"
            st.rerun()


def render_presentation_bar() -> None:
    if not st.session_state.presentation_mode:
        return

    inject_presentation_keyboard_listener()
    idx = st.session_state.presentation_step
    step_cfg = PRESENTATION_STEPS[idx]

    st.markdown(
        f"""
        <div class="os-presenter-bar">
            <div class="os-presenter-step">
                GUIDED PRESENTATION — STEP {step_cfg["step"]} OF {len(PRESENTATION_STEPS)}: {step_cfg["title"].upper()}
            </div>
            <div class="os-presenter-caption">{step_cfg["caption"]}</div>
            <div class="os-presenter-hint">💡 {step_cfg["hint"]} · Use <b>← / →</b> arrow keys or buttons to navigate.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns([1.2, 2.8, 1.2, 1.4])
    with c1:
        if st.button("← Previous", disabled=(idx == 0), use_container_width=True):
            st.session_state.presentation_step -= 1
            st.session_state.active_view = PRESENTATION_STEPS[st.session_state.presentation_step]["view"]
            st.rerun()
    with c2:
        if st.button(step_cfg["action_label"], type="primary", use_container_width=True, key=step_cfg["action_key"]):
            _execute_presentation_step_action(step_cfg["step"])
            st.rerun()
    with c3:
        if st.button("Next →", disabled=(idx == len(PRESENTATION_STEPS) - 1), use_container_width=True):
            st.session_state.presentation_step += 1
            st.session_state.active_view = PRESENTATION_STEPS[st.session_state.presentation_step]["view"]
            st.rerun()
    with c4:
        if st.button("Switch to Free Exploration", use_container_width=True):
            st.session_state.presentation_mode = False
            st.rerun()


def _execute_presentation_step_action(step_num: int) -> None:
    sim: CubeSatSimulator = st.session_state.sim
    gw: SecureCommandGateway = st.session_state.gateway
    store: EventStore = st.session_state.store

    if step_num == 1:
        st.session_state.sim_running = True
        advance_simulation(3)
        st.session_state.scene_revision += 1
    elif step_num == 2:
        advance_simulation(4)
        st.session_state.scene_revision += 1
    elif step_num == 3:
        inject_fault_and_log("F-01")
        advance_simulation(4)
        st.session_state.scene_revision += 1
    elif step_num == 4:
        st.session_state.active_view = "1. Mission Overview"
        st.session_state.scene_revision += 1
    elif step_num == 5:
        out_tampered = gw.run_demo_case("ALTERED", sim)
        store.log_command(out_tampered, sim.tick)
        out_accepted = gw.run_demo_case("ACCEPTED", sim)
        store.log_command(out_accepted, sim.tick)
        st.session_state.last_command_outcome = out_accepted
        advance_simulation(1)
        st.session_state.scene_revision += 1
    elif step_num == 6:
        st.session_state.active_view = "6. Event History"


# ---------------------------------------------------------------------------
# LIVE AUTO-TICKING TELEMETRY FRAGMENT (Isolated from 3D Scene so camera never resets!)
# ---------------------------------------------------------------------------
@st.fragment(run_every=1.5)
def live_overview_metrics_fragment() -> None:
    if st.session_state.sim_running:
        advance_simulation(1)

    sim: CubeSatSimulator = st.session_state.sim
    rules: RuleEngine = st.session_state.rules
    rec = sim.last_record or sim.generate_snapshot()
    health = rules.overall_health()

    # Mission Clock & Top Telemetry Strip
    m1, m2, m3, m4, m5, m6 = st.columns(6)
    m1.metric("Mission Clock", format_met(rec.mission_elapsed_sec), f"Orbit #{rec.orbit_number} · Tick {rec.tick}")
    m2.metric("Battery SOC", f"{rec.battery_soc_pct:.1f}%", f"{rec.battery_voltage_v:.2f} V")
    m3.metric("Temperature", f"{rec.temperature_c:.1f} °C", "F-05 FROZEN" if "F-05" in rec.active_faults else ("SUNLIGHT" if rec.sunlight else "ECLIPSE"))
    m4.metric("Solar Power", f"{rec.solar_power_w:.1f} W", "SUNLIGHT" if rec.sunlight else "ECLIPSE (0 W)")
    m5.metric("Electrical Load", f"{rec.load_power_w:.1f} W", f"Net {rec.net_power_w:+.1f} W")
    m6.metric("Comms Link", rec.comm_status, "IN PASS" if rec.in_contact_window else "OUT OF PASS")

    # Subsystem Health Cards + Active Alerts
    left_c, right_c = st.columns([1.35, 1.0])
    with left_c:
        st.markdown("#### Subsystem Telemetry Cards")
        sc1, sc2 = st.columns(2)
        with sc1:
            bat_cls = "os-card-crit" if "R-02" in rules.active_alerts else ("os-card-warn" if "R-04" in rules.active_alerts else "os-card-ok")
            st.markdown(
                f"""
                <div class="os-card {bat_cls}">
                    <div class="os-card-label">Electrical Power & Battery (EPS)</div>
                    <div class="os-card-val">{rec.battery_soc_pct:.1f}% <span style="font-size:1rem;color:#94A8C4;">({rec.battery_voltage_v:.2f} V)</span></div>
                    <div class="os-card-sub">Solar: <b>{rec.solar_power_w:.1f} W</b> · Load: <b>{rec.load_power_w:.1f} W</b> · Mode: <b>{rec.mission_mode}</b></div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            comm_cls = "os-card-crit" if "R-03" in rules.active_alerts else "os-card-ok"
            st.markdown(
                f"""
                <div class="os-card {comm_cls}">
                    <div class="os-card-label">Communications Subsystem</div>
                    <div class="os-card-val">{rec.comm_status}</div>
                    <div class="os-card-sub">Contact Window: <b>{"ACTIVE PASS" if rec.in_contact_window else "STANDBY"}</b> · Heartbeat: <b>{"OK" if rec.heartbeat_ok else "NONE"}</b></div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with sc2:
            th_cls = "os-card-crit" if ("R-01" in rules.active_alerts and rules.active_alerts["R-01"].severity == "CRITICAL") else ("os-card-warn" if ("R-01" in rules.active_alerts or "R-05" in rules.active_alerts) else "os-card-ok")
            st.markdown(
                f"""
                <div class="os-card {th_cls}">
                    <div class="os-card-label">Thermal Control & Sensors</div>
                    <div class="os-card-val">{rec.temperature_c:.1f} °C</div>
                    <div class="os-card-sub">Heater: <b>{"ON" if rec.heater_active else "OFF"}</b> · Payload: <b>{"ON" if rec.payload_active else "OFF"}</b> · Thermal Offset: <b>{sim.thermal_target_offset_c:+.1f} °C</b></div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            orb_sub = f"Phase {rec.orbit_phase_deg:.1f}° · {'Sunlight' if rec.sunlight else 'Eclipse'}"
            st.markdown(
                f"""
                <div class="os-card os-card-ok">
                    <div class="os-card-label">Orbit & Attitude (500 km LEO)</div>
                    <div class="os-card-val">Orbit #{rec.orbit_number}</div>
                    <div class="os-card-sub">{orb_sub} · Overall Health: <b>{health}</b></div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with right_c:
        st.markdown("#### Active Alerts")
        if not rules.active_alerts:
            st.markdown(
                """
                <div class="os-card os-card-ok">
                    <div class="os-card-label">Rule Engine Status</div>
                    <div class="os-card-val" style="font-size:1.2rem;color:#34D399;">ALL SUBSYSTEMS NOMINAL</div>
                    <div class="os-card-sub">No active anomalies. Inject a fault in the Fault Lab to test mission-aware detection.</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            for alert in rules.active_alerts.values():
                cls = "os-card-crit" if alert.severity == "CRITICAL" else "os-card-warn"
                b_cls = "badge-crit" if alert.severity == "CRITICAL" else "badge-warn"
                st.markdown(
                    f"""
                    <div class="os-card {cls}">
                        <div style="display:flex;justify-content:space-between;align-items:center;">
                            <strong>[{alert.rule_id}] {alert.title}</strong>
                            <span class="badge {b_cls}">{alert.severity}</span>
                        </div>
                        <div class="os-card-sub">
                            <b>What changed:</b> {alert.what_changed}<br/>
                            <b>Persisted:</b> {alert.persistence_ticks} ticks (since tick {alert.triggered_tick})<br/>
                            <b>Clears when:</b> {alert.clear_condition}<br/>
                            <b>Action:</b> {alert.recommendation}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )


# ---------------------------------------------------------------------------
# VIEW 1: MISSION OVERVIEW
# ---------------------------------------------------------------------------
def render_view_overview() -> None:
    sim: CubeSatSimulator = st.session_state.sim
    rules: RuleEngine = st.session_state.rules
    rec = sim.last_record or sim.generate_snapshot()

    # Simulation Control Bar
    ctrl1, ctrl2, ctrl3, ctrl4, ctrl5, ctrl6 = st.columns([1.15, 1.15, 1.2, 1.35, 1.5, 1.25])
    with ctrl1:
        if st.button("▶ Start Mission", type="primary", disabled=st.session_state.sim_running, use_container_width=True):
            st.session_state.sim_running = True
            advance_simulation(1)
            st.session_state.scene_revision += 1
            st.rerun()
    with ctrl2:
        if st.button("⏸ Pause", disabled=not st.session_state.sim_running, use_container_width=True):
            st.session_state.sim_running = False
            st.session_state.scene_revision += 1
            st.rerun()
    with ctrl3:
        if st.button("⏩ Step +5 Ticks", use_container_width=True):
            advance_simulation(5)
            st.session_state.scene_revision += 1
            st.rerun()
    with ctrl4:
        if st.button("↺ Reset Mission", use_container_width=True):
            reset_to_baseline("Mission Overview reset")
            st.rerun()
    with ctrl5:
        speed = st.select_slider(
            "Sim Speed",
            options=[1.0, 2.0, 4.0, 8.0],
            value=st.session_state.sim_speed,
            format_func=lambda x: f"Speed: {int(x)}x ({int(x)} min/tick)",
            label_visibility="collapsed",
        )
        if speed != st.session_state.sim_speed:
            st.session_state.sim_speed = speed
    with ctrl6:
        if st.button("🔄 Sync 3D Telemetry", use_container_width=True, help="Push latest telemetry & alerts into 3D HUD"):
            st.session_state.scene_revision += 1
            st.rerun()

    # Interactive 3D CubeSat Scene (stays stable while live metrics fragment ticks!)
    html_3d = build_threejs_scene_html(
        telemetry=rec.to_dict(),
        active_alerts=[a.to_dict() for a in rules.active_alerts.values()],
        mode="console",
        default_preset="closeup",
        sim_running=st.session_state.sim_running,
        sim_speed=st.session_state.sim_speed,
        height_px=470,
    )
    components.html(html_3d, height=476)

    # Live Telemetry Metrics, Subsystem Cards, and Active Alerts
    live_overview_metrics_fragment()


# ---------------------------------------------------------------------------
# VIEW 2: LIVE TELEMETRY
# ---------------------------------------------------------------------------
def _plotly_dark_layout(fig: go.Figure, height: int = 320, title: str = "") -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color="#F0F6FC")),
        height=height,
        paper_bgcolor="rgba(12, 24, 41, 0.92)",
        plot_bgcolor="rgba(6, 13, 26, 0.95)",
        font=dict(color="#CBD5E1", family="Inter, sans-serif", size=12),
        margin=dict(l=48, r=24, t=42, b=38),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis=dict(gridcolor="rgba(0,212,255,0.10)", title="Simulation Tick"),
        yaxis=dict(gridcolor="rgba(0,212,255,0.10)"),
    )
    return fig


def render_view_telemetry() -> None:
    sim: CubeSatSimulator = st.session_state.sim
    store: EventStore = st.session_state.store
    th: RuleThresholds = st.session_state.thresholds

    df = store.get_telemetry_df(sim.run_id)

    top1, top2, top3 = st.columns([2.2, 1.5, 1.3])
    with top1:
        st.markdown("### Live Subsystem Telemetry")
    with top2:
        rng_opt = st.selectbox("Time Range", ["All Ticks", "Last 25 Ticks", "Last 50 Ticks", "Last 100 Ticks"], label_visibility="collapsed")
    with top3:
        csv_bytes = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇ Export Telemetry CSV",
            data=csv_bytes,
            file_name=f"orbitshield_telemetry_{sim.run_id}.csv",
            mime="text/csv",
            use_container_width=True,
        )

    if rng_opt != "All Ticks" and not df.empty:
        n_keep = int(rng_opt.split()[1])
        df_plot = df.tail(n_keep)
    else:
        df_plot = df

    if df_plot.empty:
        st.info("No telemetry recorded yet. Start or step the mission to generate telemetry.")
        return

    c1, c2 = st.columns(2)
    with c1:
        fig_bat = go.Figure()
        fig_bat.add_trace(go.Scatter(
            x=df_plot["tick"], y=df_plot["battery_soc_pct"],
            mode="lines+markers", name="Battery SOC (%)",
            line=dict(color="#10B981", width=2.6), marker=dict(size=5),
        ))
        fig_bat.add_hline(y=th.soc_warn_pct, line_dash="dash", line_color="#F59E0B", annotation_text=f"Warn {th.soc_warn_pct}%")
        fig_bat.add_hline(y=th.soc_crit_pct, line_dash="dot", line_color="#EF4444", annotation_text=f"Crit {th.soc_crit_pct}%")
        _plotly_dark_layout(fig_bat, height=310, title="Battery State of Charge (%)")
        fig_bat.update_yaxes(range=[0, 105])
        st.plotly_chart(fig_bat, use_container_width=True)

    with c2:
        fig_temp = go.Figure()
        fig_temp.add_trace(go.Scatter(
            x=df_plot["tick"], y=df_plot["temperature_c"],
            mode="lines+markers", name="Temperature (°C)",
            line=dict(color="#F59E0B", width=2.6), marker=dict(size=5),
        ))
        fig_temp.add_hline(y=th.temp_warn_c, line_dash="dash", line_color="#F59E0B", annotation_text=f"Warn {th.temp_warn_c}°C")
        fig_temp.add_hline(y=th.temp_crit_c, line_dash="dot", line_color="#EF4444", annotation_text=f"Crit {th.temp_crit_c}°C")
        _plotly_dark_layout(fig_temp, height=310, title="Spacecraft Temperature (°C)")
        st.plotly_chart(fig_temp, use_container_width=True)

    c3, c4 = st.columns(2)
    with c3:
        fig_pwr = go.Figure()
        fig_pwr.add_trace(go.Scatter(
            x=df_plot["tick"], y=df_plot["solar_power_w"],
            mode="lines+markers", name="Solar Generation (W)",
            line=dict(color="#00D4FF", width=2.5), fill="tozeroy", fillcolor="rgba(0,212,255,0.10)",
        ))
        fig_pwr.add_trace(go.Scatter(
            x=df_plot["tick"], y=df_plot["load_power_w"],
            mode="lines+markers", name="Electrical Load (W)",
            line=dict(color="#F43F5E", width=2.4),
        ))
        fig_pwr.add_hline(y=th.load_warn_w, line_dash="dash", line_color="#F59E0B", annotation_text=f"Load Warn {th.load_warn_w}W")
        _plotly_dark_layout(fig_pwr, height=310, title="Solar Generation vs. Electrical Load (W)")
        st.plotly_chart(fig_pwr, use_container_width=True)

    with c4:
        status_map = {"DROPOUT": 0, "STANDBY": 1, "NOMINAL": 2}
        y_comm = [status_map.get(s, 1) for s in df_plot["comm_status"]]
        fig_comm = go.Figure()
        fig_comm.add_trace(go.Scatter(
            x=df_plot["tick"], y=y_comm,
            mode="lines+markers", name="Comm Status",
            line=dict(color="#38BDF8", width=2.5, shape="hv"),
            marker=dict(
                size=7,
                color=["#EF4444" if v == 0 else ("#94A3B8" if v == 1 else "#10B981") for v in y_comm],
            ),
            text=df_plot["comm_status"],
            hovertemplate="Tick %{x}<br>Status: %{text}<extra></extra>",
        ))
        _plotly_dark_layout(fig_comm, height=310, title="Communications Link Status")
        fig_comm.update_yaxes(
            tickvals=[0, 1, 2],
            ticktext=["DROPOUT", "STANDBY", "NOMINAL"],
            range=[-0.3, 2.4],
        )
        st.plotly_chart(fig_comm, use_container_width=True)

    with st.expander("Inspect Raw Canonical Telemetry Table", expanded=False):
        st.dataframe(df_plot.iloc[::-1], use_container_width=True, hide_index=True)


# ---------------------------------------------------------------------------
# VIEW 3: ORBIT SIMULATOR
# ---------------------------------------------------------------------------
def render_view_orbit() -> None:
    sim: CubeSatSimulator = st.session_state.sim
    rules: RuleEngine = st.session_state.rules
    rec = sim.last_record or sim.generate_snapshot()
    cd = sim.next_event_countdowns()

    st.markdown("### 500 km Circular LEO Orbit Simulator")

    o1, o2, o3, o4, o5 = st.columns(5)
    o1.metric("Altitude / Period", f"{ORBIT_ALTITUDE_KM:.0f} km", f"{ORBITAL_PERIOD_MIN:.2f} min")
    o2.metric("Orbit Phase", f"{rec.orbit_phase_deg:.1f}°", f"Orbit #{rec.orbit_number}")
    o3.metric("Illumination", "SUNLIGHT" if rec.sunlight else "ECLIPSE", f"{cd['solar_label']}: {cd['solar_min']} min")
    o4.metric("Ground Contact", "ACTIVE PASS" if rec.in_contact_window else "OUT OF PASS", f"{cd['contact_label']}: {cd['contact_min']} min")
    o5.metric("Sunlight / Eclipse", f"{SUNLIGHT_INTERVAL_MIN:.2f}m", f"Eclipse {ECLIPSE_DURATION_MIN:.2f}m")

    c_left, c_right = st.columns([1.35, 1.0])
    with c_left:
        html_3d = build_threejs_scene_html(
            telemetry=rec.to_dict(),
            active_alerts=[a.to_dict() for a in rules.active_alerts.values()],
            mode="console",
            default_preset="orbit",
            sim_running=st.session_state.sim_running,
            sim_speed=st.session_state.sim_speed,
            height_px=470,
        )
        components.html(html_3d, height=476)

    with c_right:
        # 2D Engineering Orbital Phase Diagram (Zero-beta cylindrical shadow + Contact Windows)
        angles = np.linspace(0, 360, 361)
        rad = np.deg2rad(angles)
        r_orbit = 1.0

        fig = go.Figure()
        # Full orbit ring
        fig.add_trace(go.Scatter(
            x=r_orbit * np.cos(rad), y=r_orbit * np.sin(rad),
            mode="lines", name="Sunlight Arc",
            line=dict(color="#FDE047", width=3),
        ))
        # Eclipse arc
        ecl_ang = np.linspace(ECLIPSE_START_DEG, ECLIPSE_END_DEG, 120)
        fig.add_trace(go.Scatter(
            x=r_orbit * np.cos(np.deg2rad(ecl_ang)),
            y=r_orbit * np.sin(np.deg2rad(ecl_ang)),
            mode="lines", name="Eclipse Shadow",
            line=dict(color="#3B82F6", width=6),
        ))
        # Scheduled Virtual Contact Windows
        for idx, (s_deg, e_deg) in enumerate(CONTACT_WINDOWS_DEG):
            cw_ang = np.linspace(s_deg, e_deg, 60)
            fig.add_trace(go.Scatter(
                x=1.08 * np.cos(np.deg2rad(cw_ang)),
                y=1.08 * np.sin(np.deg2rad(cw_ang)),
                mode="lines", name=f"Contact Pass {idx+1} ({int(s_deg)}°–{int(e_deg)}°)",
                line=dict(color="#10B981", width=5),
            ))
        # Earth circle
        e_ang = np.linspace(0, 2 * np.pi, 100)
        fig.add_trace(go.Scatter(
            x=0.62 * np.cos(e_ang), y=0.62 * np.sin(e_ang),
            fill="toself", fillcolor="rgba(14, 77, 130, 0.75)",
            line=dict(color="#00D4FF", width=1.5), name="Earth (R=6378 km)",
        ))
        # Satellite marker
        sat_r = np.deg2rad(rec.orbit_phase_deg)
        fig.add_trace(go.Scatter(
            x=[r_orbit * np.cos(sat_r)], y=[r_orbit * np.sin(sat_r)],
            mode="markers+text", name="ORBITSHIELD CubeSat",
            marker=dict(size=14, color="#00D4FF", line=dict(color="#FFFFFF", width=2)),
            text=["SAT"], textposition="top center", textfont=dict(color="#FFFFFF", size=12),
        ))

        fig.update_layout(
            title=dict(text="Orbital Phase, Eclipse Zone & Contact Windows", font=dict(size=15, color="#F0F6FC")),
            height=470,
            paper_bgcolor="rgba(12, 24, 41, 0.92)",
            plot_bgcolor="rgba(6, 13, 26, 0.95)",
            font=dict(color="#CBD5E1"),
            xaxis=dict(range=[-1.35, 1.35], showgrid=False, zeroline=False, visible=False, scaleanchor="y"),
            yaxis=dict(range=[-1.35, 1.35], showgrid=False, zeroline=False, visible=False),
            legend=dict(orientation="h", y=-0.12, x=0.5, xanchor="center", font=dict(size=11)),
            margin=dict(l=16, r=16, t=44, b=52),
            annotations=[
                dict(x=1.22, y=0.0, text="☀ SUN", showarrow=False, font=dict(color="#FDE047", size=12)),
                dict(x=-1.18, y=0.0, text="ECLIPSE", showarrow=False, font=dict(color="#93C5FD", size=11)),
            ],
        )
        st.plotly_chart(fig, use_container_width=True)

    # Quick step to next eclipse or contact for classroom demonstration
    b1, b2, b3 = st.columns(3)
    with b1:
        if st.button("⏩ Advance +5 Ticks", use_container_width=True):
            advance_simulation(5)
            st.session_state.scene_revision += 1
            st.rerun()
    with b2:
        if st.button("🌒 Jump to Eclipse Entry", use_container_width=True):
            # Step deterministically until inside eclipse
            for _ in range(100):
                advance_simulation(1)
                if not sim.last_record.sunlight:
                    break
            st.session_state.scene_revision += 1
            st.rerun()
    with b3:
        if st.button("📡 Jump to Ground Contact Window", use_container_width=True):
            for _ in range(100):
                advance_simulation(1)
                if sim.last_record.in_contact_window:
                    break
            st.session_state.scene_revision += 1
            st.rerun()


# ---------------------------------------------------------------------------
# VIEW 4: FAULT LAB
# ---------------------------------------------------------------------------
def render_view_fault_lab() -> None:
    sim: CubeSatSimulator = st.session_state.sim
    rules: RuleEngine = st.session_state.rules
    th: RuleThresholds = st.session_state.thresholds

    h1, h2, h3 = st.columns([2.6, 1.2, 1.2])
    with h1:
        st.markdown("### Repeatable Fault Injection Lab (F-01 to F-05)")
    with h2:
        if st.button("⏩ Advance +3 Ticks", type="primary", use_container_width=True):
            advance_simulation(3)
            st.session_state.scene_revision += 1
            st.rerun()
    with h3:
        if st.button("🧹 Clear All Faults", use_container_width=True):
            for fid in list(sim.active_faults):
                clear_fault_and_log(fid)
            st.rerun()

    # 5 Repeatable Fault Cards
    fault_cols = st.columns(5)
    for idx, (fid, meta) in enumerate(FAULT_CATALOG.items()):
        is_active = fid in sim.active_faults
        with fault_cols[idx]:
            cls = "os-card-crit" if is_active else "os-card-ok"
            status_badge = '<span class="badge badge-crit">INJECTED</span>' if is_active else '<span class="badge badge-ok">INACTIVE</span>'
            st.markdown(
                f"""
                <div class="os-card {cls}" style="min-height:175px;">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                        <span class="mono" style="font-weight:700;color:#00D4FF;">{fid}</span>
                        {status_badge}
                    </div>
                    <div style="font-weight:700;font-size:1.05rem;color:#FFFFFF;margin-bottom:6px;">{meta["name"]}</div>
                    <div style="font-size:0.82rem;color:#CBD5E1;line-height:1.35;">{meta["summary"]}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if not is_active:
                if st.button(f"Inject {fid}", key=f"inj_{fid}", use_container_width=True):
                    inject_fault_and_log(fid)
                    st.rerun()
            else:
                if st.button(f"Clear {fid}", key=f"clr_{fid}", use_container_width=True):
                    clear_fault_and_log(fid)
                    st.rerun()

    st.markdown("---")
    st.markdown("#### Mission-Aware Rule Engine Diagnostics")

    # Show active alerts with What Changed, Rule Triggered, Persistence, and Clear Condition
    if rules.active_alerts:
        for alert in rules.active_alerts.values():
            cls = "os-card-crit" if alert.severity == "CRITICAL" else "os-card-warn"
            st.markdown(
                f"""
                <div class="os-card {cls}">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <span style="font-size:1.08rem;font-weight:700;">Rule {alert.rule_id} Triggered — {alert.title} ({alert.subsystem})</span>
                        <span class="badge {'badge-crit' if alert.severity == 'CRITICAL' else 'badge-warn'}">{alert.severity} · Persisted {alert.persistence_ticks} ticks</span>
                    </div>
                    <div class="os-card-sub" style="margin-top:8px;">
                        <b>What changed:</b> {alert.what_changed}<br/>
                        <b>Why it triggered:</b> {alert.explanation}<br/>
                        <b>What clears the alert:</b> {alert.clear_condition}<br/>
                        <b>Operator recommendation:</b> {alert.recommendation}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    else:
        st.info("No rules currently triggered. Inject a fault above and advance 2–4 ticks to observe persistence & rule triggering.")

    # Persistence counter readout table
    p_df = pd.DataFrame([
        {"Rule": "R-01 Overheat", "Subsystem": "Thermal", "Trigger Threshold": f">= {th.temp_warn_c}°C (Crit {th.temp_crit_c}°C)", "Hysteresis Clear": f"< {th.temp_clear_c}°C", "Required Persistence": f"{th.temp_persistence} ticks", "Current Counter": rules.persistence["R-01"], "State": "ACTIVE" if "R-01" in rules.active_alerts else "NOMINAL"},
        {"Rule": "R-02 Low Battery", "Subsystem": "Battery", "Trigger Threshold": f"<= {th.soc_warn_pct}% (Crit {th.soc_crit_pct}%)", "Hysteresis Clear": f"> {th.soc_clear_pct}%", "Required Persistence": f"{th.soc_persistence} ticks", "Current Counter": rules.persistence["R-02"], "State": "ACTIVE" if "R-02" in rules.active_alerts else "NOMINAL"},
        {"Rule": "R-03 Comm Dropout", "Subsystem": "Communications", "Trigger Threshold": "Missed heartbeat in contact", "Hysteresis Clear": "Valid heartbeat", "Required Persistence": f"{th.comm_missed_samples} samples", "Current Counter": rules.persistence["R-03"], "State": "ACTIVE" if "R-03" in rules.active_alerts else "NOMINAL"},
        {"Rule": "R-04 Excess Load", "Subsystem": "Power", "Trigger Threshold": f">= {th.load_warn_w}W (Crit {th.load_crit_w}W)", "Hysteresis Clear": f"< {th.load_clear_w}W", "Required Persistence": f"{th.load_persistence} ticks", "Current Counter": rules.persistence["R-04"], "State": "ACTIVE" if "R-04" in rules.active_alerts else "NOMINAL"},
        {"Rule": "R-05 Stuck Sensor", "Subsystem": "Sensors", "Trigger Threshold": "Zero temp change across ticks", "Hysteresis Clear": "Normal temp variation", "Required Persistence": f"{th.stuck_samples} samples", "Current Counter": rules.persistence["R-05"], "State": "ACTIVE" if "R-05" in rules.active_alerts else "NOMINAL"},
    ])
    st.dataframe(p_df, use_container_width=True, hide_index=True)

    # Configurable Thresholds, Persistence & Hysteresis
    with st.expander("⚙️ Configure Detection Thresholds, Persistence & Hysteresis", expanded=False):
        tc1, tc2, tc3 = st.columns(3)
        with tc1:
            th.temp_warn_c = st.slider("Overheat Warning (°C)", 32.0, 55.0, float(th.temp_warn_c), 1.0)
            th.temp_clear_c = st.slider("Overheat Hysteresis Clear (°C)", 25.0, 48.0, float(th.temp_clear_c), 1.0)
            th.temp_persistence = st.slider("Overheat Persistence (ticks)", 1, 5, int(th.temp_persistence))
        with tc2:
            th.soc_warn_pct = st.slider("Low Battery Warning (%)", 20.0, 50.0, float(th.soc_warn_pct), 1.0)
            th.soc_clear_pct = st.slider("Low Battery Clear (%)", 25.0, 60.0, float(th.soc_clear_pct), 1.0)
            th.comm_missed_samples = st.slider("Comm Dropout Missed Samples", 2, 6, int(th.comm_missed_samples))
        with tc3:
            th.load_warn_w = st.slider("Excess Load Warning (W)", 9.0, 16.0, float(th.load_warn_w), 0.5)
            th.load_clear_w = st.slider("Excess Load Clear (W)", 7.5, 14.0, float(th.load_clear_w), 0.5)
            th.stuck_samples = st.slider("Stuck Sensor Samples", 2, 8, int(th.stuck_samples))


# ---------------------------------------------------------------------------
# VIEW 5: SECURE COMMAND CENTER
# ---------------------------------------------------------------------------
def render_view_command_center() -> None:
    sim: CubeSatSimulator = st.session_state.sim
    gw: SecureCommandGateway = st.session_state.gateway
    store: EventStore = st.session_state.store

    st.markdown("### Secure Command Center (Local-Only Educational Gateway)")
    st.caption(
        "All commands are strictly local and fictional. Each command passes through 6 independent gates: "
        "1) HMAC-SHA256 Integrity, 2) Freshness, 3) Anti-Replay, 4) Role Authorization, 5) Safety Interlocks, 6) Audit + Apply."
    )

    st.markdown("#### Prebuilt Demonstration Cases (One-Click Security Tests)")
    d1, d2, d3, d4, d5, d6 = st.columns(6)
    demo_buttons = [
        (d1, "ACCEPTED", "✅ Accepted", "Valid signed OPERATOR command"),
        (d2, "EXPIRED", "⏱️ Expired", "Stale timestamp rejected by Gate 2"),
        (d3, "ALTERED", "🧪 Altered (F-06)", "Body tampered after HMAC signing"),
        (d4, "REPEATED", "🔁 Repeated (F-07)", "Replayed sequence/ID rejected by Gate 3"),
        (d5, "UNAUTHORIZED", "🚫 Unauthorized", "VIEWER attempting restricted action"),
        (d6, "UNSAFE", "⚠️ Unsafe", "Thermal setpoint outside safe bounds"),
    ]
    for col, case_key, label, help_txt in demo_buttons:
        with col:
            if st.button(label, help=help_txt, use_container_width=True, key=f"demo_{case_key}"):
                outcome = gw.run_demo_case(case_key, sim)
                store.log_command(outcome, sim.tick)
                st.session_state.last_command_outcome = outcome
                st.session_state.scene_revision += 1
                st.rerun()

    st.markdown("---")
    c_form, c_result = st.columns([1.0, 1.35])

    with c_form:
        st.markdown("#### Manual Local Operator Command")
        role = st.selectbox("Operator Role", list(ROLE_PERMISSIONS.keys()), index=1)
        cmd_type = st.selectbox(
            "Command Action",
            [
                "SET_SAFE_MODE",
                "SET_NOMINAL_MODE",
                "TOGGLE_PAYLOAD",
                "TOGGLE_HEATER",
                "REBOOT_COMMS",
                "ADJUST_THERMAL_TARGET",
                "CLEAR_FAULTS",
            ],
        )
        params: Dict = {}
        if cmd_type == "TOGGLE_PAYLOAD":
            params["enable"] = st.checkbox("Enable Science Payload (+3.8 W)", value=not sim.payload_active)
        elif cmd_type == "TOGGLE_HEATER":
            params["enable"] = st.checkbox("Enable Thermal Heater (+2.0 W)", value=not sim.heater_active)
        elif cmd_type == "ADJUST_THERMAL_TARGET":
            params["offset_c"] = st.slider("Thermal Target Offset (°C)", -25.0, 50.0, 0.0, 5.0)

        st.caption(f"Next monotonic sequence number: **#{gw.next_sequence()}** | Current Mode: **{sim.mission_mode}**")
        if st.button("🔐 Sign (HMAC-SHA256) & Submit Command", type="primary", use_container_width=True):
            env = gw.build_signed_envelope(command_type=cmd_type, operator_role=role, parameters=params)
            outcome = gw.process_command(env, sim, case_label="MANUAL")
            store.log_command(outcome, sim.tick)
            st.session_state.last_command_outcome = outcome
            st.session_state.scene_revision += 1
            st.rerun()

    with c_result:
        st.markdown("#### Latest Command Verification Result")
        outcome = st.session_state.last_command_outcome
        if outcome is None:
            st.info("Select a prebuilt demonstration case above or submit a manual signed command to inspect the 6-gate verification pipeline.")
        else:
            card_cls = "os-card-ok" if outcome.accepted else "os-card-crit"
            badge_cls = "badge-ok" if outcome.accepted else "badge-crit"
            verdict = "ACCEPTED & APPLIED" if outcome.accepted else f"REJECTED ({outcome.failed_gate})"
            st.markdown(
                f"""
                <div class="os-card {card_cls}">
                    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
                        <strong style="font-size:1.08rem;">{outcome.command_type} — Case: {outcome.case_label}</strong>
                        <span class="badge {badge_cls}">{verdict}</span>
                    </div>
                    <div class="os-card-sub" style="margin-top:8px;">
                        <b>ID:</b> <span class="mono">{outcome.command_id}</span> · <b>Seq:</b> #{outcome.sequence_num} · <b>Role:</b> {outcome.operator_role}<br/>
                        <b>Plain-language reason:</b> {outcome.reason}<br/>
                        <b>Virtual spacecraft effect:</b> {outcome.state_effect}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            gate_boxes = []
            for g in outcome.gates:
                g_cls = "gate-pass" if g.passed else "gate-fail"
                icon = "✓ PASS" if g.passed else "✕ FAIL"
                color = "#34D399" if g.passed else "#F87171"
                gate_boxes.append(
                    f"""
                    <div class="gate-box {g_cls}">
                        <div class="gate-title">GATE {g.gate_number}: {g.gate_name}</div>
                        <div style="font-size:0.78rem;font-weight:700;color:{color};margin-bottom:4px;">{icon}</div>
                        <div class="gate-detail">{g.detail}</div>
                    </div>
                    """
                )
            st.markdown(f'<div class="gate-grid">{"".join(gate_boxes)}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# VIEW 6: EVENT HISTORY
# ---------------------------------------------------------------------------
def render_view_event_history() -> None:
    sim: CubeSatSimulator = st.session_state.sim
    store: EventStore = st.session_state.store

    st.markdown("### Mission Event History & SQLite Audit Store")

    runs = store.list_runs()
    run_options = ["ALL"] + runs
    default_idx = run_options.index(sim.run_id) if sim.run_id in run_options else 0

    f1, f2, f3 = st.columns([1.8, 2.2, 1.2])
    with f1:
        selected_run = st.selectbox("Filter by Run ID", run_options, index=default_idx)
    with f2:
        all_types = ["MISSION", "FAULT", "ALERT", "ALERT_CLEARED", "COMMAND"]
        selected_types = st.multiselect("Filter by Event Type", all_types, default=all_types)

    df_events = store.get_events_df(run_id=selected_run, event_types=selected_types or None)
    summary = store.get_summary_metrics(run_id=selected_run)

    with f3:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        st.download_button(
            "⬇ Export Visible CSV",
            data=df_events.to_csv(index=False).encode("utf-8"),
            file_name=f"orbitshield_events_{selected_run}.csv",
            mime="text/csv",
            use_container_width=True,
        )

    s1, s2, s3, s4, s5 = st.columns(5)
    s1.metric("Total Events", summary["total"])
    s2.metric("Fault Injections", summary["faults"])
    s3.metric("Alerts Triggered", summary["alerts"])
    s4.metric("Commands Accepted", summary["commands_accepted"])
    s5.metric("Commands Rejected", summary["commands_rejected"])

    if df_events.empty:
        st.info("No events match the current filter.")
    else:
        st.dataframe(
            df_events,
            use_container_width=True,
            hide_index=True,
            column_config={
                "id": st.column_config.NumberColumn("ID", width="small"),
                "run_id": st.column_config.TextColumn("Run ID", width="medium"),
                "timestamp_utc": st.column_config.TextColumn("Timestamp (UTC)", width="medium"),
                "tick": st.column_config.NumberColumn("Tick", width="small"),
                "event_type": st.column_config.TextColumn("Type", width="small"),
                "severity": st.column_config.TextColumn("Severity", width="small"),
                "subsystem": st.column_config.TextColumn("Subsystem", width="small"),
                "title": st.column_config.TextColumn("Event", width="medium"),
                "detail": st.column_config.TextColumn("Details", width="large"),
            },
        )


# ---------------------------------------------------------------------------
# MAIN ROUTER
# ---------------------------------------------------------------------------
def main() -> None:
    init_app_state()
    st.markdown(get_mission_control_css(fullscreen=st.session_state.fullscreen_mode), unsafe_allow_html=True)

    if st.session_state.screen == "opening":
        render_opening_scene()
        return

    render_top_chrome()
    render_presentation_bar()

    view = st.session_state.active_view
    if view == VIEWS[0]:
        render_view_overview()
    elif view == VIEWS[1]:
        render_view_telemetry()
    elif view == VIEWS[2]:
        render_view_orbit()
    elif view == VIEWS[3]:
        render_view_fault_lab()
    elif view == VIEWS[4]:
        render_view_command_center()
    elif view == VIEWS[5]:
        render_view_event_history()


if __name__ == "__main__":
    main()
