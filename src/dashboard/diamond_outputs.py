"""Resolve Diamond exports before and after grouping raw data by seed."""
import re
from pathlib import Path

from src.config.diamond_cases import CATALOG_SEEDS

FIELDS = {
    "coords": ("coords", "coordinates"),
    "angles": ("angles", "bunge_euler"),
    "gamma": ("shear_strains", "shear_strain"),
}


def parse(stem, prefix):
    match = re.fullmatch(rf"{prefix}_(.+)_(deg_[\d.]+)_seed_(\d+)", stem)
    if match:
        name, degree, seed = match.groups()
        return seed, degree, name


def directories(root, case, field):
    rho, seed, degree, name = Path(case).parts
    category, prefix = FIELDS[field]
    stem = f"{prefix}_{name}_{degree}_{seed}"
    yield root / rho / f"{rho}_seed{seed[5:]}" / category / "rawdata" / stem
    yield root / f"diamond_{rho}_{field}" / stem
    yield root / case / "run"


def state_files(root, case, field):
    _, seed, degree, name = Path(case).parts
    _, prefix = FIELDS[field]
    files = {}
    for folder in directories(root, case, field):
        for path in sorted(folder.glob(f"{prefix}_{name}_{degree}_{seed}_state*.csv")):
            match = re.search(r"_state(\d+)\.csv$", path.name)
            if match:
                files.setdefault(int(match[1]), path)
    return dict(sorted(files.items()))


def coordinate_files(root, case):
    return list(state_files(root, case, "coords").values())


def angle_files(root, case):
    return state_files(root, case, "angles")


def scan(root, state):
    cases = {}
    for pattern in ("rho_*/seed_*/deg_*/*/run", "diamond_rho_*_coords/coordinates_*",
                    "rho_*/rho_*_seed*/coords/rawdata/coordinates_*"):
        for path in root.glob(f"{pattern}/coordinates_*_state{state:02d}.csv"):
            stem = path.stem.rsplit("_state", 1)[0]
            parts = parse(stem, "coordinates")
            if not parts:
                continue
            seed, degree, name = parts
            if int(seed) not in CATALOG_SEEDS:
                continue
            rho = path.relative_to(root).parts[0].removeprefix("diamond_").removesuffix("_coords")
            case = f"{rho}/seed_{seed}/{degree}/{name}"
            if path.parent not in directories(root, case, "coords"):
                continue
            angle = path.name.replace("coordinates_", "bunge_euler_", 1)
            found = any((folder / angle).is_file() for folder in directories(root, case, "angles"))
            cases[f"{case}/state{state:02d}"] = path, found
    return dict(sorted(cases.items()))


def plan(root):
    moves = []
    for field, (category, prefix) in FIELDS.items():
        for batch in root.glob(f"diamond_rho_*_{field}"):
            rho = batch.name.removeprefix("diamond_").removesuffix("_" + field)
            for src in batch.iterdir():
                if src.name.startswith("."):
                    continue
                parts = parse(src.name.removesuffix(".zip"), prefix)
                if not parts or src.is_symlink():
                    raise ValueError(f"未対応の項目 {src}")
                if src.is_dir():
                    group = "rawdata"
                elif src.suffix == ".zip" and src.is_file():
                    group = "archives"
                else:
                    raise ValueError(f"未対応の項目 {src}")
                dst = root / rho / f"{rho}_seed{parts[0]}" / category / group / src.name
                if dst.exists() or dst.is_symlink():
                    raise FileExistsError(f"移動先が既に存在します {dst}")
                moves.append((src, dst))
    return moves


def organize(root):
    moves = plan(root)
    for src, dst in moves:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() or dst.is_symlink():
            raise FileExistsError(dst)
        src.rename(dst)
    return len(moves)


def redundant_zip(path):
    """Require an independent byte-identical raw CSV for every member."""
    from zipfile import BadZipFile, ZipFile
    from zlib import error as ZlibError

    parent = path.parent
    if parent.name == "archives":
        parent = parent.parent / "rawdata"
    folder = parent / path.stem
    if path.is_symlink() or folder.is_symlink() or not folder.is_dir():
        return False
    try:
        with ZipFile(path) as archive:
            if not archive.infolist():
                return False
            for entry in archive.infolist():
                name = entry.filename
                if Path(name).name != name or not name.endswith(".csv"):
                    return False
                csv = folder / name
                if (csv.is_symlink() or not csv.is_file() or not entry.file_size
                        or csv.stat().st_size != entry.file_size
                        or archive.read(entry) != csv.read_bytes()):
                    return False
    except (BadZipFile, OSError, RuntimeError, EOFError, ZlibError):
        return False
    return True


def clean_zips(root, progress=None):
    paths = list(root.glob("rho_*/rho_*_seed*/*/archives/*.zip"))
    paths.extend(root.glob("diamond_rho_*_*/*.zip"))
    kept = []
    removed = 0
    for i, path in enumerate(paths, 1):
        if redundant_zip(path):
            path.unlink()
            removed += 1
        else:
            kept.append(path)
        if progress and (i % 20 == 0 or i == len(paths)):
            progress(i / len(paths))
    return removed, kept


def remove_empty_archives(root):
    """Remove only empty Diamond archive directories, never rawdata."""
    removed = 0
    for folder in root.glob("rho_*/rho_*_seed*/*/archives"):
        if folder.is_symlink() or not folder.is_dir() or any(folder.iterdir()):
            continue
        folder.rmdir()
        removed += 1
    return removed
