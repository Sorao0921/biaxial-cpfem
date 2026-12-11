import numpy as np
import pandas as pd
import pytest

from src.data_catalog.catalog import iter_files, scan
from tools.database import update
from tools.database.migrate_outputs import transfer


def test_incremental_refresh(tmp_path, monkeypatch):
    db = tmp_path / "database"
    outputs = tmp_path / "outputs"
    case = outputs / "rho_1/rho_1_seed1"
    root = case / "angles/grain_orientation_metrics/cube_sd2_seed1"
    root.mkdir(parents=True)
    (case / "eps_equivalent.csv").write_text("eps_eq\n0\n0.1\n0.2\n")
    csv = "element_count,gos_deg,grain_rotation_deg\n1,2,3\n2,4,6\n0,0,0\n"
    (root / "grain_metrics_cube_sd2_seed1_state01_to_state02.csv").write_text(csv)
    update.refresh(outputs, db)
    filename = db / "crystallography/orientation.parquet"
    row = pd.read_parquet(filename).iloc[0]
    assert (row.gos_deg_mean, row.gos_deg_std, row.eps_eq) == (3, 1, .1)
    calls = []
    original = update.summarize

    def track(kind, path):
        calls.append(path)
        return original(kind, path)

    monkeypatch.setattr(update, "summarize", track)
    new = root / "grain_metrics_cube_sd2_seed1_state01_to_state03.csv"
    new.write_text(csv)
    update.refresh(outputs, db)
    assert calls == [new]
    assert list(pd.read_parquet(filename).state) == [2, 3]
    new.write_text(csv.replace("1,2,3", "1,20,3"))
    update.refresh(outputs, db)
    assert calls == [new, new]
    assert list(pd.read_parquet(filename).gos_deg_mean) == [3, 12]


def test_plane_and_units(tmp_path):
    x, y = np.indices((113, 113)).reshape(2, -1)
    z = 3*x + 2*y + 0.001 * ((x+y) % 2)
    path = tmp_path / "height.csv"
    np.savetxt(path, np.column_stack([x, y, z]), delimiter=",")
    result = update.summarize("height", path)
    assert result == pytest.approx(dict(Sa_um=.5, Sq_um=.5, Sz_um=1))


def test_catalog_handles_external_outputs(tmp_path):
    root = tmp_path / "pipeline"
    root.mkdir()
    drive = tmp_path / "drive"
    drive.mkdir()
    link = root / "outputs"
    link.symlink_to(drive)
    (drive / "test.csv").write_text("x,y\n1,2\n")
    (root / "results").mkdir()
    (root / "results/test.csv").write_text("test")
    assert list(iter_files(root)) == [link / "test.csv"]
    drive.rename(tmp_path / "offline")
    with pytest.raises(FileNotFoundError):
        scan(root, root / "analysis.db")


def test_migration_rejects_conflicts(tmp_path):
    stage, drive = tmp_path / "stage", tmp_path / "drive"
    (drive / "rho_1").mkdir(parents=True)
    stage.mkdir()
    (stage / "a").write_bytes(b"abc")
    (drive / "a").write_bytes(b"def")
    with pytest.raises(FileExistsError):
        transfer(stage, drive)
    assert (stage / "a").read_bytes() == b"abc"
    assert (drive / "a").read_bytes() == b"def"
    (drive / "a").write_bytes(b"abc")
    (stage / "b").write_bytes(b"ok")
    assert transfer(stage, drive) == 2
    assert not stage.exists()
    assert (drive / "b").read_bytes() == b"ok"
