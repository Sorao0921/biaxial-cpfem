"""Numerical equal-CRSS Taylor minima projected onto the cubic {111} pole figure."""
from itertools import permutations, product

import numpy as np
from scipy.optimize import differential_evolution
from scipy.spatial.transform import Rotation

from src.crystal_plasticity.taylor_factor import bunge_sample_to_crystal, taylor_factor


def weak_poles(rho):
    bounds = [(0, 2*np.pi), (0, np.pi), (0, 2*np.pi)]
    solutions = []
    for seed in range(8):
        result = differential_evolution(
            lambda x: taylor_factor(x.T, rho), bounds, seed=seed, vectorized=True,
            updating="deferred", tol=1e-9, maxiter=450, popsize=20, polish=False,
        )
        solutions.append(result)
    best = min(result.fun for result in solutions)
    # All cubic equivalents of the indexed (111) pole are the four plane axes.
    family = np.array([(x, y, 1) for x, y in product((-1, 1), repeat=2)]) / np.sqrt(3)
    poles = np.concatenate([family @ bunge_sample_to_crystal(r.x)
                            for r in solutions if r.fun <= best + 1e-7])
    d = np.diag([1., rho, -1.-rho])
    # M is invariant under D -> -D and specimen rotations preserving D.
    images = []
    for perm in permutations(range(3)):
        for signs in product((-1, 1), repeat=3):
            rot = np.eye(3)[list(perm)] * signs
            transformed = rot @ d @ rot.T
            if np.linalg.det(rot) > 0 and (np.allclose(transformed, d) or np.allclose(transformed, -d)):
                images.append(poles @ rot.T)
    xyz = np.concatenate(images)
    for axis in range(3):
        transverse = np.delete(np.diag(d), axis)
        if transverse[0] == transverse[1]:
            spin = np.arange(360)[:, None] * np.pi/180 * np.eye(3)[axis]
            xyz = (Rotation.from_rotvec(spin).as_matrix() @ xyz.T).transpose(0, 2, 1).reshape(-1, 3)
            break
    xyz[xyz[:, 2] < 0] *= -1
    xy = xyz[:, :2] / (1 + xyz[:, 2:])
    return best, np.unique(xy.round(4), axis=0)
