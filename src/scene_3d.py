"""Custom Embedded Three.js 3D CubeSat & 500 km LEO Orbit Scene for ORBITSHIELD.

Features:
- Real interactive Three.js 3D scene with OrbitControls (drag to orbit, scroll to zoom,
  right-drag/shift-drag to pan, and Reset Camera).
- Camera movement is completely independent of simulation time.
- Metallic 3U CubeSat body, procedural solar-cell array textures, deployable antenna,
  star tracker, and structural rails.
- Clickable component hotspots (Battery, Solar Panels, Thermal Subsystem, Communications Unit)
  both via 3D mesh raycasting and quick-select HUD buttons; selecting highlights the subsystem
  and opens its live telemetry panel.
- Toggle between Exterior View and clearly labeled ILLUSTRATIVE CUTAWAY.
- Idealized 500 km circular orbit animation around Earth with subtle starfield, glowing orbital
  path, sunlight/eclipse cylindrical shadow zone, and visible solar panel response.
- Camera presets: Earth Orbit, Satellite Close-Up, and Subsystem Inspection.
"""

from typing import Any, Dict, List
import json


def build_threejs_scene_html(
    telemetry: Dict[str, Any],
    active_alerts: List[Dict[str, Any]],
    mode: str = "console",
    default_preset: str = "closeup",
    sim_running: bool = False,
    sim_speed: float = 1.0,
    height_px: int = 520,
) -> str:
    """Return self-contained HTML/JS for the interactive Three.js CubeSat digital twin."""
    state_payload = {
        "mode": mode,
        "defaultPreset": default_preset,
        "simRunning": bool(sim_running),
        "simSpeed": float(sim_speed),
        "orbitPhaseDeg": float(telemetry.get("orbit_phase_deg", 24.0)),
        "sunlight": bool(telemetry.get("sunlight", True)),
        "inContact": bool(telemetry.get("in_contact_window", True)),
        "batterySoc": float(telemetry.get("battery_soc_pct", 82.0)),
        "batteryVoltage": float(telemetry.get("battery_voltage_v", 8.04)),
        "temperatureC": float(telemetry.get("temperature_c", 22.0)),
        "solarPowerW": float(telemetry.get("solar_power_w", 16.5)),
        "loadPowerW": float(telemetry.get("load_power_w", 6.2)),
        "netPowerW": float(telemetry.get("net_power_w", 10.3)),
        "commStatus": str(telemetry.get("comm_status", "NOMINAL")),
        "missionMode": str(telemetry.get("mission_mode", "NOMINAL")),
        "activeFaults": telemetry.get("active_faults", []),
        "alerts": [
            {
                "rule_id": a.get("rule_id"),
                "subsystem": a.get("subsystem"),
                "severity": a.get("severity"),
                "title": a.get("title"),
                "what_changed": a.get("what_changed"),
                "clear_condition": a.get("clear_condition"),
            }
            for a in active_alerts
        ],
    }
    state_json = json.dumps(state_payload)

    show_controls = "false" if mode == "opening" else "true"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%;
    height: {height_px}px;
    overflow: hidden;
    background: #050B16;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    color: #F0F6FC;
    user-select: none;
  }}
  #canvas-wrap {{
    position: relative;
    width: 100%;
    height: 100%;
    border: 1px solid rgba(0, 212, 255, 0.28);
    border-radius: 10px;
    overflow: hidden;
    background: radial-gradient(circle at 50% 45%, #0A172B 0%, #040914 100%);
  }}
  canvas {{ display: block; width: 100%; height: 100%; }}

  .hud-top {{
    position: absolute;
    top: 12px;
    left: 12px;
    right: 12px;
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    pointer-events: none;
    gap: 10px;
    flex-wrap: wrap;
  }}
  .hud-group {{
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
    pointer-events: auto;
  }}
  .hud-btn {{
    background: rgba(8, 19, 36, 0.84);
    border: 1px solid rgba(0, 212, 255, 0.35);
    color: #E2EEF9;
    padding: 6px 11px;
    border-radius: 6px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    backdrop-filter: blur(6px);
    transition: all 0.15s ease;
    letter-spacing: 0.03em;
  }}
  .hud-btn:hover {{
    background: rgba(0, 212, 255, 0.22);
    border-color: #00D4FF;
    color: #FFFFFF;
  }}
  .hud-btn.active {{
    background: rgba(0, 212, 255, 0.28);
    border-color: #00D4FF;
    color: #FFFFFF;
    box-shadow: 0 0 12px rgba(0, 212, 255, 0.25);
  }}
  .hud-btn.cutaway-on {{
    background: rgba(245, 158, 11, 0.24);
    border-color: #F59E0B;
    color: #FDE68A;
  }}

  .hud-bottom-left {{
    position: absolute;
    bottom: 12px;
    left: 12px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    pointer-events: auto;
  }}
  .hotspot-bar {{
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }}
  .hs-btn {{
    background: rgba(8, 19, 36, 0.88);
    border: 1px solid rgba(148, 168, 196, 0.35);
    color: #E2EEF9;
    padding: 5px 10px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 600;
    cursor: pointer;
    display: flex;
    align-items: center;
    gap: 6px;
    transition: all 0.15s ease;
  }}
  .hs-btn:hover, .hs-btn.selected {{
    border-color: #00D4FF;
    background: rgba(0, 212, 255, 0.22);
    color: #FFFFFF;
  }}
  .hs-dot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #10B981;
    display: inline-block;
  }}
  .hs-dot.warn {{ background: #F59E0B; }}
  .hs-dot.crit {{ background: #EF4444; box-shadow: 0 0 8px #EF4444; }}

  .status-strip {{
    display: flex;
    gap: 10px;
    align-items: center;
    background: rgba(6, 13, 26, 0.82);
    border: 1px solid rgba(0, 212, 255, 0.22);
    padding: 5px 10px;
    border-radius: 6px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 11.5px;
    color: #CBD5E1;
  }}
  .pill-sun {{ color: #FDE047; font-weight: 700; }}
  .pill-ecl {{ color: #93C5FD; font-weight: 700; }}
  .pill-cutaway {{
    position: absolute;
    top: 52px;
    left: 12px;
    background: rgba(245, 158, 11, 0.22);
    border: 1px solid #F59E0B;
    color: #FDE68A;
    padding: 4px 10px;
    border-radius: 5px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.08em;
    display: none;
    pointer-events: none;
  }}

  /* Telemetry Inspector Drawer */
  #inspector {{
    position: absolute;
    right: 12px;
    bottom: 12px;
    width: 285px;
    background: rgba(8, 18, 34, 0.94);
    border: 1px solid rgba(0, 212, 255, 0.45);
    border-left: 4px solid #00D4FF;
    border-radius: 9px;
    padding: 12px 14px;
    display: none;
    backdrop-filter: blur(8px);
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.55);
  }}
  #inspector-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
  }}
  #inspector-title {{
    font-size: 13.5px;
    font-weight: 700;
    color: #FFFFFF;
    letter-spacing: 0.04em;
    text-transform: uppercase;
  }}
  #inspector-close {{
    background: transparent;
    border: none;
    color: #94A8C4;
    font-size: 16px;
    cursor: pointer;
    padding: 0 4px;
  }}
  #inspector-close:hover {{ color: #FFFFFF; }}
  .insp-row {{
    display: flex;
    justify-content: space-between;
    font-size: 12px;
    padding: 4px 0;
    border-bottom: 1px solid rgba(148, 168, 196, 0.14);
  }}
  .insp-key {{ color: #94A8C4; }}
  .insp-val {{ font-family: 'JetBrains Mono', monospace; color: #FFFFFF; font-weight: 600; }}
  .insp-alert {{
    margin-top: 8px;
    padding: 7px 8px;
    border-radius: 6px;
    font-size: 11.5px;
    line-height: 1.35;
    background: rgba(239, 68, 68, 0.16);
    border: 1px solid rgba(239, 68, 68, 0.45);
    color: #FECACA;
  }}
  .insp-ok {{
    margin-top: 8px;
    padding: 6px 8px;
    border-radius: 6px;
    font-size: 11.5px;
    background: rgba(16, 185, 129, 0.14);
    border: 1px solid rgba(16, 185, 129, 0.35);
    color: #A7F3D0;
  }}
  #offline-fallback {{
    display: none;
    position: absolute;
    inset: 0;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 24px;
    background: #060D1A;
    color: #CBD5E1;
  }}
  .hint-caption {{
    font-size: 11px;
    color: #8BA2C0;
  }}
</style>
</head>
<body>
<div id="canvas-wrap">
  <div id="offline-fallback">
    <div>
      <h3 style="color:#00D4FF;margin-bottom:8px;">3D WebGL Renderer Unavailable (Offline / CDN Blocked)</h3>
      <p style="font-size:13px;max-width:460px;line-height:1.5;">
        The Three.js CDN could not be reached in this browser environment. All Python simulation,
        Plotly telemetry charts, Fault Lab, Command Gateway, and SQLite Event History remain fully functional.
      </p>
    </div>
  </div>

  <div class="hud-top" id="hud-top">
    <div class="hud-group">
      <button class="hud-btn" id="btn-preset-orbit" onclick="setCameraPreset('orbit')">Earth Orbit</button>
      <button class="hud-btn" id="btn-preset-closeup" onclick="setCameraPreset('closeup')">Satellite Close-Up</button>
      <button class="hud-btn" id="btn-preset-inspect" onclick="setCameraPreset('inspect')">Subsystem Inspection</button>
      <button class="hud-btn" onclick="resetCamera()">Reset Camera</button>
    </div>
    <div class="hud-group">
      <button class="hud-btn" id="btn-cutaway" onclick="toggleCutaway()">Exterior View</button>
    </div>
  </div>

  <div class="pill-cutaway" id="cutaway-badge">ILLUSTRATIVE CUTAWAY — EDUCATIONAL SUBSYSTEM VIEW</div>

  <div class="hud-bottom-left" id="hud-bottom">
    <div class="hotspot-bar">
      <button class="hs-btn" id="hs-battery" onclick="selectSubsystem('battery')"><span class="hs-dot" id="dot-battery"></span>Battery</button>
      <button class="hs-btn" id="hs-solar" onclick="selectSubsystem('solar')"><span class="hs-dot" id="dot-solar"></span>Solar Panels</button>
      <button class="hs-btn" id="hs-thermal" onclick="selectSubsystem('thermal')"><span class="hs-dot" id="dot-thermal"></span>Thermal</button>
      <button class="hs-btn" id="hs-comms" onclick="selectSubsystem('comms')"><span class="hs-dot" id="dot-comms"></span>Communications</button>
    </div>
    <div class="status-strip">
      <span id="lbl-orbit">500 km LEO | Phase: --°</span>
      <span id="lbl-solar" class="pill-sun">SUNLIGHT</span>
      <span id="lbl-gen">Solar: -- W</span>
      <span class="hint-caption">Drag: Orbit · Scroll: Zoom · Right-Drag: Pan · Click CubeSat parts</span>
    </div>
  </div>

  <div id="inspector">
    <div id="inspector-header">
      <div id="inspector-title">SUBSYSTEM</div>
      <button id="inspector-close" onclick="clearSelection()">&times;</button>
    </div>
    <div id="inspector-body"></div>
  </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js"></script>
<script>
const STATE = {state_json};
const SHOW_CONTROLS = {show_controls};

if (!SHOW_CONTROLS) {{
  document.getElementById('hud-top').style.display = 'none';
  document.getElementById('hud-bottom').style.display = 'none';
}}

if (typeof THREE === 'undefined') {{
  document.getElementById('offline-fallback').style.display = 'flex';
}} else {{
  initScene();
}}

let camera, controls, scene, renderer;
let earthGroup, satPivot, satGroup;
let hullPanels = [];
let cutawayActive = false;
let selectedSub = null;
let subsystemMeshes = {{}};
let solarPanelMats = [];
let thermalCoreMat = null;
let commsBeaconMat = null;
let currentPreset = STATE.defaultPreset || 'closeup';
let livePhaseDeg = STATE.orbitPhaseDeg;
const ORBIT_RADIUS = 13.8; // Visual scaled 500 km orbit around Earth radius 9.2

function makeSolarTexture() {{
  const c = document.createElement('canvas');
  c.width = 256; c.height = 128;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#091A3A';
  ctx.fillRect(0, 0, 256, 128);
  // Solar cell grid
  ctx.strokeStyle = '#38BDF8';
  ctx.lineWidth = 2;
  for (let x = 0; x <= 256; x += 32) {{
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 128); ctx.stroke();
  }}
  for (let y = 0; y <= 128; y += 32) {{
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(256, y); ctx.stroke();
  }}
  ctx.strokeStyle = 'rgba(200, 235, 255, 0.35)';
  ctx.lineWidth = 1;
  for (let x = 8; x < 256; x += 8) {{
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 128); ctx.stroke();
  }}
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping; tex.wrapT = THREE.RepeatWrapping;
  return tex;
}}

