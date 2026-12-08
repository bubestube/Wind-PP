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
    """Vectorized resampling with circular mean for wind direction."""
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

    # Reconstruct circular degrees from interpolated unit vector
    deg = (np.rad2deg(np.arctan2(df_interp["_sin"], df_interp["_cos"])) + 360.0) % 360.0
    df_interp["direzione_deg"] = deg
    df_interp = df_interp.drop(columns=["_sin", "_cos"]).reset_index()
    df_interp["direzione_cardinal"] = deg_to_cardinal_vec(df_interp["direzione_deg"])
    return df_interp

# Continuous Beaufort Color Scale for Horizontal Area Fill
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

st.markdown("""
    <style>
    .stApp {
        background-color: #f8fafc;
        color: #1e293b;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }
    .wg-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 12px 16px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
        text-align: center;
    }
    .wg-card-title {
        font-size: 0.8rem;
        font-weight: 600;
        text-transform: uppercase;
        color: #64748b;
        margin-bottom: 4px;
    }
    .wg-card-val {
        font-size: 1.6rem;
        font-weight: 700;
        font-family: monospace;
    }

    div.stButton > button {
        background-color: #ffffff !important;
        color: #0f172a !important;
        border: 1px solid #cbd5e1 !important;
        border-radius: 6px !important;
        font-weight: 600 !important;
    }
    div.stButton > button:hover {
        background-color: #f8fafc !important;
        border-color: #94a3b8 !important;
        color: #0284c7 !important;
    }
    div.stButton > button p, div.stButton > button span {
        color: inherit !important;
    }

    div[data-testid="stSelectbox"] label p {
        color: #475569 !important;
        font-weight: 600 !important;
    }
    div[data-testid="stSelectbox"] div[role="combobox"] {
        background-color: #f1f5f9 !important;
        color: #0f172a !important;
        border-color: #cbd5e1 !important;
        border-radius: 6
