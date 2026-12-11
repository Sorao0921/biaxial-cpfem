"""Shared extraction routines for the diamond mesh."""
import csv
import re
import subprocess
from pathlib import Path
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


def read_surface(path, coordinates):
    ids = TOP_NODES if coordinates else TOP_ELEMENTS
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
        tables = [read_surface(path, not components) for path in paths]
        staged = work / output.name
        with staged.open("w", encoding="utf-8", newline="") as target:
            writer = csv.writer(target)
            if components:
                writer.writerow(["element_id", *components.values()])
                for eid in TOP_ELEMENTS:
                    writer.writerow([eid, *(table[eid][0] for table in tables)])
            else:
                writer.writerows(tables[0][nid] for nid in TOP_NODES)
        staged.replace(output)
    print(output)


def run_field(field):
    plots = sorted(ROOT.glob("seed_*/deg_*/*/run/d3plot"))
    if not plots:
        raise SystemExit(f"No diamond run/d3plot under {ROOT}")
    for plot in plots:
        for state in range(1, 14):
            extract(plot, state, field)
