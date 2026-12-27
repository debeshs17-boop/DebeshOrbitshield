"""Configuration, physical constants, and project metadata for ORBITSHIELD.

Source of truth: ORBITSHIELD Project Synopsis (Software / Simulation Only).
Note: All orbit, subsystem, and security settings are educational simulation
parameters and are NOT intended for spacecraft flight operations.
"""

from dataclasses import dataclass, field
from typing import Dict, List

# ---------------------------------------------------------------------------
# Astrodynamic & Illustrative Orbit Constants (PDF Page 3 & Page 8)
# ---------------------------------------------------------------------------
EARTH_RADIUS_KM: float = 6378.137            # Earth equatorial radius (NSSDC)
EARTH_GM_KM3_S2: float = 398600.435507       # JPL DE440 Earth GM
ORBIT_ALTITUDE_KM: float = 500.0             # Idealized circular LEO altitude
ORBIT_RADIUS_KM: float = EARTH_RADIUS_KM + ORBIT_ALTITUDE_KM
ORBITAL_PERIOD_MIN: float = 94.62            # Illustrative 500 km circular LEO
ORBITAL_PERIOD_SEC: float = ORBITAL_PERIOD_MIN * 60.0  # 5677.2 s
SUNLIGHT_INTERVAL_MIN: float = 58.86         # Zero-beta cylindrical shadow
ECLIPSE_DURATION_MIN: float = 35.75          # Zero-beta cylindrical shadow
ECLIPSE_FRACTION: float = ECLIPSE_DURATION_MIN / ORBITAL_PERIOD_MIN  # ~0.3778

# Eclipse occurs symmetrically around the anti-solar point (180 deg)
# Eclipse half-angle in degrees: (35.75 / 94.62) * 360 / 2 = 68.01 deg
ECLIPSE_HALF_ANGLE_DEG: float = (ECLIPSE_DURATION_MIN / ORBITAL_PERIOD_MIN) * 180.0
ECLIPSE_START_DEG: float = 180.0 - ECLIPSE_HALF_ANGLE_DEG   # ~111.99 deg
ECLIPSE_END_DEG: float = 180.0 + ECLIPSE_HALF_ANGLE_DEG     # ~248.01 deg

# Virtual ground-station contact windows (orbit phase in degrees)
# Two scheduled passes per orbit for clear demonstration
CONTACT_WINDOWS_DEG: List[tuple] = [
    (20.0, 58.0),    # Primary Ground Station Pass A (Sunlight)
    (265.0, 305.0),  # Secondary Ground Station Pass B (Post-eclipse)
]

# Simulation stepping
DEFAULT_DT_SEC: float = 60.0                 # 1 simulated minute per tick at 1x
DEFAULT_SEED: int = 42                       # Deterministic seeded noise

# ---------------------------------------------------------------------------
# Subsystem Baseline Parameters (Lumped Educational Model)
# ---------------------------------------------------------------------------
BATTERY_CAPACITY_WH: float = 40.0            # 3U CubeSat illustrative pack
INITIAL_BATTERY_SOC_PCT: float = 82.0        # Known baseline starting SOC
NOMINAL_SOLAR_PEAK_W: float = 18.0           # Peak solar array output in sunlight
NOMINAL_BASE_LOAD_W: float = 6.2             # Avionics + ADCS + baseline bus load
PAYLOAD_EXTRA_LOAD_W: float = 3.8            # Optional science payload load
HEATER_EXTRA_LOAD_W: float = 2.0             # Active thermal heater load
SAFE_MODE_LOAD_W: float = 3.5                # Reduced load in SAFE_MODE
INITIAL_TEMP_C: float = 22.0                 # Known baseline starting temp
SUNLIGHT_EQUILIBRIUM_TEMP_C: float = 32.0    # First-order thermal target in sun
ECLIPSE_EQUILIBRIUM_TEMP_C: float = 6.0      # First-order thermal target in eclipse
THERMAL_TIME_CONSTANT_SEC: float = 900.0     # First-order thermal inertia

