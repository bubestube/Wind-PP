import datetime
import math
import os
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

st.set_page_config(
    page_title="Porto Pollo - Windguru Live Station",
    page_icon="🪁",
    layout="wide",
)

CSV_FILE = "porto_pollo_wind_history.csv"
BFT_EXP = 1.85  # Stretched Beaufort scale exponent for better speed/gust separation


# --- Vectorized Calculations ---
def knots_to_bft(knots):
    if isinstance(knots, pd.Series):
        s = pd.to_numeric(knots, errors="coerce").clip(lower=0)
        return np.power(s / 1.625, 2.0 / 3.0)
    if pd.isna(knots):
        return np.nan
    return np.power(max(0.0, float(knots)) / 1.625, 2.0 / 3.0)


def bft_to_stretched(bft_val):
    if isinstance(bft_val, pd.Series):
        s = pd.to_numeric(bft_val, errors="coerce").clip(lower=0)
        return np.power(s, BFT_EXP)
    if pd.isna(bft_val):
        return np.nan
    return math.pow(max(0.0, float(bft_val)), BFT_EXP)


def deg_to_cardinal(deg):
    if pd.isna(deg):
        return ""
    dirs = [
        "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
        "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
    ]
    ix = int(round(deg / (360.0 / len(dirs)))) % len(dirs)
    return dirs[ix]


def deg_to_major_dir(deg_series):
    dirs_8 = np.array(["N", "NE", "E", "SE", "S", "SW", "W", "NW"])
    vals = pd.to_numeric(deg_series, errors="coerce").to_numpy(dtype=float)
    valid = ~np.isnan(vals)
    out = np.full(len(vals), None, dtype=object)
    idx = (np.rint(vals[valid] / 45.0).astype(int)) % 8
    out[valid] = dirs_8[idx]
    return out


def resample_equal_density(df_slice, rule):
    """Resample with circular mean on direction so every window matches 6h visual density."""
    df_tmp = df_slice.set_index("timestamp").copy()
    rad = np.deg2rad(df_tmp["direzione_deg"])
    df_tmp["_sin"] = np.sin(rad)
    df_tmp["_cos"] = np.cos(rad)

    agg_dict = {
        "velocita_knots": "mean",
        "raffica_knots": "max",
        "_sin": "mean",
        "_cos": "mean",
    }
    if "temperatura_c" in df_tmp.columns:
        agg_dict["temperatura_c"] = "mean"

    df_agg = df_tmp.resample(rule).agg(agg_dict)
    df_res = df_agg.interpolate(method="time", limit=3).dropna(subset=["velocita_knots"])
    df_res["direzione_deg"] = (np.rad2deg(np.arctan2(df_res["_sin"], df_res["_cos"])) + 360.0) % 360.0
    df_res = df_res.drop(columns=["_sin", "_cos"]).reset_index()
    df_res["direzione_cardinal"] = df_res["direzione_deg"].apply(deg_to_cardinal)
    return df_res


# Continuous Beaufort Color Scale for Horizontal Area Fill
WIND_COLORSCALE_SMOOTH = [
    [0.00, "#ffffff"],  # 0 Bft
    [0.12, "#e0f2fe"],  # 1 Bft
    [0.25, "#7dd3fc"],  # 2-3 Bft
    [0.40, "#38bdf8"],  # 4 Bft
    [0.55, "#4ade80"],  # 5 Bft
    [0.70, "#facc15"],  # 6 Bft
    [0.85, "#c084fc"],  # 7 Bft
    [1.00, "#f87171"],  # 8+ Bft
]


def get_wg_badge(val):
    if pd.isna(val):
        return "#94a3b8", "#ffffff"
    if val < 7:
        return "#f1f5f9", "#0f172a"
    elif val < 14:
        return "#38bdf8", "#0f172a"
    elif val < 20:
        return "#4ade80", "#0f172a"
    elif val < 27:
        return "#facc15", "#0f172a"
    elif val < 35:
        return "#c084fc", "#ffffff"
    else:
        return "#f87171", "#ffffff"


