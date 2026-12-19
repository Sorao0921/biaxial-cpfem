from io import BytesIO

import numpy as np
import streamlit as st
from matplotlib.collections import LineCollection
from matplotlib.colors import ListedColormap
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from src.config.diamond_cases import OUTPUT_DIR
from src.dashboard.diamond_surface import top_mesh, grain_edges
from src.config.pipeline_paths import DATABASE_DIR, DIAMOND_OUTPUTS_DIR
from src.dashboard.diamond_labels import (
    DEFAULT,
    DONE,
    FLAT,
    HOLD,
    PENDING,
    export,
    read_db,
    save,
    scan,
    surface,
)

DB = DATABASE_DIR / "theme1" / "diamond_labels.sqlite"
st.set_page_config(page_title="Theme 1 | 表面マップ", layout="wide")


@st.cache_data(ttl=120)
def catalog(root, state):
    return scan(root, state)


@st.cache_data(max_entries=1024)
def boundaries(deck, modified):
    xyz, faces, labels = top_mesh(deck)
    return len(xyz), grain_edges(faces, labels)


@st.cache_data(max_entries=512)
def render(source, modified, limit, edges=None, count=None):
    x, y, z = surface(source)
    fig = Figure(figsize=(3.6, 3.25), dpi=110, layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    # LS-PrePost style fringe bands. Interpolate heights before assigning colors.
    cmap = ListedColormap([
        "#0000ff", "#0071ff", "#00e3ff", "#00ffaa", "#00ff39",
        "#39ff00", "#aaff00", "#ffe300", "#ff7100", "#ff0000",
    ])
    levels = np.linspace(-limit, limit, cmap.N + 1)
    plot = ax.tricontourf(x, y, z, levels=levels, cmap=cmap, extend="both")
    missing = edges is not None and count != len(x)
    if edges is not None and not missing:
        segments = np.column_stack((x, y))[edges]
        ax.add_collection(LineCollection(segments, colors="black", linewidths=1.1,
                                         capstyle="round", zorder=5))
    ax.set_aspect("equal")
    ax.set_axis_off()
    bar = fig.colorbar(plot, ax=ax, shrink=0.90, ticks=levels, drawedges=True,
                       extendrect=True, extendfrac=0, format="%.3g")
    bar.ax.set_title("µm", fontsize=9)
    bar.ax.tick_params(labelsize=8, length=2)
    bar.dividers.set_linewidth(0.35)
    buf = BytesIO()
    fig.savefig(buf, format="png")
    return buf.getvalue(), float(z.min()), float(z.max()), missing


@st.cache_data(show_spinner="全ケースの高さ分布を集計中…")
def scale_stats(sources):
    values = []
    for source in sources:
        try:
            values.append(np.abs(surface(source)[2]))
        except (ValueError, OSError):
            continue
    if not values:
        return 0.5, 0
    heights = np.concatenate(values)
    bound = max(0.001, float(np.percentile(heights, 97)))
    step = 0.5 * 10 ** np.floor(np.log10(bound))
    limit = round(round(bound / step) * step, 6)
    return limit, float(np.mean(heights > limit) * 100)


sb = st.sidebar
sb.header("Theme 1  /  Diamond")
trial = sb.radio("データ", ["解析結果", "デモ（合成データ）"]) != "解析結果"
reveal = False
if trial:
    classes, records = st.session_state.setdefault("trial_data", (DEFAULT.copy(), {}))
    st.warning("合成マップです。判定はこのセッション内だけに保持します。")
    data = {f"demo/{i + 1:02d}": (i, False) for i in range(12)}
else:
    classes, records = read_db(DB)
    state = sb.number_input("State", 1, value=13)
    if sb.button("ファイルを再検索"):
        catalog.clear()
        render.clear()
        scale_stats.clear()
    from src.dashboard.diamond_outputs import clean_zips, organize, remove_empty_archives

    with sb.expander("HDDのフォルダ整理"):
        st.caption("展開済みCSVと全ファイルの内容が一致したZIPと、空になったarchivesフォルダを削除します。")
        group = st.button("Polycrystalと同じ階層に整理して重複ZIPを削除")
        if st.button("重複ZIPと空のarchivesを削除") or group:
            try:
                if group:
                    count = organize(DIAMOND_OUTPUTS_DIR)
                    st.success(f"{count} 件を移動しました")
                bar = st.progress(0, text="ZIPとCSVを照合中")
                removed, kept = clean_zips(DIAMOND_OUTPUTS_DIR, bar.progress)
                folders = remove_empty_archives(DIAMOND_OUTPUTS_DIR)
                bar.empty()
                st.success(f"archives削除 {folders} 件 ／ ZIP削除 {removed} 件 ／ 保留 {len(kept)} 件")
                if kept:
                    st.text("\n".join(map(str, kept)))
            except (ValueError, OSError) as error:
                st.error(str(error))
            finally:
                catalog.clear()
    data = catalog(DIAMOND_OUTPUTS_DIR, state)

st.title("表面マップの目視分類")
st.caption(
    "上面の高さ − 同じ面の節点平均（µm）　低い側から 青 → 水色 → 緑 → 黄 → 赤（10段階）　右が +X、上が +Y"
)
with sb.expander("分類項目を編集"):
    st.caption(
        "1行に1項目。外した項目の過去の判定は保持します。改名は新項目として扱います。"
    )
    with st.form(f"classes_{trial}"):
        lines = st.text_area(
            "観察項目", "\n".join(classes), height=185, key=f"names_{trial}"
        )
        if st.form_submit_button("項目を反映"):
            updated = list(
                dict.fromkeys(s.strip() for s in lines.splitlines() if s.strip())
            )
            if updated:
                if trial:
                    st.session_state.trial_data = updated, records
                else:
                    save(DB, {"classes": updated})
                st.rerun()
            else:
                st.error("1項目以上入力してください")

sources = tuple(v[0] for v in data.values())
if not trial:
    sb.download_button(
        "全判定をCSV出力", export(records, classes), "diamond_labels.csv", "text/csv"
    )
    if not data:
        st.info("このstateの上面座標CSVは未検出です。左側の「デモ」で操作を試せます。")
        st.code(
            str(DIAMOND_OUTPUTS_DIR)
            + "/rho_*/rho_*_seed*/coords/rawdata/coordinates_*/coordinates_*_stateXX.csv"
        )
        st.caption(
            "展開済みCSVを使用します。外付けHDDの接続とstateを確認し、ファイルを再検索してください。"
        )
        st.stop()
    reveal = sb.checkbox("条件で絞り込み・方位CSVの有無を表示")
    if reveal:
        for idx, title in enumerate(["ひずみ比", "Seed", "方位偏差", "Texture / case"]):
            choices = sb.multiselect(title, sorted({k.split("/")[idx] for k in data}))
            if choices:
                data = {k: v for k, v in data.items() if k.split("/")[idx] in choices}


def status(k):
    item = records.get(k)
    if not item:
        return PENDING
    if item["status"] in (FLAT, DONE) and set(classes) - set(item["assessed"]):
        return "追加項目あり"
    return item["status"]


done = sum(status(k) in (FLAT, DONE) for k in data)
st.progress(done / max(len(data), 1), text=f"判定完了 {done} / {len(data)} 件")
st.caption(
    "各マップの判定とメモは自動保存。観察項目は複数選択できます。保留・未評価は学習用の列が空欄になります。"
)
choice = sb.selectbox("判定状況", ["すべて", PENDING, HOLD, "追加項目あり", DONE, FLAT])
if sb.checkbox("Stateごとに共通範囲を自動設定", value=True):
    limit, clipped = scale_stats(sources)
    sb.caption(f"全ケース共通 ±{limit:g} µm（1段 {limit/5:g} µm）"
               f"　範囲外の節点 {clipped:.1f}% は両端の色で表示")
else:
    limit = sb.number_input("共通カラースケール ± µm", 0.001, value=0.5, step=0.05, format="%.3f")
show_edges = sb.checkbox("粒界を表示", value=True) if not trial else False
cols = sb.slider("列数", 2, 6, 4)
size = sb.selectbox("1ページの表示数", [12, 24, 48, 96, "全件"])
keys = [k for k in data if choice == "すべて" or status(k) == choice]
if not keys:
    st.info("条件に合うマップはありません。")
    st.stop()
if size != "全件":
    page = sb.number_input("ページ", 1, (len(keys) - 1) // size + 1, 1)
    keys = keys[(page - 1) * size : page * size]


def update(k, field):
    item = records.get(k, dict(labels=[], note="", status=PENDING, assessed=[])).copy()
    if field == "note":
        item["note"] = st.session_state["note" + k]
    else:
        selected = st.session_state["labels" + k]
        mode = st.session_state["mode" + k]
        if field == "labels":
            mode = DONE if selected else PENDING
            st.session_state["mode" + k] = mode
        elif mode in (FLAT, PENDING):
            selected = []
            st.session_state["labels" + k] = []
        if mode == DONE and not selected:
            mode = PENDING
            st.session_state["mode" + k] = mode
        item.update(labels=selected, status=mode, assessed=classes)
    if trial:
        st.session_state.trial_data[1][k] = item
    else:
        save(DB, {k: item})


for i, key in enumerate(keys):
    if i % cols == 0:
        columns = st.columns(cols)
    source, angles = data[key]
    with columns[i % cols].container(border=True):
        if trial:
            st.markdown(f"**デモ {key.split('/')[-1]}**　{status(key)}")
        else:
            rho, seed, degree, name, state_id = key.split("/")
            st.markdown(f"**{name}**　{status(key)}")
            st.caption(f"ρ = {rho[4:]} ｜ Seed {seed[5:]} ｜ {degree[4:]}° ｜ State {state_id[5:]}")
        if reveal:
            st.caption(key + ("　方位CSVあり" if angles else "　方位CSVなし"))
        edges = None
        if show_edges:
            deck = OUTPUT_DIR / (key.rsplit("/", 1)[0] + ".k")
            try:
                count, edges = boundaries(deck, deck.stat().st_mtime_ns)
            except (ValueError, OSError, IndexError):
                st.caption("対応メッシュを取得できないため粒界なし")
        try:
            img, lo, hi, missing = render(
                source, 0 if trial else source.stat().st_mtime_ns, limit, edges, count if edges is not None else None
            )
        except (OSError, ValueError, RuntimeError) as exc:
            st.error(f"読込不可　{exc}")
            continue
        if missing:
            st.caption("節点数が一致しないため粒界なし")
        st.image(img, width="stretch")
        st.caption(f"{lo:+.3f} ～ {hi:+.3f} µm")
        old = records.get(key, {"labels": [], "note": "", "status": PENDING})
        options = list(dict.fromkeys(classes + old["labels"]))
        for field in ("labels", "note"):
            st.session_state.setdefault(field + key, old[field])
        st.session_state.setdefault("mode" + key, old["status"])
        st.multiselect(
            "観察項目",
            options,
            key="labels" + key,
            on_change=update,
            args=(key, "labels"),
        )
        modes = [PENDING, DONE, FLAT, HOLD]
        st.selectbox(
            "判定", modes, key="mode" + key, on_change=update, args=(key, "mode")
        )
        st.text_input("メモ", key="note" + key, on_change=update, args=(key, "note"))
        if status(key) == "追加項目あり":
            st.button(
                "追加項目も確認済み",
                key="confirm" + key,
                on_click=update,
                args=(key, "mode"),
            )