function makeEarthTexture() {{
  const c = document.createElement('canvas');
  c.width = 512; c.height = 256;
  const ctx = c.getContext('2d');
  // Deep ocean gradient
  const grad = ctx.createLinearGradient(0, 0, 0, 256);
  grad.addColorStop(0, '#1B4965');
  grad.addColorStop(0.5, '#0B2545');
  grad.addColorStop(1, '#1B4965');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 512, 256);

  // Stylized procedural continents
  ctx.fillStyle = '#1E5F52';
  const blobs = [
    [95, 90, 42, 26], [130, 145, 28, 38], [245, 78, 55, 28],
    [270, 128, 38, 42], [355, 88, 65, 34], [415, 165, 32, 20]
  ];
  blobs.forEach(([x, y, rx, ry]) => {{
    ctx.beginPath();
    ctx.ellipse(x, y, rx, ry, 0.25, 0, Math.PI * 2);
    ctx.fill();
  }});

  // Subtle latitude/longitude engineering grid
  ctx.strokeStyle = 'rgba(0, 212, 255, 0.14)';
  ctx.lineWidth = 1;
  for (let x = 0; x < 512; x += 32) {{
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 256); ctx.stroke();
  }}
  for (let y = 0; y < 256; y += 32) {{
    ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(512, y); ctx.stroke();
  }}
  // Polar ice caps
  ctx.fillStyle = 'rgba(226, 240, 255, 0.65)';
  ctx.fillRect(0, 0, 512, 14);
  ctx.fillRect(0, 242, 512, 14);
  return new THREE.CanvasTexture(c);
}}

