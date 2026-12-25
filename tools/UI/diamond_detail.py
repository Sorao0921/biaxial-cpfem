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
from src.config.pipeline_paths import DIAMOND_OUTPUTS_DIR
from src.crystal_plasticity.taylor_factor import taylor_factor
from src.dashboard.diamond_catalog import DB, build_catalog
from src.dashboard.diamond_labels import read_db
from src.dashboard.diamond_orientation import (
    element_grains,
    history_figure,
    orientation_history,
)
from src.dashboard.diamond_outputs import angle_files, state_files
from src.dashboard.diamond_surface import top_mesh
from src.dashboard.grain_poles import pole_figure
from src.dashboard.weak_poles import weak_poles


@st.cache_data(show_spinner="弱点方位を探索しています…")
def load_weak_poles(rho):
    return weak_poles(rho)


@st.cache_data(max_entries=32, show_spinner="角度CSVから粒平均方位を計算しています…")
def load_history(deck, modified, files, initial, top_only):
    full = element_grains(deck, top_only=False)
    mapping = element_grains(deck) if top_only else full
    return orientation_history(
        {s: p for s, p, _ in files}, mapping, initial, full_mapping=full
    )


@st.cache_data(max_entries=128)
def has_full_elements(deck, modified, source, source_modified):
    if source is None:
        return False
    try:
        ids = pd.read_csv(source, usecols=["element_id"]).element_id
        return len(ids) == len(set(ids)) and set(ids) == set(element_grains(deck, top_only=False))
    except (OSError, ValueError, TypeError):
        return False


