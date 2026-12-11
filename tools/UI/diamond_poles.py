import sqlite3
from contextlib import closing
from io import BytesIO

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

from matplotlib.collections import PolyCollection
from src.config.diamond_cases import OUTPUT_DIR
from src.dashboard.diamond_surface import read_top_faces
from src.dashboard.diamond_catalog import DB, build_catalog
from src.dashboard.grain_poles import pole_figure

from src.crystal_plasticity.taylor_factor import taylor_factor
from src.dashboard.weak_poles import weak_poles


@st.cache_data(show_spinner="弱点方位を探索しています…")
def load_weak_poles(rho):
    return weak_poles(rho)


st.set_page_config(page_title="Diamond 極点図", layout="wide")
st.title("Diamond モデルの初期極点図")
if st.sidebar.button("データベースを更新") or not DB.exists():
    with st.spinner("モデルと方位データを照合しています"):
        build_catalog()

with closing(sqlite3.connect(DB)) as conn:
    models = pd.read_sql_query("SELECT * FROM models ORDER BY rho, seed, degree, name", conn)
    strain_ratios = models.rho.unique()
    st.sidebar.caption(f"{len(models):,} モデル")
    for key, label in [("rho", "負荷比 ρ"), ("seed", "Seed"), ("degree", "方位偏差 (°)"), ("name", "Texture / case")]:
        value = st.sidebar.selectbox(label, models[key].unique())
        models = models[models[key] == value]
    model = models.iloc[0]
    grains = pd.read_sql_query("SELECT grain, variant, phi1, Phi, phi2 FROM grains WHERE stem=? ORDER BY grain",
                               conn, params=(model.stem,))

poles_tab, taylor_tab = st.tabs(["初期極点図", "Taylor因子コンターマップ"])
with poles_tab:
    plot, table = st.columns([3, 2])
    angles = grains.iloc[:, 2:].to_numpy()
    mode = st.sidebar.radio("表示する極", ["(111) 面の極（1粒1点）", "{111} 面族の全極（1粒4点）"])
    single = mode.startswith("(111)")
    overlay = st.sidebar.checkbox("弱点方位集合を重ねる")
    weak_xy = None
    if overlay:
        minimum, weak_xy = load_weak_poles(model.rho)
    fig = pole_figure(angles, grains.variant, single=single, weak_xy=weak_xy)
    with plot:
        png = BytesIO()
        fig.savefig(png, format="png", dpi=300, bbox_inches="tight")
        data = png.getvalue()
        st.image(data, width="stretch")
        filename = f"diamond_rho_{model.rho:g}_seed_{model.seed}_deg_{model.degree:g}_{model['name']}_{'111_single' if single else '111'}.png"
        if overlay:
            filename = filename.removesuffix(".png") + "_weak.png"
            st.caption(f"灰色の×は弱点方位候補の極（ρ = {model.rho:g}、探索最小 M = {minimum:.5f}）。結晶対称性で等価な極を含みます。")
        st.download_button("極点図をPNGで保存", data, file_name=filename, mime="image/png")
    plt.close(fig)
    with table:
        st.subheader("粒ごとの初期方位")
        st.caption(f"ρ = {model.rho:g} · Seed {model.seed} · {model.degree:g}° · {model['name']}")
        display = grains.copy()
        display.iloc[:, 2:] = np.rad2deg(angles)
        display.columns = ["Grain", "Variant", "φ₁ (°)", "Φ (°)", "φ₂ (°)"]
        st.dataframe(display, hide_index=True)
        st.caption("Bunge Euler 角。初期方位は同じ Seed・方位偏差・Texture / case の各負荷比で共通です。")

with taylor_tab:
    st.subheader("未変形モデル上面の初期Taylor因子")
    case = f"rho_{model.rho:g}/{model.stem}"
    st.caption(f"{case} ｜ 初期方位は粒内で一様です。")
    deck = OUTPUT_DIR / f"{case}.k"
    polygons, grain_ids = read_top_faces(deck)
    factors = pd.Series(taylor_factor(angles, model.rho), index=grains.grain)
    map_col, min_col = st.columns([3, 2])
    with map_col:
        fig, ax = plt.subplots(figsize=(6, 5), layout="constrained")
        surface = PolyCollection(polygons * 1000, cmap="viridis", edgecolors="face", linewidths=0.35)
        surface.set_array(factors.loc[grain_ids].to_numpy())
        lower, upper = factors.min(), factors.max()
        if upper - lower < 0.001:  # Match the precision of the grain labels.
            midpoint = (lower + upper) / 2
            lower, upper = midpoint - 0.0005, midpoint + 0.0005
        surface.set_clim(lower, upper)
        ax.add_collection(surface)
        ax.autoscale(tight=True)
        for gid, factor in factors.items():
            center = polygons[grain_ids == gid].mean(axis=(0, 1)) * 1000
            ax.text(*center, f"G{gid}\n{factor:.3f}", ha="center", va="center",
                    bbox=dict(facecolor="white", alpha=.85, edgecolor="none", pad=2))
        fig.colorbar(surface, ax=ax, ticks=np.linspace(lower, upper, 5),
                     format="%.4f", label="Initial Taylor factor M (case scale)")
        ax.set(xlabel="RD (µm)", ylabel="TD (µm)", aspect="equal", title=case)
        png = BytesIO()
        fig.savefig(png, format="png", dpi=300)
        plt.close(fig)
        st.image(png.getvalue(), width="stretch")
        st.download_button("コンターマップをPNGで保存", png.getvalue(),
                           file_name="taylor_initial_" + case.replace("/", "_") + ".png", mime="image/png")
    with min_col:
        st.subheader("全方位空間での探索最小値")
        st.dataframe(pd.DataFrame({"ひずみ比 ρ": strain_ratios,
                                   "最小 M": [load_weak_poles(r)[0] for r in strain_ratios]}),
                     column_config={"最小 M": st.column_config.NumberColumn(format="%.5f")},
                     hide_index=True)