function initScene() {{
  const wrap = document.getElementById('canvas-wrap');
  scene = new THREE.Scene();

  camera = new THREE.PerspectiveCamera(44, wrap.clientWidth / wrap.clientHeight, 0.1, 400);
  renderer = new THREE.WebGLRenderer({{ antialias: true, alpha: true }});
  renderer.setSize(wrap.clientWidth, wrap.clientHeight);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  wrap.appendChild(renderer.domElement);

  controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.enablePan = true;
  controls.minDistance = 2.2;
  controls.maxDistance = 65;

  // Lighting: Directional Sun from +X axis
  const sunLight = new THREE.DirectionalLight(0xFFFDF5, 2.2);
  sunLight.position.set(45, 8, 12);
  scene.add(sunLight);

  const rimLight = new THREE.DirectionalLight(0x00D4FF, 0.65);
  rimLight.position.set(-25, -10, -18);
  scene.add(rimLight);

  const ambLight = new THREE.AmbientLight(0x2B4468, 0.75);
  scene.add(ambLight);

  // Subtle Starfield
  const starGeo = new THREE.BufferGeometry();
  const starCount = 1100;
  const starPos = new Float32Array(starCount * 3);
  for (let i = 0; i < starCount * 3; i += 3) {{
    const r = 90 + Math.random() * 140;
    const theta = Math.random() * Math.PI * 2;
    const phi = Math.acos(2 * Math.random() - 1);
    starPos[i] = r * Math.sin(phi) * Math.cos(theta);
    starPos[i + 1] = r * Math.sin(phi) * Math.sin(theta);
    starPos[i + 2] = r * Math.cos(phi);
  }}
  starGeo.setAttribute('position', new THREE.BufferAttribute(starPos, 3));
  const starMat = new THREE.PointsMaterial({{ color: 0xCFE8FF, size: 0.45, transparent: true, opacity: 0.75 }});
  scene.add(new THREE.Points(starGeo, starMat));

  // Earth Group
  earthGroup = new THREE.Group();
  const earthMat = new THREE.MeshPhongMaterial({{
    map: makeEarthTexture(),
    specular: new THREE.Color(0x1E4E79),
    shininess: 18
  }});
  const earthMesh = new THREE.Mesh(new THREE.SphereGeometry(9.2, 48, 48), earthMat);
  earthGroup.add(earthMesh);

  // Atmospheric Cyan Rim Glow
  const atmoMat = new THREE.MeshBasicMaterial({{
    color: 0x00D4FF,
    transparent: true,
    opacity: 0.11,
    side: THREE.BackSide
  }});
  earthGroup.add(new THREE.Mesh(new THREE.SphereGeometry(9.65, 48, 48), atmoMat));

  // Subtle Cylindrical Eclipse Shadow Cone on -X side
  const shadowGeo = new THREE.CylinderGeometry(9.15, 9.15, 22, 32, 1, true);
  shadowGeo.rotateZ(Math.PI / 2);
  const shadowMat = new THREE.MeshBasicMaterial({{
    color: 0x020612,
    transparent: true,
    opacity: 0.34,
    side: THREE.DoubleSide,
    depthWrite: false
  }});
  const shadowCyl = new THREE.Mesh(shadowGeo, shadowMat);
  shadowCyl.position.set(-11.0, 0, 0);
  earthGroup.add(shadowCyl);
  scene.add(earthGroup);

  // Glowing 500 km Circular Orbital Path Ring
  const orbitPts = [];
  for (let i = 0; i <= 180; i++) {{
    const a = (i / 180) * Math.PI * 2;
    orbitPts.push(new THREE.Vector3(Math.cos(a) * ORBIT_RADIUS, 0, Math.sin(a) * ORBIT_RADIUS));
  }}
  const orbitGeo = new THREE.BufferGeometry().setFromPoints(orbitPts);
  const orbitMat = new THREE.LineBasicMaterial({{ color: 0x00D4FF, transparent: true, opacity: 0.65 }});
  scene.add(new THREE.Line(orbitGeo, orbitMat));

  // Build Detailed 3U CubeSat
  satPivot = new THREE.Group();
  satGroup = new THREE.Group();
  satPivot.add(satGroup);
  scene.add(satPivot);

  buildCubeSatModel();
  updateHotspotDots();
  positionSatelliteOnOrbit(livePhaseDeg);
  setCameraPreset(currentPreset, true);

  // Raycaster for clicking CubeSat components
  const raycaster = new THREE.Raycaster();
  const mouse = new THREE.Vector2();
  let downPos = {{ x: 0, y: 0 }};

  renderer.domElement.addEventListener('pointerdown', (e) => {{
    downPos = {{ x: e.clientX, y: e.clientY }};
  }});

  renderer.domElement.addEventListener('pointerup', (e) => {{
    if (!SHOW_CONTROLS) return;
    const dist = Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y);
    if (dist > 6) return; // Was a camera drag, not a click
    const rect = renderer.domElement.getBoundingClientRect();
    mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
    raycaster.setFromCamera(mouse, camera);
    const hits = raycaster.intersectObjects(satGroup.children, true);
    for (const h of hits) {{
      if (h.object.userData && h.object.userData.subsystem) {{
        selectSubsystem(h.object.userData.subsystem);
        return;
      }}
    }}
  }});

  window.addEventListener('resize', () => {{
    camera.aspect = wrap.clientWidth / wrap.clientHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(wrap.clientWidth, wrap.clientHeight);
  }});

  let lastTime = performance.now();
  function animate(now) {{
    requestAnimationFrame(animate);
    const dt = Math.min((now - lastTime) / 1000, 0.1);
    lastTime = now;

    earthMesh.rotation.y += dt * 0.04;

    // Smooth visual orbit progression when running (or gentle showcase drift in opening scene)
    const prevSatPos = satGroup.getWorldPosition(new THREE.Vector3());
    if (STATE.mode === 'opening') {{
      livePhaseDeg = (livePhaseDeg + dt * 5.2) % 360;
      positionSatelliteOnOrbit(livePhaseDeg);
    }} else if (STATE.simRunning) {{
      // Gentle real-time visual orbit advance proportional to sim speed
      livePhaseDeg = (livePhaseDeg + dt * 2.2 * Math.min(STATE.simSpeed, 4)) % 360;
      positionSatelliteOnOrbit(livePhaseDeg);
    }}
    const newSatPos = satGroup.getWorldPosition(new THREE.Vector3());
    const delta = newSatPos.clone().sub(prevSatPos);

    // If tracking satellite closely, shift camera + target by exact satellite delta
    // so user's manual orbit/zoom/pan stays 100% independent of simulation motion!
    if (currentPreset !== 'orbit' && delta.lengthSq() > 0) {{
      camera.position.add(delta);
      controls.target.add(delta);
    }}

    // Subtle pulsing on alert / selected subsystems
    const pulse = 0.5 + 0.5 * Math.sin(now * 0.005);
    if (thermalCoreMat && STATE.activeFaults.includes('F-01')) {{
      thermalCoreMat.emissiveIntensity = 0.55 + pulse * 0.65;
    }}
    if (commsBeaconMat && STATE.activeFaults.includes('F-03')) {{
      commsBeaconMat.emissiveIntensity = 0.4 + pulse * 0.9;
    }}

    controls.update();
    renderer.render(scene, camera);
  }}
  requestAnimationFrame(animate);
}}

