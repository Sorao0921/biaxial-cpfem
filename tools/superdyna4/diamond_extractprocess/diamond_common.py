"""Shared extraction routines for the diamond mesh."""
import csv
import re
import subprocess
from pathlib import Path
from functools import lru_cache
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
LSPREPOST = Path(r"C:\Program Files\LSTC\LS-PrePost 4.9\lsprepost4.9_x64.exe")

# initmesh_diamond.k: 30 x 30 x 7 bricks, numbered layer by layer.
TOP_NODES = range(6728, 7689)
TOP_ELEMENTS = range(5401, 6301)
FIELDS = {
    "coordinates": {},
    "bunge_euler": {201: "phi1", 202: "Phi", 203: "phi2"},
    "shear_strain": {
        115: "accumulated_shear_strain_total",
        **{102 + i: f"accumulated_shear_strain_slip{i:02d}" for i in range(1, 13)},
    },
}


@lru_cache(maxsize=4)
def surface_ids(seed):
    # Both mesh families are extruded, numbered layer by layer.
    deck = seed / "keywordset.k"
    if not deck.is_file():
        deck = next(seed.glob("deg_*/*/model.k"), None)
    if deck is None:
        if seed.parent.parent.name in {"staircase", "straight"}:
            raise FileNotFoundError(f"Missing keywordset.k or model.k under {seed}")
        return TOP_NODES, TOP_ELEMENTS
    nodes, solids = {}, {}
    key = ""
    with deck.open(encoding="utf-8", errors="replace") as source:
        for line in source:
            line = line.strip()
            if not line or line.startswith("$"):
                continue
            if line.startswith("*"):
                key = line.upper()
            elif key == "*NODE":
                row = line.split()
                nodes[int(row[0])] = float(row[3])
            elif key == "*ELEMENT_SOLID":
                row = list(map(int, line.split()))
                # Sorted wedge has its triangular top at slots 3,4,7.
                wedge = row[6] == row[7] and row[8] == row[9]
                solids[row[0]] = [row[4], row[5], row[8]] if wedge else row[6:10]
    z = max(nodes.values())
    top = {nid for nid, value in nodes.items() if value == z}
    elements = sorted(eid for eid, face in solids.items() if top.issuperset(face))
    if not elements:
        raise ValueError(f"No top solid faces in {deck}")
    return sorted(top), elements


def read_surface(path, coordinates, ids):
    ids = set(ids)
    values = {}
    in_nodes = False
    with path.open(encoding="utf-8", errors="replace") as source:
        for line in source:
            line = line.strip()
            if line.startswith("*"):
                in_nodes = line.upper().split()[0] == "*NODE"
                continue
            if coordinates and not in_nodes:
                continue
            parts = re.split(r"[,\s]+", line)
            if len(parts) < (4 if coordinates else 2):
                continue
            try:
                ident = float(parts[0])
            except ValueError:
                continue
            if ident in ids:
                columns = parts[1:4] if coordinates else parts[1:2]
                values[int(ident)] = tuple(float(x.replace("D", "E").replace("d", "e")) for x in columns)
    if len(values) != len(ids):
        raise ValueError(f"{path}: found {len(values)} of {len(ids)} required surface IDs")
    return values


def extract(plot, state, field):
    run = plot.parent
    texture = run.parent.name
    degree = run.parents[1].name
    seed = run.parents[2].name
    stem = f"{field}_{texture}_{degree}_{seed}_state{state:02d}"
    output = run / (stem + ".csv")
    if output.exists():
        return
    components = FIELDS[field]
    with TemporaryDirectory(dir=run) as directory:
        work = Path(directory)
        commands = [f'openc d3plot "{plot}"', "ac", f"state {state};"]
        paths = []
        for hv in components or [None]:
            path = work / f"{hv}.txt"
            paths.append(path)
            if hv is None:
                options = "1 0 1 0 1 0 0 0 0 0 0 0 0 0 1.000000 0 0"
            else:
                commands.extend([f"fringe {1000 + hv}", "pfringe"])
                options = "1 0 1 0 0 0 0 1 0 0 0"
            commands.append(f'output "{path}" {state} {options}')
        cfile = work / "extract.cfile"
        cfile.write_text("\n".join(commands + ["exit", ""]), encoding="utf-8")
        subprocess.run([str(LSPREPOST), f"c={cfile}", "-nographics"], cwd=work, check=True)
        top_nodes, top_elements = surface_ids(run.parents[2])
        ids = top_elements if components else top_nodes
        tables = [read_surface(path, not components, ids) for path in paths]
        staged = work / output.name
        with staged.open("w", encoding="utf-8", newline="") as target:
            writer = csv.writer(target)
            if components:
                writer.writerow(["element_id", *components.values()])
                for eid in top_elements:
                    writer.writerow([eid, *(table[eid][0] for table in tables)])
            else:
                writer.writerows(tables[0][nid] for nid in top_nodes)
        staged.replace(output)
    print(output)


def run_field(field):
    plots = sorted(ROOT.glob("seed_*/deg_*/*/run/d3plot"))
    if not plots:
        raise SystemExit(f"No diamond run/d3plot under {ROOT}")
    for plot in plots:
        for state in range(1, 14):
            extract(plot, state, field)
