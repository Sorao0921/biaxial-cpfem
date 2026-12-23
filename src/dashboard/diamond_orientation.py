"""Element orientation history, using cubic crystal symmetry."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial.transform import Rotation

from src.crystal_plasticity.taylor_factor import bunge_sample_to_crystal

# Active crystal-to-specimen orientations; cubic symmetry acts on the right.
CUBIC = Rotation.create_group("O").as_matrix()


def element_grains(deck: Path, *, top_only=True) -> dict[int, int]:
    """Map surface or all solid element IDs to part/grain IDs."""
    nodes, elements = {}, {}
    section = ""
    with deck.open() as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("$"):
                continue
            if line.startswith("*"):
                section = line.upper()
            elif section == "*NODE":
                nid, _, _, z, *_ = line.split()
                nodes[int(nid)] = float(z)
            elif section == "*ELEMENT_SOLID":
                eid, grain, *corners = map(int, line.split())
                elements[eid] = grain, set(corners)
    if not top_only:
        if not elements:
            raise ValueError(f"No solid elements in {deck}")
        return {eid: grain for eid, (grain, _) in elements.items()}
    if not nodes:
        raise ValueError(f"No nodes in {deck}")
    top = max(nodes.values())
    top_nodes = {nid for nid, z in nodes.items() if abs(z-top) < 1e-12}
    result = {eid: grain for eid, (grain, corners) in elements.items()
              if len(corners & top_nodes) >= 3}
    if not result:
        raise ValueError(f"No top-surface solid elements in {deck}")
    return result


def read_angles(path, mapping, full_mapping=None):
    frame = pd.read_csv(path)
    required = ["element_id", "phi1", "Phi", "phi2"]
    if not set(required).issubset(frame.columns) or frame.empty:
        raise ValueError(f"{path.name}: missing Euler columns or rows")
    ids = frame.element_id.to_numpy(dtype=float)
    if not np.isfinite(ids).all() or len(np.unique(ids)) != len(ids):
        raise ValueError(f"{path.name}: invalid or duplicate element IDs")
    supplied = set(ids)
    expected = set(mapping)
    if supplied != expected and (full_mapping is None or supplied != set(full_mapping)):
        raise ValueError(f"{path.name}: element IDs do not match the requested evaluation region")
    # A complete full-volume CSV can also be used for a surface-only analysis.
    frame = frame[frame.element_id.isin(expected)]
    ids = frame.element_id.to_numpy(dtype=float)
    if set(ids) != expected:
        raise ValueError(f"{path.name}: missing requested element IDs")
    grains = frame.element_id.map(mapping)
    angles = frame[required[1:]].to_numpy(dtype=float)
    if not np.isfinite(angles).all():
        raise ValueError(f"{path.name}: non-finite Euler angles")
    order = np.argsort(ids)
    return ids[order], grains.to_numpy(dtype=int)[order], angles[order]


def active(angles):
    return bunge_sample_to_crystal(angles).swapaxes(-1, -2)


def equivalents(matrices):
    return matrices[:, None] @ CUBIC[None]


def closest(candidates, reference):
    """Select symmetry equivalent closest to reference by maximizing trace."""
    score = np.einsum("nsij,ij->ns", candidates, reference)
    return candidates[np.arange(len(candidates)), score.argmax(axis=1)]


def distance(a, b):
    relative = np.swapaxes(a, -1, -2) @ b
    shape = relative.shape[:-2]
    return Rotation.from_matrix(relative.reshape(-1, 3, 3)).magnitude().reshape(shape) * 180 / np.pi


def grain_mean(matrices, anchor):
    """Iterative symmetry alignment and chordal rotation mean (equal element weights)."""
    candidates = equivalents(matrices)
    mean = anchor
    for _ in range(30):
        aligned = closest(candidates, mean)
        new = Rotation.from_matrix(aligned).mean().as_matrix()
        if distance(new, mean) < 1e-8:
            mean = new
            break
        mean = new
    mean = closest(equivalents(mean[None]), anchor)[0]
    aligned = closest(candidates, mean)
    return mean, aligned, float(distance(aligned, mean).mean())


@dataclass
class OrientationState:
    means: dict
    elements: dict
    metrics: pd.DataFrame
    source: str


def orientation_history(files, mapping, initial, full_mapping=None):
    """Return states and warnings. Initial is grain ID -> Bunge angles (rad).

    State 01 is from extracted data unless all Euler components are zero or
    unavailable; then use the known undeformed model orientations.
    """
    references = {g: active(a) for g, a in initial.items()}
    states, warnings = {}, []
    expected_ids = np.array(sorted(mapping))
    if set(mapping.values()) != set(references):
        raise ValueError("Model grain IDs disagree with initial orientations")
    previous = references.copy()
    reference = references.copy()
    for state in sorted({1, *files}):
        path = files.get(state)
        if state == 1:
            source = "Initial model orientations"
            ids = grains = angles = None
            if path is not None:
                try:
                    ids, grains, angles = read_angles(path, mapping, full_mapping)
                    if not np.any(angles):
                        warnings.append("State 01: all exported Euler angles are zero; using initial model orientations.")
                        angles = None
                except (OSError, ValueError, TypeError) as exc:
                    warnings.append(f"State 01: {exc}; using initial model orientations.")
            else:
                warnings.append("State 01 CSV missing; using initial model orientations.")
            if angles is None:
                means = references.copy()
                counts = {g: list(mapping.values()).count(g) for g in means}
                elements = {g: np.repeat(m[None], counts[g], axis=0) for g, m in means.items()}
                metrics = pd.DataFrame([dict(grain=g, element_count=counts[g],
                                             gr_deg=0., gos_deg=0.) for g in means])
                states[1] = OrientationState(means, elements, metrics, source)
                if ids is not None:
                    expected_ids = ids
                continue
        else:
            try:
                ids, grains, angles = read_angles(path, mapping, full_mapping)
                if not np.any(angles):
                    raise ValueError("all exported Euler angles are zero")
            except (OSError, ValueError, TypeError) as exc:
                warnings.append(f"State {state:02d}: {exc}")
                continue
        if set(grains) != set(references) or (expected_ids is not None and not np.array_equal(ids, expected_ids)):
            warnings.append(f"State {state:02d}: grain or element IDs do not match the reference; skipped.")
            if state == 1:
                # Do not silently use a malformed non-zero initial state.
                raise ValueError(warnings[-1])
            continue
        expected_ids = ids
        means, elements, rows = {}, {}, []
        matrices = active(angles)
        for g in references:
            mean, aligned, gos = grain_mean(matrices[grains == g], previous[g])
            if state == 1:
                reference[g] = mean
            gr = float(distance(closest(equivalents(mean[None]), reference[g])[0], reference[g]))
            means[g], elements[g] = mean, aligned
            rows.append(dict(grain=g, element_count=len(aligned), gr_deg=gr, gos_deg=gos))
        states[state] = OrientationState(means, elements, pd.DataFrame(rows), path.name)
        previous = means
    return states, warnings


def pole_coordinates(matrices, single=False):
    """Stereographic projection matching grain_poles.projected_poles."""
    poles = np.array([[1, 1, 1]] if single else
                     [[-1, -1, 1], [-1, 1, 1], [1, -1, 1], [1, 1, 1]]) / np.sqrt(3)
    xyz = np.asarray(matrices) @ poles.T
    xyz = xyz.swapaxes(-1, -2)
    signs = np.where(xyz[..., 2:3] < 0, -1, 1)
    xyz *= signs
    return xyz[..., :2] / (1 + xyz[..., 2:3]), signs[..., 0]


def history_figure(states, state, grains, *, single=False, cloud=True, trajectory=True, weak_xy=None):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 5.5), layout="constrained")
    ax.add_patch(plt.Circle((0, 0), 1, fill=False, color="black"))
    ax.axhline(0, color="0.85", lw=.6, zorder=0)
    ax.axvline(0, color="0.85", lw=.6, zorder=0)
    if weak_xy is not None:
        ax.scatter(*weak_xy.T, color="0.6", marker="x", s=10, label="Weak orientations")
    for g in grains:
        color = f"C{(g-1)%10}"
        selected = states[state]
        if cloud:
            xy, _ = pole_coordinates(selected.elements[g], single)
            ax.scatter(*xy.reshape(-1, 2).T, c=color, s=7, alpha=.18, linewidths=0)
        if trajectory:
            times = [s for s in states if s <= state]
            xy, signs = pole_coordinates(np.array([states[s].means[g] for s in times]), single)
            for k in range(len(times)-1):
                for j in range(xy.shape[1]):
                    # No artificial straight line across the equator or missing state.
                    if signs[k, j] == signs[k+1, j] and times[k+1] == times[k]+1:
                        ax.plot(*xy[k:k+2, j].T, color=color, lw=1.4)
            ax.scatter(*xy.reshape(-1, 2).T, color=color, s=12)
            ax.scatter(*xy[0].T, facecolors="none", edgecolors=color, s=55, linewidths=1.2)
        xy, _ = pole_coordinates(selected.means[g], single)
        row = selected.metrics.set_index("grain").loc[g]
        ax.scatter(*xy.T, color=color, s=58, marker="D", edgecolors="black", linewidths=.5,
                   label=f"G{g} | GR {row.gr_deg:.2f}° | GOS {row.gos_deg:.2f}°")
    ax.set(aspect="equal", xlim=(-1.15, 1.15), ylim=(-1.12, 1.15),
           title=f"{'(111)' if single else '{111}'} | State {state:02d}")
    ax.text(1.02, 0, "RD", va="center")
    ax.text(0, 1.02, "TD", ha="center")
    ax.axis("off")
    if grains or weak_xy is not None:
        ax.legend(loc="center left", bbox_to_anchor=(1, .5), fontsize=9)
    return fig
