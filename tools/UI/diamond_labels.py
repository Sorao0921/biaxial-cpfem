from hashlib import sha256
from io import BytesIO

import streamlit as st
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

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


@st.cache_data(max_entries=512)
def render(source, modified, limit):
    x, y, z = surface(source)
    fig = Figure(figsize=(3.6, 3.25), dpi=110, layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    plot = ax.tripcolor(
        x, y, z, shading="gouraud", cmap="RdBu_r", vmin=-limit, vmax=limit
    )
    ax.set_aspect("equal")
    ax.set_axis_off()
    fig.colorbar(plot, ax=ax, shrink=0.85, label="µm", extend="both")
    buf = BytesIO()
    fig.savefig(buf, format="png")
    return buf.getvalue(), float(z.min()), float(z.max())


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
    data = catalog(DIAMOND_OUTPUTS_DIR, state)

st.title("表面マップの目視分類")
st.caption(
    "上面の高さ − 同じ面の節点平均（µm）　青＝低い側 ／ 赤＝高い側　右が +X、上が +Y"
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

if not trial:
    sb.download_button(
        "全判定をCSV出力", export(records, classes), "diamond_labels.csv", "text/csv"
    )
    if not data:
        st.info("このstateの上面座標CSVは未検出です。左側の「デモ」で操作を試せます。")
        st.code(
            str(DIAMOND_OUTPUTS_DIR)
            + "/rho_*/seed_*/deg_*/*/run/coordinates_*_stateXX.csv"
        )
        st.caption(
            "展開済みCSVを使用します。外付けHDDの接続とstateを確認し、ファイルを再検索してください。"
        )
        st.stop()
    reveal = sb.checkbox("解析条件と方位CSVの有無を表示")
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
limit = sb.number_input(
    "共通カラースケール ± µm", 0.001, value=1.0, step=0.1, format="%.3f"
)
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
        code = sha256(key.encode()).hexdigest()[:10]
        st.markdown(f"**{code}**　{status(key)}")
        if reveal:
            st.caption(key + ("　方位CSVあり" if angles else "　方位CSVなし"))
        try:
            img, lo, hi = render(
                source, 0 if trial else source.stat().st_mtime_ns, limit
            )
        except (OSError, ValueError, RuntimeError) as exc:
            st.error(f"読込不可　{exc}")
            continue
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
