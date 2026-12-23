import numpy as np
import pandas as pd
from scipy.spatial.transform import Rotation

from src.dashboard.diamond_orientation import (
    active, grain_mean, distance, orientation_history, pole_coordinates, CUBIC,
)
from src.dashboard.grain_poles import projected_poles
from src.dashboard.diamond_outputs import angle_files


def test_pole_convention():
    angles = np.array([.8, 1.1, 2.4])
    for single in (True, False):
        xy, _ = pole_coordinates(active(angles), single)
        np.testing.assert_allclose(xy, projected_poles(angles, single=single))


def test_cubic_equivalence_and_spread():
    anchor = active([.3, .7, .8])
    mean, _, gos = grain_mean(anchor @ CUBIC, anchor)
    assert distance(mean, anchor) < 1e-8
    assert gos < 1e-8
    rotations = Rotation.from_euler('z', [[-2], [2]], degrees=True).as_matrix()
    mean, _, gos = grain_mean(rotations @ anchor, anchor)
    assert distance(mean, anchor) < 1e-8
    assert abs(gos - 2) < 1e-8


def test_state_history(tmp_path):
    case = "rho_1/seed_5/deg_5/brass"
    root = tmp_path / case / "run"
    root.mkdir(parents=True)
    files = {}
    initial = {1: np.array([.5, .6, .7])}
    for state, degrees in [(1, [0, 0]), (2, [2, 4]), (4, [5, 5])]:
        p = root / f"bunge_euler_brass_deg_5_seed_5_state{state:02d}.csv"
        rows = [[2, 0, 0, 0], [1, 0, 0, 0]] if state == 1 else [
            [2, .5 + np.deg2rad(degrees[0]), .6, .7],
            [1, .5 + np.deg2rad(degrees[1]), .6, .7],
        ]
        pd.DataFrame(rows, columns=["element_id", "phi1", "Phi", "phi2"]).to_csv(p, index=False)
        files[state] = p
    assert angle_files(tmp_path, case) == files
    states, warnings = orientation_history(files, {1: 1, 2: 1}, initial)
    assert list(states) == [1, 2, 4]
    assert "all exported Euler angles are zero" in warnings[0]
    assert states[1].metrics.iloc[0].gr_deg == 0
    assert np.isclose(states[2].metrics.iloc[0].gr_deg, 3)
    assert np.isclose(states[2].metrics.iloc[0].gos_deg, 1)
    assert np.isclose(states[4].metrics.iloc[0].gr_deg, 5)
    assert np.isclose(states[4].metrics.iloc[0].gos_deg, 0)


def test_full_and_surface_angles(tmp_path):
    import pytest
    from src.dashboard.diamond_orientation import read_angles
    full = {1: 1, 2: 1, 3: 1}
    surface = {2: 1, 3: 1}
    initial = {1: np.array([.5, .6, .7])}
    files = {}
    for state, ids in [(2, [2, 3]), (3, [1, 2, 3])]:
        path = tmp_path / f"state{state}.csv"
        pd.DataFrame([[i, .5 + i * .01, .6, .7] for i in ids],
                     columns=["element_id", "phi1", "Phi", "phi2"]).to_csv(path, index=False)
        files[state] = path
    assert read_angles(files[3], full)[0].tolist() == [1, 2, 3]
    assert read_angles(files[3], surface, full)[0].tolist() == [2, 3]
    with pytest.raises(ValueError):
        read_angles(files[2], full)
    all_states, _ = orientation_history(files, full, initial, full)
    surface_states, _ = orientation_history(files, surface, initial, full)
    assert list(all_states) == [1, 3]
    assert list(surface_states) == [1, 2, 3]
    assert all_states[3].metrics.element_count.tolist() == [3]
    assert surface_states[3].metrics.element_count.tolist() == [2]
