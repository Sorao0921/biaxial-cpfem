"""Refresh compact local tables from an attached outputs volume."""
import argparse
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd

from src.config.pipeline_paths import DATABASE_DIR, OUTPUTS_DIR, PREDICTIONS_DIR, RESULTS_DIR
from src.dashboard.catalog import scan_outputs

KEY = ["rho", "seed", "texture", "sd", "state"]
TABLES = {"height": "roughness/surface_metrics", "orientation": "crystallography/orientation",
          "taylor": "crystallography/taylor_factor"}


def save(frame, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        tmp = Path(temp.name)
    try:
        frame.to_parquet(tmp, index=False)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def summarize(kind, path):
    if kind == "height":
        xyz = np.loadtxt(path, delimiter=",", usecols=(-3, -2, -1))
        if xyz.shape != (113 * 113, 3) or not np.isfinite(xyz).all():
            raise ValueError(f"Invalid central surface: {path}")
        x, y, z = xyz.T
        design = np.column_stack((x, y, np.ones_like(z)))
        coef, _, rank, _ = np.linalg.lstsq(design, z, rcond=None)
        if rank != 3:
            raise ValueError(f"Degenerate surface: {path}")
        h = (z - design @ coef) * 1000
        return dict(Sa_um=np.abs(h).mean(), Sq_um=np.sqrt(np.mean(h*h)), Sz_um=np.ptp(h))
    cols = ["gos_deg", "grain_rotation_deg"] if kind == "orientation" else ["taylor_factor"]
    frame = pd.read_csv(path, usecols=["element_count", *cols])
    values = frame.loc[frame.element_count > 0, cols]
    if values.empty or not np.isfinite(values.to_numpy()).all():
        raise ValueError(f"Invalid grain data: {path}")
    return {f"{col}_{stat}": value for col in cols for stat, value in
            (("mean", values[col].mean()), ("std", values[col].std(ddof=0)))}


def refresh(outputs=OUTPUTS_DIR, db=DATABASE_DIR, force=False):
    if not outputs.is_dir():
        raise FileNotFoundError(f"Connect the outputs drive: {outputs}")
    strains = {}
    for path in outputs.glob("rho_*/rho_*_seed*/eps_equivalent.csv"):
        pair = float(path.parts[-3][4:]), int(path.parts[-2].split("_seed")[-1])
        frame = pd.read_csv(path)
        frame.columns = frame.columns.str.strip().str.lower()
        for state, value in enumerate(frame.eps_eq, 1):
            if not np.isfinite(value) or value < 0:
                raise ValueError(path)
            strains[(*pair, state)] = value
    if not strains:
        raise ValueError("Missing eps_equivalent.csv")
    records = scan_outputs(outputs)
    for kind, name in TABLES.items():
        path = db / (name + ".parquet")
        old = {} if force or not path.exists() else pd.read_parquet(path).set_index(KEY).to_dict("index")
        rows = []
        changed = 0
        for r in records:
            if ("taylor" if r.kind == "initial" else r.kind) != kind:
                continue
            if kind == "height" and r.source != "edge_dropped":
                continue
            stat = r.path.stat()
            meta = dict(source=str(r.path.relative_to(outputs)), size=stat.st_size, mtime_ns=stat.st_mtime_ns)
            values = old.get(r.case_key, {})
            if not all(values.get(k) == v for k, v in meta.items()):
                values = summarize(kind, r.path)
                changed += 1
            rows.append({**dict(zip(KEY, r.case_key)), **values, **meta,
                         "eps_eq": strains.get((r.rho, r.seed, r.state), np.nan)})
            if len(rows) % 500 == 0:
                print(kind, len(rows), flush=True)
        if not outputs.is_dir():
            raise OSError("Drive disconnected during update")
        if rows:
            frame = pd.DataFrame(rows)
            missing = frame.eps_eq.isna().sum()
            if missing:
                print(f"{kind}: {missing} rows without matching eps_eq (kept with null strain)")
            save(frame, path)
        print(kind, len(rows), "recalculated", changed, flush=True)
    save(pd.DataFrame([(*k, v) for k, v in strains.items()],
                      columns=["rho", "seed", "state", "eps_eq"]), db / "roughness/strain.parquet")


def publish(db=DATABASE_DIR):
    bands = db / "roughness/band_energies.csv"
    if bands.exists():
        save(pd.read_csv(bands), bands.with_suffix(".parquet"))
    contributions = RESULTS_DIR / "contributions/case_coefficients.csv"
    if contributions.is_file():
        save(pd.read_csv(contributions), db / "mechanism/contributions.parquet")
    for folder, filename, target in [
        ("initial_taylor_state13", "correlations_by_case", "mechanism/correlations"),
        ("initial_fourway_state13", "evaluation", "prediction/model_comparison"),
        ("initial_height_state13", "evaluation", "prediction/height_metrics"),
        ("valley_origins_state02_five_models", "metrics", "prediction/valley_metrics"),
        ("neighbor_height_state13", "evaluation", "prediction/neighbor_height"),
        ("sachs_equilibrium_state13", "evaluation", "prediction/sachs_equilibrium"),
    ]:
        for root in (PREDICTIONS_DIR, RESULTS_DIR / "pending_outputs/predictions"):
            source = root / folder / (filename + ".csv")
            if source.is_file():
                save(pd.read_csv(source), db / (target + ".parquet"))
                break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Recompute even unchanged files")
    parser.add_argument("--catalog", action="store_true", help="Also refresh the SQLite readiness catalog")
    args = parser.parse_args()
    refresh(force=args.force)
    publish()
    if args.catalog:
        from src.data_catalog.catalog import scan, ROOT, DEFAULT_DATABASE
        print(scan(ROOT, DEFAULT_DATABASE, fingerprint=False))


if __name__ == "__main__":
    main()
