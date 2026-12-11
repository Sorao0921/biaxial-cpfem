from itertools import product

import numpy as np
import matplotlib.pyplot as plt


def projected_poles(angles, *, single=False):
    """Rotate crystal poles into specimen coordinates and project from -ND."""
    a, b, c = angles
    def rz(t):
        return np.array([[np.cos(t), -np.sin(t), 0],
                         [np.sin(t), np.cos(t), 0], [0, 0, 1]])

    rx = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)],
                   [0, np.sin(b), np.cos(b)]])
    poles = np.array([[1, 1, 1]]) if single else np.array([(x, y, 1) for x, y in product((-1, 1), repeat=2)])
    xyz = poles @ (rz(a) @ rx @ rz(c)).T / np.sqrt(3)
    xyz[xyz[:, 2] < 0] *= -1
    return xyz[:, :2] / (1 + xyz[:, 2:3])


def pole_figure(angles, variants=None, *, single=False, weak_xy=None):
    fig, ax = plt.subplots(figsize=(7, 5), layout="constrained")
    ax.add_patch(plt.Circle((0, 0), 1, fill=False))
    if weak_xy is not None:
        ax.scatter(*weak_xy.T, color="0.45", marker="x", s=13, linewidths=0.7,
                   label="Weak orientations", zorder=1)
    for i, row in enumerate(angles):
        xy = projected_poles(row, single=single)
        label = f"Grain {i + 1}"
        if variants is not None:
            label += f" ({variants[i]})"
        ax.scatter(*xy.T, label=label, s=36, zorder=2)
    ax.set(aspect="equal", xlim=(-1.13, 1.18), ylim=(-1.08, 1.14),
           title="(111) pole per grain" if single else "{111} pole figure")
    ax.text(1.02, 0, "RD", va="center")
    ax.text(0, 1.02, "TD", ha="center")
    ax.axis("off")
    ax.legend(loc="center left", bbox_to_anchor=(1, 0.5))
    return fig