function buildCubeSatModel() {{
  const metalMat = new THREE.MeshStandardMaterial({{
    color: 0xB8C7D9, metalness: 0.78, roughness: 0.28
  }});
  const darkFrameMat = new THREE.MeshStandardMaterial({{
    color: 0x1E293B, metalness: 0.65, roughness: 0.42
  }});
  const goldMliMat = new THREE.MeshStandardMaterial({{
    color: 0xD4AF37, metalness: 0.85, roughness: 0.25
  }});

  // Structural corner rails (3U CubeSat proportions: 1.0 x 1.0 x 2.4)
  const railGeo = new THREE.BoxGeometry(0.11, 0.11, 2.5);
  [[-0.5, -0.5], [0.5, -0.5], [-0.5, 0.5], [0.5, 0.5]].forEach(([x, y]) => {{
    const rail = new THREE.Mesh(railGeo, metalMat);
    rail.position.set(x, y, 0);
    satGroup.add(rail);
  }});

  // End caps
  const capGeo = new THREE.BoxGeometry(1.02, 1.02, 0.08);
  const frontCap = new THREE.Mesh(capGeo, darkFrameMat);
  frontCap.position.set(0, 0, 1.22);
  satGroup.add(frontCap);
  const backCap = new THREE.Mesh(capGeo, darkFrameMat);
  backCap.position.set(0, 0, -1.22);
  satGroup.add(backCap);

  // Exterior Removable Hull Panels (for Illustrative Cutaway)
  const sideHullGeo = new THREE.BoxGeometry(0.05, 0.92, 2.34);
  const topHullGeo = new THREE.BoxGeometry(0.92, 0.05, 2.34);
  const hullConfigs = [
    {{ geo: sideHullGeo, pos: [0.51, 0, 0], dir: [0.7, 0, 0], mat: darkFrameMat }},
    {{ geo: sideHullGeo, pos: [-0.51, 0, 0], dir: [-0.7, 0, 0], mat: darkFrameMat }},
    {{ geo: topHullGeo, pos: [0, 0.51, 0], dir: [0, 0.7, 0], mat: goldMliMat }},
    {{ geo: topHullGeo, pos: [0, -0.51, 0], dir: [0, -0.7, 0], mat: darkFrameMat }},
  ];
  hullConfigs.forEach((cfg) => {{
    const m = new THREE.Mesh(cfg.geo, cfg.mat.clone());
    m.material.transparent = true;
    m.position.set(...cfg.pos);
    m.userData = {{ basePos: new THREE.Vector3(...cfg.pos), offsetDir: new THREE.Vector3(...cfg.dir) }};
    satGroup.add(m);
    hullPanels.push(m);
  }});

  // --- Internal Subsystem 1: BATTERY PACK (EPS) ---
  const batMat = new THREE.MeshStandardMaterial({{
    color: 0x10B981, metalness: 0.4, roughness: 0.35,
    emissive: new THREE.Color(STATE.activeFaults.includes('F-02') ? 0xEF4444 : 0x064E3B),
    emissiveIntensity: 0.35
  }});
  const batMesh = new THREE.Mesh(new THREE.BoxGeometry(0.76, 0.66, 0.68), batMat);
  batMesh.position.set(0, 0, -0.68);
  batMesh.userData = {{ subsystem: 'battery' }};
  satGroup.add(batMesh);
  subsystemMeshes.battery = [batMesh];

  // --- Internal Subsystem 2: THERMAL CORE & RADIATOR ---
  thermalCoreMat = new THREE.MeshStandardMaterial({{
    color: 0xF59E0B, metalness: 0.55, roughness: 0.3,
    emissive: new THREE.Color(STATE.activeFaults.includes('F-01') ? 0xEF4444 : 0x78350F),
    emissiveIntensity: STATE.activeFaults.includes('F-01') ? 0.8 : 0.25
  }});
  const thermalMesh = new THREE.Mesh(new THREE.BoxGeometry(0.74, 0.64, 0.68), thermalCoreMat);
  thermalMesh.position.set(0, 0, 0.05);
  thermalMesh.userData = {{ subsystem: 'thermal' }};
  satGroup.add(thermalMesh);
  // External thermal radiator louvers on top
  const radMesh = new THREE.Mesh(new THREE.BoxGeometry(0.66, 0.08, 0.72), thermalCoreMat);
  radMesh.position.set(0, 0.55, 0.05);
  radMesh.userData = {{ subsystem: 'thermal' }};
  satGroup.add(radMesh);
  subsystemMeshes.thermal = [thermalMesh, radMesh];

  // --- Internal + External Subsystem 3: COMMUNICATIONS UNIT & ANTENNAS ---
  commsBeaconMat = new THREE.MeshStandardMaterial({{
    color: 0x38BDF8, metalness: 0.5, roughness: 0.3,
    emissive: new THREE.Color(STATE.activeFaults.includes('F-03') ? 0xEF4444 : 0x0284C7),
    emissiveIntensity: 0.35
  }});
  const commsBox = new THREE.Mesh(new THREE.BoxGeometry(0.72, 0.60, 0.56), commsBeaconMat);
  commsBox.position.set(0, 0, 0.78);
  commsBox.userData = {{ subsystem: 'comms' }};
  satGroup.add(commsBox);

  // S-Band Patch Antenna & Deployable Dipole Whips
  const patchAnt = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.26, 0.08, 20), commsBeaconMat);
  patchAnt.rotation.x = Math.PI / 2;
  patchAnt.position.set(0, 0, 1.30);
  patchAnt.userData = {{ subsystem: 'comms' }};
  satGroup.add(patchAnt);

  const whipGeo = new THREE.CylinderGeometry(0.018, 0.018, 1.35, 8);
  const whip1 = new THREE.Mesh(whipGeo, metalMat);
  whip1.position.set(0.32, 0.48, 1.35);
  whip1.rotation.z = -0.55;
  whip1.userData = {{ subsystem: 'comms' }};
  satGroup.add(whip1);

  const whip2 = new THREE.Mesh(whipGeo, metalMat);
  whip2.position.set(-0.32, -0.48, 1.35);
  whip2.rotation.z = -0.55;
  whip2.userData = {{ subsystem: 'comms' }};
  satGroup.add(whip2);
  subsystemMeshes.comms = [commsBox, patchAnt, whip1, whip2];

  // --- External Subsystem 4: DEPLOYABLE SOLAR PANELS ---
  const solarTex = makeSolarTexture();
  const solarMatLeft = new THREE.MeshStandardMaterial({{
    map: solarTex,
    metalness: 0.45,
    roughness: 0.25,
    emissive: new THREE.Color(0x0EA5E9),
    emissiveIntensity: STATE.sunlight ? 0.28 : 0.03
  }});
  const solarMatRight = solarMatLeft.clone();
  solarPanelMats = [solarMatLeft, solarMatRight];

  const panelGeo = new THREE.BoxGeometry(2.6, 0.05, 1.15);
  const leftPanel = new THREE.Mesh(panelGeo, solarMatLeft);
  leftPanel.position.set(-1.92, 0, 0);
  leftPanel.userData = {{ subsystem: 'solar' }};
  satGroup.add(leftPanel);

  const rightPanel = new THREE.Mesh(panelGeo, solarMatRight);
  rightPanel.position.set(1.92, 0, 0);
  rightPanel.userData = {{ subsystem: 'solar' }};
  satGroup.add(rightPanel);

  // Hinge struts
  const strutGeo = new THREE.BoxGeometry(0.24, 0.08, 0.16);
  const strutL = new THREE.Mesh(strutGeo, metalMat);
  strutL.position.set(-0.62, 0, 0);
  satGroup.add(strutL);
  const strutR = new THREE.Mesh(strutGeo, metalMat);
  strutR.position.set(0.62, 0, 0);
  satGroup.add(strutR);

  subsystemMeshes.solar = [leftPanel, rightPanel];

  // Star tracker optical baffle on back
  const baffle = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.22, 0.24, 16), metalMat);
  baffle.rotation.x = Math.PI / 2;
  baffle.position.set(0, 0, -1.36);
  satGroup.add(baffle);
}}

