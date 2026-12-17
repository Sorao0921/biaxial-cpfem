from pathlib import Path
from io import BytesIO

import pandas as pd
from streamlit.testing.v1 import AppTest

from src.config import pipeline_paths
from src.dashboard.diamond_labels import scan, read_db, export, surface


def test_review(tmp_path, monkeypatch):
    root = tmp_path / "outputs"
    monkeypatch.setattr(pipeline_paths, "DIAMOND_OUTPUTS_DIR", root)
    monkeypatch.setattr(pipeline_paths, "DATABASE_DIR", tmp_path)
    run = root / "rho_1/seed_1/deg_5/brass/run"
    run.mkdir(parents=True)
    suffix = "brass_deg_5_seed_1_state13.csv"
    coords = run / ("coordinates_" + suffix)
    coords.write_text("0,0,0.04\n1,0,0.039\n0,1,0.041\n1,1,0.04\n")
    assert not scan(root, 12)
    key = "rho_1/seed_1/deg_5/brass/state13"
    assert scan(root, 13)[key] == (coords, False)
    assert surface(coords)[2].round(4).tolist() == [0, -1, 1, 0]
    (run / ("bunge_euler_" + suffix)).touch()
    assert scan(root, 13)[key][1]
    app = Path(__file__).resolve().parents[1] / "tools/UI/diamond_labels.py"
    a = AppTest.from_file(str(app), default_timeout=30).run()
    a.multiselect[0].select("沈み込み").run()
    a.multiselect[0].select("一様な傾斜").run()
    a.text_input[0].input("test").run()
    b = AppTest.from_file(str(app), default_timeout=30).run()
    assert not b.exception
    assert b.multiselect[0].value == ["沈み込み", "一様な傾斜"]
    assert b.text_input[0].value == "test"
    classes, records = read_db(tmp_path / "theme1/diamond_labels.sqlite")
    row = pd.read_csv(BytesIO(export(records, classes + ["追加"]))).iloc[0]
    assert row.label_沈み込み == 1 and row.label_隆起 == 0 and pd.isna(row.label_追加)
    b.selectbox(key="mode"+key).select("判定保留").run()
    classes, records = read_db(tmp_path / "theme1/diamond_labels.sqlite")
    assert pd.isna(pd.read_csv(BytesIO(export(records, classes))).iloc[0].label_沈み込み)