def show_detail(label_db, render_surface, boundaries, review_widgets):
    st.title("Diamond | ケース詳細")
    if st.sidebar.button("初期方位カタログを更新") or not DB.exists():
        try:
            with st.spinner("モデルと方位データを照合しています"):
                build_catalog()
        except (OSError, ValueError) as exc:
            st.error(str(exc))
            return
    with closing(sqlite3.connect(DB)) as conn:
        models = pd.read_sql_query(
            "SELECT * FROM models ORDER BY rho, seed, degree, name", conn
        )
        strain_ratios = models.rho.unique()
        models["case"] = [
            f"rho_{r:g}/{stem}" for r, stem in zip(models.rho, models.stem)
        ]
        cases = models.case.tolist()
        if not cases:
            st.info("初期方位カタログにケースがありません。")
            return
        # The initial-orientation catalog includes models not yet simulated.
        # Prefer cases with local result CSVs instead of selecting an uncomputed
        # load ratio merely because it sorts first.
        angle_cases = {case: angle_files(DIAMOND_OUTPUTS_DIR, case) for case in cases}
        ready = [case for case in cases if angle_cases[case]]
        st.sidebar.caption(f"角度CSVあり：{len(ready)} / {len(cases)} ケース")
        show_all = st.sidebar.checkbox(
            "角度CSVのないケースも表示", value=not ready, key="detail_show_all",
            disabled=not ready,
        )
        options = cases if show_all or not ready else ready
        requested = st.session_state.get("detail_case")
        if requested not in options:
            if requested and requested not in cases:
                st.warning(
                    f"{requested} は初期方位カタログにありません。必要に応じてカタログを更新してください。"
                )
            elif requested and requested not in ready:
                st.caption("選択されていたケースに角度CSVがないため、取得済みケースに切り替えました。")
            st.session_state.detail_case = options[0]
        case = st.sidebar.selectbox(
            "解析ケース", options, key="detail_case",
            format_func=lambda case: case if angle_cases[case] else f"{case}（角度CSVなし）",
        )
        model = models[models.case == case].iloc[0]
        grains = pd.read_sql_query(
            "SELECT grain, variant, phi1, Phi, phi2 FROM grains WHERE stem=? ORDER BY grain",
            conn,
            params=(model.stem,),
        )
    angles = grains.iloc[:, 2:].to_numpy()
    initial = dict(zip(grains.grain, angles))
    deck = OUTPUT_DIR / f"{case}.k"
    st.caption(case)
    section = st.radio(
        "表示",
        ["極点図・GR/GOS", "初期極点図", "Taylor因子コンターマップ", "ND方向の検証"],
        horizontal=True,
    )
    if section in ("極点図・GR/GOS", "初期極点図"):
        single = st.sidebar.radio(
            "表示する極",
            ["(111) 面の極（1方位1点）", "{111} 面族の全極（1方位4点）"],
            index=1,
        ).startswith("(111)")
        overlay = st.sidebar.checkbox("弱点方位集合を重ねる")
        weak_xy = None
        if overlay:
            minimum, weak_xy = load_weak_poles(model.rho)
            st.caption(f"灰色の×：弱点方位候補（探索最小 M = {minimum:.5f}）")
    if section == "初期極点図":
        fig = pole_figure(angles, grains.variant, single=single, weak_xy=weak_xy)
        show_png(fig, "initial_" + case.replace("/", "_"))
        display = grains.copy()
        display.iloc[:, 2:] = np.rad2deg(angles)
        display.columns = ["Grain", "Variant", "φ₁ (°)", "Φ (°)", "φ₂ (°)"]
        st.dataframe(display, hide_index=True)
        return
    if section == "極点図・GR/GOS":
        files = angle_cases[case]
        if not files:
            st.info(f"{case} の角度CSVが未検出です。初期方位のみ表示します。")
            from src.dashboard.diamond_outputs import directories
            with st.expander("角度CSVの検索先"):
                for folder in directories(DIAMOND_OUTPUTS_DIR, case, "angles"):
                    st.code(str(folder))
                st.caption("ZIPの場合はCSVを展開してから再表示してください。")
        try:
            latest = files[max(files)] if files else None
            full_available = has_full_elements(
                deck, deck.stat().st_mtime_ns, latest, latest.stat().st_mtime_ns if latest else 0
            )
            scope = st.radio("GR/GOSの評価範囲", ["全要素", "上面要素"],
                             index=0 if full_available else 1, horizontal=True)
            top_only = scope == "上面要素"
            if files and not full_available:
                st.info("最新Stateに全要素の角度CSVがありません。旧CSVは上面要素モードで評価できます。")
            history, warnings = load_history(
                deck,
                deck.stat().st_mtime_ns,
                tuple((s, p, p.stat().st_mtime_ns) for s, p in files.items()),
                initial,
                top_only,
            )
        except (OSError, ValueError, TypeError) as exc:
            st.error(str(exc))
            return
        for warning in warnings:
            st.warning(warning)
        available = sorted(history)
        missing_states = sorted(set(range(1, max(available) + 1)) - set(available))
        if missing_states:
            st.caption(
                "未取得・無効なState: " + ", ".join(f"{s:02d}" for s in missing_states)
            )
        if st.session_state.get("detail_state") not in available:
            requested_state = st.session_state.get("detail_state")
            if requested_state is not None:
                st.warning(
                    f"State {requested_state:02d} の有効な角度データがないため、最新の利用可能Stateを表示します。"
                )
            st.session_state.detail_state = available[-1]
        state = (
            st.select_slider("State", options=available, key="detail_state")
            if len(available) > 1
            else available[0]
        )
        if len(available) == 1:
            st.caption(f"State {state:02d} のみ")
        chosen = st.multiselect(
            "表示する結晶粒",
            list(initial),
            default=list(initial),
            format_func=lambda g: f"Grain {g}",
        )
        cloud = st.checkbox(f"GOS：{scope}の極を散布", value=True)
        trajectory = st.checkbox("GR：粒平均方位の軌跡を表示", value=True)
        st.caption(
            "○ 初期平均、◆ 選択stateの平均、線・小点：平均方位の履歴、淡色点：選択stateの要素方位。FCC対称性で等価な方位を連続的に揃えています。(111) はその代表極であり、GR/GOS自体は投影距離ではなく3次元の方位差です。"
        )
        left, right = st.columns([3, 2])
        with left:
            fig = history_figure(
                history,
                state,
                chosen,
                single=single,
                cloud=cloud,
                trajectory=trajectory,
                weak_xy=weak_xy,
            )
            show_png(fig, f"poles_{case.replace('/', '_')}_{'surface' if top_only else 'all'}_state{state:02d}")
        with right:
            st.subheader("同じStateの表面マップ")
            surface_path = state_files(DIAMOND_OUTPUTS_DIR, case, "coords").get(state)
            if surface_path:
                try:
                    count, edges = boundaries(deck, deck.stat().st_mtime_ns)
                    image, lo, hi, missing, bound, saturated = render_surface(
                        surface_path,
                        surface_path.stat().st_mtime_ns,
                        None,
                        edges,
                        count,
                    )
                    st.image(image, width="stretch")
                    st.caption(f"絶対高さ Z　{bound[0]:.4f} ～ {bound[1]:.4f} µm ｜ 範囲外 {saturated:.1f}%")
                    if missing:
                        st.caption("節点数が一致しないため粒界なし")
                except (OSError, ValueError, RuntimeError, IndexError) as exc:
                    st.warning(str(exc))
            else:
                st.info("このStateの上面座標CSVはありません。")
            if surface_path:
                classes, records = read_db(label_db)
                st.caption("目視判定（分類画面と共通のデータベースに自動保存）")
                review_widgets(f"{case}/state{state:02d}", classes, records)
        st.caption(f"方位データ：{history[state].source}")
        st.dataframe(
            history[state].metrics,
            hide_index=True,
            column_config={
                "gr_deg": st.column_config.NumberColumn("GR (°)", format="%.4f"),
                "gos_deg": st.column_config.NumberColumn("GOS (°)", format="%.4f"),
            },
        )
        metrics = pd.concat(
            [v.metrics.assign(state=s, source=v.source, scope="surface" if top_only else "all") for s, v in history.items()],
            ignore_index=True,
        )
        st.caption(
            f"GR：State 01 の粒平均方位との差。GOS：選択Stateの粒平均方位に対する{scope}の方位差の算術平均。FCC対称性を考慮し、{scope}を等重みで評価（体積重みではありません）。"
        )
        shown = metrics[metrics.grain.isin(chosen)]
        for col, metric, title in zip(
            st.columns(2), ["gr_deg", "gos_deg"], ["GR (°)", "GOS (°)"]
        ):
            with col:
                st.subheader(title)
                if not shown.empty:
                    series = shown.pivot(index="state", columns="grain", values=metric)
                    st.line_chart(
                        series.reindex(range(1, max(available) + 1)).rename(
                            columns=lambda g: f"G{g}"
                        )
                    )
        st.download_button(
            "全StateのGR/GOSをCSVで保存",
            metrics.to_csv(index=False),
            file_name=f"orientation_{case.replace('/', '_')}_{'surface' if top_only else 'all'}.csv",
            mime="text/csv",
        )
        return
    try:
        mesh = top_mesh(deck)
        xyz, faces, grain_ids = mesh
        polygons = xyz[faces, :2]
        factors = pd.Series(taylor_factor(angles, model.rho), index=grains.grain)
    except (OSError, ValueError, IndexError) as exc:
        st.error(str(exc))
        return
    if section == "Taylor因子コンターマップ":
        st.subheader("未変形モデル上面の初期Taylor因子")
        map_col, min_col = st.columns([3, 2])
        with map_col:
            fig, ax = plt.subplots(figsize=(6, 5), layout="constrained")
            surface = PolyCollection(
                polygons * 1000, cmap="viridis", edgecolors="face", linewidths=0.35
            )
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
                ax.text(
                    *center,
                    f"G{gid}\n{factor:.3f}",
                    ha="center",
                    va="center",
                    bbox=dict(facecolor="white", alpha=0.85, edgecolor="none", pad=2),
                )
            fig.colorbar(
                surface,
                ax=ax,
                ticks=np.linspace(lower, upper, 5),
                format="%.4f",
                label="Initial Taylor factor M (case scale)",
            )
            ax.set(xlabel="RD (µm)", ylabel="TD (µm)", aspect="equal", title=case)
            png = BytesIO()
            fig.savefig(png, format="png", dpi=300)
            plt.close(fig)
            st.image(png.getvalue(), width="stretch")
            st.download_button(
                "コンターマップをPNGで保存",
                png.getvalue(),
                file_name="taylor_initial_" + case.replace("/", "_") + ".png",
                mime="image/png",
            )
        with min_col:
            st.subheader("全方位空間での探索最小値")
            st.dataframe(
                pd.DataFrame(
                    {
                        "ひずみ比 ρ": strain_ratios,
                        "最小 M": [load_weak_poles(r)[0] for r in strain_ratios],
                    }
                ),
                column_config={"最小 M": st.column_config.NumberColumn(format="%.5f")},
                hide_index=True,
            )

    if section == "ND方向の検証":
        from src.dashboard.diamond_nd import nd_prediction, relative_height

        st.subheader("初期方位から予測した板厚方向の収縮と上面の凹凸")
        m = st.number_input(
            "ひずみ速度感受性 m", 0.001, 1.0, 0.05, 0.005, format="%.3f"
        )
        try:
            nd, beta, weights = nd_prediction(angles, model.rho, m, mesh)
        except ValueError as error:
            st.error(str(error))
            return
        nd["Taylor_M"] = factors.to_numpy()
        st.caption(
            f"等応力・平面応力を仮定し、体積平均の Dyy/Dxx = {model.rho:g} に合わせた応力比 σyy/σxx = {beta:.5f}。"
            "χ は粒自身、K は体積平均変形速度テンソルの相当速度で −Dzz を規格化。"
        )
        st.write(
            "K が大きいほど ND に縮みやすく、height_score = 平均 K − 粒の K が正なら相対的に高くなると予測します。"
        )
        from src.dashboard.diamond_outputs import coordinate_files

        files = coordinate_files(DIAMOND_OUTPUTS_DIR, case)
        if files:
            path = st.selectbox(
                "CPFEM 上面座標",
                files,
                format_func=lambda p: p.stem.split("_")[-1],
                index=min(1, len(files) - 1),
            )
            try:
                coords = np.loadtxt(path, delimiter=",", ndmin=2)
                nd["height_um"] = relative_height(mesh, weights, coords)
            except (OSError, ValueError) as error:
                st.warning(str(error))
        else:
            st.info(
                f"上面座標 CSV が見つからないため初期予測のみ表示します。参照先 {DIAMOND_OUTPUTS_DIR} / {case}"
            )
        columns = ["height_score"]
        if "height_um" in nd:
            columns.append("height_um")
            st.caption(
                "height_um は粒平均の上面変位から上面全体の平均変位を引いた値（初期面積重み、µm）。"
                "板厚ひずみの直接測定ではありません。初期の変形状態で比較してください。"
            )
            if nd.height_um.std() > 1e-10 and nd.height_score.std() > 1e-10:
                r = nd.height_score.corr(nd.height_um)
                st.write(f"予測と相対高さの Pearson 相関（5粒、参考値）　{r:.3f}")
        for col, key in zip(st.columns(len(columns)), columns):
            fig, ax = plt.subplots(figsize=(5, 4), layout="constrained")
            values = nd.set_index("grain")[key]
            limit = max(values.abs().max(), 1e-10)
            field = PolyCollection(
                polygons * 1000,
                array=values.loc[grain_ids].to_numpy(),
                cmap="RdBu_r",
                edgecolors="face",
                clim=(-limit, limit),
            )
            ax.add_collection(field)
            ax.autoscale(tight=True)
            for gid, value in values.items():
                center = polygons[grain_ids == gid].mean(axis=(0, 1)) * 1000
                ax.text(
                    *center,
                    f"G{gid}\n{value:+.3g}",
                    ha="center",
                    va="center",
                    bbox=dict(facecolor="white", alpha=0.85, edgecolor="none", pad=2),
                )
            ax.set(xlabel="RD (µm)", ylabel="TD (µm)", aspect="equal", title=key)
            fig.colorbar(field, ax=ax)
            col.pyplot(fig)
            plt.close(fig)
        st.dataframe(nd, hide_index=True)
        st.download_button(
            "粒別の比較結果をCSVで保存",
            nd.assign(
                case=case, m=m, beta=beta, source=path.name if len(columns) == 2 else ""
            ).to_csv(index=False),
            file_name="nd_" + case.replace("/", "_") + ".csv",
        )


def show_png(fig, filename):
    png = BytesIO()
    fig.savefig(png, format="png", dpi=300, bbox_inches="tight")
    plt.close(fig)
    st.image(png.getvalue(), width="stretch")
    st.download_button(
        "極点図をPNGで保存",
        png.getvalue(),
        file_name=filename + ".png",
        mime="image/png",
    )