function positionSatelliteOnOrbit(phaseDeg) {{
  const rad = (phaseDeg * Math.PI) / 180.0;
  satGroup.position.set(Math.cos(rad) * ORBIT_RADIUS, 0, Math.sin(rad) * ORBIT_RADIUS);
  // Nadir-pointing attitude toward Earth center
  satGroup.lookAt(0, 0, 0);

  // Update visual sunlight / eclipse response
  const p = ((phaseDeg % 360) + 360) % 360;
  const inSun = !(p >= 112.0 && p <= 248.0);
  solarPanelMats.forEach((m) => {{
    m.emissiveIntensity = inSun ? 0.30 : 0.02;
  }});

  if (SHOW_CONTROLS) {{
    document.getElementById('lbl-orbit').textContent = `500 km LEO | Phase: ${{p.toFixed(1)}}°`;
    const lblSol = document.getElementById('lbl-solar');
    lblSol.textContent = inSun ? 'SUNLIGHT' : 'ECLIPSE';
    lblSol.className = inSun ? 'pill-sun' : 'pill-ecl';
    const estGen = inSun ? STATE.solarPowerW.toFixed(1) : '0.0';
    document.getElementById('lbl-gen').textContent = `Solar: ${{estGen}} W`;
  }}
}}

function setCameraPreset(preset, instant = false) {{
  currentPreset = preset;
  ['orbit', 'closeup', 'inspect'].forEach((k) => {{
    const el = document.getElementById('btn-preset-' + k);
    if (el) el.classList.toggle('active', k === preset);
  }});

  const satPos = satGroup.getWorldPosition(new THREE.Vector3());
  if (preset === 'orbit') {{
    controls.target.set(0, 0, 0);
    camera.position.set(22, 16, 26);
  }} else if (preset === 'closeup') {{
    controls.target.copy(satPos);
    const outDir = satPos.clone().normalize();
    camera.position.copy(satPos).add(outDir.multiplyScalar(4.8)).add(new THREE.Vector3(2.4, 2.2, 3.2));
  }} else if (preset === 'inspect') {{
    controls.target.copy(satPos);
    const outDir = satPos.clone().normalize();
    camera.position.copy(satPos).add(outDir.multiplyScalar(3.1)).add(new THREE.Vector3(1.5, 1.4, 1.8));
    if (!cutawayActive) toggleCutaway();
  }}
  controls.update();
}}

