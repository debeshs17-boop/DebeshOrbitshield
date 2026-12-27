"""Aerospace mission-control CSS styling for ORBITSHIELD.

Visual direction:
- Deep navy backgrounds (#060D1A / #0C1829)
- Crisp white typography (#F0F6FC)
- Cyan telemetry accents (#00D4FF)
- Subtle engineering grid lines
- Restrained amber (#F59E0B) and red (#EF4444) alerts
- Large, readable labels suitable for a classroom projector
"""


def get_mission_control_css(fullscreen: bool = False) -> str:
    fs_css = """
    header[data-testid="stHeader"],
    section[data-testid="stSidebar"],
    div[data-testid="stToolbar"],
    footer {
        display: none !important;
    }
    .block-container {
        padding-top: 0.75rem !important;
        padding-left: 1.5rem !important;
        padding-right: 1.5rem !important;
        max-width: 100% !important;
    }
    """ if fullscreen else """
    .block-container {
        padding-top: 1.1rem !important;
        padding-bottom: 2rem !important;
        max-width: 1520px !important;
    }
    """

    return f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600;700&display=swap');

    :root {{
        --bg-navy: #060D1A;
        --bg-panel: #0C1829;
        --bg-panel-elev: #102138;
        --border-subtle: rgba(0, 212, 255, 0.18);
        --border-strong: rgba(0, 212, 255, 0.45);
        --text-primary: #F0F6FC;
        --text-muted: #94A8C4;
        --accent-cyan: #00D4FF;
        --status-ok: #10B981;
        --status-warn: #F59E0B;
        --status-crit: #EF4444;
    }}

    html, body, [data-testid="stAppViewContainer"] {{
        background-color: var(--bg-navy) !important;
        background-image:
            linear-gradient(rgba(0, 212, 255, 0.03) 1px, transparent 1px),
            linear-gradient(90deg, rgba(0, 212, 255, 0.03) 1px, transparent 1px);
        background-size: 36px 36px;
        color: var(--text-primary) !important;
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    }}

    {fs_css}

    /* Typography — projector-friendly sizing */
    h1, h2, h3, h4 {{
        color: #FFFFFF !important;
        letter-spacing: 0.02em;
    }}
    .mono {{
        font-family: 'JetBrains Mono', monospace !important;
    }}

    /* Top Mission Header Bar */
    .os-topbar {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        background: linear-gradient(90deg, rgba(12,24,41,0.96), rgba(16,33,56,0.92));
        border: 1px solid var(--border-subtle);
        border-left: 4px solid var(--accent-cyan);
        border-radius: 10px;
        padding: 12px 18px;
        margin-bottom: 14px;
    }}
    .os-brand {{
        display: flex;
        align-items: baseline;
        gap: 12px;
    }}
    .os-brand-title {{
        font-size: 1.45rem;
        font-weight: 700;
        letter-spacing: 0.14em;
        color: #FFFFFF;
    }}
    .os-brand-sub {{
        font-size: 0.88rem;
        color: var(--accent-cyan);
        font-weight: 500;
        letter-spacing: 0.04em;
    }}
    .os-disclaimer-pill {{
        font-size: 0.76rem;
        color: #CBD5E1;
        background: rgba(148, 168, 196, 0.12);
        border: 1px solid rgba(148, 168, 196, 0.3);
        border-radius: 999px;
        padding: 4px 12px;
        letter-spacing: 0.03em;
    }}

    /* Status Badges */
    .badge {{
        display: inline-block;
        padding: 4px 12px;
        border-radius: 6px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.82rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
    }}
    .badge-ok {{
        background: rgba(16, 185, 129, 0.16);
        color: #34D399;
        border: 1px solid rgba(16, 185, 129, 0.45);
    }}
    .badge-warn {{
        background: rgba(245, 158, 11, 0.18);
        color: #FBBF24;
        border: 1px solid rgba(245, 158, 11, 0.5);
    }}
    .badge-crit {{
        background: rgba(239, 68, 68, 0.20);
        color: #F87171;
        border: 1px solid rgba(239, 68, 68, 0.55);
    }}
    .badge-cyan {{
        background: rgba(0, 212, 255, 0.14);
        color: #00D4FF;
        border: 1px solid rgba(0, 212, 255, 0.4);
    }}

    /* Aerospace Cards */
    .os-card {{
        background: rgba(12, 24, 41, 0.92);
        border: 1px solid var(--border-subtle);
        border-radius: 10px;
        padding: 16px 18px;
        margin-bottom: 12px;
    }}
    .os-card-warn {{
        border-left: 4px solid var(--status-warn);
        background: rgba(245, 158, 11, 0.07);
    }}
    .os-card-crit {{
        border-left: 4px solid var(--status-crit);
        background: rgba(239, 68, 68, 0.08);
    }}
    .os-card-ok {{
        border-left: 4px solid var(--status-ok);
    }}
    .os-card-label {{
        font-size: 0.80rem;
        text-transform: uppercase;
        letter-spacing: 0.09em;
        color: var(--text-muted);
        font-weight: 600;
        margin-bottom: 4px;
    }}
    .os-card-val {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 1.65rem;
        font-weight: 700;
        color: #FFFFFF;
        line-height: 1.2;
    }}
    .os-card-sub {{
        font-size: 0.86rem;
        color: #CBD5E1;
        margin-top: 6px;
    }}

    /* Presentation Guided Banner */
    .os-presenter-bar {{
        background: linear-gradient(135deg, rgba(0, 212, 255, 0.12), rgba(12, 24, 41, 0.96));
        border: 1px solid var(--border-strong);
        border-radius: 12px;
        padding: 16px 20px;
        margin-bottom: 14px;
    }}
    .os-presenter-step {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.84rem;
        color: var(--accent-cyan);
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
    }}
    .os-presenter-caption {{
        font-size: 1.08rem;
        color: #FFFFFF;
        margin-top: 6px;
        line-height: 1.45;
    }}
    .os-presenter-hint {{
        font-size: 0.85rem;
        color: #94A8C4;
        margin-top: 6px;
    }}

    /* Security Pipeline Gate Chips */
    .gate-grid {{
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
        gap: 10px;
        margin: 12px 0;
    }}
    .gate-box {{
        background: rgba(12, 24, 41, 0.95);
        border-radius: 8px;
        padding: 11px 12px;
        border: 1px solid var(--border-subtle);
    }}
    .gate-pass {{
        border-top: 3px solid #10B981;
    }}
    .gate-fail {{
        border-top: 3px solid #EF4444;
        background: rgba(239, 68, 68, 0.09);
    }}
    .gate-title {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.78rem;
        font-weight: 700;
        color: #FFFFFF;
        margin-bottom: 4px;
    }}
    .gate-detail {{
        font-size: 0.80rem;
        color: #CBD5E1;
        line-height: 1.35;
    }}

    /* Streamlit Button Refinements */
    div.stButton > button {{
        border-radius: 8px !important;
        font-weight: 600 !important;
        letter-spacing: 0.02em;
        border: 1px solid rgba(0, 212, 255, 0.35) !important;
        background-color: #0E1F38 !important;
        color: #F0F6FC !important;
        transition: all 0.16s ease !important;
    }}
    div.stButton > button:hover {{
        border-color: #00D4FF !important;
        background-color: #142D4F !important;
        color: #FFFFFF !important;
    }}
    div.stButton > button[kind="primary"] {{
        background: linear-gradient(90deg, #0099CC, #00C2EA) !important;
        color: #04101E !important;
        border: none !important;
        font-weight: 700 !important;
    }}
    div.stButton > button[kind="primary"]:hover {{
        background: linear-gradient(90deg, #00B4E6, #2CE0FF) !important;
        color: #04101E !important;
    }}

    /* Metric styling */
    [data-testid="stMetricValue"] {{
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 1.6rem !important;
        color: #FFFFFF !important;
    }}
    [data-testid="stMetricLabel"] {{
        font-size: 0.88rem !important;
        color: #94A8C4 !important;
        text-transform: uppercase;
        letter-spacing: 0.06em;
    }}

    /* Opening Hero Overlay */
    .opening-hero-box {{
        text-align: center;
        padding: 14px 20px 6px 20px;
    }}
    .opening-title {{
        font-size: 3.1rem;
        font-weight: 800;
        letter-spacing: 0.22em;
        color: #FFFFFF;
        margin-bottom: 4px;
        text-shadow: 0 0 28px rgba(0, 212, 255, 0.35);
    }}
    .opening-sub {{
        font-size: 1.25rem;
        color: #00D4FF;
        letter-spacing: 0.08em;
        font-weight: 500;
        margin-bottom: 8px;
    }}
    .opening-project-line {{
        font-size: 0.96rem;
        color: #CBD5E1;
        max-width: 820px;
        margin: 0 auto 10px auto;
    }}
    </style>
    """
