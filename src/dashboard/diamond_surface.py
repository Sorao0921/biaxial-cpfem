"""Upper HEX8 faces of an undeformed diamond keyword model."""
import numpy as np


def top_mesh(path):
    nodes = {}
    elements = []
    section = ""
    with path.open() as deck:
        for line in deck:
            line = line.strip()
            if not line or line.startswith("$"):
                continue
            if line.startswith("*"):
                section = line.upper()
            elif section == "*NODE":
                nid, x, y, z, *_ = line.split()
                nodes[int(nid)] = (float(x), float(y), float(z))
            elif section == "*ELEMENT_SOLID":
                _, grain, *corners = map(int, line.split())
                elements.append((grain, corners))
    top = max(z for _, _, z in nodes.values())
    polygons, labels = [], []
    for grain, corners in elements:
        face = [n for n in corners if abs(nodes[n][2] - top) < 1e-12]
        if len(face) == 4:
            polygons.append(face)
            labels.append(grain)
    ids = sorted(n for n, xyz in nodes.items() if xyz[2] == top)
    faces = np.searchsorted(ids, polygons)
    return np.array([nodes[n] for n in ids]), faces, np.asarray(labels)


def read_top_faces(path):
    xyz, faces, labels = top_mesh(path)
    return xyz[faces, :2], labels
