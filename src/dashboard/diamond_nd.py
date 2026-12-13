"""Initial Sachs response and relative surface height for columnar grains."""
import numpy as np
import pandas as pd

from src.crystal_plasticity.stress_response import (
    initial_stress_response, stress_ratio_for_strain_ratio,
)


def nd_prediction(angles, rho, m, mesh):
    xyz, faces, labels = mesh
    # Integrate bilinear nodal fields on each reference quad via 2x2 Gauss points.
    x, y = xyz[faces, :2].transpose(2, 0, 1)
    a = np.array([-1, 1, 1, -1])
    b = np.array([-1, -1, 1, 1])
    weights = np.zeros(faces.shape)
    for u, v in zip(a / np.sqrt(3), b / np.sqrt(3)):
        du = a * (1 + b*v) / 4
        dv = b * (1 + a*u) / 4
        jac = (x @ du)*(y @ dv) - (x @ dv)*(y @ du)
        if np.any(jac <= 0):
            raise ValueError("Invalid top face ordering")
        weights += jac[:, None] * ((1 + a*u)*(1 + b*v)/4)
    ids = np.arange(1, len(angles)+1)
    if not np.array_equal(np.unique(labels), ids):
        raise ValueError("Grain IDs disagree with initial orientations")
    # All columns have the same thickness.
    area = np.bincount(labels, weights.sum(axis=1))[1:]
    beta = stress_ratio_for_strain_ratio(angles, rho, m, area)
    response = initial_stress_response(angles, beta, m, area)
    k = response["k"]
    table = pd.DataFrame({"grain": ids, "area_fraction": area/area.sum(),
                          "chi_ND": response["chi"], "K_ND": k,
                          "height_score": np.average(k, weights=area)-k})
    return table, beta, weights


def relative_height(mesh, weights, coords):
    xyz, faces, labels = mesh
    if coords.shape != xyz.shape or not np.isfinite(coords).all():
        raise ValueError("上面座標の行数・列数または数値を確認してください")
    dz = (coords[:, 2]-xyz[:, 2])*1000
    area = np.bincount(labels, weights.sum(axis=1))[1:]
    integral = np.bincount(labels, (weights*dz[faces]).sum(axis=1))[1:]
    return integral/area - integral.sum()/area.sum()
