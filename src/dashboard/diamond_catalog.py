"""SQLite snapshot of generated diamond models and their initial orientations."""
import sqlite3
from tempfile import NamedTemporaryFile
from pathlib import Path

from src.config.diamond_cases import CATALOG_SEEDS, ORIENTATION_DIR, OUTPUT_DIR
from src.config.pipeline_paths import DATABASE_DIR
from src.make_model_process.diamond_orientation import OrientationCase, read_manifest

import numpy as np

DB = DATABASE_DIR / "catalog/diamond_poles.db"


def build_catalog():
    manifest = read_manifest(ORIENTATION_DIR)
    grains = []
    cases = []
    stems = set()
    for record in manifest["records"]:
        seed, deg, texture, sample = (record[k] for k in ("seed", "degree", "texture", "sample"))
        if int(seed) not in CATALOG_SEEDS:
            continue
        case = OrientationCase(seed, deg, texture, sample)
        numbered = OrientationCase(seed, deg, texture, sample, numbered=True)
        csv = numbered.csv_path(ORIENTATION_DIR)
        if not csv.exists() and sample == 1:
            csv = case.csv_path(ORIENTATION_DIR)
        angles = np.loadtxt(csv, delimiter=",", ndmin=2)
        if angles.shape != (5, 3) or not np.allclose(angles, record["euler_rad"], atol=1e-12, rtol=0):
            raise ValueError(f"Manifest and orientation CSV disagree: {csv}")
        stem = csv.relative_to(ORIENTATION_DIR).with_suffix("").as_posix()
        stems.add(stem)
        for i, row in enumerate(angles):
            variant = manifest["variant_names"][int(record["variant_ids"][i]) - 1]
            grains.append((stem, i+1, str(variant), *row))

    for model in sorted(OUTPUT_DIR.glob("rho_*/seed_*/deg_*/*.k")):
        rho, seed, degree, _ = model.relative_to(OUTPUT_DIR).parts
        if int(seed[5:]) not in CATALOG_SEEDS:
            continue
        stem = model.relative_to(OUTPUT_DIR / rho).with_suffix("").as_posix()
        if stem not in stems:
            raise ValueError(f"Missing orientation for {model}")
        cases.append((float(rho[4:]), int(seed[5:]), float(degree[4:]), model.stem, stem))
    if not cases:
        raise ValueError(f"No diamond model files in {OUTPUT_DIR}")
    DB.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=DB.parent, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        conn = sqlite3.connect(path)
        try:
            with conn:
                conn.execute("CREATE TABLE models (rho REAL, seed INTEGER, degree REAL, name TEXT, stem TEXT, PRIMARY KEY(rho,seed,degree,name))")
                conn.execute("CREATE TABLE grains (stem TEXT, grain INTEGER, variant TEXT, phi1 REAL, Phi REAL, phi2 REAL, PRIMARY KEY(stem,grain))")
                conn.executemany("INSERT INTO models VALUES (?,?,?,?,?)", cases)
                conn.executemany("INSERT INTO grains VALUES (?,?,?,?,?,?)", grains)
        finally:
            conn.close()
        path.replace(DB)
    finally:
        path.unlink(missing_ok=True)
    return len(cases)


if __name__ == "__main__":
    print(f"{build_catalog()} models indexed in {DB}")