function resetCamera() {{
  setCameraPreset(currentPreset, true);
}}

function toggleCutaway() {{
  cutawayActive = !cutawayActive;
  const btn = document.getElementById('btn-cutaway');
  const badge = document.getElementById('cutaway-badge');
  btn.textContent = cutawayActive ? 'Illustrative Cutaway: ON' : 'Exterior View';
  btn.classList.toggle('cutaway-on', cutawayActive);
  badge.style.display = cutawayActive ? 'block' : 'none';

  hullPanels.forEach((p) => {{
    if (cutawayActive) {{
      p.position.copy(p.userData.basePos).add(p.userData.offsetDir);
      p.material.opacity = 0.22;
    }} else {{
      p.position.copy(p.userData.basePos);
      p.material.opacity = 1.0;
    }}
  }});
}}

function updateHotspotDots() {{
  const alerts = STATE.alerts || [];
  const map = {{
    battery: alerts.find(a => a.subsystem === 'Battery' || a.subsystem === 'Power'),
    solar: alerts.find(a => a.subsystem === 'Power'),
    thermal: alerts.find(a => a.subsystem === 'Thermal' || a.subsystem === 'Sensors'),
    comms: alerts.find(a => a.subsystem === 'Communications'),
  }};
  Object.keys(map).forEach((k) => {{
    const dot = document.getElementById('dot-' + k);
    if (!dot) return;
    dot.className = 'hs-dot';
    if (map[k]) {{
      dot.classList.add(map[k].severity === 'CRITICAL' ? 'crit' : 'warn');
    }}
  }});
}}

