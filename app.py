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
BFT_EXP = 1.85  # Increased exponent to further stretch the upper scale and separate speed vs. gusts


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
        border-radius: 6px !important;
    }

    .slider-month-pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background-color: #ffffff;
        border: 1px solid #cbd5e1;
        border-radius: 20px;
        padding: 4px 14px;
        font-size: 0.90rem;
        font-weight: 600;
        color: #0f172a;
        margin-bottom: 4px;
        box-shadow: 0 1px 2px rgba(0,0,0,0.04);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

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
            "Peak Mean Wind (kts)": ("velocita_knots", "max"),
            "Peak Gust (kts)": ("raffica_knots", "max"),
            "Recorded Days": ("date", "nunique"),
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
        dir_counts = dir_counts[major_dirs].add_prefix("Days ")

        out = summary.join(dir_counts, how="left").fillna(0)
        for d in major_dirs:
            out[f"Days {d}"] = out[f"Days {d}"].astype(int)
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

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.markdown(
            f"""<div class="wg-card">
            <div class="wg-card-title">💨 Live Wind (Bft / Knots)</div>
            <div class="wg-card-val" style="color: {speed_fg}; background:{speed_bg}; border-radius:4px; padding:2px;">
                {latest_bft:.1f} <span style="font-size:0.9rem;">Bft</span> <span style="font-size:0.85rem; font-weight:normal;">({latest['velocita_knots']:.1f} kts)</span>
            </div>
        </div>""",
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f"""<div class="wg-card">
            <div class="wg-card-title">💨 Live Gust (Knots)</div>
            <div class="wg-card-val" style="color: {gust_fg}; background:{gust_bg}; border-radius:4px; padding:2px;">
                {latest['raffica_knots']:.1f} <span style="font-size:0.9rem;">kts</span>
            </div>
        </div>""",
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            f"""<div class="wg-card">
            <div class="wg-card-title">🧭 Direction</div>
            <div class="wg-card-val" style="color: #0f172a;">
                {latest['direzione_cardinal']} <span style="font-size:1.1rem; color:#64748b;">({latest['direzione_deg']:.0f} deg)</span>
            </div>
        </div>""",
            unsafe_allow_html=True,
        )
    with c4:
        st.markdown(
            f"""<div class="wg-card">
            <div class="wg-card-title">🌡️ Temperature</div>
            <div class="wg-card-val" style="color: #ca8a04;">
                {f"{temp_val:.1f} C" if pd.notnull(temp_val) else "N/A"}
            </div>
        </div>""",
            unsafe_allow_html=True,
        )
    with c5:
        st.markdown(
            f"""<div class="wg-card">
            <div class="wg-card-title">⏱️ Last Reading</div>
            <div class="wg-card-val" style="font-size:1.1rem; padding-top:6px; color:#334155;">
                {latest['timestamp'].strftime('%d.%m. %H:%M')}
            </div>
        </div>""",
            unsafe_allow_html=True,
        )

    st.write("")

    if "window_end_time" not in st.session_state:
        st.session_state.window_end_time = t_global_max.to_pydatetime()
    if "window_span_hours" not in st.session_state:
        st.session_state.window_span_hours = 24

    ctrl_col1, ctrl_col2, ctrl_col3, ctrl_col4, ctrl_col5, ctrl_col6 = st.columns([1, 1, 1.3, 1, 1, 1])

    with ctrl_col3:
        st.session_state.window_span_hours = st.selectbox(
            "Window Width:",
            options=[6, 12, 24, 72, 168, 720],
            index=2,
            format_func=lambda h: f"{h} Hours" if h < 24 else f"{h//24} Day{'s' if h > 24 else ''}",
        )

    span_h = st.session_state.window_span_hours

    with ctrl_col1:
        if st.button("◀ -1 Day"):
            st.session_state.window_end_time = max(
                (t_global_min + pd.Timedelta(hours=span_h)).to_pydatetime(),
                st.session_state.window_end_time - datetime.timedelta(days=1),
            )
            st.rerun()
    with ctrl_col2:
        if st.button("◀ -6 Hours"):
            st.session_state.window_end_time = max(
                (t_global_min + pd.Timedelta(hours=span_h)).to_pydatetime(),
                st.session_state.window_end_time - datetime.timedelta(hours=6),
            )
            st.rerun()
    with ctrl_col4:
        if st.button("+6 Hours ▶"):
            st.session_state.window_end_time = min(
                t_global_max.to_pydatetime(),
                st.session_state.window_end_time + datetime.timedelta(hours=6),
            )
            st.rerun()
    with ctrl_col5:
        if st.button("+1 Day ▶"):
            st.session_state.window_end_time = min(
                t_global_max.to_pydatetime(),
                st.session_state.window_end_time + datetime.timedelta(days=1),
            )
            st.rerun()
    with ctrl_col6:
        if st.button("🔴 Live Latest"):
            st.session_state.window_end_time = t_global_max.to_pydatetime()
            st.rerun()

    min_slider = (t_global_min + pd.Timedelta(hours=span_h)).to_pydatetime()
    max_slider = t_global_max.to_pydatetime()

    # Proportional resampling: keeps exact same number of data points across screen as 6h view
    if span_h <= 6:
        resample_rule = None
        slider_freq = "15min"
    else:
        scaled_min = max(base_step_min, int(round(base_step_min * (span_h / 6.0))))
        resample_rule = f"{scaled_min}min"
        slider_freq = f"{max(15, scaled_min)}min"

    v_end = min(pd.to_datetime(st.session_state.window_end_time), t_global_max)
    v_start = v_end - pd.Timedelta(hours=span_h)

    date_header_str = f"{v_start.strftime('%a %d.%m. %H:%M')} - {v_end.strftime('%a %d.%m. %H:%M')}"
    st.markdown(
        f'<div class="slider-month-pill">📅 <span><b>{date_header_str}</b></span> ({span_h}h View)</div>',
        unsafe_allow_html=True,
    )

    if min_slider < max_slider:
        timeline_ticks = pd.date_range(start=min_slider, end=max_slider, freq=slider_freq).to_pydatetime().tolist()
        if not timeline_ticks or timeline_ticks[-1] != max_slider:
            timeline_ticks.append(max_slider)

        curr_target = min(max_slider, max(min_slider, st.session_state.window_end_time))
        closest_idx = int(np.argmin([abs((t - curr_target).total_seconds()) for t in timeline_ticks]))

        selected_slider_idx = st.select_slider(
            "Scroll Active Timeline Window:",
            options=range(len(timeline_ticks)),
            value=closest_idx,
            format_func=lambda idx: timeline_ticks[idx].strftime("%a %d.%m. %H:%M"),
        )

        chosen_dt = timeline_ticks[selected_slider_idx]
        if abs((chosen_dt - st.session_state.window_end_time).total_seconds()) > 60:
            st.session_state.window_end_time = chosen_dt
            st.rerun()

    df_slice = df_all[(df_all["timestamp"] >= v_start) & (df_all["timestamp"] <= v_end)].copy()

    if df_slice.empty:
        st.warning("No records in selected window.")
        df_slice = df_all.tail(20).copy()

    if resample_rule is not None and not df_slice.empty:
        df_slice = resample_equal_density(df_slice, resample_rule)

    df_slice["velocita_bft"] = knots_to_bft(df_slice["velocita_knots"])
    df_slice["raffica_bft"] = knots_to_bft(df_slice["raffica_knots"])
    df_slice["velocita_plot_y"] = bft_to_stretched(df_slice["velocita_bft"])
    df_slice["raffica_plot_y"] = bft_to_stretched(df_slice["raffica_bft"])
    df_slice["arrow_angle"] = (df_slice["direzione_deg"].fillna(0) + 180) % 360

    has_temp = "temperatura_c" in df_slice.columns and df_slice["temperatura_c"].notnull().any()
    df_plot_lines = df_slice.sort_values("timestamp").reset_index(drop=True)

    max_observed_y = (
        df_plot_lines["raffica_plot_y"].dropna().max()
        if not df_plot_lines["raffica_plot_y"].dropna().empty
        else bft_to_stretched(7.5)
    )
    top_y_limit = max(bft_to_stretched(7.5), max_observed_y * 1.18)

    # Dynamic Labels & Arrow Vectors (uniform 6h density across all views)
    speed_labels = [""] * len(df_plot_lines)
    gust_labels = [""] * len(df_plot_lines)
    labeled_speed_points = []

    valid_mask = df_plot_lines["velocita_knots"].notnull()
    valid_indices = df_plot_lines.index[valid_mask].tolist()

    if valid_indices:
        f_idx = valid_indices[0]
        v0 = df_plot_lines.loc[f_idx, "velocita_knots"]
        d0 = df_plot_lines.loc[f_idx, "direzione_deg"]
        speed_labels[f_idx] = f"{v0:.1f}"
        labeled_speed_points.append({
            "timestamp": df_plot_lines.loc[f_idx, "timestamp"],
            "velocita_plot_y": df_plot_lines.loc[f_idx, "velocita_plot_y"],
            "direzione_deg": d0,
        })

        last_s_val = v0
        last_s_idx = f_idx
        last_g_val = (
            df_plot_lines.loc[f_idx, "raffica_knots"]
            if pd.notnull(df_plot_lines.loc[f_idx, "raffica_knots"])
            else -999.0
        )
        last_g_idx = f_idx

        v_arr = df_plot_lines["velocita_knots"].to_numpy()
        r_arr = df_plot_lines["raffica_knots"].to_numpy()
        d_arr = df_plot_lines["direzione_deg"].to_numpy()
        y_arr = df_plot_lines["velocita_plot_y"].to_numpy()
        t_arr = df_plot_lines["timestamp"].to_numpy()

        # Exact 6h label spacing parameters for every window width
        min_pts_step, max_pts_step, delta_threshold = 2, 8, 1.0

        for idx in valid_indices[1:]:
            curr_v, curr_d, curr_g = v_arr[idx], d_arr[idx], r_arr[idx]
            delta_s = abs(curr_v - last_s_val)
            pts_since_s = idx - last_s_idx

            if (delta_s >= delta_threshold and pts_since_s >= min_pts_step) or pts_since_s >= max_pts_step:
                speed_labels[idx] = f"{curr_v:.1f}"
                labeled_speed_points.append({
                    "timestamp": t_arr[idx],
                    "velocita_plot_y": y_arr[idx],
                    "direzione_deg": curr_d,
                })
                last_s_val, last_s_idx = curr_v, idx

            if pd.notnull(curr_g):
                delta_g = abs(curr_g - last_g_val)
                pts_since_g = idx - last_g_idx
                if (delta_g >= delta_threshold and pts_since_g >= min_pts_step) or pts_since_g >= max_pts_step:
                    gust_labels[idx] = f"{curr_g:.1f}"
                    last_g_val, last_g_idx = curr_g, idx

    df_plot_lines["speed_label"] = speed_labels
    df_plot_lines["gust_label"] = gust_labels

    subplot_titles_list = ["", "<b>Wind direction</b>"]
    if has_temp:
        subplot_titles_list.append("<b>Temperature (C)</b>")

    fig = make_subplots(
        rows=3 if has_temp else 2,
        cols=1,
        shared_xaxes=False,
        vertical_spacing=0.075,
        subplot_titles=tuple(subplot_titles_list),
        row_heights=[0.58, 0.24, 0.18] if has_temp else [0.68, 0.32],
    )

    # --- TRUE CONTINUOUS 2D HORIZONTAL GRADIENT SURFACE ---
    y_levels = np.linspace(0, top_y_limit, 200)
    bft_levels = np.power(y_levels, 1.0 / BFT_EXP)
    z_gradient = np.tile(bft_levels, (2, 1)).T

    fig.add_trace(
        go.Heatmap(
            x=[v_start, v_end],
            y=y_levels,
            z=z_gradient,
            colorscale=WIND_COLORSCALE_SMOOTH,
            zmin=0,
            zmax=8,
            zsmooth="best",
            showscale=False,
            hoverinfo="skip",
        ),
        row=1,
        col=1,
    )

    # --- INVERTED MASK: BLOCKS OUT EVERYTHING ABOVE GUST LINE ---
    x_mask = [v_start] + list(df_plot_lines["timestamp"]) + [v_end, v_end, v_start]
    y_mask = [df_plot_lines["raffica_plot_y"].iloc[0]] + list(df_plot_lines["raffica_plot_y"]) + [
        df_plot_lines["raffica_plot_y"].iloc[-1],
        top_y_limit * 1.05,
        top_y_limit * 1.05,
    ]

    fig.add_trace(
        go.Scatter(
            x=x_mask,
            y=y_mask,
            fill="toself",
            fillcolor="#ffffff",
            line=dict(color="rgba(255, 255, 255, 0)", width=0),
            hoverinfo="skip",
            showlegend=False,
        ),
        row=1,
        col=1,
    )

    # --- PERFECT RECTANGULAR NIGHT SHADING BOXES ---
    day_cursor = v_start.floor("D")
    while day_cursor <= v_end + pd.Timedelta(days=2):
        night_start = day_cursor + pd.Timedelta(hours=19)
        night_end = day_cursor + pd.Timedelta(days=1, hours=6)
        if night_start < v_end and night_end > v_start:
            x_left = max(night_start, v_start)
            x_right = min(night_end, v_end)

            fig.add_trace(
                go.Scatter(
                    x=[x_left, x_right, x_right, x_left, x_left],
                    y=[0, 0, top_y_limit * 1.05, top_y_limit * 1.05, 0],
                    fill="toself",
                    fillcolor="rgba(148, 163, 184, 0.22)",
                    line=dict(color="rgba(0,0,0,0)", width=0),
                    hoverinfo="skip",
                    showlegend=False,
                ),
                row=1,
                col=1,
            )

            fig.add_trace(
                go.Scatter(
                    x=[x_left, x_right, x_right, x_left, x_left],
                    y=[-35, -35, 395, 395, -35],
                    fill="toself",
                    fillcolor="rgba(148, 163, 184, 0.22)",
                    line=dict(color="rgba(0,0,0,0)", width=0),
                    hoverinfo="skip",
                    showlegend=False,
                ),
                row=2,
                col=1,
            )

            if has_temp:
                t_min = df_plot_lines["temperatura_c"].min()
                t_max = df_plot_lines["temperatura_c"].max()
                t_pad = max(2.0, (t_max - t_min) * 0.1) if pd.notnull(t_min) and pd.notnull(t_max) else 5.0
                fig.add_trace(
                    go.Scatter(
                        x=[x_left, x_right, x_right, x_left, x_left],
                        y=[
                            (t_min - t_pad) if pd.notnull(t_min) else 0,
                            (t_min - t_pad) if pd.notnull(t_min) else 0,
                            (t_max + t_pad) if pd.notnull(t_max) else 40,
                            (t_max + t_pad) if pd.notnull(t_max) else 40,
                            (t_min - t_pad) if pd.notnull(t_min) else 0,
                        ],
                        fill="toself",
                        fillcolor="rgba(148, 163, 184, 0.22)",
                        line=dict(color="rgba(0,0,0,0)", width=0),
                        hoverinfo="skip",
                        showlegend=False,
                    ),
                    row=3,
                    col=1,
                )

        day_cursor += pd.Timedelta(days=1)

    # Subplot 1: Gust Trace (uniform 6h styling)
    fig.add_trace(
        go.Scatter(
            x=df_plot_lines["timestamp"],
            y=df_plot_lines["raffica_plot_y"],
            text=df_plot_lines["gust_label"],
            textposition="top center",
            textfont=dict(family="Arial, sans-serif", size=10.0, color="#b91c1c"),
            customdata=np.stack((df_plot_lines["raffica_bft"], df_plot_lines["raffica_knots"]), axis=-1),
            mode="lines+markers+text",
            name="Gust (Raffica)",
            connectgaps=True,
            line=dict(color="#0f172a", width=1.6, dash="dot"),
            marker=dict(symbol="circle", size=4.0, color="#0f172a"),
            hovertemplate="<b>Gust:</b> %{customdata[0]:.1f} Bft (%{customdata[1]:.1f} kts)<extra></extra>",
        ),
        row=1,
        col=1,
    )

    # Subplot 1: Sustained Speed Trace (uniform 6h styling)
    fig.add_trace(
        go.Scatter(
            x=df_plot_lines["timestamp"],
            y=df_plot_lines["velocita_plot_y"],
            text=df_plot_lines["speed_label"],
            textposition="bottom center",
            textfont=dict(family="Arial, sans-serif", size=10.0, color="#0f172a"),
            customdata=np.stack((df_plot_lines["velocita_bft"], df_plot_lines["velocita_knots"], df_plot_lines["direzione_deg"]), axis=-1),
            mode="lines+markers+text",
            name="Wind Speed (Avg)",
            connectgaps=True,
            line=dict(color="#0f172a", width=2.2),
            marker=dict(symbol="circle", size=4.0, color="#0f172a"),
            hovertemplate="<b>Speed:</b> %{customdata[0]:.1f} Bft (%{customdata[1]:.1f} kts)<br><b>Dir:</b> %{customdata[2]:.0f} deg<extra></extra>",
        ),
        row=1,
        col=1,
    )

    # Stemmed mini vector arrows
    mini_arrow_len = 18
    for pt in labeled_speed_points:
        deg = pt["direzione_deg"]
        if pd.isna(deg) or pd.isna(pt["velocita_plot_y"]):
            continue

        angle_rad = math.radians((float(deg) + 180.0) % 360.0)
        dx = mini_arrow_len * math.sin(angle_rad)
        dy = mini_arrow_len * math.cos(angle_rad)

        fig.add_annotation(
            x=pt["timestamp"],
            y=pt["velocita_plot_y"],
            xref="x1",
            yref="y1",
            yshift=-24,
            ax=-dx,
            ay=dy,
            axref="pixel",
            ayref="pixel",
            showarrow=True,
            arrowhead=2,
            arrowsize=1.35,
            arrowwidth=1.3,
            arrowcolor="#0f172a",
            opacity=0.95,
        )

    # Subplot 2: Direction Trace (uniform 6h styling)
    fig.add_trace(
        go.Scatter(
            x=df_plot_lines["timestamp"],
            y=df_plot_lines["direzione_deg"],
            mode="markers",
            name="Direction",
            connectgaps=False,
            marker=dict(symbol="circle", size=3.5, color="#64748b"),
            customdata=df_plot_lines[["direzione_cardinal", "velocita_knots", "velocita_bft"]],
            hovertemplate="<b>Direction:</b> %{customdata[0]} (%{y:.0f} deg)<br><b>Speed:</b> %{customdata[2]:.1f} Bft (%{customdata[1]:.1f} kts)<extra></extra>",
        ),
        row=2,
        col=1,
    )

    # Subplot 2: Direction Arrows (uniform 6h density)
    df_for_arrows = df_slice.sort_values("timestamp").reset_index(drop=True)
    df_for_arrows["arrow_angle"] = (df_for_arrows["direzione_deg"].fillna(0) + 180) % 360

    target_arrow_count = 25
    steady_step = max(3, len(df_for_arrows) // target_arrow_count)
    selected_indices = []
    if not df_for_arrows.empty:
        selected_indices.append(0)
        last_idx = 0
        last_deg = df_for_arrows.loc[0, "direzione_deg"]

        for i in range(1, len(df_for_arrows)):
            curr_deg = df_for_arrows.loc[i, "direzione_deg"]
            if pd.isna(curr_deg):
                continue
            delta_deg = abs((curr_deg - last_deg + 180) % 360 - 180)
            points_since_last = i - last_idx

            if delta_deg > 20.0 or points_since_last >= steady_step:
                selected_indices.append(i)
                last_idx = i
                last_deg = curr_deg

    df_sub = df_for_arrows.iloc[selected_indices]
    arrow_length_px = 36

    for _, row_data in df_sub.iterrows():
        angle_deg = row_data["arrow_angle"]
        speed_val = row_data["velocita_knots"]

        if pd.isna(angle_deg) or pd.isna(row_data["direzione_deg"]):
            continue

        arrow_color = "#16a34a" if (pd.notnull(speed_val) and speed_val >= 18.0) else "#dc2626"
        rad = math.radians(angle_deg)
        dx = arrow_length_px * math.sin(rad)
        dy = arrow_length_px * math.cos(rad)

        fig.add_annotation(
            x=row_data["timestamp"],
            y=row_data["direzione_deg"],
            xref="x2",
            yref="y2",
            ax=-dx,
            ay=dy,
            axref="pixel",
            ayref="pixel",
            showarrow=True,
            arrowhead=2,
            arrowsize=2,
            arrowwidth=1.5,
            arrowcolor=arrow_color,
            opacity=0.9,
        )

    # Subplot 3: Temperature (uniform 6h styling)
    if has_temp:
        m_size = 4.0
        l_width = 2.2

        is_day_point = df_plot_lines["timestamp"].dt.hour.between(6, 18)
        point_colors = ["#eab308" if day else "#1e3a8a" for day in is_day_point]

        t_series = df_plot_lines["timestamp"].to_numpy()
        y_series = df_plot_lines["temperatura_c"].to_numpy()

        day_x, day_y = [], []
        night_x, night_y = [], []

        for i in range(len(df_plot_lines) - 1):
            t1 = pd.Timestamp(t_series[i])
            t2 = pd.Timestamp(t_series[i + 1])
            y1, y2 = y_series[i], y_series[i + 1]

            if pd.isna(y1) or pd.isna(y2):
                continue

            t_mid = t1 + (t2 - t1) / 2
            is_segment_night = not (6 <= t_mid.hour < 19)

            if is_segment_night:
                night_x.extend([t1, t2, None])
                night_y.extend([y1, y2, None])
            else:
                day_x.extend([t1, t2, None])
                day_y.extend([y1, y2, None])

        if day_x:
            fig.add_trace(
                go.Scatter(
                    x=day_x,
                    y=day_y,
                    mode="lines",
                    line=dict(color="#eab308", width=l_width),
                    hoverinfo="skip",
                    showlegend=False,
                ),
                row=3,
                col=1,
            )

        if night_x:
            fig.add_trace(
                go.Scatter(
                    x=night_x,
                    y=night_y,
                    mode="lines",
                    line=dict(color="#1e3a8a", width=l_width),
                    hoverinfo="skip",
                    showlegend=False,
                ),
                row=3,
                col=1,
            )

        fig.add_trace(
            go.Scatter(
                x=df_plot_lines["timestamp"],
                y=df_plot_lines["temperatura_c"],
                mode="markers",
                name="Temperature (C)",
                marker=dict(size=m_size, color=point_colors),
                hovertemplate="<b>Temp:</b> %{y:.1f} C<extra></extra>",
            ),
            row=3,
            col=1,
        )

        fig.update_yaxes(
            title_text="<b>C</b>",
            title_font=dict(color="#0f172a", size=12),
            tickfont=dict(color="#0f172a", size=11),
            showline=False,
            gridcolor="#cbd5e1",
            fixedrange=True,
            row=3,
            col=1,
        )

    # Windguru Midnight Date Dividers & In-Graph Date Headers
    day_cursor = v_start.floor("D")
    while day_cursor <= v_end + pd.Timedelta(days=1):
        midnight = day_cursor
        if v_start <= midnight <= v_end:
            fig.add_vline(
                x=midnight,
                line_width=1.2,
                line_dash="dash",
                line_color="#64748b",
                opacity=0.6,
            )
            fig.add_annotation(
                x=midnight + pd.Timedelta(hours=1),
                y=top_y_limit * 0.96,
                xref="x1",
                yref="y1",
                text=f"<b>{midnight.strftime('%a %d %b')}</b>",
                showarrow=False,
                font=dict(size=10, color="#334155"),
                bgcolor="rgba(255, 255, 255, 0.85)",
                bordercolor="#cbd5e1",
                borderwidth=1,
                borderpad=2,
                xanchor="left",
            )
        day_cursor += pd.Timedelta(days=1)

    # Axis Calibrations using BFT_EXP = 1.85
    bft_ticks = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
    bft_stretched_vals = [bft_to_stretched(b) for b in bft_ticks]
    bft_labels = [
        "0 Bft", "1 Bft", "2 Bft", "3 Bft (Gentle)", "4 Bft (Moderate)",
        "5 Bft (Fresh)", "6 Bft (Strong)", "7 Bft (Near Gale)", "8 Bft (Gale)", "9 Bft (Storm)",
    ]

    fig.update_yaxes(
        title_text="<b>Beaufort Force (Stretched)</b>",
        title_font=dict(color="#0f172a", size=12),
        range=[0, top_y_limit],
        tickvals=bft_stretched_vals,
        ticktext=bft_labels,
        tickfont=dict(color="#0f172a", size=11),
        showline=False,
        gridcolor="#cbd5e1",
        zerolinecolor="#cbd5e1",
        fixedrange=True,
        row=1,
        col=1,
    )

    fig.update_yaxes(
        title_text="<b>Direction</b>",
        title_font=dict(color="#0f172a", size=12),
        range=[-35, 395],
        tickvals=[0, 90, 180, 270, 360],
        ticktext=["N (0)", "E (90)", "S (180)", "W (270)", "N (360)"],
        tickfont=dict(color="#0f172a", size=11),
        showline=False,
        gridcolor="#cbd5e1",
        fixedrange=True,
        row=2,
        col=1,
    )

    if span_h >= 720:
        dtick_val = 24 * 3600 * 1000
        tick_format_str = "%a %d.%m."
    elif span_h >= 168:
        dtick_val = 6 * 3600 * 1000
        tick_format_str = "%H:%M<br>%a %d"
    elif span_h >= 72:
        dtick_val = 3 * 3600 * 1000
        tick_format_str = "%H:%M<br>%a %d"
    elif span_h >= 24:
        dtick_val = 2 * 3600 * 1000
        tick_format_str = "%H:%M<br>%a %d"
    else:
        dtick_val = 1 * 3600 * 1000
        tick_format_str = "%H:%M"

    fig.update_xaxes(
        range=[v_start, v_end],
        gridcolor="#cbd5e1",
        showgrid=True,
        dtick=dtick_val,
        tickformat=tick_format_str,
        tickfont=dict(color="#0f172a", size=10, family="Arial, sans-serif"),
        showline=False,
        fixedrange=True,
        side="top",
        row=1,
        col=1,
    )

    for r in range(2, (4 if has_temp else 3)):
        fig.update_xaxes(
            range=[v_start, v_end],
            showticklabels=False,
            fixedrange=True,
            row=r,
            col=1,
        )

    fig.add_annotation(
        xref="paper",
        yref="paper",
        x=0.5,
        y=1.07,
        text="<b>Wind speed and gusts (Stretched Beaufort Scale)</b>",
        showarrow=False,
        font=dict(size=13, color="#0f172a", family="Arial, sans-serif"),
        xanchor="center",
        yanchor="bottom",
    )

    fig.update_layout(
        height=820 if has_temp else 640,
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(color="#1e293b", family="Arial, sans-serif"),
        dragmode=False,
        hovermode="x unified",
        showlegend=False,
        margin=dict(l=35, r=20, t=80, b=30),
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
        config={
            "scrollZoom": False,
            "displayModeBar": True,
            "displaylogo": False,
            "modeBarButtonsToRemove": [
                "zoom2d",
                "pan2d",
                "lasso2d",
                "select2d",
                "autoScale2d",
                "resetScale2d",
            ],
        },
    )

    with st.expander("📋 View Data Log (Active Window)"):
        st.dataframe(
            df_slice.sort_values("timestamp", ascending=False),
            use_container_width=True,
        )

    st.markdown("---")
    st.subheader("📊 Historical Wind and Weather Statistics (Monthly and Yearly)")

    df_monthly, df_yearly = compute_period_stats(df_all)

    tab_month, tab_year = st.tabs(["📅 Monthly Breakdown", "📆 Yearly Breakdown"])

    col_cfg = {
        "Peak Mean Wind (kts)": st.column_config.NumberColumn(format="%.1f kts"),
        "Peak Gust (kts)": st.column_config.NumberColumn(format="%.1f kts"),
        "Max Temp (C)": st.column_config.NumberColumn(format="%.1f C"),
        "Min Temp (C)": st.column_config.NumberColumn(format="%.1f C"),
    }

    with tab_month:
        st.dataframe(df_monthly, use_container_width=True, column_config=col_cfg)

    with tab_year:
        st.dataframe(df_yearly, use_container_width=True, column_config=col_cfg)
else:
    st.info("No data file found yet.")

app-mobile-v2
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
            <div class="wg-card-val" style="color:{speed_fg}; background:{speed_bg}; border-radius:4px; padding:1px;">
                {latest_bft:.1f} <span style="font-size:0.75rem;">Bft</span>
            </div>
        </div>""",
            unsafe_allow_html=True,
        )
    with kpi_row1[1]:
        st.markdown(
            f"""<div class="wg-card">
            <div class="wg-card-title">💨 Gust</div>
            <div class="wg-card-val" style="color:{gust_fg}; background:{gust_bg}; border-radius:4px; padding:1px;">
                {latest['raffica_knots']:.0f} <span style="font-size:0.75rem;">kts</span>
            </div>
        </div>""",
            unsafe_allow_html=True,
        )
    with kpi_row1[2]:
        st.markdown(
            f"""<div class="wg-card">
            <div class="wg-card-title">🧭 Dir</div>
            <div class="wg-card-val" style="color:#0f172a;">
                {latest['direzione_cardinal']} <span style="font-size:0.8rem; color:#64748b;">({latest['direzione_deg']:.0f} deg)</span>
            </div>
        </div>""",
            unsafe_allow_html=True,
        )

    kpi_row2 = st.columns(2)
    with kpi_row2[0]:
        st.markdown(
            f"""<div class="wg-card">
            <div class="wg-card-title">🌡️ Temp</div>
            <div class="wg-card-val" style="color:#ca8a04;">
                {f"{temp_val:.1f} C" if pd.notnull(temp_val) else "N/A"}
            </div>
        </div>""",
            unsafe_allow_html=True,
        )
    with kpi_row2[1]:
        st.markdown(
            f"""<div class="wg-card">
            <div class="wg-card-title">⏱️ Updated</div>
            <div class="wg-card-val" style="font-size:0.95rem; padding-top:4px; color:#334155;">
                {latest['timestamp'].strftime('%d.%m. %H:%M')}
            </div>
        </div>""",
            unsafe_allow_html=True,
        )

    if "window_end_time" not in st.session_state:
        st.session_state.window_end_time = t_global_max.to_pydatetime()
    if "window_span_hours" not in st.session_state:
        st.session_state.window_span_hours = 12
    if "is_portrait_mode" not in st.session_state:
        st.session_state.is_portrait_mode = True

    # Controls row: Width selector & Color-changing Portrait button toggle
    ctrl_col1, ctrl_col2 = st.columns([1.6, 1.4])
    with ctrl_col1:
        st.session_state.window_span_hours = st.selectbox(
            "Window Width:",
            options=[6, 12, 24, 72, 168, 720],
            index=1,
            format_func=lambda h: f"{h}h" if h < 24 else f"{h//24}d",
        )
    with ctrl_col2:
        st.markdown(
            '<div style="font-size:0.75rem; font-weight:600; color:#475569; margin-bottom:2px;">Layout Mode:</div>',
            unsafe_allow_html=True,
        )

        btn_bg = "#16a34a" if st.session_state.is_portrait_mode else "#dc2626"
        st.markdown(
            f"""
            <style>
            div.stButton > button#modeToggleBtn {{
                background-color: {btn_bg} !important;
                color: #ffffff !important;
                border: 2px solid #ffffff !important;
                box-shadow: 0 0 0 1px {btn_bg} !important;
            }}
            div.stButton > button#modeToggleBtn:hover {{
                opacity: 0.95 !important;
                color: #ffffff !important;
            }}
            </style>
            """,
            unsafe_allow_html=True,
        )

        if st.button(
            "📱 Portrait Mode" if st.session_state.is_portrait_mode else "💻 Landscape Mode",
            key="modeToggleBtn",
        ):
            st.session_state.is_portrait_mode = not st.session_state.is_portrait_mode
            st.rerun()

    is_portrait_mode = st.session_state.is_portrait_mode

    # Horizontal navigation button bar
    btn_cols = st.columns(5)
    with btn_cols[0]:
        st.markdown('<div class="mobile-nav-btn"></div>', unsafe_allow_html=True)
        if st.button("◀ -1d"):
            st.session_state.window_end_time = max(
                (t_global_min + pd.Timedelta(hours=st.session_state.window_span_hours)).to_pydatetime(),
                st.session_state.window_end_time - datetime.timedelta(days=1),
            )
            st.rerun()
    with btn_cols[1]:
        st.markdown('<div class="mobile-nav-btn"></div>', unsafe_allow_html=True)
        if st.button("◀ -6h"):
            st.session_state.window_end_time = max(
                (t_global_min + pd.Timedelta(hours=st.session_state.window_span_hours)).to_pydatetime(),
                st.session_state.window_end_time - datetime.timedelta(hours=6),
            )
            st.rerun()
    with btn_cols[2]:
        st.markdown('<div class="mobile-nav-btn"></div>', unsafe_allow_html=True)
        if st.button("+6h ▶"):
            st.session_state.window_end_time = min(
                t_global_max.to_pydatetime(),
                st.session_state.window_end_time + datetime.timedelta(hours=6),
            )
            st.rerun()
    with btn_cols[3]:
        st.markdown('<div class="mobile-nav-btn"></div>', unsafe_allow_html=True)
        if st.button("+1d ▶"):
            st.session_state.window_end_time = min(
                t_global_max.to_pydatetime(),
                st.session_state.window_end_time + datetime.timedelta(days=1),
            )
            st.rerun()
    with btn_cols[4]:
        st.markdown('<div class="mobile-nav-btn"></div>', unsafe_allow_html=True)
        if st.button("🔴 Live"):
            st.session_state.window_end_time = t_global_max.to_pydatetime()
            st.rerun()

    span_h = st.session_state.window_span_hours
    min_slider = (t_global_min + pd.Timedelta(hours=span_h)).to_pydatetime()
    max_slider = t_global_max.to_pydatetime()

    # Proportional resampling: keeps exact same number of data points across screen as 6h view
    if span_h <= 6:
        resample_rule = None
        slider_freq = "15min"
    else:
        scaled_min = max(base_step_min, int(round(base_step_min * (span_h / 6.0))))
        resample_rule = f"{scaled_min}min"
        slider_freq = f"{max(15, scaled_min)}min"

    v_end = min(pd.to_datetime(st.session_state.window_end_time), t_global_max)
    v_start = v_end - pd.Timedelta(hours=span_h)

    date_header_str = f"{v_start.strftime('%a %d.%m. %H:%M')} - {v_end.strftime('%a %d.%m. %H:%M')}"
    st.markdown(
        f'<div class="slider-month-pill">📅 <span><b>{date_header_str}</b></span> ({span_h}h View)</div>',
        unsafe_allow_html=True,
    )

    if min_slider < max_slider:
        timeline_ticks = pd.date_range(start=min_slider, end=max_slider, freq=slider_freq).to_pydatetime().tolist()
        if not timeline_ticks or timeline_ticks[-1] != max_slider:
            timeline_ticks.append(max_slider)

        curr_target = min(max_slider, max(min_slider, st.session_state.window_end_time))
        closest_idx = int(np.argmin([abs((t - curr_target).total_seconds()) for t in timeline_ticks]))

        selected_slider_idx = st.select_slider(
            "Timeline Window:",
            options=range(len(timeline_ticks)),
            value=closest_idx,
            label_visibility="collapsed",
            format_func=lambda idx: timeline_ticks[idx].strftime("%a %d.%m. %H:%M"),
        )

        chosen_dt = timeline_ticks[selected_slider_idx]
        if abs((chosen_dt - st.session_state.window_end_time).total_seconds()) > 60:
            st.session_state.window_end_time = chosen_dt
            st.rerun()

    df_slice = df_all[(df_all["timestamp"] >= v_start) & (df_all["timestamp"] <= v_end)].copy()

    if df_slice.empty:
        st.warning("No records in selected window.")
        df_slice = df_all.tail(20).copy()

    if resample_rule is not None and not df_slice.empty:
        df_slice = resample_equal_density(df_slice, resample_rule)

    df_slice["velocita_bft"] = knots_to_bft(df_slice["velocita_knots"])
    df_slice["raffica_bft"] = knots_to_bft(df_slice["raffica_knots"])
    df_slice["velocita_plot_y"] = bft_to_stretched(df_slice["velocita_bft"])
    df_slice["raffica_plot_y"] = bft_to_stretched(df_slice["raffica_bft"])
    df_slice["arrow_angle"] = (df_slice["direzione_deg"].fillna(0) + 180) % 360

    has_temp = "temperatura_c" in df_slice.columns and df_slice["temperatura_c"].notnull().any()
    df_plot_lines = df_slice.sort_values("timestamp").reset_index(drop=True)

    max_observed_y = (
        df_plot_lines["raffica_plot_y"].dropna().max()
        if not df_plot_lines["raffica_plot_y"].dropna().empty
        else bft_to_stretched(7.5)
    )
    top_y_limit = max(bft_to_stretched(7.5), max_observed_y * 1.14)

    # Uniform 6h density for labels and arrows across all views
    speed_labels = [""] * len(df_plot_lines)
    gust_labels = [""] * len(df_plot_lines)
    labeled_speed_points = []

    valid_mask = df_plot_lines["velocita_knots"].notnull()
    valid_indices = df_plot_lines.index[valid_mask].tolist()

    if valid_indices:
        f_idx = valid_indices[0]
        v0 = df_plot_lines.loc[f_idx, "velocita_knots"]
        d0 = df_plot_lines.loc[f_idx, "direzione_deg"]
        speed_labels[f_idx] = f"{v0:.1f}"
        labeled_speed_points.append({
            "timestamp": df_plot_lines.loc[f_idx, "timestamp"],
            "velocita_plot_y": df_plot_lines.loc[f_idx, "velocita_plot_y"],
            "direzione_deg": d0,
        })

        last_s_val = v0
        last_s_idx = f_idx
        last_g_val = (
            df_plot_lines.loc[f_idx, "raffica_knots"]
            if pd.notnull(df_plot_lines.loc[f_idx, "raffica_knots"])
            else -999.0
        )
        last_g_idx = f_idx

        v_arr = df_plot_lines["velocita_knots"].to_numpy()
        r_arr = df_plot_lines["raffica_knots"].to_numpy()
        d_arr = df_plot_lines["direzione_deg"].to_numpy()
        y_arr = df_plot_lines["velocita_plot_y"].to_numpy()
        t_arr = df_plot_lines["timestamp"].to_numpy()

        # Exact 6h label spacing parameters for every window width
        min_pts_step, max_pts_step, delta_threshold = 2, 5, 0.5

        for idx in valid_indices[1:]:
            curr_v, curr_d, curr_g = v_arr[idx], d_arr[idx], r_arr[idx]
            delta_s = abs(curr_v - last_s_val)
            pts_since_s = idx - last_s_idx

            if (delta_s >= delta_threshold and pts_since_s >= min_pts_step) or pts_since_s >= max_pts_step:
                speed_labels[idx] = f"{curr_v:.1f}"
                labeled_speed_points.append({
                    "timestamp": t_arr[idx],
                    "velocita_plot_y": y_arr[idx],
                    "direzione_deg": curr_d,
                })
                last_s_val, last_s_idx = curr_v, idx

            if pd.notnull(curr_g):
                delta_g = abs(curr_g - last_g_val)
                pts_since_g = idx - last_g_idx
                if (delta_g >= delta_threshold and pts_since_g >= min_pts_step) or pts_since_g >= max_pts_step:
                    gust_labels[idx] = f"{curr_g:.1f}"
                    last_g_val, last_g_idx = curr_g, idx

    df_plot_lines["speed_label"] = speed_labels
    df_plot_lines["gust_label"] = gust_labels

    subplot_titles_list = ["", "<b>Direction</b>"]
    if has_temp:
        subplot_titles_list.append("<b>Temp (C)</b>")

    fig = make_subplots(
        rows=3 if has_temp else 2,
        cols=1,
        shared_xaxes=False,
        vertical_spacing=0.075,
        subplot_titles=tuple(subplot_titles_list),
        row_heights=[0.64, 0.20, 0.16] if has_temp else [0.74, 0.26],
    )

    y_levels = np.linspace(0, top_y_limit, 200)
    bft_levels = np.power(y_levels, 1.0 / BFT_EXP)
    z_gradient = np.tile(bft_levels, (2, 1)).T

    fig.add_trace(
        go.Heatmap(
            x=[v_start, v_end],
            y=y_levels,
            z=z_gradient,
            colorscale=WIND_COLORSCALE_SMOOTH,
            zmin=0,
            zmax=8,
            zsmooth="best",
            showscale=False,
            hoverinfo="skip",
        ),
        row=1,
        col=1,
    )

    x_mask = [v_start] + list(df_plot_lines["timestamp"]) + [v_end, v_end, v_start]
    y_mask = [df_plot_lines["raffica_plot_y"].iloc[0]] + list(df_plot_lines["raffica_plot_y"]) + [
        df_plot_lines["raffica_plot_y"].iloc[-1],
        top_y_limit * 1.05,
        top_y_limit * 1.05,
    ]

    fig.add_trace(
        go.Scatter(
            x=x_mask,
            y=y_mask,
            fill="toself",
            fillcolor="#ffffff",
            line=dict(color="rgba(255, 255, 255, 0)", width=0),
            hoverinfo="skip",
            showlegend=False,
        ),
        row=1,
        col=1,
    )

    day_cursor = v_start.floor("D")
    while day_cursor <= v_end + pd.Timedelta(days=2):
        night_start = day_cursor + pd.Timedelta(hours=19)
        night_end = day_cursor + pd.Timedelta(days=1, hours=6)
        if night_start < v_end and night_end > v_start:
            x_left = max(night_start, v_start)
            x_right = min(night_end, v_end)

            fig.add_trace(
                go.Scatter(
                    x=[x_left, x_right, x_right, x_left, x_left],
                    y=[0, 0, top_y_limit * 1.05, top_y_limit * 1.05, 0],
                    fill="toself",
                    fillcolor="rgba(148, 163, 184, 0.22)",
                    line=dict(color="rgba(0,0,0,0)", width=0),
                    hoverinfo="skip",
                    showlegend=False,
                ),
                row=1,
                col=1,
            )

            fig.add_trace(
                go.Scatter(
                    x=[x_left, x_right, x_right, x_left, x_left],
                    y=[-35, -35, 395, 395, -35],
                    fill="toself",
                    fillcolor="rgba(148, 163, 184, 0.22)",
                    line=dict(color="rgba(0,0,0,0)", width=0),
                    hoverinfo="skip",
                    showlegend=False,
                ),
                row=2,
                col=1,
            )

            if has_temp:
                t_min = df_plot_lines["temperatura_c"].min()
                t_max = df_plot_lines["temperatura_c"].max()
                t_pad = max(2.0, (t_max - t_min) * 0.1) if pd.notnull(t_min) and pd.notnull(t_max) else 5.0
                fig.add_trace(
                    go.Scatter(
                        x=[x_left, x_right, x_right, x_left, x_left],
                        y=[
                            (t_min - t_pad) if pd.notnull(t_min) else 0,
                            (t_min - t_pad) if pd.notnull(t_min) else 0,
                            (t_max + t_pad) if pd.notnull(t_max) else 40,
                            (t_max + t_pad) if pd.notnull(t_max) else 40,
                            (t_min - t_pad) if pd.notnull(t_min) else 0,
                        ],
                        fill="toself",
                        fillcolor="rgba(148, 163, 184, 0.22)",
                        line=dict(color="rgba(0,0,0,0)", width=0),
                        hoverinfo="skip",
                        showlegend=False,
                    ),
                    row=3,
                    col=1,
                )

        day_cursor += pd.Timedelta(days=1)

    # Uniform 6h styling for lines, markers, and labels
    fig.add_trace(
        go.Scatter(
            x=df_plot_lines["timestamp"],
            y=df_plot_lines["raffica_plot_y"],
            text=df_plot_lines["gust_label"],
            textposition="top center",
            textfont=dict(family="Arial, sans-serif", size=9.0, color="#b91c1c"),
            customdata=np.stack((df_plot_lines["raffica_bft"], df_plot_lines["raffica_knots"]), axis=-1),
            mode="lines+markers+text",
            name="Gust",
            connectgaps=True,
            line=dict(color="#0f172a", width=1.4, dash="dot"),
            marker=dict(symbol="circle", size=3.0, color="#0f172a"),
            hovertemplate="<b>Gust:</b> %{customdata[0]:.1f} Bft (%{customdata[1]:.1f} kts)<extra></extra>",
        ),
        row=1,
        col=1,
    )

    fig.add_trace(
        go.Scatter(
            x=df_plot_lines["timestamp"],
            y=df_plot_lines["velocita_plot_y"],
            text=df_plot_lines["speed_label"],
            textposition="bottom center",
            textfont=dict(family="Arial, sans-serif", size=9.0, color="#0f172a"),
            customdata=np.stack((df_plot_lines["velocita_bft"], df_plot_lines["velocita_knots"], df_plot_lines["direzione_deg"]), axis=-1),
            mode="lines+markers+text",
            name="Speed",
            connectgaps=True,
            line=dict(color="#0f172a", width=2.0),
            marker=dict(size=3.0, color="#0f172a"),
            hovertemplate="<b>Speed:</b> %{customdata[0]:.1f} Bft (%{customdata[1]:.1f} kts)<br><b>Dir:</b> %{customdata[2]:.0f} deg<extra></extra>",
        ),
        row=1,
        col=1,
    )

    mini_arrow_len = 16
    for pt in labeled_speed_points:
        deg = pt["direzione_deg"]
        if pd.isna(deg) or pd.isna(pt["velocita_plot_y"]):
            continue

        angle_rad = math.radians((float(deg) + 180.0) % 360.0)
        dx = mini_arrow_len * math.sin(angle_rad)
        dy = mini_arrow_len * math.cos(angle_rad)

        fig.add_annotation(
            x=pt["timestamp"],
            y=pt["velocita_plot_y"],
            xref="x1",
            yref="y1",
            yshift=-20,
            ax=-dx,
            ay=dy,
            axref="pixel",
            ayref="pixel",
            showarrow=True,
            arrowhead=2,
            arrowsize=1.2,
            arrowwidth=1.2,
            arrowcolor="#0f172a",
            opacity=0.9,
        )

    fig.add_trace(
        go.Scatter(
            x=df_plot_lines["timestamp"],
            y=df_plot_lines["direzione_deg"],
            mode="markers",
            name="Dir",
            connectgaps=False,
            marker=dict(symbol="circle", size=2.5, color="#64748b"),
            customdata=df_plot_lines[["direzione_cardinal", "velocita_knots", "velocita_bft"]],
            hovertemplate="<b>Dir:</b> %{customdata[0]} (%{y:.0f} deg)<br><b>Speed:</b> %{customdata[2]:.1f} Bft<extra></extra>",
        ),
        row=2,
        col=1,
    )

    df_for_arrows = df_slice.sort_values("timestamp").reset_index(drop=True)
    df_for_arrows["arrow_angle"] = (df_for_arrows["direzione_deg"].fillna(0) + 180) % 360

    target_arrow_count = 16
    steady_step = max(4, len(df_for_arrows) // target_arrow_count)
    selected_indices = []
    if not df_for_arrows.empty:
        selected_indices.append(0)
        last_idx = 0
        last_deg = df_for_arrows.loc[0, "direzione_deg"]

        for i in range(1, len(df_for_arrows)):
            curr_deg = df_for_arrows.loc[i, "direzione_deg"]
            if pd.isna(curr_deg):
                continue
            delta_deg = abs((curr_deg - last_deg + 180) % 360 - 180)
            points_since_last = i - last_idx

            if delta_deg > 30.0 or points_since_last >= steady_step:
                selected_indices.append(i)
                last_idx = i
                last_deg = curr_deg

    df_sub = df_for_arrows.iloc[selected_indices]
    arrow_length_px = 28

    for _, row_data in df_sub.iterrows():
        angle_deg = row_data["arrow_angle"]
        speed_val = row_data["velocita_knots"]

        if pd.isna(angle_deg) or pd.isna(row_data["direzione_deg"]):
            continue

        arrow_color = "#16a34a" if (pd.notnull(speed_val) and speed_val >= 18.0) else "#dc2626"
        rad = math.radians(angle_deg)
        dx = arrow_length_px * math.sin(rad)
        dy = arrow_length_px * math.cos(rad)

        fig.add_annotation(
            x=row_data["timestamp"],
            y=row_data["direzione_deg"],
            xref="x2",
            yref="y2",
            ax=-dx,
            ay=dy,
            axref="pixel",
            ayref="pixel",
            showarrow=True,
            arrowhead=2,
            arrowsize=1.6,
            arrowwidth=1.3,
            arrowcolor=arrow_color,
            opacity=0.9,
        )

    if has_temp:
        m_size = 2.5
        temp_l_width = 1.8

        is_day_point = df_plot_lines["timestamp"].dt.hour.between(6, 18)
        point_colors = ["#eab308" if day else "#1e3a8a" for day in is_day_point]

        t_series = df_plot_lines["timestamp"].to_numpy()
        y_series = df_plot_lines["temperatura_c"].to_numpy()

        day_x, day_y = [], []
        night_x, night_y = [], []

        for i in range(len(df_plot_lines) - 1):
            t1 = pd.Timestamp(t_series[i])
            t2 = pd.Timestamp(t_series[i + 1])
            y1, y2 = y_series[i], y_series[i + 1]

            if pd.isna(y1) or pd.isna(y2):
                continue

            t_mid = t1 + (t2 - t1) / 2
            is_segment_night = not (6 <= t_mid.hour < 19)

            if is_segment_night:
                night_x.extend([t1, t2, None])
                night_y.extend([y1, y2, None])
            else:
                day_x.extend([t1, t2, None])
                day_y.extend([y1, y2, None])

        if day_x:
            fig.add_trace(
                go.Scatter(
                    x=day_x,
                    y=day_y,
                    mode="lines",
                    line=dict(color="#eab308", width=temp_l_width),
                    hoverinfo="skip",
                    showlegend=False,
                ),
                row=3,
                col=1,
            )

        if night_x:
            fig.add_trace(
                go.Scatter(
                    x=night_x,
                    y=night_y,
                    mode="lines",
                    line=dict(color="#1e3a8a", width=temp_l_width),
                    hoverinfo="skip",
                    showlegend=False,
                ),
                row=3,
                col=1,
            )

        fig.add_trace(
            go.Scatter(
                x=df_plot_lines["timestamp"],
                y=df_plot_lines["temperatura_c"],
                mode="markers",
                name="Temp",
                marker=dict(size=m_size, color=point_colors),
                hovertemplate="<b>Temp:</b> %{y:.1f} C<extra></extra>",
            ),
            row=3,
            col=1,
        )

        fig.update_yaxes(
            title_text="",
            tickfont=dict(color="#0f172a", size=9),
            showline=False,
            gridcolor="#cbd5e1",
            fixedrange=True,
            row=3,
            col=1,
        )

    day_cursor = v_start.floor("D")
    while day_cursor <= v_end + pd.Timedelta(days=1):
        midnight = day_cursor
        if v_start <= midnight <= v_end:
            fig.add_vline(
                x=midnight,
                line_width=1.0,
                line_dash="dash",
                line_color="#64748b",
                opacity=0.6,
            )
            fig.add_annotation(
                x=midnight + pd.Timedelta(minutes=30),
                y=top_y_limit * 0.95,
                xref="x1",
                yref="y1",
                text=f"<b>{midnight.strftime('%a %d')}</b>",
                showarrow=False,
                font=dict(size=9, color="#334155"),
                bgcolor="rgba(255, 255, 255, 0.85)",
                bordercolor="#cbd5e1",
                borderwidth=1,
                borderpad=1,
                xanchor="left",
            )
        day_cursor += pd.Timedelta(days=1)

    bft_ticks = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
    bft_stretched_vals = [bft_to_stretched(b) for b in bft_ticks]
    bft_labels_compact = [f"{b} Bft" for b in bft_ticks]

    fig.update_yaxes(
        title_text="",
        range=[0, top_y_limit],
        tickvals=bft_stretched_vals,
        ticktext=bft_labels_compact,
        tickfont=dict(color="#0f172a", size=9.5),
        showline=False,
        gridcolor="#cbd5e1",
        zerolinecolor="#cbd5e1",
        fixedrange=True,
        row=1,
        col=1,
    )

    fig.update_yaxes(
        title_text="",
        range=[-35, 395],
        tickvals=[0, 90, 180, 270, 360],
        ticktext=["N", "E", "S", "W", "N"],
        tickfont=dict(color="#0f172a", size=9.5),
        showline=False,
        gridcolor="#cbd5e1",
        fixedrange=True,
        row=2,
        col=1,
    )

    if span_h >= 720:
        dtick_val = 24 * 3600 * 1000
        tick_format_str = "%d.%m."
    elif span_h >= 168:
        dtick_val = 12 * 3600 * 1000
        tick_format_str = "%H:%M<br>%a"
    elif span_h >= 72:
        dtick_val = 6 * 3600 * 1000
        tick_format_str = "%H:%M<br>%a"
    elif span_h >= 24:
        dtick_val = 6 * 3600 * 1000 if is_portrait_mode else 3 * 3600 * 1000
        tick_format_str = "%H:%M"
    else:
        dtick_val = 2 * 3600 * 1000 if is_portrait_mode else 1 * 3600 * 1000
        tick_format_str = "%H:%M"

    fig.update_xaxes(
        range=[v_start, v_end],
        gridcolor="#cbd5e1",
        showgrid=True,
        dtick=dtick_val,
        tickformat=tick_format_str,
        tickfont=dict(color="#0f172a", size=9, family="Arial, sans-serif"),
        showline=False,
        fixedrange=True,
        side="top",
        row=1,
        col=1,
    )

    for r in range(2, (4 if has_temp else 3)):
        fig.update_xaxes(
            range=[v_start, v_end],
            showticklabels=False,
            fixedrange=True,
            row=r,
            col=1,
        )

    fig.update_layout(
        height=700 if has_temp else 540,
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(color="#1e293b", family="Arial, sans-serif"),
        dragmode=False,
        hovermode="x unified",
        showlegend=False,
        margin=dict(l=22, r=10, t=30, b=15),
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
        config={
            "scrollZoom": False,
            "displayModeBar": False,
            "staticPlot": False,
        },
    )

    with st.expander("📋 View Data Log"):
        st.dataframe(
            df_slice.sort_values("timestamp", ascending=False),
            use_container_width=True,
        )

    st.markdown("---")
    st.subheader("📊 Wind & Weather Stats")

    df_monthly, df_yearly = compute_period_stats(df_all)

    tab_month, tab_year = st.tabs(["📅 Monthly", "📆 Yearly"])

    col_cfg = {
        "Peak Mean (kts)": st.column_config.NumberColumn(format="%.1f"),
        "Peak Gust (kts)": st.column_config.NumberColumn(format="%.1f"),
        "Max Temp (C)": st.column_config.NumberColumn(format="%.1f"),
        "Min Temp (C)": st.column_config.NumberColumn(format="%.1f"),
    }

    with tab_month:
        st.dataframe(df_monthly, use_container_width=True, column_config=col_cfg)

    with tab_year:
        st.dataframe(df_yearly, use_container_width=True, column_config=col_cfg)
else:
    st.info("No data file found yet.")
