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
    app = Path(__file__).resolve().parents[1] / "tools/UI/diamond.py"
    a = AppTest.from_file(str(app), default_timeout=30).run()
    assert any("**brass**" in m.value for m in a.markdown)
    assert any("ρ = 1 ｜ Seed 1 ｜ 5° ｜ State 13" in c.value for c in a.caption)
    a.multiselect[0].select("相対的な陥没").run()
    a.multiselect[0].select("一様な傾斜").run()
    a.text_input[0].input("test").run()
    b = AppTest.from_file(str(app), default_timeout=30).run()
    assert not b.exception
    assert b.multiselect[0].value == ["相対的な陥没", "一様な傾斜"]
    assert b.text_input[0].value == "test"
    classes, records = read_db(tmp_path / "theme1/diamond_labels.sqlite")
    row = pd.read_csv(BytesIO(export(records, classes + ["追加"]))).iloc[0]
    assert row.label_相対的な陥没 == 1 and row.label_相対的な突出 == 0 and pd.isna(row.label_追加)
    b.selectbox(key="mode"+key).select("判定保留").run()
    classes, records = read_db(tmp_path / "theme1/diamond_labels.sqlite")
    assert pd.isna(pd.read_csv(BytesIO(export(records, classes))).iloc[0].label_相対的な陥没)


def test_reorganize(tmp_path):
    from src.dashboard.diamond_outputs import FIELDS, coordinate_files, organize

    case = "rho_0/seed_1/deg_5/brass"
    for field, (_, prefix) in FIELDS.items():
        stem = prefix + "_brass_deg_5_seed_1"
        folder = tmp_path / f"diamond_rho_0_{field}" / stem
        folder.mkdir(parents=True)
        (folder / f"{stem}_state13.csv").write_text("1,2,3")
        folder.with_suffix(".zip").touch()
    for count in (6, 0):
        path, angle = scan(tmp_path, 13)[case + "/state13"]
        assert angle and coordinate_files(tmp_path, case) == [path]
        assert path.read_text() == "1,2,3"
        assert organize(tmp_path) == count
    assert path.parent.parent == tmp_path / "rho_0/rho_0_seed1/coords/rawdata"


def test_clean_zips(tmp_path):
    from zipfile import ZipFile
    from src.dashboard.diamond_outputs import clean_zips

    base = tmp_path / "rho_0/rho_0_seed1/coords"
    (base / "archives").mkdir(parents=True)
    folder = base / "rawdata/case"
    folder.mkdir(parents=True)
    archive = base / "archives/case.zip"
    with ZipFile(archive, "w") as z:
        z.writestr("a.csv", b"123")
        z.writestr("b.csv", b"456")
    (folder / "a.csv").write_bytes(b"123")
    assert clean_zips(tmp_path) == (0, [archive])
    (folder / "b.csv").write_bytes(b"457")
    assert clean_zips(tmp_path) == (0, [archive])
    (folder / "b.csv").write_bytes(b"456")
    assert clean_zips(tmp_path) == (1, [])
    assert not archive.exists() and (folder / "b.csv").read_bytes() == b"456"
    assert clean_zips(tmp_path) == (0, [])


def test_empty_archives(tmp_path):
    from src.dashboard.diamond_outputs import remove_empty_archives

    seed = tmp_path / "rho_0/rho_0_seed1"
    empty = seed / "coords/archives"
    full = seed / "angles/archives"
    raw = seed / "coords/rawdata"
    for folder in (empty, full, raw):
        folder.mkdir(parents=True)
    (full / "keep.zip").touch()
    assert remove_empty_archives(tmp_path) == 1
    assert not empty.exists() and full.exists() and raw.exists()
    assert remove_empty_archives(tmp_path) == 0


def test_shared_grain_edges():
    import numpy as np
    from src.dashboard.diamond_surface import grain_edges

    faces = np.array([[0, 1, 4, 3], [1, 2, 5, 4], [3, 4, 7, 6]])
    assert grain_edges(faces, [1, 2, 1]).tolist() == [[1, 4]]


def test_seed_split():
    from collections import Counter
    from src.dashboard.diamond_labels import split_for_case

    for n in (15, 20):
        groups = []
        for seed in range(1, n+1):
            labels = {split_for_case(f"rho_{r}/seed_{seed}/deg_{d}/{name}/state{state}")
                      for r in (0, 1) for d in (5, 25) for name in ("cube", "brass")
                      for state in ("01", "13")}
            assert len(labels) == 1
            groups.append(labels.pop())
        assert Counter(groups) == dict(train=3*n//5, val=n//5, test=n//5)


def test_catalog_seed_cutoff(tmp_path):
    records = {}
    for seed in (15, 16, 20):
        case = f"rho_0/seed_{seed}/deg_5/brass"
        folder = tmp_path / case / "run"
        folder.mkdir(parents=True)
        (folder / f"coordinates_brass_deg_5_seed_{seed}_state13.csv").touch()
        records[case + "/state13"] = dict(status="未評価", note="", labels=[], assessed=[])
    expected = ["rho_0/seed_15/deg_5/brass/state13"]
    assert list(scan(tmp_path, 13)) == expected
    assert pd.read_csv(BytesIO(export(records, []))).case_state.tolist() == expected
    assert len(records) == 3


def test_absolute_height_scale(tmp_path):
    from src.dashboard.diamond_labels import height_limits
    csv = tmp_path / "surface.csv"
    csv.write_text("".join(f"{i},0,{(6+i/100)/1000}\n" for i in range(101)))
    z = surface(csv, absolute=True)[2]
    assert z[0] == 6
    assert height_limits(z) == (6.05, 7.0)
    lo, hi = height_limits([7.0]*10)
    assert lo < 7 < hi
