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
    layout="wide"
)

CSV_FILE = "porto_pollo_wind_history.csv"
BFT_EXP = 1.85  # Stretches the upper scale to separate sustained speed vs gusts

# --- Vectorized Calculations ---
def knots_to_bft(knots):
    s = pd.to_numeric(knots, errors="coerce")
    if isinstance(s, pd.Series):
        return np.power(s.clip(lower=0) / 1.625, 2.0 / 3.0)
    return np.nan if pd.isna(s) else np.power(max(0.0, float(s)) / 1.625, 2.0 / 3.0)

def bft_to_stretched(bft_val):
    s = pd.to_numeric(bft_val, errors="coerce")
    if isinstance(s, pd.Series):
        return np.power(s.clip(lower=0), BFT_EXP)
    return np.nan if pd.isna(s) else math.pow(max(0.0, float(s)), BFT_EXP)

CARDINAL_DIRS = np.array([
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"
])

def deg_to_cardinal_vec(deg_series):
    vals = deg_series.to_numpy(dtype=float)
    valid = ~np.isnan(vals)
    out = np.full(len(vals), "", dtype=object)
    idx = (np.rint(vals[valid] / 22.5).astype(int)) % 16
    out[valid] = CARDINAL_DIRS[idx]
    return out

def resample_wind_circular(df_slice, rule):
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
    df_interp = df_agg.interpolate(method="time", limit=3).dropna(subset=["velocita_knots"])

    deg = (np.rad2deg(np.arctan2(df_interp["_sin"], df_interp["_cos"])) + 360.0) % 360.0
    df_interp["direzione_deg"] = deg
    df_interp = df_interp.drop(columns=["_sin", "_cos"]).reset_index()
    df_interp["direzione_cardinal"] = deg_to_cardinal_vec(df_interp["direzione_deg"])
    return df_interp

WIND_COLORSCALE_SMOOTH = [
    [0.00, "#ffffff"],  # 0 Bft
    [0.12, "#e0f2fe"],  # 1 Bft
    [0.25, "#7dd3fc"],  # 2-3 Bft
    [0.40, "#38bdf8"],  # 4 Bft
    [0.55, "#4ade80"],  # 5 Bft
    [0.70, "#facc15"],  # 6 Bft
    [0.85, "#c084fc"],  # 7 Bft
    [1.00, "#f87171"]   # 8+ Bft
]

Y_LEVELS_NORM = np.linspace(0, 1, 160)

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
    return "#f87171", "#ffffff"

CUSTOM_CSS = (
    "<style>"
    ".stApp { background-color: #f8fafc; color: #1e293b; font-family: -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica, Arial, sans-serif; }"
    ".wg-card { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.05); text-align: center; }"
    ".wg-card-title { font-size: 0.8rem; font-weight: 600; text-transform: uppercase; color: #64748b; margin-bottom: 4px; }"
    ".wg-card-val { font-size: 1.6rem; font-weight: 700; font-family: monospace; }"
    "div.stButton > button { background-color: #ffffff !important; color: #0f172a !important; border: 1px solid #cbd5e1 !important; border-radius: 6px !important; font-weight: 600 !important; }"
    "div.stButton > button:hover { background-color: #f8fafc !important; border-color: #94a3b8 !important; color: #0284c7 !important; }"
    "div.stButton > button p, div.stButton > button span { color: inherit !important; }"
    "div[data-testid=\"stSelectbox\"] label p { color: #475569 !important; font-weight: 600 !important; }"
    "div[data-testid=\"stSelectbox\"] div[role=\"combobox\"] { background-color: #f1f5f9 !important; color: #0f172a !important; border-color: #cbd5e1 !important; border-radius: 6px !important; }"
    ".slider-month-pill { display: inline-flex; align-items: center; gap: 6px; background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 20px; padding: 4px 14px; font-size: 0.90rem; font-weight: 600; color: #0f172a; margin-bottom: 4px; box-shadow: 0 1px 2px rgba(0,0,0,0.04); }"
    "</style>"
)
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

st.title("🪁 Porto Pollo (Sardinia) - Live Wind Station")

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
def build_wind_figure(df_slice, v_start, v_end, span_h):
    has_temp = "temperatura_c" in df_slice.columns and df_slice["temperatura_c"].notnull().any()
    df_plot = df_slice.sort_values("timestamp").reset_index(drop=True)

    max_obs_y = df_plot["raffica_plot_y"].dropna().max()
    top_y_limit = max(bft_to_stretched(7.5), (max_obs_y * 1.18) if pd.notnull(max_obs_y) else 0)

    # --- Sparse Label and Arrow Selection ---
    n_pts = len(df_plot)
    speed_labels = np.full(n_pts, "", dtype=object)
    gust_labels = np.full(n_pts, "", dtype=object)
    speed_arrow_indices = []

    v_arr = df_plot["velocita_knots"].to_numpy()
    r_arr = df_plot["raffica_knots"].to_numpy()
    valid_indices = np.flatnonzero(~np.isnan(v_arr))

    if len(valid_indices) > 0:
        f_idx = valid_indices[0]
        speed_labels[f_idx] = f"{v_arr[f_idx]:.1f}"
        speed_arrow_indices.append(f_idx)

        last_s_val, last_s_idx = v_arr[f_idx], f_idx
        last_g_val = r_arr[f_idx] if not np.isnan(r_arr[f_idx]) else -999.0
        last_g_idx = f_idx

        if span_h >= 720:
            min_step, max_step, delta_thr = 10, 30, 4.0
        elif span_h >= 168:
            min_step, max_step, delta_thr = 6, 20, 2.5
        elif span_h >= 72:
            min_step, max_step, delta_thr = 4, 14, 2.0
        else:
            min_step, max_step, delta_thr = 2, 8, 1.0

        for idx in valid_indices[1:]:
            curr_v, curr_g = v_arr[idx], r_arr[idx]
            if (abs(curr_v - last_s_val) >= delta_thr and (idx - last_s_idx) >= min_step) or (idx - last_s_idx) >= max_step:
                speed_labels[idx] = f"{curr_v:.1f}"
                speed_arrow_indices.append(idx)
                last_s_val, last_s_idx = curr_v, idx

            if not np.isnan(curr_g):
                if (abs(curr_g - last_g_val) >= delta_thr and (idx - last_g_idx) >= min_step) or (idx - last_g_idx) >= max_