function selectSubsystem(key) {{
  selectedSub = key;
  ['battery', 'solar', 'thermal', 'comms'].forEach((k) => {{
    const el = document.getElementById('hs-' + k);
    if (el) el.classList.toggle('selected', k === key);
    (subsystemMeshes[k] || []).forEach((m) => {{
      if (m.material && m.material.emissive) {{
        m.material.emissiveIntensity = (k === key) ? 0.75 : 0.25;
      }}
    }});
  }});

  if ((key === 'battery' || key === 'thermal') && !cutawayActive) {{
    toggleCutaway();
  }}

  const infoMap = {{
    battery: {{
      title: 'Battery Subsystem (EPS)',
      rows: [
        ['State of Charge', STATE.batterySoc.toFixed(1) + ' %'],
        ['Bus Voltage', STATE.batteryVoltage.toFixed(2) + ' V'],
        ['Net Power Flow', (STATE.netPowerW >= 0 ? '+' : '') + STATE.netPowerW.toFixed(2) + ' W'],
        ['Electrical Load', STATE.loadPowerW.toFixed(2) + ' W'],
      ],
      alertMatch: (a) => a.subsystem === 'Battery' || a.subsystem === 'Power'
    }},
    solar: {{
      title: 'Solar Array Subsystem',
      rows: [
        ['Solar Generation', STATE.solarPowerW.toFixed(2) + ' W'],
        ['Illumination', STATE.sunlight ? 'SUNLIGHT' : 'ECLIPSE (0 W)'],
        ['Orbit Phase', STATE.orbitPhaseDeg.toFixed(1) + '°'],
        ['Array Efficiency', STATE.activeFaults.includes('F-02') ? 'DEGRADED (15%)' : 'NOMINAL (100%)'],
      ],
      alertMatch: (a) => a.subsystem === 'Battery' || a.subsystem === 'Power'
    }},
    thermal: {{
      title: 'Thermal Control Subsystem',
      rows: [
        ['Spacecraft Temp', STATE.temperatureC.toFixed(1) + ' °C'],
        ['Thermal Env', STATE.sunlight ? 'Solar Heating' : 'Eclipse Cooling'],
        ['Sensor Health', STATE.activeFaults.includes('F-05') ? 'FROZEN (F-05)' : 'NOMINAL'],
        ['Mission Mode', STATE.missionMode],
      ],
      alertMatch: (a) => a.subsystem === 'Thermal' || a.subsystem === 'Sensors'
    }},
    comms: {{
      title: 'Communications Unit',
      rows: [
        ['Link Status', STATE.commStatus],
        ['Contact Window', STATE.inContact ? 'IN PASS' : 'OUT OF PASS'],
        ['Heartbeat', STATE.commStatus === 'DROPOUT' ? 'SUPPRESSED' : 'OK'],
        ['Architecture', 'Local Virtual Link'],
      ],
      alertMatch: (a) => a.subsystem === 'Communications'
    }}
  }};

  const cfg = infoMap[key];
  const insp = document.getElementById('inspector');
  document.getElementById('inspector-title').textContent = cfg.title;
  let html = cfg.rows.map(([k, v]) => `<div class="insp-row"><span class="insp-key">${{k}}</span><span class="insp-val">${{v}}</span></div>`).join('');

  const matchingAlert = (STATE.alerts || []).find(cfg.alertMatch);
  if (matchingAlert) {{
    html += `<div class="insp-alert"><strong>${{matchingAlert.rule_id}} ${{matchingAlert.severity}}:</strong> ${{matchingAlert.title}}<br/>${{matchingAlert.what_changed}}</div>`;
  }} else {{
    html += `<div class="insp-ok">Subsystem operating within nominal rule bounds.</div>`;
  }}
  document.getElementById('inspector-body').innerHTML = html;
  insp.style.display = 'block';
}}

function clearSelection() {{
  selectedSub = null;
  document.getElementById('inspector').style.display = 'none';
  ['battery', 'solar', 'thermal', 'comms'].forEach((k) => {{
    const el = document.getElementById('hs-' + k);
    if (el) el.classList.remove('selected');
  }});
}}
</script>
</body>
</html>
"""
