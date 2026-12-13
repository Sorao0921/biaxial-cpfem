"""Build seed 1 comparison decks with a conforming, equal-area square prism."""

import io
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.config.diamond_cases import (
    DEGREES,
    KEYWORDS_DIR,
    OUTPUT_DIR,
    PARTSMAT_DIR,
    TEXTURES,
)
from src.make_model_process.diamond_five_grain import write_diamond_node_set
from src.make_model_process.diamond_keywordset import (
    prepare_boundary,
    validate_keywordset,
    validate_material_links,
)
from src.make_model_process.keyword_output import write_output
from tools.preprocess.merge_all_diamond import (
    RHOS,
    build_paths,
    read_fragment,
    render_deck,
    write_deck,
)

DEST = OUTPUT_DIR.with_name("diamond_square_models")


def cross_section():
    # Micrometres. The original 30 x 30 grid assigns 112 cells to grain 1.
    r = np.sqrt(112 / 2)
    m = r / 2
    points, cells = {}, []

    def block(pid, corners, nx, ny):
        a, b, c, d = np.array(corners)
        grid = {}
        for j, v in enumerate(np.linspace(0, 1, ny + 1)):
            for i, u in enumerate(np.linspace(0, 1, nx + 1)):
                p = (1 - v) * ((1 - u) * a + u * b) + v * ((1 - u) * d + u * c)
                # Merge coincident block edges at the precision written to the deck.
                xy = tuple(np.round(p + 15, 8))
                grid[i, j] = points.setdefault(xy, len(points) + 1)
                if i and j:
                    cells.append(
                        (
                            pid,
                            (
                                grid[i - 1, j - 1],
                                grid[i, j - 1],
                                grid[i, j],
                                grid[i - 1, j],
                            ),
                        )
                    )

    block(1, [(r, 0), (0, r), (-r, 0), (0, -r)], 12, 12)
    for pid in range(2, 6):

        def rotate(x, y):
            for _ in range(pid - 2):
                x, y = -y, x
            return x, y

        for corners, nx, ny in [
            ([(r, 0), (15, 0), (15, 6), (m, m)], 9, 6),
            ([(m, m), (15, 6), (15, 15), (6, 15)], 9, 9),
            ([(0, r), (m, m), (6, 15), (0, 15)], 6, 9),
        ]:
            block(pid, [rotate(*p) for p in corners], nx, ny)

    xy = np.array(list(points))
    faces = np.array([face for _, face in cells])
    vertices = xy[faces - 1]
    edges = np.roll(vertices, -1, axis=1) - vertices
    x, y = edges.transpose(2, 0, 1)
    jac = x * np.roll(y, -1, axis=1) - y * np.roll(x, -1, axis=1)
    if jac.min() <= 0 or not np.isclose(jac.mean(axis=1).sum(), 900):
        raise ValueError("Invalid quadrilateral orientation or total area")
    pairs = np.stack((faces, np.roll(faces, -1, axis=1)), axis=-1).reshape(-1, 2)
    unique, counts = np.unique(np.sort(pairs), axis=0, return_counts=True)
    exterior = (np.abs(xy[unique - 1] - 15) == 15).all(axis=1).any(axis=1)
    if not np.array_equal(counts, np.where(exterior, 1, 2)):
        raise ValueError("Nonconforming mesh")
    for pid in range(2, 6):
        part_nodes = [
            set(faces[[j == part for j, _ in cells]].ravel()) for part in (1, pid)
        ]
        shared = list(part_nodes[0] & part_nodes[1])
        distance = np.abs(xy[np.array(shared) - 1] - 15).sum(axis=1)
        if len(shared) != 13 or not np.allclose(
            distance, np.sqrt(56), atol=2e-8, rtol=0
        ):
            raise ValueError(f"Invalid interface with part {pid}")
    return xy, cells


def write_partset(path, xy, cells):
    n = len(xy)
    parts = {pid: set() for pid in range(1, 6)}
    deck = io.StringIO()
    deck.write("*KEYWORD\n")
    if any(len(face) == 3 for _, face in cells):
        # ESORT=1 sorts wedges into formulation 15 within the same grain part.
        deck.write("*CONTROL_SOLID\n$#   esort\n         1\n")
    deck.write("*ELEMENT_SOLID\n")
    for k in range(7):
        for i, (pid, face) in enumerate(cells, 1):
            ids = [node + layer * n for layer in (k, k + 1) for node in face]
            if len(face) == 3:
                # LS-DYNA wedge: rectangular base, repeated apex nodes 5 and 6.
                a, b, c, at, bt, ct = ids
                ids = [b, a, at, bt, c, c, ct, ct]
            parts[pid].update(ids)
            row = [k * len(cells) + i, pid, *ids]
            deck.write("".join(f"{value:8d}" for value in row) + "\n")
    deck.write("*NODE\n")
    xyz = np.array([(x, y, k) for k in range(8) for x, y in xy])
    for nid, point in enumerate(xyz / 1000, 1):
        deck.write(
            f"{nid:8d}" + "".join(f"{v:16.11f}" for v in point) + "       0       0\n"
        )
    for axis, coords in enumerate(xyz.T):
        for side, bound in enumerate((coords.min(), coords.max())):
            name = "XYZ"[axis] + ("MIN", "MAX")[side]
            write_diamond_node_set(
                deck, 101 + 2 * axis + side, name, np.flatnonzero(coords == bound) + 1
            )
    for pid in range(2, 6):
        shared = sorted(parts[1] & parts[pid])
        write_diamond_node_set(
            deck, 299 + pid, f"INTERFACE_CENTER_TO_PART_{pid}", shared
        )
    path.write_text(deck.getvalue() + "*END\n")


def generate_cases(dest, xy, cells):
    with TemporaryDirectory() as tmp:
        partset = Path(tmp) / "square.k"
        write_partset(partset, xy, cells)
        for rho in RHOS:
            jobs = [
                build_paths(rho, 1, deg, KEYWORDS_DIR, PARTSMAT_DIR, dest)
                for deg in DEGREES
            ]
            boundary = Path(tmp) / f"boundary_{rho:g}.k"
            prepare_boundary(jobs[0].boundary, partset, boundary)
            case = jobs[0]
            body = render_deck(
                [case.control, boundary, case.section, case.curve, partset]
            )
            info = validate_keywordset(body)
            write_output(case.keywordset, body.encode(), reuse_existing=True)
            for job in jobs:
                for texture in TEXTURES:
                    mat = job.partsmat_dir / f"partsmat_{texture}.k"
                    validate_material_links(read_fragment(mat), info)
                    write_deck(
                        job.merged_dir / f"{texture}.k",
                        [job.keywordset, mat],
                        reuse_existing=True,
                    )
            print(
                f"Verified {len(jobs) * len(TEXTURES)} cases in {case.keywordset.parent}"
            )


def main():
    generate_cases(DEST, *cross_section())


if __name__ == "__main__":
    main()
