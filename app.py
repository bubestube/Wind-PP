import datetime
import math
import os
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

st.set_page_config(
    page_title="Porto Pollo – Windguru Live Station",
    page_icon="🪁",
    layout="wide"
)

CSV_FILE = "porto_pollo_wind_history.csv"
BFT_EXP = 1.85  # Stretches the upper scale to separate sustained speed vs. gusts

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
        font-size: 1.6rem;import datetime
import math
import os
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

st.set_page_config(
    page_title="Porto Pollo – Windguru Live Station",
    page_icon="🪁",
    layout="wide"
)

CSV_FILE = "porto_pollo_wind_history.csv"
BFT_EXP = 1.85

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

WIND_COLORSCALE_SMOOTH = [
    [0.00, "#ffffff"],
    [0.12, "#e0f2fe"],
    [0.25, "#7dd3fc"],
    [0.40, "#38bdf8"],
    [0.55, "#4ade80"],
    [0.70, "#facc15"],
    [0.85, "#c084fc"],
    [1.00, "#f87171"]
]

# Precompute static 1D->2D gradient array once at module load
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
    """Cached Plotly figure construction so UI widget reruns don't rebuild unchanged charts."""
    has_temp = "temperatura_c" in df_slice.columns and df_slice["temperatura_c"].notnull().any()
    df_plot = df_slice.sort_values("timestamp").reset_index(drop=True)

    max_obs_y = df_plot["raffica_plot_y"].dropna().max()
    top_y_limit = max(bft_to_stretched(7.5), (max_obs_y * 1.18) if pd.notnull(max_obs_y) else 0)

    # --- Sparse Label & Arrow Selection ---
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
                if (abs(curr_g - last_g_val) >= delta_thr and (idx - last_g_idx) >= min_step) or (idx - last_g_idx) >= max_step:
                    gust_labels[idx] = f"{curr_g:.1f}"
                    last_g_val, last_g_idx = curr_g, idx

    subplot_titles = ("", "<b>Wind direction</b>", "<b>Temperature (°C)</b>") if has_temp else ("", "<b>Wind direction</b>")
    fig = make_subplots(
        rows=3 if has_temp else 2,
        cols=1,
        shared_xaxes=False,
        vertical_spacing=0.075,
        subplot_titles=subplot_titles,
        row_heights=[0.58, 0.24, 0.18] if has_temp else [0.68, 0.32]
    )

    # 1. Continuous 2D Gradient Surface
    y_levels = Y_LEVELS_NORM * top_y_limit
    bft_levels = np.power(y_levels, 1.0 / BFT_EXP)
    fig.add_trace(go.Heatmap(
        x=[v_start, v_end],
        y=y_levels,
        z=np.column_stack((bft_levels, bft_levels)),
        colorscale=WIND_COLORSCALE_SMOOTH,
        zmin=0,
        zmax=8,
        zsmooth="best",
        showscale=False,
        hoverinfo="skip"
    ), row=1, col=1)

    # 2. Inverted White Mask Above Gust Line
    x_mask = [v_start] + df_plot["timestamp"].tolist() + [v_end, v_end, v_start]
    y_mask = [df_plot["raffica_plot_y"].iloc[0]] + df_plot["raffica_plot_y"].tolist() + [
        df_plot["raffica_plot_y"].iloc[-1], top_y_limit * 1.05, top_y_limit * 1.05
    ]
    fig.add_trace(go.Scatter(
        x=x_mask,
        y=y_mask,
        fill="toself",
        fillcolor="#ffffff",
        line=dict(color="rgba(255,255,255,0)", width=0),
        hoverinfo="skip",
        showlegend=False
    ), row=1, col=1)

    # 3. Night Shading & Midnight Dividers via Layout Shapes (Zero extra Scatter traces!)
    day_cursor = v_start.floor("D")
    midnight_annotations = []
    while day_cursor <= v_end + pd.Timedelta(days=1):
        night_start = day_cursor + pd.Timedelta(hours=19)
        night_end = day_cursor + pd.Timedelta(days=1, hours=6)
        if night_start < v_end and night_end > v_start:
            fig.add_vrect(
                x0=max(night_start, v_start),
                x1=min(night_end, v_end),
                fillcolor="rgba(148, 163, 184, 0.22)",
                line_width=0,
                layer="above"
            )
        if v_start <= day_cursor <= v_end:
            fig.add_vline(
                x=day_cursor,
                line_width=1.2,
                line_dash="dash",
                line_color="#64748b",
                opacity=0.6
            )
            midnight_annotations.append(dict(
                x=day_cursor + pd.Timedelta(hours=1),
                y=top_y_limit * 0.96,
                xref="x1",
                yref="y1",
                text=f"<b>{day_cursor.strftime('%a %d %b')}</b>",
                showarrow=False,
                font=dict(size=10, color="#334155"),
                bgcolor="rgba(255, 255, 255, 0.85)",
                bordercolor="#cbd5e1",
                borderwidth=1,
                borderpad=2,
                xanchor="left"
            ))
        day_cursor += pd.Timedelta(days=1)

    # 4. Gust & Sustained Speed Traces
    m_size = 3.0 if span_h >= 720 else (3.5 if span_h >= 72 else 4.0)
    fig.add_trace(go.Scatter(
        x=df_plot["timestamp"],
        y=df_plot["raffica_plot_y"],
        text=gust_labels,
        textposition="top center",
        textfont=dict(family="Arial, sans-serif", size=9.5 if span_h >= 720 else 10.0, color="#b91c1c"),
        customdata=np.column_stack((df_plot["raffica_bft"], df_plot["raffica_knots"])),
        mode="lines+markers+text",
        name="Gust (Raffica)",
        connectgaps=True,
        line=dict(color="#0f172a", width=1.4 if span_h >= 720 else 1.6, dash="dot"),
        marker=dict(symbol="circle", size=m_size, color="#0f172a"),
        hovertemplate="<b>Gust:</b> %{customdata[0]:.1f} Bft (%{customdata[1]:.1f} kts)<extra></extra>"
    ), row=1, col=1)

    fig.add_trace(go.Scatter(
        x=df_plot["timestamp"],
        y=df_plot["velocita_plot_y"],
        text=speed_labels,
        textposition="bottom center",
        textfont=dict(family="Arial, sans-serif", size=9.5 if span_h >= 720 else 10.0, color="#0f172a"),
        customdata=np.column_stack((df_plot["velocita_bft"], df_plot["velocita_knots"], df_plot["direzione_deg"])),
        mode="lines+markers+text",
        name="Wind Speed (Avg)",
        connectgaps=True,
        line=dict(color="#0f172a", width=1.8 if span_h >= 720 else 2.2),
        marker=dict(symbol="circle", size=m_size, color="#0f172a"),
        hovertemplate="<b>Speed:</b> %{customdata[0]:.1f} Bft (%{customdata[1]:.1f} kts)<br><b>Dir:</b> %{customdata[2]:.0f}°<extra></extra>"
    ), row=1, col=1)

    # 5. Single Batched Vector Trace for Subplot 1 Mini-Arrows (Replaces N annotations!)
    if speed_arrow_indices:
        df_mini = df_plot.iloc[speed_arrow_indices].dropna(subset=["direzione_deg", "velocita_plot_y"])
        fig.add_trace(go.Scatter(
            x=df_mini["timestamp"],
            y=df_mini["velocita_plot_y"] - (top_y_limit * 0.055),
            mode="markers",
            marker=dict(
                symbol="arrow",
                size=11,
                angle=(df_mini["direzione_deg"] + 180.0) % 360.0,
                color="#0f172a",
                line=dict(width=0.8, color="#0f172a")
            ),
            hoverinfo="skip",
            showlegend=False
        ), row=1, col=1)

    # 6. Subplot 2: Direction Dots + Single Batched Arrow Trace
    fig.add_trace(go.Scatter(
        x=df_plot["timestamp"],
        y=df_plot["direzione_deg"],
        mode="markers",
        name="Direction",
        marker=dict(symbol="circle", size=2.5 if span_h >= 720 else 3.2, color="#64748b"),
        customdata=np.column_stack((df_plot["direzione_cardinal"], df_plot["velocita_knots"], df_plot["velocita_bft"])),
        hovertemplate="<b>Direction:</b> %{customdata[0]} (%{y:.0f}°)<br><b>Speed:</b> %{customdata[2]:.1f} Bft (%{customdata[1]:.1f} kts)<extra></extra>"
    ), row=2, col=1)

    target_arrows = 14 if span_h >= 720 else (18 if span_h >= 72 else 25)
    steady_step = max(3, n_pts // target_arrows)
    angle_sens = 45.0 if span_h >= 720 else (35.0 if span_h >= 72 else 20.0)
    deg_arr = df_plot["direzione_deg"].to_numpy()

    dir_indices = []
    if n_pts > 0:
        dir_indices.append(0)
        last_i, last_d = 0, deg_arr[0]
        for i in range(1, n_pts):
            cd = deg_arr[i]
            if np.isnan(cd):
                continue
            if np.isnan(last_d) or abs((cd - last_d + 180.0) % 360.0 - 180.0) > angle_sens or (i - last_i) >= steady_step:
                dir_indices.append(i)
                last_i, last_d = i, cd

    if dir_indices:
        df_sub = df_plot.iloc[dir_indices].dropna(subset=["direzione_deg"])
        arrow_colors = np.where(df_sub["velocita_knots"].fillna(0) >= 18.0, "#16a34a", "#dc2626")
        fig.add_trace(go.Scatter(
            x=df_sub["timestamp"],
            y=df_sub["direzione_deg"],
            mode="markers",
            marker=dict(
                symbol="arrow",
                size=16,
                angle=(df_sub["direzione_deg"] + 180.0) % 360.0,
                color=arrow_colors,
                line=dict(width=1.0, color=arrow_colors)
            ),
            hoverinfo="skip",
            showlegend=False
        ), row=2, col=1)

    # 7. Subplot 3: Vectorized Day/Night Temperature Segmentation
    if has_temp:
        t_m_size = 2.5 if span_h >= 720 else (3.5 if span_h >= 72 else 4.0)
        l_width = 1.8 if span_h >= 720 else 2.2
        hours = df_plot["timestamp"].dt.hour.to_numpy()
        is_day = (hours >= 6) & (hours < 19)

        y_temp = df_plot["temperatura_c"].to_numpy(dtype=float)
        # Duplicate boundary points where day/night transitions so segments stay connected
        y_day = np.where(is_day, y_temp, np.nan)
        y_night = np.where(~is_day, y_temp, np.nan)
        transitions = np.flatnonzero(is_day[:-1] != is_day[1:])
        for idx in transitions:
            if is_day[idx]:
                y_day[idx + 1] = y_temp[idx + 1]
            else:
                y_night[idx + 1] = y_temp[idx + 1]

        fig.add_trace(go.Scatter(
            x=df_plot["timestamp"], y=y_day, mode="lines",
            line=dict(color="#eab308", width=l_width), connectgaps=False,
            hoverinfo="skip", showlegend=False
        ), row=3, col=1)

        fig.add_trace(go.Scatter(
            x=df_plot["timestamp"], y=y_night, mode="lines",
            line=dict(color="#1e3a8a", width=l_width), connectgaps=False,
            hoverinfo="skip", showlegend=False
        ), row=3, col=1)

        fig.add_trace(go.Scatter(
            x=df_plot["timestamp"],
            y=df_plot["temperatura_c"],
            mode="markers",
            name="Temperature (°C)",
            marker=dict(size=t_m_size, color=np.where(is_day, "#eab308", "#1e3a8a")),
            hovertemplate="<b>Temp:</b> %{y:.1f} °C<extra></extra>"
        ), row=3, col=1)

        fig.update_yaxes(
            title_text="<b>°C</b>", title_font=dict(color="#0f172a", size=12),
            tickfont=dict(color="#0f172a", size=11), showline=False,
            gridcolor="#cbd5e1", fixedrange=True, row=3, col=1
        )

    # Axis & Layout Configuration
    bft_ticks = list(range(10))
    bft_labels = [
        "0 Bft", "1 Bft", "2 Bft", "3 Bft (Gentle)", "4 Bft (Moderate)",
        "5 Bft (Fresh)", "6 Bft (Strong)", "7 Bft (Near Gale)", "8 Bft (Gale)", "9 Bft (Storm)"
    ]
    fig.update_yaxes(
        title_text="<b>Beaufort Force (Stretched)</b>", title_font=dict(color="#0f172a", size=12),
        range=[0, top_y_limit], tickvals=[bft_to_stretched(b) for b in bft_ticks], ticktext=bft_labels,
        tickfont=dict(color="#0f172a", size=11), showline=False, gridcolor="#cbd5e1",
        zerolinecolor="#cbd5e1", fixedrange=True, row=1, col=1
    )
    fig.update_yaxes(
        title_text="<b>Direction</b>", title_font=dict(color="#0f172a", size=12),
        range=[-35, 395], tickvals=[0, 90, 180, 270, 360],
        ticktext=["N (0°)", "E (90°)", "S (180°)", "W (270°)", "N (360°)"],
        tickfont=dict(color="#0f172a", size=11), showline=False, gridcolor="#cbd5e1",
        fixedrange=True, row=2, col=1
    )

    dtick_map = {720: (24 * 3600000, "%a %d.%m."), 168: (6 * 3600000, "%H:%M<br>%a %d"),
                 72: (3 * 3600000, "%H:%M<br>%a %d"), 24: (2 * 3600000, "%H:%M<br>%a %d")}
    dtick_val, tick_fmt = next((v for k, v in dtick_map.items() if span_h >= k), (3600000, "%H:%M"))

    fig.update_xaxes(
        range=[v_start, v_end], gridcolor="#cbd5e1", showgrid=True,
        dtick=dtick_val, tickformat=tick_fmt, tickfont=dict(color="#0f172a", size=10),
        showline=False, fixedrange=True, side="top", row=1, col=1
    )
    for r in range(2, 4 if has_temp else 3):
        fig.update_xaxes(range=[v_start, v_end], showticklabels=False, fixedrange=True, row=r, col=1)

    midnight_annotations.append(dict(
        xref="paper", yref="paper", x=0.5, y=1.07,
        text="<b>Wind speed and gusts (Stretched Beaufort Scale)</b>",
        showarrow=False, font=dict(size=13, color="#0f172a"),
        xanchor="center", yanchor="bottom"
    ))

    fig.update_layout(
        annotations=midnight_annotations,
        height=820 if has_temp else 640,
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(color="#1e293b", family="Arial, sans-serif"),
        dragmode=False,
        hovermode="x unified",
        showlegend=False,
        margin=dict(l=35, r=20, t=80, b=30)
    )
    return fig
