"""
Shared design-system CSS for all pages.

Palette (from hydrogen_dashboard_v3.jsx):
  Turquoise      #29e7cd   — brand accent, positive outputs
  Deep Space     #13293d   — headers, primary text
  Lavender Blush #ebebeb   — page background
  White          #ffffff   — panel surfaces
  Dim Grey       #6c6f7d   — secondary labels
  Ruby Red       #a31621   — danger, conventional pathway
"""
import streamlit as st

_FONTS = "@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@300;400;500;600;700;800&family=Epilogue:wght@400;500;700;800&display=swap');"

_CSS = """
<style>
{fonts}

/* ── Root variables ───────────────────────────────────────────────────── */
:root {{
  --cyan:     #29e7cd;
  --deep:     #13293d;
  --blush:    #ebebeb;
  --grey:     #6c6f7d;
  --white:    #ffffff;
  --red:      #a31621;
  --border:   #ddd5da;
  --mid:      #c8bcc3;
  --cyan-bg:  rgba(41,231,205,0.10);
  --cyan-bdr: rgba(41,231,205,0.35);
  --green:    #0ea890;
}}

/* ── Typography ───────────────────────────────────────────────────────── */
html, body, [class*="css"] {{
  font-family: 'Manrope', sans-serif;
}}

h1, h2, h3, h4 {{
  font-family: 'Epilogue', sans-serif;
  color: var(--deep);
  letter-spacing: -0.02em;
}}

h1 {{ font-size: 26px; font-weight: 800; line-height: 1.15; }}
h2 {{ font-size: 20px; font-weight: 700; }}
h3 {{ font-size: 15px; font-weight: 700; }}

/* ── App background ───────────────────────────────────────────────────── */
.stApp {{ background-color: var(--blush); }}

/* ── Main content block ───────────────────────────────────────────────── */
.block-container {{
  padding-top: 28px;
  max-width: 1320px;
}}

/* ── Sidebar ──────────────────────────────────────────────────────────── */
[data-testid="stSidebar"] {{
  background-color: var(--white);
  border-right: 1px solid var(--border);
}}

[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3 {{
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.18em;
  text-transform: uppercase;
  color: var(--grey);
  margin-bottom: 6px;
  padding-bottom: 4px;
  border-bottom: 1px solid var(--border);
}}

/* ── Metric cards ─────────────────────────────────────────────────────── */
[data-testid="stMetric"] {{
  background: var(--white);
  border: 1px solid var(--border);
  border-top: 3px solid var(--cyan);
  padding: 14px 16px 12px;
}}

[data-testid="stMetricLabel"] > div {{
  font-family: 'Manrope', sans-serif;
  font-size: 9px !important;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--grey) !important;
}}

[data-testid="stMetricValue"] {{
  font-family: 'Epilogue', sans-serif !important;
  font-size: 28px !important;
  font-weight: 800 !important;
  color: var(--deep) !important;
  letter-spacing: -0.02em;
  line-height: 1.1;
}}

[data-testid="stMetricDelta"] {{
  font-size: 10px;
  font-weight: 600;
}}

/* ── Dividers ─────────────────────────────────────────────────────────── */
hr {{ border-color: var(--border); }}

/* ── Chart containers ─────────────────────────────────────────────────── */
[data-testid="stPlotlyChart"] {{
  background: var(--white);
  border: 1px solid var(--border);
  padding: 4px;
}}

/* ── DataFrames / tables ──────────────────────────────────────────────── */
[data-testid="stDataFrame"] {{
  background: var(--white);
  border: 1px solid var(--border);
}}

/* ── Expanders ────────────────────────────────────────────────────────── */
[data-testid="stExpander"] {{
  background: var(--white);
  border: 1px solid var(--border) !important;
}}

/* ── Tabs ─────────────────────────────────────────────────────────────── */
[data-testid="stTabs"] [role="tab"] {{
  font-family: 'Manrope', sans-serif;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--grey);
}}

[data-testid="stTabs"] [role="tab"][aria-selected="true"] {{
  color: var(--deep);
  border-bottom-color: var(--cyan);
}}

/* ── Info / success / warning boxes ──────────────────────────────────── */
[data-testid="stInfoMessage"] {{
  background: var(--cyan-bg);
  border-left: 3px solid var(--cyan);
  color: var(--deep);
  font-size: 11px;
}}

/* ── Buttons ──────────────────────────────────────────────────────────── */
.stButton > button {{
  font-family: 'Manrope', sans-serif;
  font-weight: 700;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  font-size: 10px;
  border-radius: 0;
  border: 1px solid var(--deep);
  background: var(--deep);
  color: var(--cyan);
}}

.stButton > button:hover {{
  background: var(--cyan);
  color: var(--deep);
  border-color: var(--cyan);
}}

/* ── Sliders ──────────────────────────────────────────────────────────── */
[data-testid="stSlider"] [data-baseweb="slider"] [role="slider"] {{
  background: var(--deep);
  border: 2px solid var(--cyan);
  border-radius: 0;
}}

/* ── Section subheaders ───────────────────────────────────────────────── */
.section-eyebrow {{
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.18em;
  text-transform: uppercase;
  color: var(--grey);
  margin-bottom: 10px;
  display: block;
}}




/* ── Panel card utility class ─────────────────────────────────────────── */
.tea-panel {{
  background: var(--white);
  border: 1px solid var(--border);
  padding: 20px 22px;
  margin-bottom: 12px;
}}

.tea-panel-head {{
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.15em;
  text-transform: uppercase;
  color: var(--grey);
  margin-bottom: 14px;
  display: flex;
  justify-content: space-between;
  align-items: center;
}}

.tea-badge {{
  font-size: 8px;
  font-weight: 700;
  letter-spacing: 0.1em;
  background: var(--cyan-bg);
  border: 1px solid var(--cyan-bdr);
  color: var(--green);
  padding: 2px 8px;
}}

/* ── Title tag ──────────────────────────────────────────────────────── */

.tea-title {{
  font-size: 16px;
  font-weight: 800;
  letter-spacing: 0.2em;
  text-transform: uppercase;
  color: var(--cyan);
  background: var(--blush);
  display: inline-block;
  padding: 3px 10px;
  margin-bottom: 10px;
}}

/* ── Eyebrow tag ──────────────────────────────────────────────────────── */

.tea-eyebrow {{
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.2em;
  text-transform: uppercase;
  color: var(--cyan);
  background: var(--cyan-bg);
  border: 1px solid var(--cyan-bdr);
  display: inline-block;
  padding: 3px 10px;
  margin-bottom: 10px;
}}

/* ── Process flow strip ───────────────────────────────────────────────── */
.flow-strip {{
  background: var(--white);
  border: 1px solid var(--border);
  padding: 18px 26px;
  display: flex;
  align-items: center;
  overflow: hidden;
  margin-bottom: 22px;
}}

.flow-node {{
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
}}

.flow-box {{
  padding: 6px 13px;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.13em;
  text-transform: uppercase;
  border: 1px solid;
  white-space: nowrap;
  font-family: 'Manrope', sans-serif;
}}

.flow-box.feed    {{ border-color: var(--border); color: var(--grey); }}
.flow-box.reactor {{ border-color: var(--green);  color: var(--green);  background: rgba(14,168,144,0.06); }}
.flow-box.carbon  {{ border-color: #22c97a;        color: #1a9e5e;       background: rgba(34,201,122,0.06); }}
.flow-box.steel   {{ border-color: var(--deep);    color: var(--deep);   background: rgba(19,41,61,0.04); }}

.flow-sub {{
  font-size: 7.5px;
  color: var(--grey);
  letter-spacing: 0.07em;
  font-weight: 400;
  font-family: 'Manrope', sans-serif;
}}

.flow-connector {{
  flex: 1;
  min-width: 18px;
  height: 1px;
  background: linear-gradient(90deg, var(--border), var(--mid), var(--border));
  position: relative;
  margin: 0 2px;
}}

.flow-connector::after {{
  content: '›';
  position: absolute;
  right: -4px;
  top: -8px;
  color: var(--mid);
  font-size: 14px;
}}

/* ── Out rows (key-value table) ───────────────────────────────────────── */
.out-row {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6px 0;
  border-bottom: 1px solid var(--blush);
  font-size: 10px;
  font-family: 'Manrope', sans-serif;
}}

.out-k {{
  font-weight: 600;
  color: var(--grey);
  letter-spacing: 0.05em;
  text-transform: uppercase;
  font-size: 8.5px;
}}

.out-v {{ font-weight: 700; color: var(--deep); }}
.out-v.hi  {{ color: var(--green); }}
.out-v.red {{ color: var(--red);   }}

/* ── Caption / footer text ────────────────────────────────────────────── */
.stCaption, [data-testid="stCaptionContainer"] {{
  font-size: 10px;
  color: var(--grey);
  letter-spacing: 0.02em;
}}
</style>
"""


