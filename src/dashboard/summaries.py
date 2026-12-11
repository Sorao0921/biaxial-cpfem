"""Offline aggregate view. No case discovery or filesystem access on outputs."""
import pandas as pd
import streamlit as st

from src.config.pipeline_paths import DATABASE_DIR

LABELS = {
    "roughness/surface_metrics": "表面あれ (µm)",
    "crystallography/orientation": "GOS・粒回転 (°)",
    "crystallography/taylor_factor": "Taylor factor",
    "mechanism/contributions": "寄与係数",
    "mechanism/correlations": "相関係数",
    "prediction/model_comparison": "予測モデル比較",
    "prediction/height_metrics": "高さ予測",
    "prediction/valley_metrics": "谷検出",
    "prediction/neighbor_height": "周辺粒モデル",
    "prediction/sachs_equilibrium": "Sachs平衡モデル",
}


def render():
    available = {label: k for k, label in LABELS.items() if (DATABASE_DIR / (k + ".parquet")).is_file()}
    if not available:
        st.info("集計がありません。tools.database.update を実行してください。")
        return
    name = available[st.selectbox("集計データ", list(available))]
    frame = pd.read_parquet(DATABASE_DIR / (name + ".parquet"))
    for c, col in zip(st.columns(3), ["rho", "seed", "sd"]):
        if col in frame:
            value = c.selectbox(col, sorted(frame[col].dropna().unique()))
            frame = frame[frame[col] == value]
    if name in ("roughness/surface_metrics", "crystallography/orientation", "crystallography/taylor_factor"):
        metrics = [c for c in frame if c.endswith(("_um", "_mean", "_std"))]
        metric = st.selectbox("指標", metrics)
        axis = st.radio("横軸", ["state", "eps_eq"], horizontal=True)
        if axis == "eps_eq" and frame.eps_eq.isna().any():
            st.warning("相当ひずみが未登録の行はグラフから除外します。")
        chart = frame.dropna(subset=[axis])
        if not chart.empty:
            st.line_chart(chart, x=axis, y=metric, color="texture")
    view = frame.drop(columns=["mtime_ns", "size", "source"], errors="ignore")
    st.dataframe(view, hide_index=True)
    st.download_button("表示中の集計をCSV保存", view.to_csv(index=False), name.split("/")[-1] + ".csv")
