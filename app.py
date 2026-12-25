"""Auckland Property Insights: suburb property dashboard.

Reads only data/clean/, the SA2 geojson (the Glossary is written for dashboard readers).
Run: streamlit run app.py      Previous design: app_v1_2026-11-18.py
"""
import base64
import glob
import html
import io
import os
import json
import re
import subprocess
import time
import unicodedata
from urllib.parse import urlencode

import markdown
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from docx import Document
from fpdf import FPDF, XPos, YPos
from plotly.subplots import make_subplots

import importlib

import chat
import city
import crime_context
import search
import sources

# Streamlit Cloud reruns app.py after a deploy but keeps the modules it already imported: a stale search.py served
# Auckland's data under the Christchurch picker (5 Dec 2026). Reload any helper whose file is newer than its loaded copy.
for _m in (city, search, crime_context, chat, sources):  # dependency order
    if max(os.path.getmtime(f) for f in (_m.__file__, getattr(_m, "YML", _m.__file__))) > getattr(_m, "LOADED", 0):
        importlib.reload(_m)
from crime_context import crime_note, TYPES as CRIME_TYPES, crime_explanation, crime_parts  # noqa: E402 (after the reload above)
from search import _sa2_rows, with_home_rent, check_note, load_data, rent_areas, rent_period, rental_search, default_inner_city, rent_sample_fails  # noqa: E402

# The visitor's city: the sidebar picker (key "city"), first from the link (?city=christchurch), else CITY env / Auckland
if st.session_state.get("city") not in city.CITIES:
    st.session_state["city"] = st.query_params.get("city", city.CITY) if st.query_params.get("city") in city.CITIES else city.CITY
    if st.query_params.get("city") in city.CITIES:  # a city link opens that city's Overview; a bare link opens the NZ home page
        st.session_state.setdefault("view", "Data & Methods" if st.query_params.get("view") == "methods" else "Overview")  # README link
HOME = "NZ home"  # not a sidebar item: the "All NZ cities" button sets view to None, which shows it
if st.session_state.get("view") == HOME:  # older links and the tests name it
    st.session_state["view"] = None
# A city picked on the NZ home page opens its Overview. Set here, before the City and View widgets exist.
if (picked := st.session_state.pop("go_city", None)) in city.CITIES:
    st.session_state.update(city=picked, view="Overview")
    for k in [k for k in st.session_state if k.startswith("ask_") and k != "ask_used"]:  # a fresh chat, as city_changed()
        del st.session_state[k]
    st.query_params["city"] = picked
city.use(st.session_state["city"])
CLEAN = str(city.CLEAN)
# City wording (city.py): name, valuation year and source, footer sources
CN, CVY, CVSRC, SOURCES = city.NAME, city.CFG["cv_year"], city.CFG["cv_source"], city.CFG["sources"]
# No open council valuation (city.py cv=None, e.g. Wellington): CV and yield tiles and table columns are dropped (kpis,
# dataframe), and the investor screen, its quick lists and the Yield & rent screen are hidden
HAS_CV = bool(city.CFG["cv"])
CV_LABEL = re.compile(r"\bCV\b|capital value|yield|value score|screen rank", re.I)
st.set_page_config(page_title=f"{city.NAME} Property Insights", page_icon="🏠", layout="wide")

