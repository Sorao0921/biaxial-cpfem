"""Diamond surface annotations, independent of the renewable model catalog."""
import json
import sqlite3
from contextlib import closing

import numpy as np
import pandas as pd

DEFAULT = ["沈み込み", "隆起", "一様な傾斜", "局所的な谷", "局所的な山", "粒界付近の変形"]
PENDING, HOLD, FLAT, DONE = "未評価", "判定保留", "特徴なし", "分類済み"


def scan(root, state):
    cases = {}
    for path in root.glob(f"rho_*/seed_*/deg_*/*/run/coordinates_*_state{state:02d}.csv"):
        case = path.parent.parent.relative_to(root)
        _, seed, degree, name = case.parts
        suffix = f"{name}_{degree}_{seed}_state{state:02d}.csv"
        if path.name == "coordinates_" + suffix:
            cases[f"{case.as_posix()}/state{state:02d}"] = (
                path, path.with_name("bunge_euler_" + suffix).is_file())
    return dict(sorted(cases.items()))


def surface(source):
    if isinstance(source, int):
        i = source
        x, y = np.meshgrid(*[np.linspace(-1, 1, 31)] * 2)
        z = (i % 3 - 1)*.5*x + .08*y
        z += (-1)**i * (.25 + .14*(i % 4)) * np.exp(-9*((x-.3*np.sin(i))**2+y*y))
        return x.ravel(), y.ravel(), (z-z.mean()).ravel()
    xyz = np.loadtxt(source, delimiter=",", ndmin=2)
    if xyz.shape[1] != 3 or len(xyz) < 3 or not np.isfinite(xyz).all():
        raise ValueError("上面座標には有限な x,y,z の3列が必要です")
    x, y, z = xyz.T
    return x, y, (z-z.mean())*1000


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


def export(records, classes):
    rows = []
    for key, item in sorted(records.items()):
        row = dict(case_state=key, status=item["status"], note=item["note"],
                   labels=json.dumps(item["labels"], ensure_ascii=False))
        for label in classes:
            if item["status"] in (FLAT, DONE) and label in item["assessed"]:
                row["label_" + label] = int(label in item["labels"])
        rows.append(row)
    columns = ["case_state", "status", "note", "labels"] + ["label_" + c for c in classes]
    return pd.DataFrame(rows, columns=columns, dtype=object).to_csv(index=False).encode("utf-8-sig")