# ---------------------------------------------------------------------------
# Default Configurable Anomaly Detection Thresholds (Persistence + Hysteresis)
# ---------------------------------------------------------------------------
@dataclass
class RuleThresholds:
    # F-01 Overheat
    temp_warn_c: float = 42.0
    temp_crit_c: float = 52.0
    temp_clear_c: float = 38.0          # Hysteresis clear threshold
    temp_persistence: int = 2           # Consecutive ticks to trigger

    # F-02 Low Battery
    soc_warn_pct: float = 35.0
    soc_crit_pct: float = 22.0
    soc_clear_pct: float = 40.0         # Hysteresis clear threshold
    soc_persistence: int = 2

    # F-03 Comm Dropout (PDF: link-loss after 3 missed samples in expected contact)
    comm_missed_samples: int = 3

    # F-04 Excess Load
    load_warn_w: float = 12.0
    load_crit_w: float = 15.5
    load_clear_w: float = 10.5          # Hysteresis clear threshold
    load_persistence: int = 2

    # F-05 Stuck Sensor
    stuck_samples: int = 4              # Identical readings while stimulus changes
    stuck_epsilon: float = 1e-4

# ---------------------------------------------------------------------------
# Security Gateway Settings (Educational HMAC-SHA256 Pattern)
# ---------------------------------------------------------------------------
# Local demonstration shared secret (educational simulation only)
DEMO_HMAC_SECRET: str = "ORBITSHIELD-EDU-LOCAL-SECRET-2026"
COMMAND_FRESHNESS_WINDOW_SEC: int = 60

ROLE_PERMISSIONS: Dict[str, List[str]] = {
    "VIEWER": [],
    "OPERATOR": [
        "SET_SAFE_MODE",
        "SET_NOMINAL_MODE",
        "TOGGLE_PAYLOAD",
        "TOGGLE_HEATER",
        "REBOOT_COMMS",
    ],
    "FLIGHT_DIRECTOR": [
        "SET_SAFE_MODE",
        "SET_NOMINAL_MODE",
        "TOGGLE_PAYLOAD",
        "TOGGLE_HEATER",
        "REBOOT_COMMS",
        "ADJUST_THERMAL_TARGET",
        "CLEAR_FAULTS",
    ],
}

# ---------------------------------------------------------------------------
# Project Metadata (From ORBITSHIELD_Project.pdf Page 7)
# ---------------------------------------------------------------------------
PROJECT_INFO = {
    "name": "ORBITSHIELD",
    "subtitle": "Satellite Digital Twin & Mission Control",
    "full_title": (
        "A Smart CubeSat Digital Twin for Satellite Health Monitoring, "
        "Anomaly Detection and Secure Mission Operations"
    ),
    "disclaimer": (
        "EDUCATIONAL SIMULATION ONLY — Local synthetic digital twin. "
        "Not flight software; does not connect to physical satellites or RF links."
    ),
    "faculty_guide": {
        "name": "Jayadeep K S",
        "department": "CV",
        "email": "jayadeep.ks@rnsit.ac.in",
    },
    "team": [
        {"name": "Aditya L (Leader)", "usn": "1RN26CV063-T", "dept": "CV", "sec": "A"},
        {"name": "Ayush Arun Bharadwaj", "usn": "1RN26CD021-T", "dept": "CSE-DS", "sec": "A"},
        {"name": "Chinmayee R", "usn": "1RN26CS039-T", "dept": "CSE", "sec": "B"},
        {"name": "Jatan GM", "usn": "1RN26CI009-T", "dept": "CSE-AIML", "sec": "B"},
        {"name": "Nishchaya K", "usn": "1RN26CD005-T", "dept": "CSE-DS", "sec": "B"},
        {"name": "Debesh S", "usn": "1RN26EC049-T", "dept": "ECE", "sec": "A"},
    ],
}