st.markdown(
    """
    <style>
    /* Fixed top padding to prevent title clipping */
    .block-container {
        padding-top: 2.2rem !important;
        padding-bottom: 1.2rem !important;
        padding-left: 0.4rem !important;
        padding-right: 0.4rem !important;
    }
    .stApp {
        background-color: #f8fafc;
        color: #1e293b;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }

    /* Responsive compact cards */
    .wg-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 6px 8px;
        box-shadow: 0 1px 2px rgba(0,0,0,0.04);
        text-align: center;
        margin-bottom: 6px;
    }
    .wg-card-title {
        font-size: 0.68rem;
        font-weight: 600;
        text-transform: uppercase;
        color: #64748b;
        margin-bottom: 2px;
    }
    .wg-card-val {
        font-size: 1.2rem;
        font-weight: 700;
        font-family: monospace;
    }

    div.stButton > button {
        background-color: #ffffff !important;
        color: #0f172a !important;
        border: 1px solid #cbd5e1 !important;
        border-radius: 6px !important;
        font-weight: 600 !important;
        padding: 4px 6px !important;
        font-size: 0.78rem !important;
        width: 100% !important;
        white-space: nowrap !important;
    }
    div.stButton > button:hover {
        background-color: #f8fafc !important;
        border-color: #94a3b8 !important;
        color: #0284c7 !important;
    }

    div[data-testid="stSelectbox"] label p {
        color: #475569 !important;
        font-weight: 600 !important;
        font-size: 0.75rem !important;
    }
    div[data-testid="stSelectbox"] div[role="combobox"] {
        background-color: #f1f5f9 !important;
        color: #0f172a !important;
        border-color: #cbd5e1 !important;
        border-radius: 6px !important;
        min-height: 32px !important;
        font-size: 0.82rem !important;
    }

    .slider-month-pill {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        background-color: #ffffff;
        border: 1px solid #cbd5e1;
        border-radius: 16px;
        padding: 3px 10px;
        font-size: 0.80rem;
        font-weight: 600;
        color: #0f172a;
        margin-top: 4px;
        margin-bottom: 2px;
        box-shadow: 0 1px 2px rgba(0,0,0,0.03);
    }

    /* Force horizontal alignment of buttons on mobile screens */
    div[data-testid="stHorizontalBlock"]:has(.mobile-nav-btn) {
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        gap: 4px !important;
        margin-bottom: 4px !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.mobile-nav-btn) > div {
        flex: 1 1 0px !important;
        min-width: 0 !important;
    }
    div[data-testid="stHorizontalBlock"]:has(.mobile-nav-btn) div[data-testid="stButton"] {
        width: 100% !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🪁 Porto Pollo Live")


@st.cache_data(ttl=60, show_spinner=False)
def load_all_records(csv_path):
    if not os.path.exists(csv_path):
        return None
    try:
        df = pd.read_csv(csv_path, on_bad_lines="skip")
        if df.empty or "timestamp" not in df.columns:
            return None
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df = df.drop_duplicates(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
        df = df[df["timestamp"] >= "2026-08-27 13:11:00"].reset_index(drop=True)
        return df if not df.empty else None
    except Exception:
        return None


@st.cache_data(ttl=60, show_spinner=False)
def compute_period_stats(df):
    major_dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    df_s = df.copy()
    df_s["year"] = df_s["timestamp"].dt.year
    df_s["year_month"] = df_s["timestamp"].dt.to_period("M").astype(str)
    df_s["date"] = df_s["timestamp"].dt.date

    rad = np.deg2rad(df_s["direzione_deg"])
    df_s["_sin"] = np.sin(rad)
    df_s["_cos"] = np.cos(rad)

    daily_dir = (
        df_s.groupby(["year", "year_month", "date"], as_index=False)
        .agg(_sin=("_sin", "mean"), _cos=("_cos", "mean"))
    )
    daily_deg = (np.rad2deg(np.arctan2(daily_dir["_sin"], daily_dir["_cos"])) + 360.0) % 360.0
    daily_dir["major_dir"] = deg_to_major_dir(daily_deg)

    def summarize_group(group_col):
        agg_dict = {
            "Peak Mean (kts)": ("velocita_knots", "max"),
            "Peak Gust (kts)": ("raffica_knots", "max"),
            "Days": ("date", "nunique"),
        }
        if "temperatura_c" in df_s.columns and df_s["temperatura_c"].notnull().any():
            agg_dict["Max Temp (C)"] = ("temperatura_c", "max")
            agg_dict["Min Temp (C)"] = ("temperatura_c", "min")

        summary = df_s.groupby(group_col).agg(**agg_dict)

        dir_counts = (
            daily_dir.dropna(subset=["major_dir"])
            .groupby([group_col, "major_dir"])["date"]
            .nunique()
            .unstack(fill_value=0)
        )
        for d in major_dirs:
            if d not in dir_counts.columns:
                dir_counts[d] = 0
        dir_counts = dir_counts[major_dirs]

        out = summary.join(dir_counts, how="left").fillna(0)
        for d in major_dirs:
            out[d] = out[d].astype(int)
        return out.sort_index(ascending=False)

    return summarize_group("year_month"), summarize_group("year")


df_all = load_all_records(CSV_FILE)

if df_all is not None and not df_all.empty:
    latest = df_all.iloc[-1]
    latest_bft = knots_to_bft(latest["velocita_knots"])
    t_global_max = df_all["timestamp"].max()
    t_global_min = df_all["timestamp"].min()

    # Detect native sampling interval (in minutes) so all views match 6h point density
    diffs_min = df_all["timestamp"].diff().dropna().dt.total_seconds() / 60.0
    base_step_min = max(1, int(round(diffs_min.median()))) if not diffs_min.empty else 5

    speed_bg, speed_fg = get_wg_badge(latest["velocita_knots"])
    gust_bg, gust_fg = get_wg_badge(latest["raffica_knots"])
    temp_val = latest.get("temperatura_c")

    # Mobile-friendly 3 + 2 KPI Grid
    kpi_row1 = st.columns(3)
    with kpi_row1[0]:
        st.markdown(
            f"""<div class="wg-card">
            <div class="wg-card-title">💨 Wind</div>
            <div class="wg-card-val" style="color:{speed_fg}; background:{speed_bg}; border