def inject_theme() -> None:
    """Inject the design-system CSS into the current Streamlit page."""
    st.markdown(_CSS.format(fonts=_FONTS), unsafe_allow_html=True)


def flow_strip_html(*nodes: tuple[str, str, str]) -> str:
    """
    Build a process-flow strip as an HTML string.

    Each node is a 3-tuple: (label, sub-label, css-class)
    css-class: one of 'feed', 'reactor', 'carbon', 'steel'
    Connectors are inserted automatically between nodes.
    """
    parts = []
    for i, (label, sub, cls) in enumerate(nodes):
        if i > 0:
            parts.append('<div class="flow-connector"></div>')
        parts.append(
            f'<div class="flow-node">'
            f'<div class="flow-box {cls}">{label}</div>'
            f'<div class="flow-sub">{sub}</div>'
            f'</div>'
        )
    inner = "\n".join(parts)
    return f'<div class="flow-strip">{inner}</div>'


PROCESS_FLOW_HTML = flow_strip_html(
    ("Methane",     "CH₄ feedstock",       "feed"),
    ("Pyrolysis",   "Iron-ore catalyst",   "reactor"),
    ("Hydrogen",    "Green reductant",     "reactor"),
    ("Graphite",    "Solid carbon C",      "carbon"),
    ("DRI Furnace", "H₂ reduction",        "reactor"),
    ("EAF",         "Electric arc furn.",  "reactor"),
    ("Green Steel", "Near-zero product",   "steel"),
)
