import numpy as np
import pytest

from src.dashboard.diamond_nd import nd_prediction, relative_height


def test_column_weights_and_relative_displacement():
    xyz = np.array([[x, y, .04] for y in (0, 1) for x in (0, 1, 3)])
    mesh = xyz, np.array([[0, 1, 4, 3], [1, 2, 5, 4]]), np.array([1, 2])
    table, beta, weights = nd_prediction(np.zeros((2, 3)), 1, .05, mesh)
    np.testing.assert_allclose(table.area_fraction, [1/3, 2/3])
    np.testing.assert_allclose(table.K_ND, 1)
    np.testing.assert_allclose(table.height_score, 0, atol=1e-12)
    coords = xyz.copy()
    coords[:, 2] += .001*xyz[:, 0] - .005
    np.testing.assert_allclose(relative_height(mesh, weights, coords), [-1, .5])
    with pytest.raises(ValueError):
        relative_height(mesh, weights, coords[:-1])
