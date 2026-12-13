"""Common XY mesh for the 1 µm staircase and equal-area straight boundary."""

import numpy as np

RADIUS = np.sqrt(56.0)


def cut_cell(a):
    """Cut a unit cell at x+y=a. Only the two cut edges acquire extra nodes."""
    o, x, far, y = (0, 0), (1, 0), (1, 1), (0, 1)
    u, v = (a, 0), (0, a)
    # Retain the cut corner and triangulate the pentagon symmetrically.
    return [
        (True, (o, u, v)),
        (False, (u, x, far)),
        (False, (u, far, v)),
        (False, (v, far, y)),
    ]


def common_mesh():
    points, faces, labels = {}, [], []
    for quadrant in range(4):

        def node(x, y):
            for _ in range(quadrant):
                x, y = -y, x
            key = (round(15 + x, 8), round(15 + y, 8))
            return points.setdefault(key, len(points) + 1)

        for i in range(15):
            for j in range(15):
                # Original centroid rule: i+j+1 <= 7.5.
                stair = i + j <= 6
                offset = RADIUS - i - j
                if 0 < offset < 1:
                    pieces = cut_cell(offset)
                elif 1 < offset < 2:
                    # Rotate by 180 degrees so the triangular corner is outside.
                    pieces = [
                        (not inside, [(1 - x, 1 - y) for x, y in polygon])
                        for inside, polygon in cut_cell(2 - offset)
                    ]
                else:
                    pieces = [(stair, [(0, 0), (1, 0), (1, 1), (0, 1)])]
                for inside, polygon in pieces:
                    faces.append([node(i + x, j + y) for x, y in polygon])
                    labels.append(
                        [1 if flag else quadrant + 2 for flag in (stair, inside)]
                    )
    xy, labels = np.array(list(points)), np.array(labels)
    areas = np.empty(len(faces))
    edges = []
    for i, face in enumerate(faces):
        p = xy[np.array(face) - 1]
        x, y = (np.roll(p, -1, axis=0) - p).T
        cross = x * np.roll(y, -1) - y * np.roll(x, -1)
        if cross.min() <= 0:
            raise ValueError("Inverted or degenerate face")
        areas[i] = cross[0] / 2 if len(face) == 3 else cross.mean()
        edges.extend(zip(face, face[1:] + face[:1]))
    for ids in labels.T:
        area = np.bincount(ids, weights=areas)
        if not np.allclose(area, [0, 112, 197, 197, 197, 197], atol=1e-6, rtol=0):
            raise ValueError(f"Unexpected grain areas: {area}")
    unique, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    exterior = (np.abs(xy[unique - 1] - 15) == 15).all(axis=1).any(axis=1)
    if not np.array_equal(counts, np.where(exterior, 1, 2)):
        raise ValueError("Nonconforming mesh")
    return xy, faces, labels
