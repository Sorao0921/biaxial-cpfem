import csv
from pathlib import Path

import pytest

from tools.superdyna4.diamond_extractprocess import diamond_common as common


@pytest.mark.parametrize("field", ["bunge_euler", "shear_strain"])
def test_reextract_surface_csv(tmp_path, monkeypatch, field):
    run = tmp_path / "seed_1/deg_5/cube/run"
    run.mkdir(parents=True)
    plot = run / "d3plot"
    plot.touch()
    output = run / f"{field}_cube_deg_5_seed_1_state02.csv"
    components = common.FIELDS[field]
    header = ["element_id", *components.values()]

    with output.open("w", newline="") as handle:
        csv.writer(handle).writerows([header, [3, *([0] * len(components))]])

    monkeypatch.setattr(common, "mesh_ids", lambda *args: ([9, 10], [3], [1, 2, 3]))
    calls = []

    def mock_run(command, cwd, check):
        calls.append(command)
        for hv in components:
            (cwd / f"{hv}.txt").write_text("1 0.1\n2 0.2\n3 0.3\n")

    monkeypatch.setattr(common.subprocess, "run", mock_run)
    common.extract(plot, 2, field)
    assert common.complete_element_csv(output, [1, 2, 3], components)
    assert len(calls) == 1
    common.extract(plot, 2, field)
    assert len(calls) == 1


def test_missing_elements_preserve_existing_csv(tmp_path, monkeypatch):
    run = tmp_path / "seed_1/deg_5/cube/run"
    run.mkdir(parents=True)
    plot = run / "d3plot"
    plot.touch()
    output = run / "bunge_euler_cube_deg_5_seed_1_state02.csv"
    previous = "element_id,phi1,Phi,phi2\n3,0,0,0\n"
    output.write_text(previous)
    monkeypatch.setattr(common, "mesh_ids", lambda *args: ([9, 10], [3], [1, 2, 3]))

    def mock_run(command, cwd, check):
        for hv in common.FIELDS["bunge_euler"]:
            (cwd / f"{hv}.txt").write_text("3 0.3\n")

    monkeypatch.setattr(common.subprocess, "run", mock_run)
    with pytest.raises(ValueError, match="found 1 of 3"):
        common.extract(plot, 2, "bunge_euler")
    assert output.read_text() == previous


def test_coordinates_still_top_only(tmp_path, monkeypatch):
    run = tmp_path / "seed_1/deg_5/cube/run"
    run.mkdir(parents=True)
    plot = run / "d3plot"
    plot.touch()
    monkeypatch.setattr(common, "mesh_ids", lambda *args: ([9, 10], [3], [1, 2, 3]))

    def mock_run(command, cwd, check):
        (cwd / "None.txt").write_text("*NODE\n1,0,0,0\n9,1,2,3\n10,4,5,6\n")

    monkeypatch.setattr(common.subprocess, "run", mock_run)
    common.extract(plot, 2, "coordinates")
    output = run / "coordinates_cube_deg_5_seed_1_state02.csv"
    with output.open() as handle:
        assert len(list(csv.reader(handle))) == 2


def test_standard_mesh_fallback(tmp_path):
    top_nodes, top_elements, all_elements = common.mesh_ids(tmp_path / "seed_1")
    assert len(top_nodes) == 961
    assert list(top_elements) == list(range(5401, 6301))
    assert list(all_elements) == list(range(1, 6301))