# ---------- design tokens ----------
# Palette and card style follow SA Property Insights (the Adelaide dashboard), at the user's request (21 Nov 2026)
INK, MUTED, LINE = "#18222f", "#647181", "#d9dfdc"
GREEN, AMBER, BLUE, RED = "#176b5b", "#a87922", "#285f96", "#c94e3f"   # KPI borders: count, rent/price, volume, risk
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]  # dataviz categorical order
SEQ = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
DIV = ["#184f95", "#5598e7", "#f0efec", "#ec8a89", "#b8302f"]

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"], p, label, li, span, div, h1, h2, h3, h4, button, input { font-family: 'Inter', system-ui, sans-serif !important; }
/* Icons are ligatures in Streamlit's icon font; the Inter rule above would print them as words ("keyboard_double_arrow_left") */
[data-testid="stIconMaterial"] { font-family: 'Material Symbols Rounded' !important; }
.stApp { background: #f5f6f1; }
.block-container { padding-top: 1.4rem; max-width: 1480px; }
h1, h2, h3 { color: #18222f; letter-spacing: 0; }
section[data-testid="stSidebar"] { background: #ffffff; border-right: 1px solid #d9dfdc; }
section[data-testid="stSidebar"] [role="radiogroup"] label p { font-weight: 650; }
.card { background: #fff; border-radius: 8px; box-shadow: 0 12px 30px rgba(24,34,47,0.06); border: 1px solid #d9dfdc; padding: 18px 20px; margin-bottom: 14px; }
.card h4 { margin: 0 0 6px; font-size: 1rem; color: #18222f; }
.card p, .card li { font-size: .88rem; color: #3b4654; line-height: 1.5; }
.kicker { font-size: .78rem; font-weight: 800; color: #176b5b; text-transform: uppercase; }
.hero h1 { font-size: 2.15rem; font-weight: 850; margin: 4px 0 4px; line-height: 1.05; }
.hero p { color: #647181; margin: 0; }
.note-box { color: #55471f; background: #fbf5e7; border: 1px solid #ead9ad; border-radius: 8px; padding: .9rem 1rem; font-size: .9rem; line-height: 1.45; margin-bottom: 14px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(165px, 1fr)); gap: 14px; margin: 4px 0 18px; }
.kpi { background: #fff; border-radius: 8px; border: 1px solid #d9dfdc; box-shadow: 0 10px 24px rgba(24,34,47,0.06); border-top: 4px solid var(--c); padding: 1rem; }
.kpi .l { font-size: .74rem; color: #647181; font-weight: 800; text-transform: uppercase; }
.kpi .v { font-size: 1.62rem; font-weight: 850; color: #18222f; margin-top: 4px; }
.kpi .c { font-size: .8rem; color: #647181; margin-top: 4px; line-height: 1.3; }
.stButton > button { background: linear-gradient(135deg, #176b5b, #285f96) !important; color: #fff !important; border: 0 !important;
  border-radius: 8px !important; font-weight: 800 !important; min-height: 2.8rem; box-shadow: 0 10px 22px rgba(24,34,47,0.18) !important; }
.stButton > button * , .stDownloadButton > button * { color: #fff !important; }
.stButton > button:hover { filter: brightness(1.08); }
.stDownloadButton > button { background: linear-gradient(135deg, #a87922, #c94e3f) !important; color: #fff !important; border: 0 !important;
  border-radius: 8px !important; font-weight: 800 !important; }
.score { color: #fff; background: #176b5b; border-radius: 999px; padding: 2px 9px; font-size: .78rem; font-weight: 800; float: right; }
.stTabs [data-baseweb="tab"] { border-radius: 8px 8px 0 0; padding: .5rem .8rem; font-weight: 750; }
.stTabs [aria-selected="true"] { background: #fff !important; border: 1px solid #d9dfdc; border-bottom-color: #fff; }
.stTabs [aria-selected="true"] * { color: #176b5b !important; }
.badge { display: inline-block; font-size: .72rem; font-weight: 600; padding: 2px 10px; border-radius: 999px; margin: 0 6px 6px 0; }
.badge.ok { background: #dcfce7; color: #166534; } .badge.warn { background: #fef3c7; color: #92400e; }
.badge.bad { background: #fee2e2; color: #991b1b; } .badge.info { background: #dbeafe; color: #1e40af; }
.pill { display: inline-block; background: #f1f5f9; border-radius: 8px; padding: 4px 9px; margin: 6px 6px 0 0; font-size: .78rem; color: #475569; }
.pill b { color: #0f172a; }
.snap .name { font-weight: 700; font-size: 1rem; color: #0f172a; } .snap .type { font-size: .76rem; color: #64748b; margin-bottom: 8px; }
.caveat { font-size: .78rem; color: #64748b; margin: 2px 0 16px; line-height: 1.45; }
.brand .t { font-weight: 800; font-size: 1.08rem; color: #0f172a; } .brand .s { font-size: .8rem; color: #64748b; margin-bottom: 10px; }
[data-testid="stPlotlyChart"], [data-testid="stDataFrame"] { background: #fff; border-radius: 12px; box-shadow: 0 2px 8px rgba(0,0,0,0.04); padding: 6px; }
.stTabs [data-baseweb="tab-list"] { gap: 6px; }
.fact { background: #fff; border-radius: 10px; border-left: 7px solid var(--c); box-shadow: 0 2px 8px rgba(0,0,0,0.04); padding: 14px 18px; margin-bottom: 10px; }
.fact .ft { font-weight: 700; font-size: 1.1rem; color: #0f172a; } .fact .fx { font-size: 1rem; color: #334155; margin-top: 3px; line-height: 1.5; }
</style>
""", unsafe_allow_html=True)


# ---------- small helpers ----------
def esc(x):
    return html.escape(str(x))


def money(v):
    return "—" if pd.isna(v) else f"${v:,.0f}"


def num(v, f="{:.1f}", suffix=""):
    return "—" if pd.isna(v) else f.format(v) + suffix


def kpis(items):
    """items: (label, value, caption, colour)."""
    items = [i for i in items if HAS_CV or not CV_LABEL.search(i[0])]
    st.markdown('<div class="kpis">' + "".join(
        f'<div class="kpi" style="--c:{c}"><div class="l">{esc(label)}</div><div class="v">{esc(v)}</div><div class="c">{esc(cap)}</div></div>'
        for label, v, cap, c in items) + "</div>", unsafe_allow_html=True)


def card(inner_html):
    st.markdown(f'<div class="card">{inner_html}</div>', unsafe_allow_html=True)


def md_card(title, body):
    card(markdown.markdown(f"#### {title}\n\n{body}"))


def dataframe(df, column_config=None, **kw):
    """st.dataframe with floats rounded as shown, so the table's CSV download matches the screen (re-test 6 Dec 2026: 622.2094978192126)."""
    df = df.copy() if HAS_CV else df[[c for c in df.columns if not CV_LABEL.search(str(c))]].copy()
    for c in df.select_dtypes("float").columns:
        fmt = ((column_config or {}).get(c) or {}).get("type_config", {}).get("format") or "%.1f"
        dp = re.search(r"\.(\d)f", fmt)
        df[c] = df[c].round(int(dp.group(1)) if dp else 0 if fmt.endswith("d") else 1)
    return st.dataframe(df, column_config=column_config, **kw)


def caveat(text):
    st.markdown(f'<div class="caveat">{esc(text)}</div>', unsafe_allow_html=True)


def badge_html(items):
    return "".join(f'<span class="badge {k}">{esc(t)}</span>' for t, k in items)


def style(fig, height=360, title=None):
    fig.update_layout(height=height, title=title, margin=dict(l=10, r=10, t=44 if title else 16, b=10),
                      paper_bgcolor="#ffffff", plot_bgcolor="#ffffff", hovermode="closest",
                      font=dict(family="Inter, system-ui, sans-serif", color=INK, size=12), title_font=dict(size=15),
                      legend=dict(orientation="h", y=-0.18, x=0))
    fig.update_xaxes(showgrid=False, linecolor=LINE)
    fig.update_yaxes(gridcolor="#f1f5f9", zeroline=False)
    return fig


# ---------- data ----------
# st.cache_data hashes only the cached function's own code, so a deploy with new clean files (or a changed search.py) kept serving
# the old frames (KeyError 'nzdep2023', 29 Nov 2026). The newest clean-file time is part of the key, so new data reloads.
# search.LOADED is too: a stale search.py once cached Auckland frames under the Christchurch key (5 Dec 2026).
STAMP = tuple((os.path.basename(p), os.stat(p).st_mtime_ns) for p in sorted(glob.glob(f"{CLEAN}/*.csv")))


@st.cache_data(max_entries=2 * len(city.CITIES))
def load(level, stamp, city_key, loaded):  # search.py: shared with the chat; suburb and SA2 level per city
    return load_data(level)


@st.cache_data(max_entries=len(city.CITIES))
def sa2_figures(stamp, city_key, loaded):
    """SA2 rows only (no series), for the suburb drill-down, so it doesn't load the whole SA2 level."""
    s, t = _sa2_rows(), pd.read_csv(f"{CLEAN}/rent_by_type_sa2.csv", dtype={"beds": str})
    allh = t[(t["dwelling"] == "ALL") & (t["beds"] == "ALL")]
    s["median_rent_weekly"] = s["median_rent_weekly"].mask(s["sa2_code"].isin(allh.loc[rent_sample_fails(allh), "sa2_code"]))
    return s[["sa2_code", "sa2_name", "population_2023", "median_rent_weekly", "crime_per_1000_residents",
                        "analysis_ready", "crime_total", "flag_crime_hotspot", *CRIME_TYPES.values()]].set_index("sa2_code")


@st.cache_data(max_entries=3 * len(city.CITIES))
def geo(level, city_key, stamp):
    # Plain json, no geopandas, so Streamlit Cloud installs only light packages. Suburb file: build_suburbs.py map_file()
    if level in ("suburb", "analysis"):  # analysis: union of each suburb's assigned SA2s (build_suburbs.py analysis_map())
        path, key = city.DATA / "boundaries" / f"{city.CITY}_suburbs_{'map' if level == 'suburb' else 'analysis_map'}.geojson", "suburb_id"
    else:
        path, key = city.SA2_FILE, "SA22023_V1_00"
    with open(path, encoding="utf-8") as fh:
        g = json.load(fh)
    for f in g["features"]:
        f["properties"] = {"sa2_code": int(f["properties"][key])}  # same key as the data rows (search._suburb_rows)
    return g


def map_geo(level):
    path = (city.SA2_FILE if level == "sa2" else city.DATA / "boundaries" /
            f"{city.CITY}_suburbs_{'map' if level == 'suburb' else 'analysis_map'}.geojson")
    return geo(level, city.CITY, path.stat().st_mtime_ns)


VIEWS = ["Overview", f"{CN}'s Story", f"Ask {CN}",f"Rent in {CN}", "Explore suburb", "Compare suburbs", "Yield & rent screen", "Map lab", "Suburb in plain English",
         "Find a rental under my budget", "Family screen", "Data & Methods", "Glossary"]
if city.CITY != "auckland":  # the Story page's charts and findings are Auckland's (visualizations/, Notebooks 01-08)
    VIEWS.remove(f"{CN}'s Story")
if not HAS_CV:  # its budget, yield and screen rank all need valuations
    VIEWS.remove("Yield & rent screen")


def city_changed():
    """Picker callback: same page in the new city (Story is Auckland only), a fresh chat, and the city in the link."""
    new = city.CITIES[st.session_state["city"]]["name"]
    v = st.session_state.get("view") or ""  # None = NZ home, which stays
    for old in (c["name"] for c in city.CITIES.values()):
        v = v.replace(old, new)
    gone = (v.endswith("'s Story") and st.session_state["city"] != "auckland"
            or v == "Yield & rent screen" and not city.CITIES[st.session_state["city"]]["cv"])
    st.session_state["view"] = ("Overview" if gone else v) or None
    for k in [k for k in st.session_state if k.startswith("ask_") and k != "ask_used"]:  # ask_used: the visitor's AI quota
        del st.session_state[k]
    st.query_params["city"] = st.session_state["city"]
with st.sidebar:
    st.button("← All NZ cities", key="go_home", on_click=lambda: st.session_state.update(view=None))
    st.markdown(f'<div class="brand"><div class="t">{CN} Property Insights</div><div class="s">Suburb Property Dashboard</div></div>',
                unsafe_allow_html=True)
    st.selectbox("City", list(city.CITIES), format_func=lambda k: city.CITIES[k]["name"], key="city", on_change=city_changed)
    # key: methods_link() switches to Data & Methods; no selection (None) = NZ home, also for a bare link on first load
    view = st.radio("View", VIEWS, label_visibility="collapsed", key="view", index=None) or HOME  # index fixed: changing it renews the widget
    st.divider()
    LEVEL = st.radio("Show figures for", ["suburb", "sa2"], horizontal=True, key="level",
                     format_func={"suburb": "Suburbs", "sa2": "SA2 areas"}.get)
# Streamlit keeps the last run's elements on screen until this run redraws them, so after a city, view or level switch the old
# city's tables (and the Ask chat) showed for 6-8 s on Cloud (re-test 6 Dec 2026); a keyed container did not clear them.
# Two page slots, swapped on every switch: the old page's slot gets an empty element before the slow data load, which drops it
# at once. Ordinary reruns keep the same slot, so they don't flicker.
SWITCHED = st.session_state.get("page_key") != (city.CITY, view, LEVEL)
if SWITCHED:
    st.session_state["page_key"], st.session_state["page_slot"] = (city.CITY, view, LEVEL), 1 - st.session_state.get("page_slot", 0)
PAGE = [st.container() if st.session_state["page_slot"] == i else st.empty() for i in (0, 1)][st.session_state["page_slot"]]
LOADING = PAGE.empty()
if SWITCHED:
    LOADING.info(f"Loading {CN}: {view}…")
SUB = LEVEL == "suburb"
UNIT = "suburb" if SUB else "SA2"
D = load(LEVEL, STAMP, city.CITY, search.LOADED)
if D.get("city") != city.CITY:  # a stale cache or helper module served another city's frames (5 Dec 2026): reload once
    load.clear()
    D = load(LEVEL, STAMP, city.CITY, search.LOADED)
    if D.get("city") != city.CITY:  # never show one city's rows under another city's name
        st.error(f"{CN} data did not load correctly. Please reload the page in a minute.")
        st.stop()
S = D["sa2"]
READY = S[S["analysis_ready"]]
RANKED = S[S["ranked"] == True]  # noqa: E712 (object column after merge)
BY_NAME = S.set_index("sa2_name")
# Auckland totals count each SA2 once: places sharing a parent SA2 repeat its residents
OWN = S[S["independent"]]
# Benchmarks (percentiles, quick lists, medians, map colours) use independently represented rows only, so adding or removing a
# place that borrows a parent SA2 can't move another suburb's figure. Borrowed places keep their wider-area warning.
BENCH = READY[READY["independent"]]
# budget pages open at the typical passing 3-bed house rent, so the first view is not empty (review 20 Dec: $580/$600 gave 0)
TYPICAL_3BED = int(round(S.loc[S["flag_verify_3bed_house"] != True, "rent_3bed_house"].median(), -1))  # noqa: E712
AREAS_DESC = "LINZ suburbs and localities" if SUB else "Stats NZ SA2 areas"
AREA_NOTE = ("Suburbs are LINZ suburbs built from Stats NZ SA2 areas; suburb rents are a lodgement-weighted mean of MBIE rent-area "
             "medians and census medians are weighted means of SA2 medians, so both are approximate."
             if SUB else "SA2 areas are close to suburbs but boundaries differ.")
# Areas whose all-dwelling rent is thin or swings between quarters (e.g. Otara Central $350-$750): their growth figures are noise
_all = D["by_type"][(D["by_type"]["dwelling"] == "ALL") & (D["by_type"]["beds"] == "ALL")]
JUMPY = set(_all.loc[rent_sample_fails(_all), "sa2_code"])  # noqa: E712
JUMPY_NOTE = "check: few rentals, fewer than three quarters, or prices jump around"
ALL_RENT = _all.set_index("sa2_code").rename(columns={"lodged_bonds_4q_in_suburb": "bonds_apportioned"})
DIST_FROM = ("a point inside the suburb's LINZ boundary (its representative point, not the centre)" if SUB
             else "the SA2's representative point (a point inside it, not the centre)")
RENT_PERIOD = rent_period(D)
DATA_REFRESHED = "20 December 2026"  # last rebuild of data/clean (git log -1 -- data/clean); release_checks.py compares
# File 8 backtest, shown beside every forecast: the selected model ("auckland") against the unchanged-rent benchmark ("naive")
@st.cache_data
def backtest(city_key, stamp):
    return pd.read_csv(f"{CLEAN}/rent_forecast_backtest.csv").set_index(["test", "h", "model"])["mape"]


_bt = backtest(city.CITY, STAMP)
LATEST, ROLLING = "trained to Sep 2024", "13 origins 2012-2024"
FC_COVERAGE = pd.read_csv(f"{CLEAN}/rent_forecast_coverage.csv").iloc[0]  # combined, year 1 and year 2 (File 8 Step 5)
FC_WEAK = FC_COVERAGE.cover_pct < 60  # an 80% range that held under 60% of the outcomes it was tested on
FC_KIND = "Experimental (weak)" if FC_WEAK else "Experimental"
FC_LABEL = f"{FC_KIND} {CN}-trend scenario"
HAS_CV_CHANGE = BENCH["cv_change_2021_2024_pct"].notna().any()
RISK_INPUTS = "crime, rent volatility, " + ("CV fall, " if HAS_CV_CHANGE else "") + "rental depth"
INPUT_COUNT = 7 if HAS_CV_CHANGE else 6
MOSQUE_SOURCE = city.mosque_note()
NZDEP_NOTE = ("Deprivation: NZDep2023 (University of Otago, CC BY 4.0), built from nine 2023 Census answers (income, benefits, jobs, "
              "qualifications, home ownership, single parents, crowding, damp or mould, no internet at home). It describes the area, not any "
              "household, and the 1–10 scale is a ranking: 10 is not twice as deprived as 5."
              + (" Suburb figure: population-weighted average of its SA2 scores, placed in the national SA2 deciles (approximate)." if SUB else ""))
FC_NOTE = (f"{FC_LABEL}: {CN}'s damped rent trend applied to this area's current rent, so every area gets the same % change. "
           f"Chosen because over 13 tests (starting each September, 2012–2024) its average error was {_bt[ROLLING, 1, 'auckland']:.1f}% "
           f"at one year and {_bt[ROLLING, 2, 'auckland']:.1f}% at two, against {_bt[ROLLING, 1, 'naive']:.1f}% and "
           f"{_bt[ROLLING, 2, 'naive']:.1f}% for assuming rent stays unchanged. In the latest test (trained to Sep 2024, scored "
           f"Oct 2024–Sep 2026), errors for unchanged rent versus the trend model were "
           f"{_bt[LATEST, 1, 'naive']:.1f}% against {_bt[LATEST, 1, 'auckland']:.1f}% "
           f"at one year, {_bt[LATEST, 2, 'naive']:.1f}% against {_bt[LATEST, 2, 'auckland']:.1f}% at two. "
           # File 8 Step 5 output (bands from tests ending by Sep 2024, scored on 2024-26)
           f"Range = 10th to 90th percentile of past errors; ranges built from tests that ended by Sep 2024 held "
           f"{FC_COVERAGE.cover_pct:.0f}% of 2024–26 outcomes ({FC_COVERAGE.cover_y1_pct:.0f}% at one year, {FC_COVERAGE.cover_y2_pct:.0f}% at two), "
           + ("weak coverage in past tests: do not treat this range as a guide." if FC_WEAK
              else "so treat them as a guide, not a guarantee.")
           + (f" Suburb scenarios reuse the SA2 model's {CN} growth factors and error ranges on the suburb's current rent; "
              "no accuracy has been measured for suburbs." if SUB else ""))
on = lambda r, k: r.get(k) == True  # noqa: E731,E712 (blank flags are NaN, which is truthy)


def fc_range(r, y):
    """Past-error range for forecast year y (1 or 2), with the weak-coverage warning beside the figures."""
    return (f"past-error range {money(r.get(f'y{y}_low'))}–{money(r.get(f'y{y}_high'))}"
            + (f" (weak coverage in past tests: held {FC_COVERAGE[f'cover_y{y}_pct']:.0f}% — do not treat this range as a guide)" if FC_WEAK else ""))


def fc_caption(r, y):
    if pd.isna(r.get(f"forecast_rent_y{y}")):
        return "No scenario: no rent figure, or it fails the sample checks"
    return f"{FC_KIND}. {r[f'year{y}_period']}; {fc_range(r, y)}; unchanged {money(r['rent_now'])}"


def rent_fails(r):
    """The all-home weekly rent fails the sample checks (thin or unstable): never shown as a confident or green figure."""
    return pd.notna(r.get("median_rent_weekly")) and r["sa2_code"] in JUMPY


def rent_check(r):
    """search.check_note for the all-home rent: pass/fail, source-area bonds and (suburbs) the apportioned estimate."""
    if pd.isna(r.get("median_rent_weekly")) or r["sa2_code"] not in ALL_RENT.index:
        return ""
    return check_note({**ALL_RENT.loc[r["sa2_code"]], "coverage": r.get("coverage"), "coverage_source_name": r.get("coverage_source_name")})


def rent_text(r):
    return "— insufficient data (fails sample checks)" if rent_fails(r) else money(r["median_rent_weekly"])


def coverage_text(r):
    return (f"Wider-area estimate—covers neighbouring places ({r['coverage_source_name']} SA2)" if r.get("coverage") == "borrowed"
            else "Own SA2s")


def warnings(r):
    """(st level, text) beside every suburb result and in the reports: exceptional place, shared area, rent quality."""
    out = [("error", r["special_note"])] if r.get("special_note") else []
    if r.get("coverage") in ("borrowed", "parent"):
        out.append(("warning" if r["coverage"] == "borrowed" else "info", r["coverage_note"]))
    if SUB and on(r, "flag_shared_rent_area"):
        out.append(("info", "Shared rent series: an MBIE rent area behind this suburb's rent also feeds another suburb, so their rent figures overlap."))
    if rent_fails(r):
        out.append(("warning", f"Weekly rent: {rent_check(r)}. Check listings."))
    return out


def show_warnings(r):
    for level, text in warnings(r):
        getattr(st, level)(text.replace("$", r"\$"))  # two dollar figures in one line would render as a LaTeX formula


def badges(r):
    out = []
    rating = r.get("crime_rating")
    if rating in ("Low", "Moderate", "High"):
        out.append((f"Crime: {rating}", {"Low": "ok", "Moderate": "warn", "High": "bad"}[rating]))
    if on(r, "flag_crime_hotspot"): out.append(("Crime hotspot: rate not comparable", "bad"))
    if on(r, "has_hotspot_sa2") and not on(r, "flag_crime_hotspot"): out.append(("Contains a busy commercial area (excluded from crime rate)", "info"))
    if r.get("units_per_dwelling", 0) > 1.4: out.append(("Commercial / mixed units", "warn"))  # early: cards show 3 badges, and CV/yield mix in non-homes; rating units well above homes: shops, offices
    if r.get("coverage") == "borrowed": out.append(("Wider-area estimate—covers neighbouring places", "warn"))
    if on(r, "flag_shared_rent_area" if SUB else "flag_borrowed_rent"): out.append(("Shares rent figures with a neighbour", "warn"))
    if rent_fails(r): out.append(("Rent fails sample checks", "warn"))
    if on(r, "flag_verify_3bed_house"): out.append(("3-bed rent: insufficient data", "warn"))
    if on(r, "is_new_development"): out.append(("New development: rent history from 2018 parent area", "info"))
    if on(r, "flag_rapid_growth"): out.append(("Rapid growth", "info"))
    if not on(r, "analysis_ready"): out.append(("Not analysis-ready", "bad"))
    if pd.notna(r.get("rank_Balanced")): out.append((f"Screen rank {int(r['rank_Balanced'])} of {len(RANKED)}", "info"))
    return out


def pct_rank(col, v):
    """Share of independently represented analysis-ready areas with a lower value (0-100)."""
    s = BENCH[col].dropna()
    return None if pd.isna(v) or s.empty else round(100 * (s < v).mean())


# ---------- sidebar ----------
NAMES = sorted(S["sa2_name"])
# The CBD by default; SA2s split it, so at SA2 level the nearest SA2 is used (Queen Street)
DEFAULT_SUBURB = city.CFG["default_suburb"] if SUB else city.CFG["default_sa2"]
with st.sidebar:
    if st.session_state.get("suburb") not in NAMES:  # first run, or a name from the other level
        st.session_state["suburb"] = DEFAULT_SUBURB  # via state, since a map click also sets it
    suburb = st.selectbox("Suburb" if SUB else "SA2 area", NAMES, key="suburb")
    if view == "Compare suburbs":  # only that page uses it
        compare = st.multiselect("Compare suburbs", NAMES, max_selections=8, placeholder="Pick up to 8 suburbs")
    R = BY_NAME.loc[suburb]
    # Visitor's choice: mosque names, counts and distances appear only when switched on (every page and the reports).
    # The switch sits on the rental searches and Explore > Amenities (mosque_toggle); the choice is kept in show_mosques.
    MOSQUES = bool(st.session_state.get("show_mosques", False))
    st.caption(("Suburbs are LINZ suburbs and localities, built from Stats NZ SA2 areas; suburb rents and medians are approximate. "
                if SUB else "SA2s are Stats NZ statistical areas: names are close to suburb names, boundaries differ. ") +
               f"Sources: Stats NZ 2023 Census, MBIE bonds, {SOURCES}, © OpenStreetMap contributors.")


def mosque_toggle(where):
    """The 'Show nearby mosques' switch, off by default. Its value lives in show_mosques, not the widget key, so it survives
    pages where the switch is not drawn."""
    k = f"mosques_{where}"
    st.toggle("Show nearby mosques", value=MOSQUES, key=k, on_change=lambda: st.session_state.update(show_mosques=st.session_state[k]))


# ---------- shared charts ----------
def risk_return(highlight_codes, label="Highlighted"):
    d = RANKED.dropna(subset=["risk_level", "return_score"]).copy()
    d["group"] = np.where(d["sa2_code"].isin(highlight_codes), label, "Other screened areas")
    fig = px.scatter(d, x="risk_level", y="return_score", size="population_2023", color="group", size_max=20,
                     color_discrete_map={"Other screened areas": "#9ec5f4", label: SERIES[1]},
                     category_orders={"group": ["Other screened areas", label]}, hover_name="sa2_name",
                     hover_data={"group": False, "population_2023": False, "risk_level": ":.0f", "return_score": ":.0f",
                                 "gross_yield_pct": ":.2f", "rent_cagr_10y_pct": ":.1f", "crime_per_1000_residents": ":.0f"},
                     labels={"risk_level": "Risk percentile (higher = riskier)", "return_score": "Return percentile (yield + growth)",
                             "gross_yield_pct": "Gross yield % (rent ÷ CV)", "rent_cagr_10y_pct": "Rent growth 10y %/yr",
                             "crime_per_1000_residents": "Crime /1,000"})
    fig.update_traces(marker=dict(line=dict(width=1, color="#ffffff")))
    fig.add_hline(y=50, line_dash="dot", line_color="#94a3b8")
    fig.add_vline(x=50, line_dash="dot", line_color="#94a3b8")
    for x, y, t in [(3, 98, "Higher return · lower risk"), (97, 98, "Higher return · higher risk"),
                    (3, 2, "Lower return · lower risk"), (97, 2, "Lower return · higher risk")]:
        fig.add_annotation(x=x, y=y, text=t, showarrow=False, font=dict(size=11, color=MUTED), xanchor="left" if x < 50 else "right")
    fig.update_xaxes(range=[0, 100]); fig.update_yaxes(range=[0, 100])
    return style(fig, 460, "Risk vs return, File 4 screen")


def choropleth(df, col, label, scale, fmt, height=600, highlight=None, analysis=False):
    d = df[["sa2_code", "sa2_name", col]].dropna()
    if scale == "div":
        lim = d[col].abs().quantile(0.95)
        kw = dict(color_continuous_scale=DIV, range_color=(-lim, lim), color_continuous_midpoint=0)
    else:
        kw = dict(color_continuous_scale=SEQ, range_color=(d[col].quantile(0.02), d[col].quantile(0.98)))  # outliers don't flatten the scale
    fig = px.choropleth_mapbox(
        d, geojson=map_geo(LEVEL), locations="sa2_code", featureidkey="properties.sa2_code", color=col,
        hover_name="sa2_name", hover_data={"sa2_code": False, col: fmt}, labels={col: label},
        mapbox_style="open-street-map", center=dict(zip(("lat", "lon"), city.CFG["map_center"])), zoom=9, opacity=0.62, **kw)
    fig.update_traces(marker_line_width=0.4, marker_line_color="#ffffff",
                      selected_marker_opacity=0.62, unselected_marker_opacity=0.62)  # a click selects; don't fade the map
    if highlight is not None:  # outline the selected suburb
        fig.add_trace(go.Choroplethmapbox(geojson=map_geo(LEVEL), locations=[highlight], z=[0], featureidkey="properties.sa2_code",
                                          colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]], showscale=False,
                                          marker_line_width=3, marker_line_color=INK, hoverinfo="skip"))
    if analysis and highlight is not None:  # the SA2 area the census, crime and rent figures come from
        fig.add_trace(go.Choroplethmapbox(geojson=map_geo("analysis"), locations=[highlight], z=[0], featureidkey="properties.sa2_code",
                                          colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]], showscale=False,
                                          marker_line_width=3, marker_line_color="#d97706", hoverinfo="skip"))
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="#ffffff",
                      coloraxis_colorbar=dict(title="", thickness=10, len=0.6), font=dict(family="Inter, system-ui, sans-serif", color=INK))
    return fig


def three_bed_check(r):
    """The 3-bed house rent's File 2 sample check, in words (flagged rents are withheld at load)."""
    return "Fails sample checks" if on(r, "flag_verify_3bed_house") else "No figure" if pd.isna(r.get("rent_3bed_house")) else "Passes"


def shortlist_table(df, n=15):
    t = df.head(n)[["sa2_name", "area_type", "median_rent_weekly", "median_cv_2024", "gross_yield_pct", "rent_cagr_10y_pct",
                    "cooling_pa", "crime_per_1000_residents", "rank_Balanced"]].copy()
    t.insert(3, "Rent check", np.select([t["median_rent_weekly"].isna(), df.head(n)["sa2_code"].isin(JUMPY)],
                                        ["No rent figure", "Fails sample checks"], "Passes"))
    t["median_rent_weekly"] = t["median_rent_weekly"].mask(t["Rent check"] == "Fails sample checks")
    t.insert(4, "3-bed house rent check", [three_bed_check(r) for _, r in df.head(n).iterrows()])
    dataframe(t.rename(columns={
        "sa2_name": "Area", "area_type": "Area type", "median_rent_weekly": "Rent $/wk", "median_cv_2024": f"CV {CVY}",
        "gross_yield_pct": "Gross yield % (rent ÷ CV)", "rent_cagr_10y_pct": "Rent growth 10y %/yr", "cooling_pa": "Rent trend 2y %/yr",
        "crime_per_1000_residents": "Crime /1,000", "rank_Balanced": "Screen rank"}),
        hide_index=True, use_container_width=True, column_config={
            "Rent $/wk": st.column_config.NumberColumn(format="$%.0f"), f"CV {CVY}": st.column_config.NumberColumn(format="$%,d"),
            "Gross yield % (rent ÷ CV)": st.column_config.NumberColumn(format="%.2f"), "Rent growth 10y %/yr": st.column_config.NumberColumn(format="%.1f"),
            "Rent trend 2y %/yr": st.column_config.NumberColumn(format="%.1f"), "Crime /1,000": st.column_config.NumberColumn(format="%.0f"),
            "Screen rank": st.column_config.NumberColumn(format="%d")})


def snapshot_cards(df, n=6, per_row=3):
    for i, (_, r) in enumerate(df.head(n).iterrows()):
        if i % per_row == 0:  # a new row of columns each time, so stacked (mobile) cards keep the list order
            cols = st.columns(per_row)
        pills = [("Rent", "insufficient data" if rent_fails(r) else money(r["median_rent_weekly"]) + "/wk"), ("Yield", num(r["gross_yield_pct"], "{:.2f}", "%")),
                 ("Growth 10y", num(r["rent_cagr_10y_pct"], suffix="%/yr")), ("Rent 2y", num(r.get("cooling_pa"), "{:+.1f}", "%/yr")),
                 ("3-bed house rent", three_bed_check(r)), ("Crime", num(r["crime_per_1000_residents"], "{:.0f}", "/1k"))]
        pills = [p for p in pills if HAS_CV or p[0] != "Yield"]
        score = f'<span class="score">{r["score_Balanced"]:.0f}</span>' if pd.notna(r.get("score_Balanced")) else ""
        with cols[i % per_row]:
            card(f'<div class="snap">{score}<div class="name">{esc(r["sa2_name"])}</div><div class="type">{esc(r.get("area_type") or "")}</div>'
                 + badge_html(badges(r)[:3]) + "<div>" + "".join(f'<span class="pill">{k} <b>{esc(v)}</b></span>' for k, v in pills) + "</div></div>")


# ---------- views ----------
FAMILY_RULE = f"a Year 1 school and a mapped public playground inside the area, and crime at or below the {CN} median"
QUICK = {
    "Top of the research screen": (lambda: RANKED.sort_values("rank_Balanced"),
                           f"Balanced rank in the File 4 research screen ({len(RANKED)} house-dominated areas, value + growth + risk). Not investment advice."),
    "Highest yield": (lambda: RANKED.sort_values("gross_yield_pct", ascending=False),
                      f"Gross yield ({CVY} CV proxy) among the {len(RANKED)} screened house-dominated areas; apartment areas are left out because small units inflate it."),
    "Most growing": (lambda: RANKED.sort_values("rent_cagr_10y_pct", ascending=False),
                     f"10-year rent growth, % a year, among the {len(RANKED)} screened areas. Past performance: read it next to the 2-year trend."),
    "Lowest recorded crime": (lambda: BENCH[~BENCH["flag_crime_hotspot"]].sort_values("crime_per_1000_residents"),
                       "Lowest recorded victimisations per 1,000 residents, analysis-ready areas. Counted where crime happens; crimes inside homes other than burglary are not in the data."),
    "Cheapest rent": (lambda: BENCH[~BENCH["flag_crime_hotspot"] & ~BENCH["sa2_code"].isin(JUMPY)].sort_values("median_rent_weekly"),
                      "Lowest new-tenancy rent, all home types, average of published quarters in the last 12 months. Areas with few rentals, too few quarters or jumpy prices are left out. "
                      "Inner-city areas top the list because most of their rentals are small apartments; use 'Find a rental under my budget' for a home type and size."),
    # Same rule as the Rent in Auckland page: enough rentals, steady prices, one row per MBIE rent area
    "Rent falling fastest": (lambda: BENCH[(BENCH["forecast_thin_sample"] == False) & ~BENCH["sa2_code"].isin(JUMPY)]  # noqa: E712
                             .dropna(subset=["cooling_pa"]).drop_duplicates("rent_source_sa2").sort_values("cooling_pa"),
                             "Rent change over the last 2 years, % a year, most negative first. Areas with few rentals, too few quarters or jumpy prices are left out; "
                             "neighbours that share one MBIE rent figure appear once. Past change, not a forecast."),
    "Highest crime": (lambda: BENCH.sort_values("crime_per_1000_residents", ascending=False),
                      "Highest recorded victimisations per 1,000 residents. Town centres and malls rank high because visitors are not residents."),
    "Lowest risk": (lambda: RANKED.sort_values("risk_score", ascending=False),
                    "Highest risk score (= lowest risk) in the File 4 screen: crime, rent volatility, CV fall and rental depth."),
    "Family friendly": (lambda: BENCH[~BENCH["flag_crime_hotspot"] & (BENCH["year1_schools_in_area"] > 0) & (BENCH["playgrounds_in_area"] > 0)
                                      & (BENCH["crime_per_1000_residents"] <= BENCH["crime_per_1000_residents"].median())]
                        .sort_values("pct_under_15", ascending=False),
                        f"Areas with {FAMILY_RULE}, sorted by share of children under 15. A starting list, not a rating. Playgrounds come from OpenStreetMap. "
                        "Areas with no all-dwelling rent figure are kept (rent shows as —), because the list ranks children, not rent."),
}
if not HAS_CV:  # lists drawn from the investor screen, which ranks nothing without valuations
    for k in ["Top of the research screen", "Highest yield", "Most growing", "Lowest risk"]:
        del QUICK[k]


def qtr(row):
    return f"{row['quarter_end'].year} Q{row['quarter_end'].quarter}"


@st.cache_data(ttl=60)  # not per process: Cloud updates code in place, and a per-process cache kept the old commit (6 Dec 2026)
def build_id():
    """Short git commit of the running code, so a stale deploy or cache shows on the home page."""
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5,
                              cwd=os.path.dirname(os.path.abspath(__file__))).stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


@st.cache_resource  # first run of this process: older than the last deploy means Cloud updated code in place without a reboot
def process_started():
    return time.time()


def view_overview():
    stamp = lambda t: time.strftime('%d %b %Y %H:%M %Z', time.localtime(t))  # noqa: E731
    caveat(f"Build {build_id()} · data refreshed {DATA_REFRESHED} · helpers loaded {stamp(search.LOADED)} · process started {stamp(process_started())}")
    card(f'<div class="hero"><div class="kicker">Property intelligence</div><h1>{CN} property, suburb by suburb</h1>'
         f'<p>Rent, {"valuations, " * HAS_CV}risk and community for {len(S)} {AREAS_DESC}. Source periods differ by metric.</p></div>')
    st.markdown(f'<div class="note-box">{CN} Property Insights combines new-tenancy rents, {"council valuations, " * HAS_CV}crime, schools, '
                f'community and a rent outlook for every {CN} area. New here? Start with <b>Suburb in plain English</b> or '
                '<b>Find a rental under my budget</b> in the sidebar.</div>', unsafe_allow_html=True)
    rm, sales = D["rent_m"], D["sales"]
    last3 = rm.tail(3)
    sales_ok = sales[~sales["provisional"]]
    latest, peak = sales_ok.iloc[-1], sales_ok.loc[sales_ok["median_sale_price"].idxmax()]
    kpis([
        ("Areas", f"{len(S)}", f"{AREAS_DESC} in {CN}", GREEN),
        ("Analysis-ready", f"{len(READY)}", f"{100 * OWN.loc[OWN['analysis_ready'], 'population_2023'].sum() / OWN['population_2023'].sum():.1f}% of residents; "
         f"{READY['median_rent_weekly'].isna().sum()} have no all-dwelling rent estimate", GREEN),
        ("Avg. of monthly rent medians", f"${last3['median_rent'].mean():,.0f}/wk", f"MBIE, new tenancies, {last3['month'].iloc[0]:%b}–{last3['month'].iloc[-1]:%b %Y}", AMBER),
        (f"Median sale price, {qtr(latest)}", money(latest["median_sale_price"]),
         f"HUD quarterly, {CN} council area; " + ("HUD's highest quarter" if latest.name == peak.name else
                                       f"{latest['median_sale_price'] / peak['median_sale_price'] - 1:+.1%} vs HUD's {qtr(peak)} high"), AMBER),
        ("CV change 2021–24", f"{BENCH['cv_change_2021_2024_pct'].median():+.2f}%",
         f"Median {UNIT}{' with its own SA2s' if SUB else ''}; council valuations, not prices. Bases: Data & Methods", BLUE)
        if BENCH["cv_change_2021_2024_pct"].notna().any() else  # one valuation only (Christchurch): show its level
        (f"Median CV {CVY}", money(BENCH["median_cv_2024"].median()),
         f"Median {UNIT}{' with its own SA2s' if SUB else ''}; council valuation, not a price", BLUE),
        ("Residents, 2023 Census", f"{city.CFG['census_total']:,.0f}", "Official council-area count on census night, March 2023; later Stats NZ estimates are higher", BLUE),
    ])

    if sales["provisional"].any():
        t = sales[sales["provisional"]].iloc[-1]
        caveat(f"HUD's {qtr(t)} median, {money(t['median_sale_price'])}, is provisional (low sales volume; may be revised), so the headline "
               "uses the latest quarter that passes the project’s low-volume rule (a project estimate, not a HUD status). REINZ and QV publish different series that are not in "
               "this data, so they can show a different latest price or record.")
    st.markdown(SOURCE_LINE, unsafe_allow_html=True)

    st.markdown("#### Quick searches")
    caveat("Click once to surface common suburb lists.")
    if st.session_state.get("qs") not in QUICK:  # also after switching to a city without some lists
        st.session_state.qs = next(iter(QUICK))
    grid = st.columns(4)
    for i, name in enumerate(QUICK):
        if grid[i % 4].button(name, use_container_width=True):
            st.session_state.qs = name
            st.rerun()
    fn, desc = QUICK[st.session_state.qs]
    # drop rows missing the column each list ranks by (Family friendly ranks children, so no-rent areas stay)
    need = {"Lowest recorded crime": "crime_per_1000_residents", "Highest crime": "crime_per_1000_residents", "Family friendly": "pct_under_15"}
    df = fn().dropna(subset=[need.get(st.session_state.qs, "median_rent_weekly")])
    st.markdown(f"#### {st.session_state.qs}")
    shortlist_table(df)
    caveat(f"{st.session_state.qs}: {desc} {len(df)} areas qualify."
           + (" Places with no SA2 of their own (wider-area estimates) are left out of lists and rankings." if SUB else ""))

    st.markdown("#### Executive snapshot")
    caveat("Top six of this list. The badge is the Balanced screen score (0–100, higher is better) where the area is ranked.")
    snapshot_cards(df)
    if not HAS_CV:
        return
    st.plotly_chart(risk_return(set(df.head(15)["sa2_code"]), f"{st.session_state.qs} (top 15)"), use_container_width=True)
    caveat(f"Each bubble is one of the {len(RANKED)} ranked areas, sized by population. Return = mean of the value (yield) and growth (rent, population) "
           f"percentiles; risk = 100 − the risk percentile ({RISK_INPUTS}). Percentiles are relative to these {len(RANKED)} areas. "
           "A research screen, not investment advice.")


# ---------- Auckland's Story: the 36 research charts (visualizations/*.png, Notebooks 01-08) in six chapters ----------
# Each chart: (file stem, title, takeaway, caveat). Figures quote the notebooks' summaries and METRIC_RULES.md.
def pct(v):  # signed %, typographic minus as in the rest of the Story text
    return f"{v:+.1f}%".replace("-", "−")


_AKL_FC = pd.read_csv(city.ROOT / "data" / "clean" / "rent_forecast_by_sa2.csv").iloc[0]  # File 8: one Auckland-wide % for every area
STORY = [
    ("Big picture & geography", "Who lives where, what homes are valued at, and why areas differ.", "Map lab", [
        ("01_cv_distribution", "Council valuations by area",
         "Most areas have a median 2024 council valuation between about $0.8m and $1.6m; the top mixes Remuera and Herne Bay with "
         "industrial land and hospital sites.", "Council valuation (CV), not a sale price; it mixes all property types, including commercial."),
        ("01_cv_maps", "Valuations fell between 2021 and 2024",
         "The median SA2 area's CV fell 8.6% (−8.57%; the median suburb fell 7.55%, see Data & Methods), and only 56 of 599 SA2s rose, mostly on the rural fringe.",
         "Two valuation dates only (2021 near the peak), so this is a before-and-after, not a trend."),
        ("01_correlation", "How the measures move together",
         "Valuations follow income (r 0.68), age (0.67) and home ownership (0.56); five-year rent change barely relates to anything.",
         "Correlation is not cause."),
        ("03_population_change", "Growth went to the edges",
         "Auckland grew 5.4% from 2018 to 2023, almost all in new subdivisions, while 243 of 599 areas shrank, the inner city most.",
         "The 2023 census came soon after the border reopened, when students and new migrants were few."),
        ("03_life_stage_maps", "Children, older residents and crowding",
         "Children and crowded homes cluster in the south (Ōtara, Māngere, Manurewa, Papakura); older residents on the coast.",
         "2023 Census, randomly rounded; small areas are noisy."),
        ("03_area_types", "Six types of area",
         "Areas group into six types: apartments & inner city, affluent established, middle, outer & lifestyle, crowded family, older & coastal.",
         "Useful labels, not sharp borders (silhouette 0.25)."),
        ("03_rent_price_drivers", "What goes with higher rent and price",
         "Rent and price rise with income and ownership and fall with crowding; every link is weaker for rent than for price.",
         "Correlation is not cause; schools and stops nearby barely separate areas."),
        ("01_crime_top20", "Where crime is recorded",
         "Recorded crime follows visitors: town centres, malls, the CBD and the airport top the list because few people live there.",
         "Victimisations per resident; crimes inside homes other than burglary are not in Police data."),
    ]),
    ("33 years of rent vs sale prices", "Auckland-wide rent since 1993, and sale prices since their 2021 peak.", "Rent in Auckland", [
        ("05_rent_long_run", "Rent since 1994",
         "New-tenancy rent went from $200 to $650 a week between 1994 and 2025, about 3.9% a year.",
         "MBIE bonds for new tenancies, not what sitting tenants pay."),
        ("05_rent_growth_by_year", "Rent growth year by year",
         "Calendar-year average of MBIE's monthly medians: rent rose almost every year; 2025 (−0.1%) and Jan–Oct 2026 (−1.1%) are the first back-to-back falls in 27 years.",
         "2026 is part-year. The data does not show why rent cooled."),
        ("01_rent_trend", "Rent flattened after 2024",
         "The bond-weighted average of area medians grew about 2–6% a year up to 2024, then went flat (−0.8% in 2025, +0.4% so far in 2026). A different measure from the city-wide median in the previous chart (−0.1% and −1.1%), so the figures differ.",
         "A bond-weighted average of area medians; the headline figure is $647/wk, the three-month average of MBIE's monthly Auckland medians, Aug–Oct 2026."),
        ("05_sale_prices", "Sale prices fell; rent did not",
         "Historical chart, not current figures: from 2021 Q4 to 2025 Q4 the Auckland median sale price fell about a fifth while rent rose 8.8%. The current sale price and its change from the peak are on the Overview (HUD's latest file, which revises past quarters).",
         "The archived Urban Development TA.csv behind this chart is Auckland-wide: no suburb sale prices. HUD revises past quarters, so later files differ slightly."),
        ("05_covid", "COVID: volume fell, price barely moved",
         "New bonds fell 65% in April 2020 and bounced back within about a month; rent dipped only briefly ($570 to $550).",
         "Monthly MBIE series; rent did fall briefly, so never say it 'never fell'."),
        ("05_seasonality", "Moving season",
         "February and March are the busiest months for new tenancies; rent itself barely has a season (within ±1% of trend).",
         "Compare a quarter with the same quarter a year earlier."),
        ("05_market_size_turnover", "A bigger, slower rental market",
         "Tenancies running grew 4.4 times since 1994 (35k to 157k), and the turnover proxy fell from 75% to 31% a year.",
         "The turnover proxy is not an average tenancy length."),
        ("05_boom_cooling_by_type", "The areas that rose most are falling most",
         "Crowded family suburbs rose fastest in 2020–24 (+5.3% a year) and are now falling fastest (−1.5% a year).",
         "Two-year changes are noisy; past change, not a forecast."),
    ]),
    ("Rent gaps & affordability", "What a home costs to rent, and how new-tenancy rent compares with what all renters pay.",
     "Find a rental under my budget", [
        ("01_rent_distribution", "The spread of area rents",
         "Most areas' typical new-tenancy rent sits between about $600 and $700 a week, with a long tail above $800.",
         "All home types mixed; inner-city areas look cheap because their rentals are small apartments."),
        ("02_rent_maps", "Rent level and 5-year change on the map",
         "Rent is highest on the isthmus and North Shore; over five years cheaper areas rose faster.",
         "Big moves in small areas are often changes in the homes let, not in price."),
        ("02_rent_bands", "Cheaper areas caught up",
         "Areas in the cheapest fifth 10 years ago grew 3.6% a year against 2.6% for the dearest; all bands have been flat since 2024.",
         "Median area per band; mix changes move small areas."),
        ("02_rent_by_type_beds", "Rent by home type and bedrooms",
         "A 3-bedroom house rents for about $700 a week across Auckland, the largest and cleanest category in the bond data.",
         "Bedroom counts for 1-bedroom houses look wrong in MBIE data, so they are left off."),
        ("02_affordability_map", "Area rent against area income",
         "The median area's annual new-tenancy rent is 29.4% of its median household income (2023); 259 of 585 areas are above 30%.",
         "An area-level ratio of new-tenancy rent to all-household income: not rental stress, not what renters pay."),
        ("06_census_rent_bands", "What all renters paid in 2023",
         "All renting households paid a median $540 a week at the 2023 Census, against $603 for new tenancies: an observed gap of about 12%.",
         "Two different populations; the gap is observed, not what any one tenancy is short of the market."),
        ("06_premium_vs_social", "Social housing drives the extremes",
         "Where over half of renters are in social housing, census rent is income-related and the gap passes 100%; under 30% it is modest.",
         "Not a market signal in social-heavy areas."),
        ("06_premium_by_type", "The gap by area type",
         "Where social housing is small, the observed gap is about 6–7% (+7.1%, $48/wk, 129 areas); typical area gap +11.2%.",
         "305 areas with 30+ new bonds; the gap shrinks as the sample rule tightens (20 bonds +12.1%, 50 bonds +9.5%)."),
        ("06_premium_maps", "Where the gap is largest",
         "Gaps are largest in affluent established and older coastal areas (about 12%) and smallest in apartment areas (2%).",
         "Only areas with 30+ new bonds and under 30% social housing are mapped."),
    ]),
    ("Changing communities", "How Auckland's communities grew and where they live (2013–2023 censuses).", "Explore suburb", [
        ("07_community_growth", "Who grew",
         "From 2013 to 2023 Asian (+69%), Muslim (+55%), Hindu (+47%), Māori (+43%) and Pacific (+41%) Aucklanders grew far faster than European (+5%).",
         "Multi-response census groups: one person can be in several."),
        ("07_dissimilarity", "Communities are spreading out",
         "Almost every community became less concentrated; Muslims went from 0.39 to 0.33 on the dissimilarity index.",
         "0 = spread evenly, 1 = fully separate; same areas in all three censuses."),
        ("07_lq_maps", "Where each community is most common",
         "Muslim residents cluster in Mount Roskill–Blockhouse Bay–Avondale and Māngere–Papatoetoe; Pacific residents in Māngere, Ōtāhuhu, Ōtara and Manurewa.",
         "Census shares show where people live, not where mosques, temples, halal shops or faith schools are."),
        ("07_rent_by_community", "Rent where each community lives",
         "Area rents where each community lives differ less than expected: $649 to $698 a week against $672 for all Auckland.",
         "Describes the areas where members live, not what members pay or earn."),
    ]),
    ("Risk vs return screen", "The File 4 research screen: value, growth and risk, ranked across house-dominated areas.", "Yield & rent screen", [
        ("01_yield_scatter", "Yield is mostly the inverse of price",
         "Gross yield (2024 CV proxy) and valuation move in opposite directions (rank correlation −0.93); median yield 3.25%.",
         "Yields above 6% are inner-city apartments with low CVs per unit, not hidden bargains."),
        ("04_yield_vs_growth", "Yield against 10-year rent growth",
         "The top 20 sit at high yield (about 4–4.8%) with above-median rent growth; value, growth and risk are nearly independent.",
         "Gross yield (2024 CV proxy), before costs. Past growth, not a forecast."),
        ("04_top20_scores", "The top of the screen",
         "The top 20 are mostly South Auckland (Papatoetoe, Takanini, Pukekohe, Papakura, Manurewa); 16 of them have above-median recorded crime.",
         "A research screen, not investment advice. 6 of the top 20 have a 3-bed rent that fails sample checks."),
        ("04_weight_sensitivity", "The ranking holds under different weights",
         "Rank correlation is 0.97 between the Balanced, Income-focused and Cautious weightings; 13 areas are top 20 under all three.",
         "Scores are relative to the 450 ranked areas, not absolute quality."),
        ("04_score_map", "Screen scores on the map",
         "Scores are highest in the south and lowest in affluent established suburbs (median score 35).",
         "Read the score as past performance: 15 of the top 20 saw rent fall over the last two years."),
    ]),
    ("Experimental rent outlook", "File 8: a tested, deliberately simple rent scenario.", "Rent in Auckland", [
        ("08_backtest_error", "How wrong past forecasts were",
         "Over 13 tests the Auckland-trend model missed by 5.1% (year 1) and 6.9% (year 2), against 5.8% and 8.5% for assuming rent stays unchanged.",
         "In the latest test (trained to Sep 2024) unchanged rent did slightly better: 4.7% against 5.0% at one year."),
        ("08_auckland_outlook", "The two-year scenario",
         f"Experimental Auckland-trend scenario: {pct(_AKL_FC['change_y1_pct'])} for {_AKL_FC['year1_period']} and "
         f"{pct(_AKL_FC['change_y2_pct'])} for {_AKL_FC['year2_period']}, the same % for every area.",
         "Ranges built from past errors held 72% of 2024–26 outcomes. Never rank areas by forecast growth."),
    ]),
]


def story_renter_charts():
    """Two suburb-level charts for renters; same sample rules as the rest of the dashboard."""
    sd = load("suburb", STAMP, city.CITY, search.LOADED)
    s = sd["sa2"]
    s = s[s["analysis_ready"] & s["independent"] & ~s["flag_crime_hotspot"]].set_index("sa2_code")
    bt = sd["by_type"]
    h = bt[(bt["dwelling"] == "House") & (bt["beds"] == "3") & bt["rent"].notna()
           & ~rent_sample_fails(bt)]
    h = h.set_index("sa2_code").join(s[["sa2_name", "crime_per_1000_residents", "year1_schools_in_area", "playgrounds_in_area"]],
                                     how="inner").dropna(subset=["crime_per_1000_residents"])
    st.markdown("#### 3-bedroom house rent against recorded crime, by suburb")
    size = st.radio("Bubble size", ["year1_schools_in_area", "playgrounds_in_area"], horizontal=True, key="story_size",
                    format_func={"year1_schools_in_area": "Year 1 schools inside", "playgrounds_in_area": "Playgrounds mapped inside"}.get)
    fig = px.scatter(h.reset_index(), x="rent", y="crime_per_1000_residents", size=h[size].fillna(0).to_numpy() + 1, size_max=26,
                     hover_name="sa2_name", color_discrete_sequence=[SERIES[0]],
                     hover_data={"rent": ":$,.0f", "crime_per_1000_residents": ":.0f", "year1_schools_in_area": True,
                                 "playgrounds_in_area": True, "lodged_bonds_4q": True})
    fig.update_traces(marker=dict(opacity=0.7, line=dict(width=0.5, color="#ffffff")))
    fig.update_xaxes(title="3-bed house rent, $ a week", tickprefix="$")
    fig.update_yaxes(title="Recorded victimisations per 1,000 residents")
    st.plotly_chart(style(fig, 460), use_container_width=True)
    caveat(f"{len(h)} suburbs whose 3-bed house rent passes the sample checks (30+ new bonds in 12 months on the source area, 3+ published quarters, steady price), "
           f"average of {RENT_PERIOD}; suburbs sharing one MBIE rent area show the same rent. Crime hotspots and wider-area estimates are left "
           "out. Crime is recorded victimisations per resident (busy centres look worse). Year 1 school counts are inside the LINZ suburb "
           "boundary; playgrounds come from OpenStreetMap (0 = none mapped). Suburb rents are approximate.")

    # same rule as 'Rent falling fastest': all-home rent passes the checks, one row per MBIE rent area (suburb level whatever the sidebar says)
    a = bt[(bt["dwelling"] == "ALL") & (bt["beds"] == "ALL")]
    jumpy = set(a.loc[rent_sample_fails(a), "sa2_code"])  # noqa: E712
    c = s[(s["forecast_thin_sample"] == False) & ~s.index.isin(jumpy)].dropna(subset=["cooling_pa"])  # noqa: E712
    c = c.reset_index().drop_duplicates("rent_source_sa2").sort_values("cooling_pa")
    both = pd.concat([c.head(10), c.tail(10)])
    st.markdown("#### Where rent cooled most and rose most, last 2 years")
    fig = go.Figure(go.Bar(x=both["cooling_pa"], y=both["sa2_name"], orientation="h",
                           marker_color=[RED if v < 0 else GREEN for v in both["cooling_pa"]],
                           hovertemplate="%{y}: %{x:+.1f}% a year<extra></extra>"))
    fig.update_xaxes(ticksuffix="%", title="Rent change, % a year (annualised over 2 years)")
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(style(fig, 560), use_container_width=True)
    caveat("Top 10 falls and top 10 rises in all-home new-tenancy rent, annualised over 2 years. Only suburbs whose rent passes the sample "
           "checks; neighbours sharing one MBIE rent area appear once. Two-year changes are noisy and describe the past, not a forecast.")


def view_story():
    st.markdown("## Auckland's Story")
    caveat("Archived Auckland research snapshot. For the current council-area sales figures, use Overview. "
           "Seven chapters: six built from the 36 research charts in Notebooks 01–08, static and SA2-level (Stats NZ "
           "statistical areas, not suburbs), and a seventh with two interactive suburb-level charts for renters. Click a chart to see it full size.")
    names = [c[0] for c in STORY] + ["For renters: your suburb"]
    if "story_ch" not in st.session_state:
        st.session_state.story_ch = names[0]
    st.radio("Chapter", names, horizontal=True, key="story_ch", label_visibility="collapsed")
    i = names.index(st.session_state.story_ch)
    nav = st.columns([1, 1, 4])
    nav[0].button("◀ Previous", disabled=i == 0, use_container_width=True,
                  on_click=lambda: st.session_state.update(story_ch=names[i - 1], story_img=None))
    nav[1].button("Next ▶", disabled=i == len(names) - 1, use_container_width=True,
                  on_click=lambda: st.session_state.update(story_ch=names[i + 1], story_img=None))
    if i == len(STORY):
        story_renter_charts()
        st.button("Open Find a rental under my budget", on_click=lambda: st.session_state.update(view="Find a rental under my budget"))
        return
    title, intro, target, charts = STORY[i]
    st.markdown(f"### Chapter {i + 1}: {title}")
    st.markdown(intro)
    pick = st.session_state.get("story_img")
    if pick in {c[0] for c in charts}:
        stem, t, take, cav = next(c for c in charts if c[0] == pick)
        st.markdown(f"#### {t}")
        st.image(str(city.ROOT / "visualizations" / f"{stem}.png"))
        st.markdown(take)
        caveat(cav)
        st.button("Close full size", on_click=lambda: st.session_state.update(story_img=None))
    cols = st.columns(2)
    for j, (stem, t, take, cav) in enumerate(charts):
        with cols[j % 2]:
            st.image(str(city.ROOT / "visualizations" / f"{stem}.png"))
            st.button(f"🔍 {t}", key=f"img_{stem}", use_container_width=True,
                      on_click=lambda stem=stem: st.session_state.update(story_img=stem))
            st.markdown(take)
            caveat(cav + " SA2-level research chart.")
    st.button(f"Explore this in the dashboard: {target}", type="primary",
              on_click=lambda: st.session_state.update(view=target))


def positioning(r):
    s = [f"{r.name} is {'an' if str(r.get('area_type', ''))[:1] in 'AEIOU' else 'a'} {str(r.get('area_type') or CN).lower()} area "
         f"with {r['population_2023']:,.0f} residents (2023 Census)."]
    if pd.notna(r["median_rent_weekly"]) and not rent_fails(r):
        s.append(f"New-tenancy rent of {money(r['median_rent_weekly'])} a week is higher than {pct_rank('median_rent_weekly', r['median_rent_weekly'])}% of analysis-ready areas")
        if pd.notna(r["median_cv_2024"]):
            s[-1] += f", and the {CVY} council valuation of {money(r['median_cv_2024'])} is higher than {pct_rank('median_cv_2024', r['median_cv_2024'])}%"
        s[-1] += "."
    if pd.notna(r["rent_cagr_10y_pct"]):
        s.append(f"Rent grew {r['rent_cagr_10y_pct']:.1f}% a year over 10 years"
                 + (f" and has moved {r['cooling_pa']:+.1f}% a year over the last two." if pd.notna(r["cooling_pa"]) else "."))
    if r["crime_rating"] in ("Low", "Moderate", "High"):
        s.append(f"Recorded crime is {r['crime_rating'].lower()} for {CN} ({r['crime_per_1000_residents']:.0f} victimisations per 1,000 residents).")
    elif r["crime_rating"] == "Hotspot":
        s.append("It is a crime hotspot (a centre with many visitors), so its rate per resident is not comparable.")
    return " ".join(s)


def annual_rent(code):
    """Yearly rent growth: mean of the quarterly medians in each complete year (4 quarters published)."""
    ts = D["rent_ts"][D["rent_ts"]["sa2_code"] == code].dropna(subset=["median_rent"])
    y = ts.groupby(ts["quarter"].dt.year)["median_rent"].agg(["mean", "count"])
    y = y[y["count"] == 4]["mean"].to_frame("rent")
    y["growth"] = y["rent"].pct_change() * 100
    return y.dropna()


def yoy_rent_tab(r):
    y = annual_rent(r["sa2_code"])
    y = y[y.index >= 2011]
    if y.empty:
        st.info("No complete yearly rent series for this area.")
        return
    best, worst = y["growth"].idxmax(), y["growth"].idxmin()
    if r["sa2_code"] in JUMPY:
        st.warning(f"These yearly figures are {JUMPY_NOTE}. Big swings here are noise, not real rent changes.")
    kpis([("Best year", f"{best}", f"Rent {y.loc[best, 'growth']:+.1f}% on the year before", GREEN),
          ("Weakest year", f"{worst}", f"Rent {y.loc[worst, 'growth']:+.1f}% on the year before", RED),
          ("Average year", f"{y['growth'].mean():+.1f}%", f"{y.index.min()}–{y.index.max()}", BLUE)])
    colours = [GREEN if i == best else RED if i == worst else "#9cb9d5" if g >= 0 else "#d8bf83" for i, g in y["growth"].items()]
    fig = go.Figure(go.Bar(x=y.index.astype(str), y=y["growth"], marker_color=colours, text=[f"{g:+.1f}%" for g in y["growth"]],
                           textposition="auto", hovertemplate="%{x}: %{y:+.1f}%<extra></extra>"))
    fig.add_hline(y=0, line_color="#9aa4ad", line_width=1)
    fig.update_yaxes(ticksuffix="%")
    st.plotly_chart(style(fig, 380, "Year-to-year rent growth, new tenancies"), use_container_width=True)
    caveat("Each year is the mean of its four quarterly medians, compared with the year before; years with a missing quarter are left out. "
           "Small areas swing a lot from year to year." + (" Series shared with neighbouring areas." if on(r, "flag_borrowed_rent") else ""))


def communities_tab(r):
    c = D["community"][D["community"]["sa2_code"] == r["sa2_code"]].set_index("group")
    if c.empty:
        st.info("No census community data for this area.")
        return
    c = c.sort_values("pct_2023")
    fig = go.Figure([go.Bar(y=c.index, x=c["pct_2023"], orientation="h", name=r.name, marker_color=SERIES[0]),
                     go.Bar(y=c.index, x=D["community_akl"].reindex(c.index), orientation="h", name=CN, marker_color="#cbd5e1")])
    fig.update_layout(barmode="group", bargap=0.25)
    fig.update_xaxes(ticksuffix="%")
    st.plotly_chart(style(fig, 520, "Community share of residents, 2023 Census"), use_container_width=True)
    hubs = c[c["is_hub"] == True].index.tolist()  # noqa: E712
    if hubs:
        st.markdown(badge_html([(f"Community hub: {g}", "info") for g in hubs]), unsafe_allow_html=True)
    t = c.sort_values("pct_2023", ascending=False)
    dataframe(pd.DataFrame({"Group": t.index, "Share 2013 %": t["pct_2013"], "Share 2023 %": t["pct_2023"],
                               "Change (pts)": t["share_change_pp_2013_2023"], f"Times {CN} share": t["lq_2023"]}),
                 hide_index=True, use_container_width=True, column_config={
                     c_: st.column_config.NumberColumn(format="%.1f") for c_ in ["Share 2013 %", "Share 2023 %", "Change (pts)", f"Times {CN} share"]})
    caveat(f"A hub is an area where the group's share is at least twice {CN}'s and 300+ people. People can belong to several groups, "
           "so shares add to more than 100%. 'Born in Middle East/Africa' includes South Africans. Census shares show where people live, "
           "not where mosques, temples, halal shops or faith schools are.")


def plain(text):
    """PDF core fonts are Latin-1 only: drop macrons (ā → a) and swap dashes."""
    text = str(text).replace("–", "-").replace("—", "-").replace("≥", ">=")
    return unicodedata.normalize("NFKD", text).encode("latin-1", "ignore").decode("latin-1")


def report_sections(r):
    """(heading, [(label, value)]) shared by the PDF and Word reports."""
    y = annual_rent(r["sa2_code"])
    y = y[y.index >= 2011]
    c = D["community"][D["community"]["sa2_code"] == r["sa2_code"]].nlargest(5, "pct_2023")
    rank = f"{int(r['rank_Balanced'])} of {len(RANKED)}" if pd.notna(r.get("rank_Balanced")) else "Not ranked"
    out = [("Data warnings", [(w.capitalize() if w != "error" else "Important", t) for w, t in warnings(r)])] * bool(warnings(r)) + [
        ("Key facts", [
            ("Area type", r.get("area_type") or "-"), ("Residents (2023)", f"{r['population_2023']:,.0f}"),
            *([("Coverage", coverage_text(r))] if SUB else []),
            ("Weekly rent, new tenancies", rent_text(r) + (f"; {rent_check(r)}" if rent_check(r) else "")),
            ("3-bed house rent", "— insufficient data (thin or unstable sample)" if on(r, "flag_verify_3bed_house") else money(r["rent_3bed_house"])),
            ("Rent growth, 10 years", num(r["rent_cagr_10y_pct"], suffix="% a year")),
            ("Rent trend, last 2 years", num(r["cooling_pa"], "{:+.1f}", "% a year") + (f" ({JUMPY_NOTE})" if r["sa2_code"] in JUMPY else "")),
            (f"Rent scenario ({FC_LABEL.lower()})",
             f"{money(r.get('forecast_rent_y1'))} for {r.get('year1_period') or '-'}, "
             f"{fc_range(r, 1)}; unchanged-rent benchmark {money(r.get('rent_now'))}"
             if pd.notna(r.get("forecast_rent_y1")) else "-"),
            *[(f"Gross yield ({CVY} CV proxy)", num(r["gross_yield_pct"], "{:.2f}", "%")),
              (f"Capital value {CVY}", money(r["median_cv_2024"]) + " (council valuation, not a sale price)")] * HAS_CV,
            ("Crime", f"{num(r['crime_per_1000_residents'], '{:.0f}')} per 1,000 residents, rating {r['crime_rating']}"),
            *[("Investment screen rank", rank)] * HAS_CV]),
        ("Schools and facilities", [
            (a, f"{int(r[n])} inside the {'LINZ suburb boundary' if SUB else 'SA2'}" if pd.notna(r[n]) and r[n] > 0
             else f"none mapped inside; nearest {r[b]}, {num(r[k], suffix=' km')} straight-line")
            for a, n, b, k in [("Year 1 schools", "year1_schools_in_area", "nearest_year1_school", "km_to_nearest_year1_school"),
                               ("Secondary schools", "secondary_schools_in_area", "nearest_secondary_school", "km_to_nearest_secondary_school"),
                               ("GP clinics (OSM)", "gp_clinics_in_area", "nearest_gp_clinic", "km_to_nearest_gp_clinic"),
                               ("Playgrounds (OSM)", "playgrounds_in_area", "nearest_playground", "km_to_nearest_playground"),
                               ("Supermarkets, main chains (OSM)", "supermarkets_in_area", "nearest_supermarket", "km_to_nearest_supermarket"),
                               ("Shopping centres (OSM)", "shopping_centres_in_area", "nearest_shopping_centre", "km_to_nearest_shopping_centre"),
                               ("Mosques (mapped)", "mosques_in_area", "nearest_mosque", "km_to_nearest_mosque")][:None if MOSQUES else -1]]),
        ("Largest communities (2023 Census)", [(g, f"{p:.1f}% of residents") for g, p in zip(c["group"], c["pct_2023"])]),
    ]
    if SUB:
        parts = crime_parts(r, sa2_figures(STAMP, city.CITY, search.LOADED))
        out.append(("Crime: understand the local areas", [
            ("Context", note) for note in crime_explanation(r, parts)] + [
            (str(p.sa2_name), f"{p.crime_total:,.0f} recorded victimisations; "
             + (f"{p.crime_per_1000_residents:.1f} per 1,000 residents" if pd.notna(p.crime_per_1000_residents) else "rate unavailable"))
            for _, p in parts.iterrows()] + [("Limits", crime_note())]))
    if not y.empty:
        note = f" ({JUMPY_NOTE})" if r["sa2_code"] in JUMPY else ""
        out.insert(1, ("Year-to-year rent", [("Best year", f"{y['growth'].idxmax()}: {y['growth'].max():+.1f}%{note}"),
                                             ("Weakest year", f"{y['growth'].idxmin()}: {y['growth'].min():+.1f}%{note}")]))
    return out


REPORT_NOTES = (f"Rent is MBIE new-tenancy bond rent, mean of published quarters in the last 12 months ({RENT_PERIOD}). " + FC_NOTE + f" Crime is NZ Police victimisations, {city.CFG['crime_period']}, "
                "counted where it happened. OSM = OpenStreetMap, which may be incomplete; distances are straight-line from " + DIST_FROM + ". "
                + AREA_NOTE + " A research summary, not financial advice.")


def report_pdf(name, r):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 10, plain(f"{name} Property Insight Report"), new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 7, f"Generated from {CN} Property Insights", new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="C")
    for head, rows in report_sections(r):
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, plain(head), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 9)
        for label, value in rows:
            pdf.multi_cell(0, 6, plain(f"**{label}:** {value}"), markdown=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(0, 5, plain("Notes: " + REPORT_NOTES))
    return bytes(pdf.output())


def report_docx(name, r):
    doc = Document()
    doc.add_heading(f"{name} Property Insight Report", 0)
    doc.add_paragraph(f"Generated from {CN} Property Insights")
    for head, rows in report_sections(r):
        doc.add_heading(head, level=1)
        for label, value in rows:
            p = doc.add_paragraph()
            p.add_run(f"{label}: ").bold = True
            p.add_run(str(value))
    doc.add_heading("Notes", level=1)
    doc.add_paragraph(REPORT_NOTES)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def open_crime_part(name):
    st.session_state["level"] = "sa2"
    st.session_state["suburb"] = name
    st.session_state["view"] = "Explore suburb"


def crime_local_context(r, key):
    st.markdown("#### Understand the local crime figures")
    if SUB:
        parts = crime_parts(r, sa2_figures(STAMP, city.CITY, search.LOADED))
        for note in crime_explanation(r, parts):
            st.write(note)
    else:
        caveat("This is one statistical area. The data cannot establish the risk at a particular street or address.")
    caveat(crime_note())
    caveat(f"Low, Moderate and High are thirds of comparable {CN} areas in this app, not official Police safety ratings. "
           "A high rate alone does not explain why incidents occurred. Use the sidebar's searchable suburb picker for any locality; "
           f"choose SA2 areas under 'Show figures for' to search smaller statistical areas across {CN}.")
    if not SUB:
        return
    with st.expander("Search smaller areas and see the full breakdown"):
        query = st.text_input("Filter smaller areas by name", key=f"crime_filter_{key}")
        shown = parts[parts.sa2_name.str.contains(query.strip(), case=False, regex=False, na=False)]
        total = parts.crime_total.sum(min_count=1)
        table = shown[["sa2_name", "population_2023", "crime_total", "crime_per_1000_residents", *CRIME_TYPES.values()]].copy()
        table["Share of all records (%)"] = (100 * shown.crime_total / total).round(1) if total > 0 else float("nan")
        table["Hotspot source area"] = shown.flag_crime_hotspot.map({True: "Yes", False: "No"})
        table = table.rename(columns={"sa2_name": "Statistical area", "population_2023": "Residents (2023)",
                                     "crime_total": "Recorded victimisations", "crime_per_1000_residents": "Per 1,000 residents",
                                     **{v: k for k, v in CRIME_TYPES.items()}})
        dataframe(table, hide_index=True, use_container_width=True)
        caveat("Counts include every assigned source area, including hotspots. Whole statistical areas are assigned to a suburb; "
               "their boundaries can extend beyond it. A hotspot flag means over 300 recorded victimisations per 1,000 residents; "
               "visitor activity can affect this measure, but the flag does not prove an area is a shopping centre.")
        if shown.empty:
            st.info("No smaller area matches this name. Try another name or clear the filter.")
        else:
            name = st.selectbox("Smaller area to explore", shown.sa2_name.tolist(), key=f"crime_part_{key}")
            st.button("Explore this smaller area", key=f"crime_open_{key}", on_click=open_crime_part, args=(name,))


def sa2_parts(r):
    """Drill-down: the SA2 areas this suburb is built from, with their own figures."""
    sa2 = sa2_figures(STAMP, city.CITY, search.LOADED)
    codes = [int(c) for c in str(r["sa2_codes"]).split(";")]
    lk = D["sa2_to_suburb"].set_index("sa2_code").reindex(codes)
    p = sa2.reindex(codes)
    with st.expander(f"SA2 parts of {suburb} ({len(codes)})"):
        dataframe(pd.DataFrame({
            "SA2 area": p["sa2_name"].values, "Residents 2023": p["population_2023"].values,
            "% of SA2 in this suburb": lk["match_pct"].where(lk["suburb_name"] == suburb).values,
            "Weekly rent": p["median_rent_weekly"].values, "Crime /1,000": p["crime_per_1000_residents"].round(0).values,
            "Analysis-ready": p["analysis_ready"].map({True: "Yes", False: "No"}).values}),
            hide_index=True, use_container_width=True, column_config={"Weekly rent": st.column_config.NumberColumn(format="$%.0f")})
        caveat(("Wider-area estimate: this place has no SA2 of its own, so its census, valuation, crime and rent figures are those of the "
                "SA2 above, which also covers neighbouring places. Its facility counts use its own LINZ boundary. "
                if r["n_sa2"] == 0 else "Each SA2 belongs to the suburb holding most of its rating units; the % column (rating units) says "
                "how much of the SA2 lies in this suburb. ") + "Suburb figures combine the parts: counts are summed, shares come from summed "
               "census counts, rents are weighted by new lodgements. Switch 'Show figures for' to SA2 areas to explore a part.")


def crime_caption(r):
    """Crime tile caption. The rating compares rates without hotspot areas with each other; a suburb whose headline leaves out hotspot
    SA2s gives its own rate with them as a separate, unrated figure (re-check 12 Dec 2026: "all areas: 241" read as a city comparator)."""
    rated = D["sa2"][D["sa2"]["crime_rating"].isin(["Low", "Moderate", "High"])].groupby("crime_rating")["crime_per_1000_residents"].min()
    text = f"Rating: {r['crime_rating']}"
    if {"Moderate", "High"} <= set(rated.index):
        text += (f", against other {CN} {UNIT}s' rates without hotspot areas (moderate from {rated['Moderate']:.0f}, "
                 f"high from {rated['High']:.0f})")
    if SUB and on(r, "has_hotspot_sa2"):
        parts = crime_parts(r, sa2_figures(STAMP, city.CITY, search.LOADED))
        pop = parts["population_2023"].sum()
        text += ". This rate leaves out its busy commercial areas" + (
            f"; with them, this suburb's own rate is {1000 * parts['crime_total'].sum() / pop:.0f} (not rated, not comparable)"
            if parts["crime_total"].notna().all() and pop >= 100 else "")
    return text


def view_explore():
    r = R
    where = f"{r['suburb_type']} · {int(r['n_sa2']) or 'no'} SA2 part{'' if r['n_sa2'] == 1 else 's'}" if SUB else f"SA2 {int(r['sa2_code'])}"
    card(f'<div class="kicker">{esc(r.get("area_type") or UNIT)} · {esc(where)}</div><h2 style="margin:6px 0">{esc(suburb)}</h2>'
         + badge_html(badges(r)) + f'<p style="margin-top:8px">{esc(positioning(r))}</p>'
         )
    show_warnings(r)
    tile_rent = "—" if rent_fails(r) else money(r["median_rent_weekly"])  # the caption gives the reason; rent_text is too long for a tile
    kpis([
        ("Weekly rent", tile_rent, rent_check(r) or "New tenancies, last 4 quarters", AMBER),
        (f"Capital value {CVY}", money(r["median_cv_2024"]), "Council valuation, not a sale price", AMBER),
        ("Gross yield (rent ÷ CV)", num(r["gross_yield_pct"], "{:.2f}", "%"), f"{CVY} CV proxy, before costs", BLUE),
        ("Rent growth 10y", num(r["rent_cagr_10y_pct"], suffix="%/yr"), "Past performance", GREEN),
        ("Crime /1,000", num(r["crime_per_1000_residents"], "{:.0f}"), crime_caption(r), RED),
    ])
    typed = home_type_rents(r)
    caveat("Rent by home type (only figures that pass sample checks; new bonds in 12 months in brackets): "
           + (" · ".join(typed) if typed else "none pass for a 3-bed house or a 2-bed apartment or flat")
           + ". The weekly rent above mixes all home types and sizes.")
    if SUB:
        sa2_parts(r)
    t1, t6, t2, t3, t4, t7, t5, t8 = st.tabs(["Growth & Trends", "Year-to-year growth", "Risk & Rental" if HAS_CV else "Rent & Market", "Crime insights", "People",
                                              "Communities", "Amenities & Lifestyle", "Download report"])
    with t6:
        yoy_rent_tab(r)
    with t7:
        communities_tab(r)
    with t8:
        st.markdown(f"#### {suburb} property insight report")
        caveat("Key facts, year-to-year rent, schools and facilities, largest communities, with their caveats.")
        file = suburb.replace(" ", "_")
        c1, c2 = st.columns(2)
        c1.download_button("Download PDF", report_pdf(suburb, r), f"{file}_report.pdf", "application/pdf", use_container_width=True)
        c2.download_button("Download Word", report_docx(suburb, r), f"{file}_report.docx",
                           "application/vnd.openxmlformats-officedocument.wordprocessingml.document", use_container_width=True)

    with t1:
        kpis([
            ("Rent growth 10y", num(r["rent_cagr_10y_pct"], suffix="%/yr"), "Compound, % a year", GREEN),
            ("Rent trend 2y", num(r["cooling_pa"], "{:+.1f}", "%/yr"),
             "Check: few rentals, too few published quarters or prices jump around" if r["sa2_code"] in JUMPY else "Last 2 years, annualised; noisy", BLUE),
            ("Rent change 5y", num(r["rent_change_5y_pct"], "{:+.1f}", "%"), "Total change", BLUE),
            ("Scenario, year 1", money(r.get("forecast_rent_y1")), fc_caption(r, 1), AMBER),
            ("Scenario, year 2", money(r.get("forecast_rent_y2")), fc_caption(r, 2), AMBER),
        ])
        ts = D["rent_ts"][D["rent_ts"]["sa2_code"] == r["sa2_code"]].sort_values("quarter")
        if ts.empty:
            st.info("No published rent series for this area.")
        else:
            fig = go.Figure(go.Scatter(x=ts["quarter"], y=ts["median_rent"], name="Quarterly median", line=dict(color=SERIES[0], width=2),
                                       hovertemplate="%{x|%b %Y}: $%{y:,.0f}<extra></extra>"))
            if pd.notna(r.get("forecast_rent_y1")):
                last = D["rent_ts"]["quarter"].max()
                xs = [last + pd.DateOffset(months=9), last + pd.DateOffset(months=21)]   # middle of each forecast year
                ys = [r["forecast_rent_y1"], r["forecast_rent_y2"]]
                fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", name=f"{FC_LABEL} (past-error range)", marker=dict(color=SERIES[1], size=9),
                                         error_y=dict(type="data", symmetric=False, array=[r["y1_high"] - ys[0], r["y2_high"] - ys[1]],
                                                      arrayminus=[ys[0] - r["y1_low"], ys[1] - r["y2_low"]], color=SERIES[1]),
                                         hovertemplate="$%{y:,.0f}<extra>scenario</extra>"))
                fig.add_trace(go.Scatter(x=xs, y=[r["rent_now"]] * 2, mode="markers", name="Unchanged-rent benchmark",
                                         marker=dict(color="#64748b", size=9, symbol="x"), hovertemplate="$%{y:,.0f}<extra>unchanged</extra>"))
            fig.update_yaxes(tickprefix="$")
            st.plotly_chart(style(fig, 360, "Weekly rent, new tenancies"), use_container_width=True)
        caveat(FC_NOTE + (" Series shared with neighbouring areas." if on(r, "flag_shared_rent_area" if SUB else "flag_borrowed_rent") else ""))
        methods_link("explore")

    with t2:
        if on(r, "ranked"):
            kpis([
                ("Value score", num(r["value_score"], "{:.0f}"), "Percentile: gross yield", GREEN),
                ("Growth score", num(r["growth_score"], "{:.0f}"), "Percentile: rent growth, population", BLUE),
                ("Risk score", num(r["risk_score"], "{:.0f}"), f"100 = lowest risk · {r.get('risk_tier')}", RED),
                ("Screen rank", f"{int(r['rank_Balanced'])} of {len(RANKED)}",
                 f"Range across weightings {int(min(r['rank_Balanced'], r['rank_Income-focused'], r['rank_Cautious']))}–"
                 f"{int(max(r['rank_Balanced'], r['rank_Income-focused'], r['rank_Cautious']))}", AMBER),
            ])
            parts = {"Gross yield": "s_gross_yield_pct", "Rent growth 10y": "s_rent_cagr_10y_pct", "Population change": "s_pop_change_2018_2023_pct",
                     "Crime": "s_crime_per_1000_residents", "Rent volatility": "s_rent_volatility", "CV change": "s_cv_change_2021_2024_pct",
                     "Rental depth": "s_bonds_per_sa2"}
            parts = {k: c for k, c in parts.items() if pd.notna(r.get(c))}  # no CV change where one valuation is published
            fig = go.Figure(go.Bar(x=[r[c] for c in parts.values()], y=list(parts), orientation="h", marker_color=SERIES[0],
                                   hovertemplate="%{y}: %{x:.0f}<extra></extra>"))
            fig.update_xaxes(range=[0, 100], title=f"Percentile among {len(RANKED)} (100 = best for an investor)")
            st.plotly_chart(style(fig, 300, "Risk and return breakdown"), use_container_width=True)
            caveat(f"A research screen, not investment advice. Scores are relative to the {len(RANKED)} ranked areas.")
        elif HAS_CV:  # no valuations: there is no investment screen to be left out of
            desc = r.get("not_ranked_reason")
            if pd.isna(desc):
                desc = f"Only analysis-ready, house-dominated areas (50%+ separate houses) with all {INPUT_COUNT} inputs are ranked."
            card(f"<h4>Not in the investment screen</h4><p>{esc(desc)}</p>")
        gap = f"{r['rent_premium_pct']:+.1f}%" if on(r, "in_premium_analysis") else "—"
        kpis([
            ("Baseline rent (census)", money(r["census_median_rent_weekly"]), "All renting households, March 2023", AMBER),
            ("Bond rent now", tile_rent, "Withheld: fails sample checks" if rent_fails(r) else "New tenancies, last 4 quarters", AMBER),
            ("Gross yield (rent ÷ CV)", num(r["gross_yield_pct"], "{:.2f}", "%"), f"{CVY} CV proxy, before costs", BLUE),
            ("New-tenancy gap 2023", gap, "Bond rent vs census rent; two populations, not a tenant discount", BLUE),
            ("Rent volatility", num(r.get("rent_volatility"), suffix=" pts"), "Std dev of yearly change; high often means a thin market", RED),
        ])
        kpis([
            *[("Land share of CV", num(r.get("land_share_of_cv_pct"), "{:.0f}", "%"),
               f"Median land value ÷ median CV, {CVY}; high = older homes on bigger sections", GREEN)] * HAS_CV,
            ("Turnover (proxy)", num(r.get("turnover_pct"), "{:.0f}", "%"), "Bonds closed in a year ÷ active bonds; not a tenancy length", BLUE),
            ("Rent spread", num(r.get("rent_spread"), "{:.2f}", "×"), "Upper-quartile ÷ lower-quartile bond rent; mixes home types", AMBER),
        ])
        caveat(("Land share is a ratio of two medians over all rating units, so it can reach 100% and includes commercial property. " if HAS_CV else "")
               + "Turnover is a proxy for how often tenancies end; never read it as an average tenancy length. Rent spread mixes "
               "dwelling types and sizes, so a wide spread can mean a mix of studios and family homes rather than volatile prices.")

    with t3:
        if on(r, "has_hotspot_sa2"):
            caveat("Total, property and person crimes and the rate leave out this suburb's hotspot areas; "
                   "'Understand the local crime figures' below counts every area.")
        kpis([
            ("Total crimes", num(r["crime_total"], "{:,.0f}"), "Recorded victimisations, latest 12 months", RED),
            ("Property crimes", num(r["crime_property"], "{:,.0f}"), "Burglary and theft", RED),
            ("Person crimes", num(r["crime_person"], "{:,.0f}"), "Assault, harm, sexual offences, robbery", RED),
            ("Crime /1,000", num(r["crime_per_1000_residents"], "{:.0f}"), crime_caption(r), RED),
        ])
        st.markdown(badge_html([(f"Crime rating: {r['crime_rating']}", {"Low": "ok", "Moderate": "warn", "High": "bad", "Hotspot": "bad"}.get(r["crime_rating"], "info"))]),
                    unsafe_allow_html=True)
        cats = {"Theft": "crime_theft", "Burglary": "crime_burglary", "Assault": "crime_assault", "Harm or endanger": "crime_harm_or_endanger_persons",
                "Robbery": "crime_robbery", "Sexual offences": "crime_sexual_offences"}
        vals = pd.Series({k: r[c] for k, c in cats.items()}).sort_values()
        if vals.notna().any():  # blank when every SA2 is a hotspot; the full breakdown is below
            fig = go.Figure(go.Bar(x=vals.values, y=vals.index, orientation="h", marker_color=SERIES[7], hovertemplate="%{y}: %{x:,.0f}<extra></extra>"))
            st.plotly_chart(style(fig, 300, "Recorded victimisations by type, latest 12 months"), use_container_width=True)
        caveat(f"NZ Police victimisations ({city.CFG['crime_period']}), counted where the crime happened and divided by the people who live there, so "
               "busy centres look worse. Police data leaves out crimes inside homes other than burglary. Ratings are thirds of analysis-ready, "
               "non-hotspot areas; hotspots (over 300 per 1,000) are not rated.")
        crime_local_context(r, "explore")

    with t4:
        kpis([
            ("Residents", f"{r['population_2023']:,.0f}", f"{num(r['pop_change_2018_2023_pct'], '{:+.1f}', '%')} since 2018", GREEN),
            ("Median age", num(r["median_age"]), "2023 Census" + (", approximate" if SUB else ""), BLUE),
            ("Household income", money(r["median_household_income"]), "Median, all households" + (", approximate" if SUB else ""), AMBER),
            ("Owner-occupied", num(r["pct_owner_occupied"], suffix="%"), "Of households", BLUE),
            ("Under 15", num(r["pct_under_15"], suffix="%"), "Of residents", GREEN),
            ("Crowded", num(r["pct_crowded"], suffix="%"), "Households needing a bedroom", RED),
            ("Deprivation (NZDep2023)", num(r["nzdep2023"], "{:.0f}", " of 10"), "1 least, 10 most deprived" + (", approximate" if SUB else ""), AMBER),
            ("Damp homes", num(r.get("pct_damp"), "{:.0f}", "%"), "Always or sometimes damp, 2023 Census; all homes, not only rentals", RED),
        ])
        mix = {"European": "pct_european", "Māori": "pct_maori", "Pacific": "pct_pacific", "Asian": "pct_asian",
               "Christian": "pct_christian", "No religion": "pct_no_religion", "Hindu": "pct_hindu", "Muslim": "pct_muslim", "Buddhist": "pct_buddhist"}
        # Auckland baseline: File 7 totals (people in the group / people who stated), the same figure as the Communities tab
        akl = D["community_akl"].reindex(list(mix))
        fig = go.Figure([go.Bar(y=list(mix), x=[r[c] for c in mix.values()], orientation="h", name=suburb, marker_color=SERIES[0]),
                         go.Bar(y=list(mix), x=akl.values, orientation="h", name=f"{CN} (2023 Census)", marker_color="#cbd5e1")])
        fig.update_layout(barmode="group", bargap=0.25)
        fig.update_yaxes(autorange="reversed"); fig.update_xaxes(ticksuffix="%")
        st.plotly_chart(style(fig, 420, "Ethnicity and religion, 2023 Census"), use_container_width=True)
        caveat("Multi-response: one person can count in several groups, so shares can add to more than 100%. Census shares show where people "
               "live, not where mosques, temples, halal shops or faith schools are.")
        caveat(NZDEP_NOTE)

    with t5:
        mosque_toggle("explore")
        rows = [
            ("Primary schools", "primary_schools_in_area", "nearest_primary_school", "km_to_nearest_primary_school"),
            ("Year 1 schools", "year1_schools_in_area", "nearest_year1_school", "km_to_nearest_year1_school"),
            ("Secondary schools", "secondary_schools_in_area", "nearest_secondary_school", "km_to_nearest_secondary_school"),
            ("GP clinics (OSM)", "gp_clinics_in_area", "nearest_gp_clinic", "km_to_nearest_gp_clinic"),
            *[("Mosques (mapped)", "mosques_in_area", "nearest_mosque", "km_to_nearest_mosque")] * MOSQUES,
            ("Halal butchers (OSM)", "halal_butchers_in_area", "nearest_halal_butcher", "km_to_nearest_halal_butcher"),
            ("Parks (OSM)", "parks_in_area", "nearest_park", "km_to_nearest_park"),
            ("Public playgrounds (OSM)", "playgrounds_in_area", "nearest_playground", "km_to_nearest_playground"),
            ("Supermarkets, main chains (OSM)", "supermarkets_in_area", "nearest_supermarket", "km_to_nearest_supermarket"),
            ("Shopping centres (OSM)", "shopping_centres_in_area", "nearest_shopping_centre", "km_to_nearest_shopping_centre"),
        ]
        dataframe(pd.DataFrame([(a, "—" if pd.isna(r[n]) else int(r[n]), r[b] if pd.notna(r[b]) else "—", num(r[k], suffix=" km"))
                                   for a, n, b, k in rows], columns=["Facility", "Inside the LINZ suburb boundary" if SUB else "Inside this SA2",
                                                                     "Nearest", "Straight-line distance"]),
                     hide_index=True, use_container_width=True)
        kpis([
            # Both schools are in Māngere, Auckland; other cities have no verified local list, so the cards are hidden there
            *([("Al-Madinah School", num(r["km_to_al_madinah_coed"], suffix=" km"), "Co-educational, Māngere", GREEN),
               ("Zayed College for Girls", num(r["km_to_zayed_college_girls"], suffix=" km"), "Girls, Years 7–15, Māngere", GREEN)]
              if city.CITY == "auckland" else []),
            ("Stops within 800 m", num(r["pt_stops_800m"], "{:.0f}"), city.CFG["stops"][:1].upper() + city.CFG["stops"][1:] + "; frequency not counted" + ("; average of the SA2 parts" if SUB else ""), BLUE),
        ])
        if pd.notna(r["nearest_year1_school_authority"]):
            caveat(f"Nearest Year 1 school: {r['nearest_year1_school_authority']}, enrolment scheme: {r['nearest_year1_school_enrolment_scheme']}. "
                   "Nearest is not the zoned school.")
        st.markdown(f"**Check before you rent or buy:** school enrolment zones on the Ministry of Education's [Find your nearest school]({SCHOOL_ZONES}) map"
                    + (f"; flood plains, overland flow paths and other hazards on [Auckland Council GeoMaps]({GEOMAPS})" if city.CITY == "auckland" else "")
                    + ". These open outside this dashboard; their data is not used in any figure here.")
        caveat("Counts are inside the area's boundary; a 0 means none mapped there, not none nearby. GPs, halal butchers, parks and playgrounds "
               "come from OpenStreetMap, which may be incomplete (school, childcare and private playgrounds left out). "
               + (MOSQUE_SOURCE + " " if MOSQUES else "")
               + f"Distances are straight-line from {DIST_FROM}, not travel time. Near a school is not the same as in its enrolment zone."
               + (" Counts and distances use the suburb's own LINZ boundary (the map outline), not its SA2 parts." if SUB else ""))


def view_compare():
    st.markdown("## Compare suburbs")
    if not compare:
        st.info("Pick up to 8 suburbs in the sidebar under 'Compare suburbs' to see them side by side.")
        return
    rows = BY_NAME.loc[compare]
    colour = {n: SERIES[i] for i, n in enumerate(compare)}
    ts = D["rent_ts"][D["rent_ts"]["sa2_code"].isin(rows["sa2_code"])].merge(S[["sa2_code", "sa2_name"]], on="sa2_code")
    ts = ts[ts["quarter"] >= "2010-01-01"]
    fig = go.Figure([go.Scatter(x=g["quarter"], y=g["median_rent"], name=n, line=dict(color=colour[n], width=2),
                                hovertemplate=f"{esc(n)}: $%{{y:,.0f}}<extra></extra>") for n, g in ts.groupby("sa2_name")])
    fig.update_yaxes(tickprefix="$"); fig.update_layout(hovermode="x unified")
    st.plotly_chart(style(fig, 380, "Quarterly median rent, new tenancies, since 2010"), use_container_width=True)
    with_rent = rows.dropna(subset=["rent_source_sa2"])  # no rent: no series, so not "shared"
    shared = with_rent[with_rent["rent_source_sa2"].duplicated(keep=False)]
    if len(shared):
        caveat(f"{', '.join(shared.index)} share one rent series, so their lines overlap.")

    spec = [*[("Coverage", coverage_text)] * SUB, ("Area type", lambda r: r.get("area_type") or "—"),
            (f"Capital value {CVY}", lambda r: money(r["median_cv_2024"])),
            ("Weekly rent (new tenancies)", rent_text),
            ("3-bed house rent", lambda r: "— insufficient data" if on(r, "flag_verify_3bed_house") else money(r["rent_3bed_house"])),
            (f"Gross yield ({CVY} CV proxy)", lambda r: num(r["gross_yield_pct"], "{:.2f}", "%")),
            ("Rent growth 10y", lambda r: num(r["rent_cagr_10y_pct"], suffix="%/yr")), ("Rent trend 2y", lambda r: num(r["cooling_pa"], "{:+.1f}", "%/yr")),
            (f"{FC_KIND} scenario", lambda r: money(r.get("forecast_rent_y1"))),
            ("Scenario period", lambda r: r["year1_period"] if pd.notna(r.get("forecast_rent_y1")) else "—"),
            ("Past-error range, next year", lambda r: f"{money(r['y1_low'])}–{money(r['y1_high'])}" if pd.notna(r.get("forecast_rent_y1")) else "—"),
            ("Unchanged-rent benchmark", lambda r: money(r["rent_now"]) if pd.notna(r.get("forecast_rent_y1")) else "—"),
            ("Crime /1,000 residents", lambda r: num(r["crime_per_1000_residents"], "{:.0f}")), ("Crime rating", lambda r: r["crime_rating"]),
            (f"Screen rank (of {len(RANKED)})", lambda r: num(r.get("rank_Balanced"), "{:.0f}")), ("Residents 2023", lambda r: f"{r['population_2023']:,.0f}"),
            ("Median household income", lambda r: money(r["median_household_income"])), ("Owner-occupied", lambda r: num(r["pct_owner_occupied"], suffix="%")),
            ("Deprivation, NZDep2023 (1 least – 10 most)", lambda r: num(r["nzdep2023"], "{:.0f}")),
            ("Under 15", lambda r: num(r["pct_under_15"], suffix="%")), ("Muslim", lambda r: num(r["pct_muslim"], suffix="%"))]
    if MOSQUES:
        spec += [("Mosques mapped inside", lambda r: mosque_inside(r["mosques_in_area"])),
                 ("Nearest mapped mosque", lambda r: f"{r['nearest_mosque']}, {num(r['km_to_nearest_mosque'], suffix=' km')}")]
    spec = [x for x in spec if HAS_CV or not CV_LABEL.search(x[0])]
    if FC_WEAK and rows["forecast_rent_y1"].notna().any():
        st.warning(f"Rent scenario: weak coverage in past tests. {CN}'s past-error ranges held {FC_COVERAGE.cover_y1_pct:.0f}% of outcomes at "
                   "one year (they are built to hold 80%). Do not treat the range below as a guide.")
    dataframe(pd.DataFrame({n: [f(rows.loc[n]) for _, f in spec] for n in compare}, index=[k for k, _ in spec]), use_container_width=True)
    if rows["forecast_rent_y1"].notna().any():
        caveat(FC_NOTE)
    for n in compare:
        for _, t in warnings(rows.loc[n]):
            caveat(f"{n}: {t}")

    # Three measures in three units: small multiples, never one shared axis
    bars = {"Rent growth 10y, %/yr": "rent_cagr_10y_pct", "Gross yield, %": "gross_yield_pct", "Crime per 1,000 residents": "crime_per_1000_residents"}
    bars = {k: c for k, c in bars.items() if HAS_CV or not CV_LABEL.search(k)}
    fig = make_subplots(rows=1, cols=len(bars), subplot_titles=list(bars))
    for i, c in enumerate(bars.values(), 1):
        fig.add_trace(go.Bar(x=compare, y=rows[c], marker_color=[colour[n] for n in compare], showlegend=False,
                             hovertemplate="%{x}: %{y:.2f}<extra></extra>"), row=1, col=i)
    fig.update_xaxes(showticklabels=False)
    st.plotly_chart(style(fig, 330, "Growth, yield and crime" if HAS_CV else "Growth and crime"), use_container_width=True)
    caveat("Bar colours follow the rent chart above. Crime is recorded victimisations per resident, so centres with many visitors look worse.")


def view_opportunity():
    st.markdown("## Yield & rent screen (research)")
    st.warning("**THIS IS NOT FINANCIAL OR INVESTMENT ADVICE. IT IS A FREE, OPEN-SOURCE OVERVIEW FOR GENERAL GUIDANCE ONLY. DO YOUR OWN CHECKS AND TALK TO A LICENSED FINANCIAL ADVISER BEFORE YOU BUY.**")
    base = BENCH.dropna(subset=["median_cv_2024", "gross_yield_pct", "crime_per_1000_residents", "rent_cagr_10y_pct"])
    cv_top = int(np.ceil(base["median_cv_2024"].max() / 50_000) * 50_000)
    y_low = float(np.floor(base["gross_yield_pct"].min() * 4) / 4)
    crime_top = int(np.ceil(base["crime_per_1000_residents"].max() / 10) * 10) + 10  # "< top" keeps the highest area
    c = st.columns(3)
    budget = c[0].slider(f"Max capital value (CV {CVY})", 500_000, cv_top, cv_top, 50_000, format="$%d")
    min_yield = c[1].slider("Min gross yield (%)", y_low, 6.0, y_low, 0.25)
    max_crime = c[2].select_slider("Max crime per 1,000 residents", options=list(range(20, crime_top + 1, 10)), value=crime_top, format_func=lambda v: f"< {v}")
    c = st.columns(3)
    g_low = min(0.0, float(np.floor(base["rent_cagr_10y_pct"].min() * 2) / 2))
    min_growth = c[0].slider("Min rent growth, 10y (% a year)", g_low, 6.0, g_low, 0.5)
    types = c[1].multiselect("Area type", sorted(S["area_type"].dropna().unique()), default=sorted(S["area_type"].dropna().unique()))
    hide = c[2].toggle("Hide high risk / crime hotspots", value=True)
    unranked = c[2].checkbox("Also show unranked areas (risk unknown)", value=False, disabled=not hide)
    c = st.columns(3)
    no_fall = c[0].toggle("Exclude falling 2-year rent", value=False, help="Leaves out areas whose rent fell over the last 2 years; areas with no 2-year figure stay.")
    need_3bed = c[1].toggle("Require a passing 3-bed house rent", value=False, help="Keeps only areas whose 3-bed house rent passes the sample checks (30+ new bonds, steady price).")

    m = base[(base["median_cv_2024"] <= budget) & (base["gross_yield_pct"] >= min_yield) & (base["crime_per_1000_residents"] < max_crime)
             & (base["rent_cagr_10y_pct"] >= min_growth) & base["area_type"].isin(types)]
    if hide:
        # Unranked areas have no risk tier, so "not Higher risk" would wrongly pass them; keep them only on request
        ranked = m["rank_Balanced"].notna()
        m = m[~m["flag_crime_hotspot"] & ((ranked & (m["risk_tier"] != "Higher risk")) | (~ranked & unranked))]
    if no_fall:  # areas with no 2-year figure stay (shown as —)
        m = m[~(m["cooling_pa"] < 0)]
    if need_3bed:
        m = m[m["rent_3bed_house"].notna() & ~m["flag_verify_3bed_house"].eq(True)]
    m = m.sort_values(["rank_Balanced", "gross_yield_pct"], ascending=[True, False], na_position="last")
    kpis([
        ("Matches", f"{len(m)}", f"of {len(base)} areas with all four measures", GREEN),
        ("Median rent of matches", money(m["median_rent_weekly"].median()), "New tenancies", AMBER),
        ("Median yield of matches", num(m["gross_yield_pct"].median(), "{:.2f}", "%"), f"{CVY} CV proxy", BLUE),
        ("MBIE rent areas", f"{rent_areas(m)}", "Distinct MBIE source areas behind the matches' rents", RED),
    ])
    with st.expander("Gross yield is before costs: what a landlord pays out of the rent"):
        st.markdown("Gross yield is a year's rent divided by the council valuation. It is not a return. Out of the rent a landlord "
                    "typically pays: **council rates**, **landlord insurance**, **body corporate levies** (units and apartments), "
                    "**property management fees** (a share of the rent, plus GST) if a manager is used, **maintenance and repairs** "
                    "(including Healthy Homes standards), and **vacancy** between tenancies; a mortgaged buyer also pays interest. "
                    "This dashboard has no data on these costs, so it shows no net yield; get quotes for the property you are looking at.")
    if m.empty:
        st.info("No area matches. Loosen a filter.")
        return
    st.markdown("#### Best matches")
    snapshot_cards(m, 3)
    st.plotly_chart(risk_return(set(m["sa2_code"]), "Matches"), use_container_width=True)
    caveat(f"Only matches that are in the File 4 screen (house-dominated, all {INPUT_COUNT} inputs) appear on the chart. "
           "'Hide high risk' drops crime hotspots and the screen's 'Higher risk' third, and keeps only ranked areas unless you also show "
           "unranked ones. Unranked areas (mostly apartment and inner-city) are not in the risk screen, so their risk is unknown.")
    shortlist_table(m, 50)
    caveat(f"Ranked by the Balanced screen rank, then yield. Capital value is the council's {CVY} valuation (median of all rating units), not a "
           "sale price. A research screen, not investment advice.")
    methods_link("opportunity")


BEDS = ["1", "2", "3", "4", "5+", "ALL"]
BED_LABEL = {"ALL": "Any", "5+": "5 or more (incl. 6)"}  # MBIE groups 5, 6 and more as "5+"


def family_screen(max_rent, dwelling, beds, include_apt=None):
    """search.rental_search (shared with the future AI chat) plus the display-only mosque column."""
    res = rental_search(D, max_rent, dwelling, beds, include_apt)
    for k in ("areas", "under", "matches", "fallbacks", "shared"):
        res[k] = res[k].assign(mosque_inside=res[k]["mosques_in_area"].map(mosque_inside))
    return res


MOSQUE_NOTE = "Distance is straight-line from the area's representative point. The mapped mosque list may be incomplete."


def mosque_inside(n):
    return "—" if pd.isna(n) else f"No mosque mapped inside this {UNIT}" if n == 0 else f"{int(n)} mapped inside this {UNIT}"


def view_family():
    st.markdown("## Family screen")
    mosque_toggle("family")
    caveat("Caps the rent of the home you ask for (dwelling type × bedrooms), never the all-dwelling median. Areas with no published rent "
           "for that home are listed separately, never dropped. Crime hotspots are left out; apartment and inner-city areas are left out "
           "if you choose House, unless you turn the option on.")
    c = st.columns(4)
    max_rent = c[0].number_input("Budget ($/wk)", 200, 2000, TYPICAL_3BED, 10, help="Starts at the typical 3-bed house rent here (figures that pass the sample checks).")
    dwelling = c[1].selectbox("Dwelling", ["House", "Apartment", "Flat", "ALL"], format_func=lambda x: "Any type" if x == "ALL" else x)
    beds = c[2].selectbox("Bedrooms", BEDS, index=2, format_func=lambda x: BED_LABEL.get(x, x))
    groups = {"pct_under_15": "Children under 15", "pct_asian": "Asian", "pct_buddhist": "Buddhist", "pct_christian": "Christian",
              "pct_hindu": "Hindu", "pct_maori": "Māori", "pct_muslim": "Muslim", "pct_pacific": "Pacific"}
    sort = c[3].selectbox("Sort by", ["rent"] + list(groups), format_func=lambda k: "Rent (lowest first)" if k == "rent" else f"Share: {groups[k]}")
    by = lambda df: df.sort_values(sort, ascending=sort == "rent")  # noqa: E731
    # key per dwelling so the default resets when the dwelling changes
    include_apt = st.checkbox("Include apartment & inner-city areas", value=default_inner_city(dwelling), key=f"apt_{dwelling}")

    res = family_screen(max_rent, dwelling, beds, include_apt)
    s, under = res["areas"], res["under"]
    missing = s[s["check"] == "no estimate"]
    kpis([
        ("Areas pass other filters", f"{len(s)}", f"{s['rent'].notna().sum()} have a rent estimate for this home", GREEN),
        ("Under budget", f"{len(under)}", f"Figures that pass the sample checks; {rent_areas(under)} distinct MBIE rent areas", AMBER),
        ("Figure withheld", f"{(s['check'] == 'verify').sum()}", "Rent fails the sample checks (under 30 new rentals, under 3 quarters or a jumpy price), so it isn't shown", BLUE),
        ("No rent figure", f"{len(missing)}", "No published rent for this home, so we can't say if it fits", RED),
    ])
    if beds == "1":
        caveat(D["by_type"].loc[D["by_type"]["beds"] == "1", "data_note"].dropna().iloc[0])

    share = groups.get(sort, "") + " %"
    cols = {"sa2_name": "Area", "area_type": "Area type", **({sort: share} if sort != "rent" else {}), "rent": "Rent $/wk", "check": "Check",
            "check_note": "Why", "rent_min_quarter": "Lowest qtr", "rent_max_quarter": "Highest qtr", "lodged_bonds_4q": "Source-area bonds (4q)",
            **({"bonds_apportioned": "Est. bonds apportioned (estimate)"} if SUB else {}),
            "quarters": "Quarters with data (of 4)",
            "crime_per_1000_residents": "Crime /1,000", "year1_schools_in_area": "Year 1 schools in area",
            "gp_clinics_in_area": "GPs mapped in area", "playgrounds_in_area": "Playgrounds in area",
            **({"mosque_inside": "Mosque inside area", "nearest_mosque": "Nearest mapped mosque",
                "km_to_nearest_mosque": "Km to mosque (mapped)"} if MOSQUES else {}),
            "km_to_nearest_halal_butcher": "Km to halal butcher (OSM)", "pt_stops_800m": "Stops ≤800 m"}
    if city.CITY != "auckland":  # OpenStreetMap points, not a transit feed
        cols["pt_stops_800m"] = "Mapped stops ≤800 m (OSM)"
    cfg = {c: st.column_config.NumberColumn(format="%.1f") for c in [share, "Km to mosque (mapped)", "Km to halal butcher (OSM)"]}
    cfg.update({c: st.column_config.NumberColumn(format="$%.0f") for c in ["Rent $/wk", "Lowest qtr", "Highest qtr"]})
    cfg.update({c: st.column_config.NumberColumn(format="%.0f") for c in ["Crime /1,000", "Stops ≤800 m", "Mapped stops ≤800 m (OSM)", "Est. bonds apportioned (estimate)"]})

    def show(df):
        dataframe(df[list(cols)].rename(columns=cols), hide_index=True, use_container_width=True, column_config=cfg)

    st.markdown("#### Under budget")
    if under.empty:
        st.info("No area is under budget on the published figures.")
    else:
        show(by(under))
    caveat("Check column: ok = passes the project's sample checks (at least 30 new rentals of this home in the last 12 months, at least three published quarters and a steady "
           "price between quarters). Passing them does not make the figure precise or mean a home is available at that price. "
           "Figures that fail the checks are withheld, so those areas are not listed. "
           + ("At suburb level the 30-bond rule is applied to the MBIE source area's bonds; the share apportioned to the suburb is an "
              "estimate, shown but not tested. " if SUB else "") +
           f"Rent = median rent on new tenancies, average of published quarters in the last 12 months ({RENT_PERIOD}).")
    shared = res["shared"]
    if len(shared):
        st.markdown(f"#### Wider-area estimates under budget ({len(shared)})")
        st.caption("Not counted above. These places have no SA2 of their own: the rent is the whole neighbouring SA2's (Covers column), "
                   "which also stands in for other places.")
        dataframe(shared[list(cols) + ["coverage_source_name"]].rename(columns={**cols, "coverage_source_name": "Covers (SA2)"}),
                     hide_index=True, use_container_width=True, column_config=cfg)
    methods_link("family")
    with st.expander("Cheapest areas that pass the sample checks for this home (any budget)"):
        show(s[s["independent"] & (s["check"] == "ok")].nsmallest(15, "rent"))
    with st.expander(f"Areas with no rent figure for this home ({len(missing)})"):
        show(by(missing))
    if MOSQUES:
        caveat(MOSQUE_SOURCE)
    caveat("Census shares show where people live, not where places of worship or halal shops are. "
           "GPs, halal food and playgrounds come from OpenStreetMap, which may be incomplete. Distances are straight-line.")


MAP_METRICS = {
    "median_cv_2024": (f"Capital value {CVY} ($)", f"{CVSRC}; not a sale price; mixes property types, including commercial.", "seq", ":$,.0f"),
    "median_rent_weekly": ("Weekly rent, new tenancies ($)", f"Mean of published quarters in the last 12 months, all dwelling types. {int(S['flag_shared_rent_area' if SUB else 'flag_borrowed_rent'].eq(True).sum())} areas share a figure with a neighbour.", "seq", ":$,.0f"),
    "gross_yield_pct": (f"Gross yield, {CVY} CV proxy (%)", "New-tenancy rent over council CV, before costs. Inflated in apartment areas.", "seq", ":.2f"),
    "rent_cagr_10y_pct": ("Rent growth, 10 years (% a year)", "Past performance.", "seq", ":.1f"),
    "cooling_pa": ("Rent trend, last 2 years (% a year)", "Annualised; noisy.", "div", ":.1f"),
    "crime_per_1000_residents": ("Crime rate per 1,000 residents", "Recorded victimisations; busy centres look worse because visitors are not residents.", "seq", ":.0f"),
    "nzdep2023": ("Deprivation, NZDep2023 (1 least – 10 most)", "University of Otago, from 2023 Census answers. Describes the area, "
                  "not any household" + ("; suburb = population-weighted score placed in the national deciles" if SUB else "") + ".", "seq", ":.0f"),
    "pct_muslim": ("Muslim share (%)","2023 Census. Where people live, not where mosques or halal shops are.", "seq", ":.1f"),
    "km_to_nearest_mosque": ("Mosque distance (km)", MOSQUE_SOURCE, "seq", ":.1f"),
}


if not HAS_CV:
    MAP_METRICS = {k: v for k, v in MAP_METRICS.items() if k not in ("median_cv_2024", "gross_yield_pct")}
RENT_KEYS = {"median_rent_weekly", "gross_yield_pct", "rent_cagr_10y_pct", "cooling_pa"}


def map_pick():
    """Map click -> sidebar suburb. Runs before the rerun, so the selectbox can still be set."""
    pts = st.session_state.map_click.selection.points
    code = pts[0].get("location") if pts else None
    hit = S.loc[S["sa2_code"].astype(str) == str(code), "sa2_name"]
    if not hit.empty:
        st.session_state.suburb = hit.iloc[0]


def view_map():
    st.markdown("## Map lab")
    key = st.selectbox("Metric", [k for k in MAP_METRICS if MOSQUES or k != "km_to_nearest_mosque"], format_func=lambda k: MAP_METRICS[k][0])
    label, cav, scale, fmt = MAP_METRICS[key]
    # rent-based measures: areas whose all-home rent fails the sample checks are left uncoloured, never shown as a confident figure
    pool_all = BENCH[~BENCH["sa2_code"].isin(JUMPY)] if key in RENT_KEYS else BENCH
    pool_all = pool_all.dropna(subset=[key])
    left, right = st.columns([3, 1.25])
    with left:
        outline = SUB and st.checkbox("Also outline the SA2 area its figures come from", value=True, key="map_analysis")
        st.plotly_chart(choropleth(pool_all, key, label, scale, fmt, highlight=R["sa2_code"], analysis=outline), use_container_width=True,
                        key="map_click", on_select=map_pick, selection_mode="points")
        one = len(pool_all) == 1
        caveat(f"Click an area to select it. {cav} Only the {len(pool_all)} analysis-ready area{'' if one else 's'}"
               + (" with their own SA2s" if SUB else "") + (" whose rent passes the sample checks" if key in RENT_KEYS else "")
               + f" {'has a value and is' if one else 'have a value and are'} coloured" + ("; places with no SA2 of their own are grey (select one to see its wider-area estimate)" if SUB else "")
               + "." + (" Black outline = the LINZ suburb boundary (facility counts use it); amber = the Stats NZ SA2 areas its census, "
                        "valuation, crime and rent figures come from." if outline else "") + " Map © OpenStreetMap contributors.")
    with right:
        v = R[key]
        vals = pool_all[key].dropna()
        distance = key.startswith("km_")
        names = ("Nearest", "Farthest") if distance else ("Highest", "Lowest")
        order = st.radio("Rank by", names, horizontal=True, key=f"order_{key}")  # key per metric: distance defaults to Nearest
        low_first = order in ("Nearest", "Lowest")
        rank = int(((vals < v) if low_first else (vals > v)).sum() + 1) if pd.notna(v) and R["sa2_code"] in set(pool_all["sa2_code"]) else None
        dollars = fmt.startswith(":$")
        card(f'<div class="kicker">Selected suburb</div><h4 style="margin-top:6px">{esc(suburb)}</h4>'
             f'<p style="font-size:1.5rem;font-weight:700;margin:4px 0">{esc(rent_text(R) if key == "median_rent_weekly" else money(v) if dollars else num(v, "{:,.1f}"))}</p>'
             f'<p>{esc(label)}</p><p>{esc(f"Rank {rank} of {len(vals)} ({order.lower()} = 1)" if rank else "Not ranked on this map: " + ("wider-area estimate (no SA2 of its own)" if R.get("coverage") == "borrowed" else "rent fails the sample checks" if key in RENT_KEYS and rent_fails(R) else "no value or not analysis-ready"))}</p>')
        # Zero is a value; the list and the selected area use the same ranked population.
        top = (pool_all.nsmallest if low_first else pool_all.nlargest)(10, key)[["sa2_name", key]].rename(columns={"sa2_name": "Area", key: "Value"})
        st.markdown(f"#### Top 10 · {order.lower()}")
        dataframe(top, hide_index=True, use_container_width=True, column_config={"Value": st.column_config.NumberColumn(format="$%,d" if dollars else "%.1f")})
        if distance:
            caveat(cav)


GLOSSARY = [
    ("Suburb (area)", "A LINZ suburb or locality (the official NZ list). The figures are built from the Stats NZ SA2 areas inside it; "
     f"each SA2 goes to the suburb holding most of its {'properties' if HAS_CV else 'land area'}. Small places with no SA2 of their own share their neighbour's figures. "
     "Switch to 'SA2 areas' in the sidebar for the finer areas." if SUB else
     "A Stats NZ SA2 area. Names are close to suburb names but boundaries differ, and big suburbs are split "
     f"(for example {city.CFG['ask']['split']})."),
    ("Analysis-ready", f"An area with at least 100 residents that is mainly residential: {len(READY)} of {CN}'s {len(S)} areas. "
     "Maps and rankings use only these."),
    ("Typical rent / weekly rent", "The median weekly rent on new tenancies (bonds lodged with Tenancy Services), averaged over the last "
     "12 months where figures are published. It is what a new tenant pays, not what people already renting pay."),
    ("New rentals counted", "How many new tenancies were lodged in the last 12 months: the number of rents the figure is based on."),
    *[("Wider-area estimate", "A place with no Stats NZ SA2 of its own. Its census, valuation, crime, rent, trend, community and "
       "forecast figures are those of the whole neighbouring SA2 (named next to it), which also covers other places. It is searchable "
       "but listed apart, never ranked or used in benchmarks. Its facility counts use its own LINZ boundary.")] * SUB,
    *[("Source-area bonds / apportioned bonds", "Source-area bonds = new bonds lodged in the MBIE rent area(s) behind a suburb's "
       "rent; the 30-bond sample rule is applied to these. Apportioned = the share of them estimated to fall in the suburb (by rented "
       "households): an estimate, shown but not tested.")] * SUB,
    ("Shared rent figure", "The rent data uses 2018 rent areas, and some of them cover more than one area, so "
     f"{int(S['flag_shared_rent_area' if SUB else 'flag_borrowed_rent'].eq(True).sum())} areas share a figure with a neighbour."
     + (" A suburb's rent is the mix of the rent areas inside it, weighted by new rentals, so it is approximate." if SUB else "")),
    ("Passes sample checks (ok / withheld / no figure)", "ok = at least 30 new rentals of that home in 12 months, three published quarters and a steady price. These are "
     "the project's screening rules: they do not make the figure precise or mean a home is available at that price. Withheld = fewer "
     "rentals, too few quarters or a price that jumps between quarters, so the figure is not shown. No figure = no rent is published for that home in that area."),
    ("Broader rent", "When a home size has too few rentals, the area's rent for that home type at any size (or for any home) is shown in "
     "a separate list of areas to investigate, never as a budget match. It mixes sizes, so one home may cost more or less."),
    ("Bedrooms: 5 or more", "The government rent data puts 5, 6 and more bedrooms in one group, so there is no separate 6-bedroom rent."),
    ("Capital value (CV)", f"{CVSRC}, the middle value of all properties in the area. It is not a sale "
     "price, and it includes shops and offices."),
    ("Gross yield", f"A year's rent divided by the {CVY} capital value, before costs such as rates, insurance and repairs. "
     "It looks too high in apartment areas, where small units have low values."),
    ("Rent growth, 10 years", "The average yearly change in rent over the last 10 years. Past performance, not a promise."),
    ("Rent trend, last 2 years", "The yearly rate of rent change over the last 2 years. It moves around a lot in areas with few rentals."),
    ("Rent scenario and past-error range", FC_NOTE),
    ("Crime per 1,000 residents", "Crimes recorded by NZ Police in the last 12 months, per 1,000 people who live there. Busy centres look "
     "worse because visitors are counted in the crimes but not in the residents."),
    ("Crime rating", f"Low, moderate or high compared with other {CN} areas (each is a third of areas). 'Busy centre' (hotspot) = over "
     "300 per 1,000 residents, mostly malls and town centres, so it is not rated."),
    ("Area type", "Six groups of areas with similar people and homes, for example 'Crowded family suburbs' or 'Apartments & inner city'."),
    ("Risk vs return chart", "Return = how an area compares with other house-dominated areas on yield and growth; risk = how it compares on "
     f"{RISK_INPUTS}. A comparison, not advice."),
    ("Screen rank", f"The area's place among {len(RANKED)} house-dominated areas on yield, growth and risk combined, with equal weight. A research "
     "screen, not advice."),
    ("Inside this area / nearest", "'Inside' counts places within the boundary shown on the map" + (" (the LINZ suburb boundary)" if SUB else "")
     + ". The nearest is also named with its distance."),
    ("Straight-line distance", f"Measured as the crow flies from {DIST_FROM}, not by road, so the trip is longer."),
    ("Mapped (OpenStreetMap)", "GPs, halal food, playgrounds, parks and supermarkets come from "
     "OpenStreetMap, a free map anyone can edit. It is good but not complete, so some places may be missing."),
    ("Year 1 school", "A school that takes children in their first school year. Being near one does not mean you are in its zone."),
    ("Community share", "The % of residents in a group at the 2023 Census. It shows where people live, not where mosques, temples or "
     "shops are."),
]


def methods_link(key):
    st.button("How these figures are made: Data & Methods", key=f"dm_{key}",
              on_click=lambda: st.session_state.update(view="Data & Methods"))


# Where each dataset comes from (re-test 6 Dec 2026: "clickable source URL + file name + access date"): data/sources.yml, read by
# sources.py, is the one list behind this page's diagram and table, docs/data-sources.svg and the README table.
REFERENCES = [  # outside series for checking, not used in any figure here
    ("Tenancy Services market rent tool (different period and areas from the bond files above)", "https://www.tenancy.govt.nz/rent-bond-and-bills/market-rent/"),
    ("REINZ monthly property reports (sale prices; a different series from HUD)", "https://www.reinz.co.nz/"),
    ("QV House Price Index (values; a different series from HUD)", "https://www.qv.co.nz/price-index/"),
    ("Stats NZ population estimates (later than the 2023 Census)", "https://www.stats.govt.nz/topics/population-estimates-and-projections/"),
    ("Stats NZ 2023 Census place summaries", "https://tools.summaries.stats.govt.nz/"),
]
SOURCE_LINE = ('<div class="caveat">Sources: <a href="{0}" target="_blank">MBIE rental bonds</a> · <a href="{1}" target="_blank">HUD sale prices</a> · '
               '<a href="{2}" target="_blank">Stats NZ 2023 Census</a> · council valuations where published. Links, files and access dates: Data &amp; Methods. '
               'Cities are not like-for-like: valuation dates differ (Auckland 1 May 2024, Christchurch 1 Aug 2025; {3} have no open valuations) and each city’s sale-price '
               'high falls in a different quarter.</div>').format(*(sources.SRC[k]["url"] for k in ("mbie_bonds", "hud_sales", "census")),
                                                                   " and ".join(c["name"] for c in city.CITIES.values() if not c["cv"]))


def view_data():
    st.markdown("## Data & Methods")
    caveat(f"Where every figure comes from: source, period, calculation, sample rule and limits. Data last refreshed {DATA_REFRESHED}; "
           f"area rents cover {RENT_PERIOD}.")
    if SUB:
        md_card("Suburbs", f"Figures are for {len(S)} LINZ suburbs and localities ({len(READY)} analysis-ready), built from the {city.N_SA2} Stats NZ "
                "SA2 areas. Counts are summed; census shares come from summed counts; medians (rent, income, age) are weighted means of the "
                "parts, so approximate; crime is summed and rated against suburbs with their own SA2s. Facility counts and nearest "
                "places use the suburb's own LINZ boundary (distances from a point inside it). Places with no SA2 of their own are "
                "wider-area estimates: shown with that label, never ranked or used in benchmarks.")
    else:
        md_card("Areas are not suburbs", f"Every figure is for a Stats NZ SA2 area ({len(S)} in {CN}; {len(READY)} analysis-ready). Names are "
                "close to suburb names but boundaries differ, and big suburbs may be split.")
    md_card("Comparing cities", "The cities are not like-for-like. Valuations are from different years ("
            + ", ".join(f"{c['name']} {c['cv_year'] or 'none open'}" for c in city.CITIES.values()) + "), so capital values and yields differ partly "
            "because of timing. Screen ranks and percentiles are relative within one city ("
            + (f"{len(RANKED)} ranked areas in {CN}" if HAS_CV else f"{CN} has no open valuations, so no screen ranks") + "), "
            "so a rank in one city says nothing about the other. The Story page is Auckland-only (its research notebooks were not "
            "rebuilt for other cities).")
    sales = D["sales"]
    latest_sale = sales.loc[~sales.provisional, "quarter_end"].max()
    mbie_month = D["rent_m"]["month"].max()
    md_card("Source periods", f"MBIE monthly rent to {mbie_month:%B %Y}; area rents use published quarters in {RENT_PERIOD}. "
            f"HUD council-area sales through {sales.quarter_end.max():%B %Y}; latest non-provisional is {latest_sale:%B %Y} "
            "under the project’s low-volume rule. Rating valuations: " + CVSRC + ".")
    if city.CITY == "wellington":
        md_card("Wellington coverage", "Wellington City territorial authority only; Lower Hutt, Upper Hutt and Porirua are separate "
                "councils and not included. Wellington City Council publishes no bulk open valuation file, so capital values, yield, "
                "the investor screen and the Yield & rent screen are not shown, and each SA2 is placed in the LINZ suburb holding most "
                "of its land area (other cities use where their rated properties sit). SA2s with fewer than 30 dwellings are marked "
                "non-residential; the rating-units-per-dwelling check used elsewhere is not available.")
    if city.CITY == "hamilton":
        md_card("Hamilton coverage", "Hamilton City territorial authority only; Waikato District (for example Ngāruawāhia) "
                "and Waipā (Cambridge, Te Awamutu) are separate councils and not included. Hamilton City Council publishes no bulk "
                "open valuation file, so capital values, yield, the investor screen and the Yield & rent screen are not shown, and each "
                "SA2 is placed in the LINZ suburb holding most of its land area. Hamilton has no coast, so its oldest area type is "
                "called 'Older suburbs'.")
    if city.CITY == "christchurch":
        md_card("Christchurch coverage", "Christchurch City territorial authority, including Banks Peninsula; not all of Greater "
                "Christchurch (for example, Selwyn and Waimakariri are not included). The Residents tile is the official 2023 "
                "Census council-area total; sums of separately published SA2 counts can differ slightly.")
        md_card("Christchurch sources and checks", "Stats NZ 2023 Census and NZDep2023 describe the area, not individuals. "
                f"NZ Police recorded victimisations in {city.CFG['crime_period']} are divided by 2023 Census residents. "
                "Schools come from the Ministry of Education; nearby stops use mapped OpenStreetMap points, not service frequency. "
                "Rent matches require 30 source-area bonds, at least 3 published quarters and a stable price. "
                "Yield is annualised rent divided by the 2025 council valuation, not a net return. The screen does not use valuation change. "
                + (MOSQUE_SOURCE if MOSQUES else ""))
    def table(head, rows):
        st.markdown("\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                              + ["| " + " | ".join(r) + " |" for r in rows]).replace("$", "\\$"))

    st.markdown("#### Data sources: how this dashboard is built")
    def wide(svg, alt):  # an <img>, as st.html's sanitiser on Cloud strips inline <svg>; scrolls sideways on a phone, stays legible
        src = "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode()
        return (f'<div style="overflow-x:auto"><img src="{src}" alt="{html.escape(alt)}" '
                'style="width:100%;min-width:760px;display:block"></div>')
    st.html(wide(sources.svg(sources.diagram()), sources.ALT))
    st.markdown("One diagram for all four cities, generated from [`data/sources.yml`](https://github.com/mussaussie/auckland-property-analysis/"
                f"blob/main/data/sources.yml), the manifest of every source (URLs checked {sources.M['checked']}). The table lists the "
                f"sources {CN} uses.")
    table(("Source", "Used for", "What we did (file in data/)", "Date range and frequency", "Limitation", "Cities", "Accessed"),
          [(sources.link(s), s["used_for"], f"{s['what_we_did']} (`{s['file']}`)", f"{s['date_range']}. {s['update_frequency']}",
            s["limitations"], sources.cities(s), s["access_date"][city.CITY]) for s in sources.M["sources"] if city.CITY in s["access_date"]])
    st.html(wide(sources.svg(sources.timeline()), sources.TIMELINE_ALT))
    st.markdown("Sources are dated differently; how each is labelled:\n\n" + "\n".join(
        f"- **{t['source']}** ({t['date']}): {t['label']}" for t in sources.M["temporal_mismatches"]))
    st.caption("For checking against other publishers (not used in any figure here): "
               + " · ".join(f"[{name}]({url})" for name, url in REFERENCES))
    keep = {"sa2_code": "Code", "sa2_name": "Area", "population_2023": "Residents 2023", "median_rent_weekly": "Rent $/wk (all homes)",
            "rent_3bed_house": "3-bed house rent $/wk", "median_cv_2024": f"Median CV {CVY}", "gross_yield_pct": "Gross yield %",
            "crime_per_1000_residents": "Crime per 1,000", "nzdep2023": "NZDep2023 decile", "analysis_ready": "Analysis-ready"}
    keep = {k: v for k, v in keep.items() if HAS_CV or not CV_LABEL.search(v)}
    out = S[list(keep)].assign(median_rent_weekly=S["median_rent_weekly"].mask(S["flag_rent_fails"] == True))  # noqa: E712 (as the caveat says)
    out = out.rename(columns=keep).round({"Rent $/wk (all homes)": 0, "3-bed house rent $/wk": 0, f"Median CV {CVY}": 0,
                                                    "Gross yield %": 2, "Crime per 1,000": 1})
    if HAS_CV:  # whole dollars as a plain number: 925000
        out[f"Median CV {CVY}"] = out[f"Median CV {CVY}"].astype("Int64")
    st.download_button(f"Download the {UNIT} table (CSV)", out.to_csv(index=False).encode("utf-8"),
                       f"{city.CITY}_{UNIT.lower()}_table.csv", "text/csv")
    caveat(f"One row per {UNIT}, rounded as shown on the dashboard. Rents that fail the sample checks are blank. Rent period {RENT_PERIOD}.")

    # Figures counted two ways, explained in one place (re-test 6 Dec 2026: 1,656,486 vs 1,656,417; -7.55% vs -8.57%)
    A = load("sa2", STAMP, city.CITY, search.LOADED)["sa2"]
    AR = A[A["analysis_ready"] & A["independent"]]
    bases = [("Residents (Overview tile)", f"{city.CFG['census_total']:,}", "Stats NZ official 2023 Census council-area total"),
             ("Residents, sum of SA2 counts", f"{A.loc[A['independent'], 'population_2023'].sum():,.0f}",
              f"Sum of the {A['independent'].sum()} SA2 counts; Stats NZ rounds each count randomly, so the sum differs slightly from the official total")]
    if HAS_CV_CHANGE:
        B = load("suburb", STAMP, city.CITY, search.LOADED)["sa2"]
        B = B[B["analysis_ready"] & B["independent"]]
        bases += [("CV change 2021–24, median suburb", f"{B['cv_change_2021_2024_pct'].median():+.2f}%",
                   f"Overview tile when showing suburbs: median of {len(B)} analysis-ready suburbs with their own SA2s"),
                  ("CV change 2021–24, median SA2", f"{AR['cv_change_2021_2024_pct'].median():+.2f}%",
                   f"Overview tile when showing SA2 areas, the Story page (rounded) and the headline table: median of {len(AR)} analysis-ready SA2s")]
    with st.expander("How headline figures are counted", expanded=True):
        table(("Figure", "Value", "Basis"), bases)
    if city.CITY != "auckland":  # Auckland's two tables are hand-kept in METRIC_RULES.md; these follow the data
        rm, sales = D["rent_m"], D["sales"]
        ok, last3 = sales[~sales["provisional"]], rm.tail(3)
        prov = sales.loc[sales["provisional"], "quarter_end"]
        year = ok["quarter_end"].dt.year
        full = year[year.map(year.value_counts()) == 4].max()
        with st.expander("Data vintages", expanded=True):
            table(("Source", "What", "Period used", "Geography"), [
                ("Stats NZ 2023 Census", "Population, households, income, tenure, religion, ethnicity, census rent paid",
                 "Census night, 7 March 2023 (also 2018)", "SA2 2023"),
                ("MBIE / Tenancy Services bond data", "New-tenancy rent, bonds lodged, active, closed",
                 f"Area rents: {RENT_PERIOD}; monthly {CN} series {rm['month'].min():%b %Y} – {rm['month'].max():%b %Y}", f"2018 SA2, {city.CFG['tas'][0]}"),
                *[(city.CFG["cv_source"][:1].upper() + city.CFG["cv_source"][1:], "Capital value (CV)",
                   "One valuation, so no CV change" if not HAS_CV_CHANGE else f"{CVY} and the previous valuation", "Rating unit → SA2")] * HAS_CV,
                ("NZ Police victimisations", "Recorded victimisations by type", f"{city.CFG['crime_period']} (latest 12 months)", "Meshblock → SA2"),
                ("Ministry of Education schools directory", "School locations, type, year levels", f"Current at the data refresh ({DATA_REFRESHED})", "Point"),
                ("OpenStreetMap (Geofabrik NZ extract, ODbL)", "Transport stops, GPs, halal food, playgrounds, parks, supermarkets, shopping centres, mosques",
                 f"Extract current at the data refresh ({DATA_REFRESHED})", "Point"),
                ("HUD archived Urban Development dataset (TA.csv)", "Median sale price, sales count",
                 f"Quarterly, {qtr(sales.iloc[0])} to {qtr(ok.iloc[-1])}"
                 + (f"; {prov.iloc[-1].year} Q{prov.iloc[-1].quarter} provisional, left out under the project’s low-volume rule" if len(prov) else ""),
                 f"{city.CFG['tas'][0]}-wide"),
                ("University of Otago NZDep2023 (CC BY 4.0)", "Socioeconomic deprivation index", "2023 Census", "SA2 2023"),
            ])
            caveat("MBIE counts are randomly rounded to base 3 and suppressed below 5 bonds. Census counts are randomly rounded to base 3. "
                   + MOSQUE_SOURCE)
        with st.expander(f"{CN} headline figures", expanded=True):
            table(("Figure", "Value", "Source and definition"), [
                (f"{CN} median weekly rent", f"**${last3['median_rent'].mean():,.0f}**",
                 f"MBIE monthly series, three-month average of the {last3['month'].iloc[0]:%b}–{last3['month'].iloc[-1]:%b %Y} monthly medians"),
                *[(f"Median SA2 CV {CVY}", f"**{money(AR['median_cv_2024'].median())}**", f"{len(AR)} analysis-ready SA2s; a council valuation, not a price"),
                  ("Median SA2 gross yield", f"**{AR['gross_yield_pct'].median():.1f}%**", f"Annual rent ÷ {CVY} CV; not a net return")] * HAS_CV,
                ("Median area rent-to-income ratio", f"**{AR['rent_to_income_pct'].median():.1f}%**", "Area-level, not rental stress"),
                ("Population 2023", f"**{city.CFG['census_total']:,}**", "Stats NZ 2023 Census, official council-area total"),
                (f"{CN} median sale price", f"**{money(ok['median_sale_price'].iloc[-1])} ({qtr(ok.iloc[-1])})**",
                 "HUD, latest quarter passing the project’s low-volume rule (not HUD-confirmed); council-area wide, never a suburb price"),
                (f"{CN} sales a year", f"**{ok.loc[year == full, 'sales_count'].sum() / 1000:.1f}k ({full})**", "HUD quarterly sales counts"),
            ])
    # The canonical metric reference; its agent-facing sections ("Rules of use", "Never say") are left out
    with open(city.ROOT / "METRIC_RULES.md", encoding="utf-8") as fh:
        text = fh.read()
    for part in text.split("\n## ")[1:]:
        head, _, body = part.partition("\n")
        if city.CITY == "auckland" and head in ("Data vintages", "Geography and keys", "Suburb level (dashboard and chat default)", "Metrics", "Auckland headline figures", "Not in the data"):
            with st.expander(head, expanded=head == "Data vintages"):
                st.markdown(body.replace("$", "\\$"))
    st.markdown("#### Rent scenario: tested against unchanged rent")
    b = _bt.unstack("model")[["auckland", "naive"]].reset_index()
    b["test"] = b["test"].map({LATEST: "Trained to Sep 2024, scored Oct 2024–Sep 2026", ROLLING: "Average of 13 tests, Sep 2012–Sep 2024 starts"})
    dataframe(b.rename(columns={"test": "Test period", "h": "Years ahead", "auckland": f"{CN}-trend scenario, mean absolute % error (MAPE)",
                                   "naive": "Unchanged rent, mean absolute % error (MAPE)"}), hide_index=True, use_container_width=True)
    caveat(FC_NOTE)


def view_home():
    """The NZ landing page: every city on a map, and a button under it that opens each city's dashboard."""
    card('<div class="hero"><div class="kicker">New Zealand</div><h1>NZ Property and Rental Analysis</h1>'
         f'<p>Rent, crime, schools and community, plus council valuations where the council publishes them as open data (Auckland and Christchurch), suburb by suburb, for {len(city.CITIES)} cities, all from free '
         'public data. Pick a city under the map to open its dashboard.</p></div>')
    pts = pd.DataFrame([dict(key=k, City=c["name"], lat=c["map_center"][0], lon=c["map_center"][1], Residents=c["census_total"])
                        for k, c in city.CITIES.items()])
    # shortcut: buttons open a city; Streamlit returned no click selection for map or geo charts (6 Dec 2026), recheck on upgrade
    fig = px.scatter_geo(pts, lat="lat", lon="lon", size="Residents", size_max=45, hover_name="City", text="City",
                         hover_data={"Residents": ":,", "lat": False, "lon": False}, color_discrete_sequence=[GREEN])
    fig.update_traces(textposition="middle right", textfont=dict(size=15, color=INK))
    fig.update_geos(projection_type="mercator", lataxis_range=[-47.6, -34.2], lonaxis_range=[166, 179.2], showland=True,
                    landcolor="#e6ece4", showocean=True, oceancolor="#dbe7ef", coastlinecolor="#9aa8a0", showcountries=False, showframe=False)
    fig.update_layout(height=620, margin=dict(l=0, r=0, t=0, b=0))
    st.plotly_chart(fig, use_container_width=True)
    for col, (k, c) in zip(st.columns(len(city.CITIES)), city.CITIES.items()):
        with col:
            md_card(c["name"], f"{c['census_total']:,} residents at the 2023 Census. Valuations: {c['cv_source']}.")
            st.button(f"Open the {c['name']} dashboard", key=f"open_{k}", use_container_width=True,
                      on_click=st.session_state.__setitem__, args=("go_city", k))
    caveat("Cities are not like-for-like: council valuations are from different dates and each city has its own rent and sale-price "
           "history. Rankings and percentiles compare areas within one city only. Research, not financial advice.")


def view_glossary():
    st.markdown("## Glossary")
    caveat("What the words on this dashboard mean.")
    cols = st.columns(2)
    terms = [g for g in GLOSSARY if HAS_CV or not (CV_LABEL.search(g[0]) or g[0] == "Risk vs return chart")]
    for i, (term, text) in enumerate(terms):
        with cols[i % 2]:
            md_card(term, text)


LIGHTS = {"green": GREEN, "amber": AMBER, "red": RED, "grey": "#94a3b8"}


def fact(light, title, text):
    st.markdown(f'<div class="fact" style="--c:{LIGHTS[light]}"><div class="ft">{esc(title)}</div><div class="fx">{esc(text)}</div></div>',
                unsafe_allow_html=True)


def count_fact(r, what, n_col, near_col, km_col, mapped=False):
    """Green if there is one inside the area, else amber with the nearest (CLAUDE.md rule: count first, nearest as fallback)."""
    n = r[n_col]
    if pd.notna(n) and n > 0:
        return "green", (f"{what}: {int(n)} {'mapped ' if mapped else ''}inside this area. Nearest is "
                         f"{r[near_col] if pd.notna(r[near_col]) else '—'}, {num(r[km_col], suffix=' km')} away")
    return "amber", (f"{what}: none {'mapped ' if mapped else ''}inside this area. Nearest is "
                     f"{r[near_col] if pd.notna(r[near_col]) else '—'}, {num(r[km_col], suffix=' km')} away")


def pick_suburb():
    st.caption(f"Showing **{suburb}**. Change the suburb in the sidebar.")
    return suburb


def view_rent():
    st.markdown(f"## Rent in {CN}")
    rm = D["rent_m"]
    now, year_ago = rm.tail(3), rm.iloc[-15:-12]
    chg = now["median_rent"].mean() / year_ago["median_rent"].mean() - 1
    word = "up" if chg > 0.01 else "down" if chg < -0.01 else "about the same as"
    # MBIE publishes monthly figures only, so the quarter's true middle-half range can't be computed: say these are averages
    fact("grey", f"Typical {CN} rent: {money(now['median_rent'].mean())} a week",
         f"Average of monthly medians, {now['month'].iloc[0]:%b}–{now['month'].iloc[-1]:%b %Y} (MBIE, new rentals). That is {word}"
         f"{'' if word.startswith('about') else ' ' + f'{abs(chg):.1%} on'} the same months a year earlier "
         f"({year_ago['month'].iloc[0]:%b}–{year_ago['month'].iloc[-1]:%b %Y}). Averaged monthly quartiles: "
         f"{money(now['lq_rent'].mean())} (lower) and {money(now['uq_rent'].mean())} (upper). These are averages of three monthly "
         "figures, not the range of the middle half of all new rentals in the quarter.")
    d = rm[rm["month"] >= "2015-01-01"]
    fig = go.Figure(go.Scatter(x=d["month"], y=d["median_rent"], line=dict(color=SERIES[0], width=2),
                               hovertemplate="%{x|%b %Y}: $%{y:,.0f} a week<extra></extra>"))
    fig.update_yaxes(tickprefix="$")
    st.plotly_chart(style(fig, 300, f"Typical weekly rent for a new rental, {CN}"), use_container_width=True)

    st.markdown("#### Rent in one suburb")
    name = pick_suburb()
    r = BY_NAME.loc[name]
    show_warnings(r)
    bt = D["by_type"]
    rows = []
    # all homes first: the same figure as Explore suburb (re-check 12 Dec 2026 compared the two pages)
    for dw, b in [("ALL", "ALL")] + [(dw, b) for dw in ["House", "Apartment", "Flat"] for b in ["1", "2", "3", "4", "5+"]]:
        x = bt[(bt["sa2_code"] == r["sa2_code"]) & (bt["dwelling"] == dw) & (bt["beds"] == b)]
        if len(x) and pd.notna(x["rent"].iloc[0]):
            x = x.iloc[0]
            fails = rent_sample_fails(pd.DataFrame([x])).iloc[0]  # failing figures are withheld, not shown with a flag
            rows.append(("All homes, all sizes" if dw == "ALL" else f"{'5 or more' if b == '5+' else b}-bedroom {dw.lower()}",
                         "— insufficient data" if fails else f"${x['rent']:,.0f}", x["lodged_bonds_4q"],
                         *([x["lodged_bonds_4q_in_suburb"]] if SUB else []), x["quarters"],
                         check_note(x)))  # the rule applied to this cell, so a withheld figure says why
    if rows:
        dataframe(pd.DataFrame(rows, columns=["Home", "Typical rent a week", "Source-area bonds (12 months)",
                                                 *(["Est. bonds apportioned (estimate)"] if SUB else []), "Quarters with data (of 4)",
                                                 "Sample check for this figure"]), hide_index=True,
                     use_container_width=True, column_config={"Est. bonds apportioned (estimate)": st.column_config.NumberColumn(format="%.0f")})
    else:
        st.info("No published rent by home size for this area.")
    if pd.notna(r.get("forecast_rent_y1")):
        fact("grey", f"{FC_KIND} scenario for next year: about {money(r['forecast_rent_y1'])} a week "
                     f"({fc_range(r, 1)}); unchanged rent would be {money(r['rent_now'])}",
             f"For {r['year1_period']}, all home types. " + FC_NOTE)
    caveat(f"Rents are new-tenancy bonds (MBIE), average of published quarters in the last 12 months ({RENT_PERIOD}). Sample checks = 30+ new rentals, at least 3 published quarters and a "
           "steady price; passing them does not make a figure precise. A withheld figure failed them: under 30 new rentals, too few published quarters, prices jump around, "
           "or a bigger home renting for less than a smaller one of the same type here (it likely covers different homes, e.g. student rooms). The last column "
           "gives the reason for each figure. Tenancy Services' market rent tool uses its own areas and the latest 6 months of bonds, so it can publish a figure "
           "we withhold, and the other way round."
           + (" This area shares its rent figures with a neighbouring area." if on(r, "flag_shared_rent_area" if SUB else "flag_borrowed_rent") else ""))

    st.markdown("#### Where rent is rising and falling (last 2 years)")
    # One row per rent area (neighbours can share a figure) and enough rentals for the trend to mean something
    t = BENCH[(BENCH["forecast_thin_sample"] == False) & ~BENCH["sa2_code"].isin(JUMPY)]  # noqa: E712
    t = t.dropna(subset=["cooling_pa"]).drop_duplicates("rent_source_sa2")
    cols = st.columns(2)
    for col, label, df in [(cols[0], "Rising most", t.nlargest(10, "cooling_pa")), (cols[1], "Falling most", t.nsmallest(10, "cooling_pa"))]:
        col.markdown(f"**{label}**")
        with col: dataframe(pd.DataFrame({"Area": df["sa2_name"], "Change a year": df["cooling_pa"], "Rent now": df["median_rent_weekly"]}),
                      hide_index=True, use_container_width=True, column_config={
                          "Change a year": st.column_config.NumberColumn(format="%+.1f%%"),
                          "Rent now": st.column_config.NumberColumn(format="$%.0f")})
    caveat("Change a year = rent trend over the last 2 years, all home types. Areas with few rentals are left out because their figures jump around.")


def view_simple():
    st.markdown("## What is this suburb like?")
    name = pick_suburb()
    r = BY_NAME.loc[name]
    st.caption(f"Green = good for most families, amber = so-so, red = worse than most of {CN}, grey = for information.")
    show_warnings(r)
    if not on(r, "analysis_ready"):
        st.warning("Few people live here (or it is mostly shops and offices): too few residents or homes for these figures to pass sample checks.")

    rent = r["median_rent_weekly"]
    if pd.isna(rent):
        fact("grey", "Rent: no figure", "Too few homes are rented here to give a typical rent.")
    elif rent_fails(r):  # no colour and no comparison on a figure that fails the checks
        fact("grey", "Rent: insufficient data (fails sample checks)",
             f"{rent_check(r)}. Too few new rentals, or prices jump between quarters, to compare with the rest of {CN}; check listings.")
    else:
        p = pct_rank("median_rent_weekly", rent)
        light, word = ("green", "cheaper than most") if p < 33 else ("amber", "about average") if p < 67 else ("red", "dearer than most")
        fact(light, f"Rent: {money(rent)} a week ({word})",
             f"A typical new rental here costs {money(rent)} a week, {word} for {CN}. All home types, last 12 months. {rent_check(r)}."
             + (" This figure is shared with a neighbouring area." if on(r, "flag_shared_rent_area" if SUB else "flag_borrowed_rent") else "")
             + (" Wider-area estimate: it is the whole neighbouring SA2's rent." if r.get("coverage") == "borrowed" else ""))
    if pd.notna(r["cooling_pa"]):
        c = r["cooling_pa"]
        word = "going up" if c > 1 else "going down" if c < -1 else "about flat"
        if r["sa2_code"] in JUMPY:
            fact("grey", "Rent trend: unclear", f"The figure ({c:+.1f}% a year) fails sample checks here: few rentals, or prices jump around between quarters.")
        else:
            fact("grey", f"Rent trend: {word}", f"Over the last 2 years rent has moved {c:+.1f}% a year.")

    rating = r["crime_rating"]
    if rating in ("Low", "Moderate", "High"):
        word = {"Low": "lower than most", "Moderate": "about average", "High": "higher than most"}[rating]
        fact({"Low": "green", "Moderate": "amber", "High": "red"}[rating], f"Crime: {rating.lower()}",
             f"{r['crime_per_1000_residents']:.0f} crimes recorded per 1,000 residents in the last 12 months, {word} for {CN}.")
    elif rating == "Hotspot":
        fact("red", "Crime: busy centre", "Many visitors come here, so crime per resident looks very high and can't be compared with other areas.")
    else:
        fact("grey", "Crime: no rating", "Too few residents to rate crime fairly.")

    crime_local_context(r, "simple")

    light, title = count_fact(r, "Primary schools (Year 1)", "year1_schools_in_area", "nearest_year1_school", "km_to_nearest_year1_school")
    fact(light, title, "Being near a school does not mean you are in its zone; check the zone on the Ministry of Education map (link below).")
    st.markdown(f"[Find your nearest school: Ministry of Education enrolment-zone map]({SCHOOL_ZONES})")
    light, title = count_fact(r, "Secondary schools", "secondary_schools_in_area", "nearest_secondary_school", "km_to_nearest_secondary_school")
    fact(light, title, f"Distance is measured in a straight line from {DIST_FROM}, not by road, so the trip is a bit longer.")
    light, title = count_fact(r, "GP clinics", "gp_clinics_in_area", "nearest_gp_clinic", "km_to_nearest_gp_clinic", mapped=True)
    fact(light, title, "Source: OpenStreetMap, a free map anyone can edit. Good but not complete, so a clinic may be missing.")
    light, title = count_fact(r, "Playgrounds", "playgrounds_in_area", "nearest_playground", "km_to_nearest_playground", mapped=True)
    fact(light, title, f"{num(r['parks_in_area'], '{:.0f}')} parks mapped inside this area. Source: OpenStreetMap, a free map; some may be missing.")
    light, title = count_fact(r, "Supermarkets", "supermarkets_in_area", "nearest_supermarket", "km_to_nearest_supermarket", mapped=True)
    fact(light, title, "Woolworths, New World, PAK'nSAVE, FreshChoice and SuperValue only. Source: OpenStreetMap, a free map; some may be missing.")
    light, title = count_fact(r, "Shopping centres", "shopping_centres_in_area", "nearest_shopping_centre", "km_to_nearest_shopping_centre", mapped=True)
    fact(light, title, "Larger shopping centres only. Source: OpenStreetMap, a free map; some may be missing.")

    km = r["km_to_nearest_mosque"]
    if MOSQUES and pd.notna(km):
        fact("green" if km <= 3 else "amber" if km <= 8 else "red", f"Mosque: {km:.1f} km",
             f"{mosque_inside(r['mosques_in_area'])}. Nearest mapped mosque: {r['nearest_mosque']}, {km:.1f} km. "
             + MOSQUE_SOURCE)
    if pd.notna(r["gross_yield_pct"]):
        fact("grey", f"For investors: rent is about {r['gross_yield_pct']:.1f}% of value a year",
             f"Yearly rent divided by the {CVY} council valuation, before costs. A rough guide, not advice."
             + (" Small apartments make this look higher than it really is here." if r.get("area_type") == "Apartments & inner city" else ""))
    fact("grey", f"People: {r['population_2023']:,.0f} residents",
         f"{num(r['pct_under_15'], '{:.0f}', '%')} are children under 15; {num(r['pct_owner_occupied'], '{:.0f}', '%')} of homes are lived in by their owner (2023 Census).")
    caveat("Rent: MBIE new-tenancy bonds. Crime: NZ Police, counted where it happened. Schools: Ministry of Education. "
           f"All distances are straight-line from {DIST_FROM}. " + ("Counts are inside the LINZ suburb boundary. " if SUB else "") +
           "For every number and caveat, open 'Explore suburb'.")


def suburb_word(sa2_name):
    """SA2 name to a listings search word: 'Glen Innes East-Wai O Taiki Bay' -> 'Glen Innes' (Trade Me knows suburbs, not SA2s)."""
    words = sa2_name.split("-")[0].split()
    while len(words) > 1 and words[-1] in ("North", "South", "East", "West", "Central"):
        words.pop()
    return " ".join(words)


SCHOOL_ZONES = "https://www.educationcounts.govt.nz/find-school"  # Ministry of Education map with enrolment zones (checked 12 Dec 2026)
GEOMAPS = "https://geomapspublic.aucklandcouncil.govt.nz/viewer/index.html"  # Auckland Council GeoMaps (checked 12 Dec 2026)


def home_type_rents(r):
    """Rents for a 3-bed house and a 2-bed apartment or flat that pass sample checks, so inner-city studios don't make the
    all-homes median look like a family rent."""
    out = []
    for dwelling, beds in (("House", "3"), ("Apartment", "2"), ("Flat", "2")):
        h = with_home_rent(pd.DataFrame([r]), D, dwelling, beds).iloc[0]
        if h["check"] == "ok":
            out.append(f"{beds}-bed {dwelling.lower()} {money(h['rent'])}/wk ({h['lodged_bonds_4q']:,.0f} bonds)")
    return out


def listings_url(sa2_name, dwelling, beds, max_rent):
    """Trade Me rental search carrying the suburb word, budget, bedrooms and type (parameters checked on trademe.co.nz, Nov 2026)."""
    if SUB:
        area = sa2_name
    else:
        parent = D["sa2_to_suburb"].loc[D["sa2_to_suburb"]["sa2_name"].eq(sa2_name), "suburb_name"].dropna()
        area = parent.iloc[0] if not parent.empty else suburb_word(sa2_name)
    area = {"Christchurch Central": "City Centre"}.get(area, area) if city.CITY == "christchurch" else area
    p = {"search_string": area, "price_max": int(max_rent)}
    if beds != "ALL":
        p["bedrooms_min"] = beds.rstrip("+")
        if not beds.endswith("+"):
            p["bedrooms_max"] = beds
    if dwelling != "ALL":
        # Trade Me ignores property_type=flat (checked live 20 Dec 2026: same count as no type); MBIE "Flat" = units and townhouses
        p["property_type"] = {"Flat": "unit,townhouse"}.get(dwelling, dwelling.lower())
    return f"https://www.trademe.co.nz/a/property/residential/rent/{city.CFG['trade_me']}/search?" + urlencode(p)


def view_find():
    st.markdown("## Find a rental under my budget")
    mosque_toggle("find")
    c = st.columns(3)
    max_rent = c[0].number_input("My budget ($ a week)", 200, 2000, TYPICAL_3BED, 10, help="Starts at the typical 3-bed house rent here (figures that pass the sample checks).")
    dwelling = c[1].selectbox("Home type", ["House", "Apartment", "Flat", "ALL"], format_func=lambda x: "Any type" if x == "ALL" else x)
    beds = c[2].selectbox("Bedrooms", BEDS, index=2, format_func=lambda x: BED_LABEL.get(x, x))
    # Area filter kept apart from home type; key per home type so its default (search.py: off only for houses) resets on change
    include_apt = st.checkbox("Include apartment & inner-city areas", value=default_inner_city(dwelling), key=f"find_apt_{dwelling}")
    res = family_screen(max_rent, dwelling, beds, include_apt)
    s, ok, shaky = res["areas"], res["matches"], res["fallbacks"]
    if not include_apt:
        hidden = family_screen(max_rent, dwelling, beds, True)["matches"]
        hidden = hidden[~hidden["sa2_code"].isin(ok["sa2_code"])]
        if len(hidden):
            st.warning(f"Area filter on: {len(hidden)} more area{'s' if len(hidden) > 1 else ''} fit this search but "
                       f"{'are' if len(hidden) > 1 else 'is'} hidden because {'they are' if len(hidden) > 1 else 'it is'} apartment or inner-city: "
                       + ", ".join(f"{n} (\\{money(r)})" for n, r in zip(hidden["sa2_name"], hidden["rent"]))
                       + ". Tick 'Include apartment & inner-city areas' to list them.")
    if beds == "1":  # same Tenancy Services note as the Family screen and the chat
        caveat(D["by_type"].loc[D["by_type"]["beds"] == "1", "data_note"].dropna().iloc[0])
    home = f"{'' if beds == 'ALL' else beds + '-bedroom '}{'home' if dwelling == 'ALL' else dwelling.lower()}"
    if ok.empty:
        cheapest = res["cheapest_ok"]
        # "\$": two plain $ signs in one message would render as a maths formula
        st.info(f"No area has a typical rent that passes the sample checks at \\{money(max_rent)} a week or less for a {home}."
                + (f" The cheapest figure that passes them is \\{money(cheapest)} a week." if pd.notna(cheapest) else "")
                + " Try a higher budget or fewer bedrooms.")
    else:
        st.markdown(f"#### {len(ok)} area{'' if len(ok) == 1 else 's'} where a typical {home} rents for \\{money(max_rent)} a week or less")
        dataframe(pd.DataFrame({
            "Area": ok["sa2_name"], "Typical rent": ok["rent"], "Source-area bonds (12 months)": ok["lodged_bonds_4q"],
            **({"Est. bonds apportioned (estimate)": ok["bonds_apportioned"].round(1)} if SUB else {}),
            "Quarters with data (of 4)": ok["quarters"], "Crime": ok["crime_rating"],
            "Primary school inside": np.where(ok["year1_schools_in_area"] > 0, "Yes", "No"),
            **({"Mosque inside area": ok["mosque_inside"], "Nearest mapped mosque": ok["nearest_mosque"],
                "Mosque (km)": ok["km_to_nearest_mosque"]} if MOSQUES else {}), "Live listings": ok["sa2_name"].map(lambda n: listings_url(n, dwelling, beds, max_rent))}),
            hide_index=True, use_container_width=True, column_config={
            "Typical rent": st.column_config.NumberColumn(format="$%.0f"), "Mosque (km)": st.column_config.NumberColumn(format="%.1f"),
            "Live listings": st.column_config.LinkColumn(display_text="Search Trade Me")})
    caveat(f"Budget matches use the rent for this exact home ({home}), median of new tenancies, average of {RENT_PERIOD}. Listed only if it passes "
           "the project's sample checks: 30+ new rentals in 12 months, at least 3 published quarters and a steady price between quarters. Passing them does not make the "
           "figure precise or mean a home is available at that price: typical rent is not a listing."
           + (" The 30-bond rule is applied to the MBIE source area's bonds; the apportioned count is an estimate, shown but not tested." if SUB else ""))
    if len(shaky):
        st.markdown(f"#### Areas to investigate using broader rent data ({len(shaky)})")
        st.caption(f"Not budget matches. These areas have too few {home} rentals, too few published quarters, or a price that jumps between quarters, so no {home} "
                   "rent passes the sample checks. The rent shown is broader: the 'Rent covers' column says which homes it includes. "
                   f"A rent across all sizes cannot show that a {home} fits your budget; check live listings.")
        dataframe(pd.DataFrame({
            "Area": shaky["sa2_name"], "Broader rent": shaky["rent"], "Rent covers": shaky["basis"],
            "Source-area bonds (12 months)": shaky["lodged_bonds_4q"],
            "Live listings": shaky["sa2_name"].map(lambda n: listings_url(n, dwelling, beds, max_rent))}),
            hide_index=True, use_container_width=True, column_config={
                "Broader rent": st.column_config.NumberColumn(format="$%.0f"),
                "Live listings": st.column_config.LinkColumn(display_text="Search Trade Me")})
    sh = res["shared"]
    if len(sh):
        st.markdown(f"#### Wider-area estimates under budget ({len(sh)})")
        st.caption("Not budget matches. These places have no SA2 of their own, so the rent is the whole neighbouring SA2's, which also covers "
                   "other places (Covers column).")
        dataframe(pd.DataFrame({
            "Area": sh["sa2_name"], "Covers (SA2)": sh["coverage_source_name"], "Typical rent (wider area)": sh["rent"],
            "Sample check": sh["check_note"],
            "Live listings": sh["sa2_name"].map(lambda n: listings_url(n, dwelling, beds, max_rent))}),
            hide_index=True, use_container_width=True, column_config={
                "Typical rent (wider area)": st.column_config.NumberColumn(format="$%.0f"),
                "Live listings": st.column_config.LinkColumn(display_text="Search Trade Me")})
    methods_link("find")
    caveat("'Search Trade Me' is a keyword search for the suburb name, so it can include nearby listings that mention it. "
           "Typical rent = new-tenancy bonds, average of published quarters in the last 12 months. "
           f"{(n_none := (s['check'] == 'no estimate').sum())} area{'' if n_none == 1 else 's'} {'has' if n_none == 1 else 'have'} no published rent for this home, so they are not shown. Busy centres with very high "
           "crime are left out" + ("" if include_apt else ", and so are apartment and inner-city areas (area filter)") + ".")
    if MOSQUES:
        caveat(MOSQUE_SOURCE)


def gemini_key():
    # .streamlit/secrets.toml locally (gitignored); app Settings > Secrets on Streamlit Cloud.
    # load_if_toml_exists() first: reading st.secrets with no file shows a red error box on the page.
    return st.secrets.get("GEMINI_API_KEY") if st.secrets.load_if_toml_exists() else None


@st.cache_resource
def gemini_client(key):
    return chat.make_client(key)  # explicit request timeout (chat.TIMEOUT_MS)


@st.cache_resource
def daily_use():
    # shortcut: per app process (Streamlit Cloud runs one), resets on restart; move to a shared store if the app is scaled out
    return {}


def manual_links(key):
    c = st.columns(2)
    for col, v in zip(c, ["Find a rental under my budget", "Family screen"]):
        col.button(f"Open {v}", key=f"go_{key}_{v}", on_click=lambda v=v: st.session_state.update(view=v))


def show_reply(m, i):
    if m.get("level"):
        st.caption("Figures for " + ("LINZ suburbs" if m["level"] == "suburb" else "Stats NZ SA2 areas"))
    st.markdown(m["text"].replace("$", "\\$"))  # plain $ pairs would render as maths
    for title, df in m.get("tables", []):
        st.markdown(f"**{esc(title)}**")
        dataframe(df, hide_index=True, use_container_width=True, column_config={
            c: st.column_config.NumberColumn(format="$%.0f") for c in df.columns if "$/wk" in c and "?" not in c})
    for n in m.get("notes", []):
        caveat(n)
    if m.get("manual"):
        manual_links(i)


def view_ask():
    st.markdown(f"## Ask {CN}")
    caveat(f"Ask about rents, recorded crime, schools and parks in {CN} areas. An AI model (Google Gemini, free tier) reads your "
           "question and turns it into filters; every figure comes from this project's data through the same searches as the manual "
           f"pages. 'Why' questions (\"why is {city.CFG['ask']['why']} crime high?\") get a written answer from the area's figures, with possible reasons "
           "from general knowledge clearly labelled; they use 2 of your 30 AI requests. Mosque information is only in the manual "
           "searches (switch on Show nearby mosques in Find a rental, Family screen or Explore suburb > Amenities). Not financial advice.")
    msgs = st.session_state.setdefault("ask_msgs", [])
    if msgs and st.session_state.get("ask_level") not in (None, LEVEL):  # geography switched: earlier names may not exist at this level
        st.session_state.get("ask_prefs", {}).pop("areas", None)
        msgs.append(dict(role="assistant", level=LEVEL, text=f"Switched to {'LINZ suburbs' if SUB else 'Stats NZ SA2 areas'}: answers from here "
                         "on are for this geography, and earlier area names are cleared."))
    st.session_state["ask_level"] = LEVEL
    for i, m in enumerate(msgs):
        with st.chat_message(m["role"]):
            if m["role"] == "assistant":
                show_reply(m, i)
            else:
                st.markdown(esc(m["text"]).replace("$", "\\$"))
    ex = city.CFG["ask"]
    q = st.chat_input(f"e.g. 3-bed houses under ${ex['rent']} a week, or compare {ex['compare']}")
    if not q:
        clear_chat_button(msgs)
        return
    q = q[:500]
    with st.chat_message("user"):
        st.markdown(esc(q).replace("$", "\\$"))
    key = gemini_key()
    from google.genai import errors
    from pydantic import ValidationError
    today = daily_use()
    day = time.strftime("%Y-%m-%d")
    limit = chat.over_limit(st.session_state.get("ask_used", 0), today.get(day, 0))
    if not key:
        r = dict(text=f"Ask {CN} isn't set up on this copy of the dashboard (no AI key). The manual filters work without it:", manual=True)
    elif limit:
        r = dict(text=limit, manual=True)
    else:
        try:
            def counted(fn):  # every Gemini request counts toward the caps, retries included
                def call(*a):
                    st.session_state["ask_used"] = st.session_state.get("ask_used", 0) + 1
                    today[day] = today.get(day, 0) + 1
                    return fn(*a)
                return call

            def extract(*a):  # 5xx and network errors: bounded retries with back-off (a 429 limit is not retried)
                return chat.with_retries(counted(chat.gemini_extract), gemini_client(key), *a)

            def explain(*a):  # 'why' questions: a second request, written from the fact sheet
                return chat.with_retries(counted(chat.gemini_explain), gemini_client(key), *a)
            history = [(m["role"], m["text"][:300]) for m in msgs]
            with st.spinner("Reading your question…"):
                r = chat.respond(D, q, st.session_state.get("ask_prefs", {}), history, extract, explain)
            st.session_state["ask_prefs"] = r["prefs"]
        except errors.APIError as e:
            r = dict(text=(f"Ask {CN} has reached the free AI usage limit for now. Try again in a minute; the daily limit resets at "
                           "midnight Pacific time. Meanwhile the manual filters give the same results:") if e.code == 429 else
                     f"Ask {CN} couldn't reach the AI service just now. Please try again in a moment, or use the manual filters, "
                     "which give the same results:", manual=True)
        except chat.net_errors():  # timeout or dropped connection after the retries (httpx2 or httpx backend)
            r = dict(text=f"Ask {CN} timed out reaching the AI service. Please try again in a moment, or use the manual filters, "
                          "which give the same results:", manual=True)
        except ValidationError:  # the model's reply didn't fit the filter schema
            r = dict(text="I couldn't turn that into a search. Please rephrase it, or use the manual filters:", manual=True)
        except Exception as e:  # anything else (SDK change, bad reply): never crash the page, keep the manual route
            r = dict(text=f"Something went wrong answering that ({type(e).__name__}). Please try again, or use the manual filters, "
                          "which give the same results:", manual=True)
    msgs += [dict(role="user", text=q), dict(role="assistant", level=LEVEL, **r)]
    with st.chat_message("assistant"):
        show_reply(msgs[-1], len(msgs))
    clear_chat_button(msgs)


def clear_chat_button(msgs):
    """Below the last answer: empties the chat and its remembered filters; the AI request count stays (usage caps)."""
    if msgs:
        st.button("Clear chat and filters", key="ask_clear", on_click=lambda: [st.session_state.pop(k, None) for k in ("ask_msgs", "ask_prefs")])


with PAGE:
    {HOME: view_home, f"Ask {CN}": view_ask, "Suburb in plain English": view_simple, f"Rent in {CN}": view_rent, "Find a rental under my budget": view_find,
     "Overview": view_overview, f"{CN}'s Story": view_story, "Explore suburb": view_explore, "Compare suburbs": view_compare, "Yield & rent screen": view_opportunity,
     "Family screen": view_family, "Map lab": view_map, "Data & Methods": view_data, "Glossary": view_glossary}[view]()
LOADING.empty()  # the switch note stays above the page until it has drawn

st.divider()
st.markdown('<div style="padding:.35rem 0 1.25rem;font-size:.95rem;color:#5b6470">Created by <strong>Abdul Mussavir</strong> | '
            '<a href="https://github.com/mussaussie/auckland-property-analysis" target="_blank" '
            'style="color:#176b5b;text-decoration:none;font-weight:600">Project repo on GitHub</a></div>', unsafe_allow_html=True)
