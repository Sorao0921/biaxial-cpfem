"""Diamond surface annotations, independent of the renewable model catalog."""
import json
import sqlite3
from contextlib import closing

import numpy as np
import pandas as pd

from src.config.diamond_cases import CATALOG_SEEDS
from src.dashboard.diamond_outputs import scan as scan

DEFAULT = ["相対的な陥没", "相対的な突出", "一様な傾斜", "局所的な谷", "局所的な山", "粒界付近の変形"]
PENDING, HOLD, FLAT, DONE = "未評価", "判定保留", "特徴なし", "分類済み"


def surface(source, *, absolute=False):
    if isinstance(source, int):
        i = source
        x, y = np.meshgrid(*[np.linspace(-1, 1, 31)] * 2)
        z = (i % 3 - 1)*.5*x + .08*y
        z += (-1)**i * (.25 + .14*(i % 4)) * np.exp(-9*((x-.3*np.sin(i))**2+y*y))
        return x.ravel(), y.ravel(), (z + 7 if absolute else z-z.mean()).ravel()
    xyz = np.loadtxt(source, delimiter=",", ndmin=2)
    if xyz.shape[1] != 3 or len(xyz) < 3 or not np.isfinite(xyz).all():
        raise ValueError("上面座標には有限な x,y,z の3列が必要です")
    x, y, z = xyz.T
    return x, y, (z if absolute else z-z.mean())*1000


def height_limits(z):
    lower, upper = np.percentile(z, [5, 100])
    # Flat surfaces still need strictly increasing contour levels.
    if upper - lower < 1e-10:
        return float(upper - 0.005), float(upper + 0.005)
    return float(lower), float(upper)


def read_db(path):
    if not path.exists():
        return DEFAULT.copy(), {}
    with closing(sqlite3.connect(path)) as db:
        data = {k: json.loads(v) for k, v in db.execute("SELECT key,value FROM review")}
    return data.pop("classes", DEFAULT.copy()), data


def save(path, changes):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS review(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.executemany("INSERT OR REPLACE INTO review VALUES (?,?)",
                       [(k, json.dumps(v, ensure_ascii=False)) for k, v in changes.items()])


def split_for_case(key):
    """Keep every load, texture, spread and state of a seed in one split."""
    seed = int(key.split("/")[1].removeprefix("seed_"))
    return ("train", "train", "train", "val", "test")[(seed - 1) % 5]


def export(records, classes):
    rows = []
    for key, item in sorted(records.items()):
        if int(key.split("/")[1].removeprefix("seed_")) not in CATALOG_SEEDS:
            continue
        row = dict(case_state=key, split=split_for_case(key), status=item["status"], note=item["note"],
                   labels=json.dumps(item["labels"], ensure_ascii=False))
        for label in classes:
            if item["status"] in (FLAT, DONE) and label in item["assessed"]:
                row["label_" + label] = int(label in item["labels"])
        rows.append(row)
    columns = ["case_state", "split", "status", "note", "labels"] + ["label_" + c for c in classes]
    return pd.DataFrame(rows, columns=columns, dtype=object).to_csv(index=False).encode("utf-8-sig")
