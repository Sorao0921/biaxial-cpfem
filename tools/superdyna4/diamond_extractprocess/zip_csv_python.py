"""Archive extracted Diamond CSVs using Python's standard zipfile module."""
import csv
import shutil
import time
import zipfile
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent
FIELDS = ("coordinates", "bunge_euler", "shear_strain")
LOG = ROOT / "zip_csv_pending.csv"


def snapshot(files):
    return {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in files}


def valid_zip(path, expected):
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        sizes = {entry.filename: entry.file_size for entry in entries}
        return (
            bool(entries)
            and len(sizes) == len(entries)
            and (not expected or sizes == {name: value[0] for name, value in expected.items()})
            and archive.testzip() is None
        )


def save_pending(pending):
    tmp = LOG.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(("case", "field", "zip", "status", "detail"))
        writer.writerows(pending.values())
    tmp.replace(LOG)


def archive_field(run, stem, target):
    files = sorted(run.glob(f"{stem}_state*.csv"))
    expected = snapshot(files)
    if target.exists():
        try:
            if valid_zip(target, expected):
                return "DONE", "existing ZIP verified"
        except (OSError, zipfile.BadZipFile, RuntimeError, ValueError):
            pass
    if not files:
        return "NO_CSV", "No matching CSV; extraction may be pending"
    temp = None
    try:
        with NamedTemporaryFile(dir=ROOT, suffix=".zip.tmp", delete=False) as stream:
            temp = Path(stream.name)
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
            for source in files:
                # Retry only the source that cannot be opened, not the whole ZIP.
                for attempt in range(3):
                    try:
                        handle = source.open("rb")
                        break
                    except OSError:
                        if attempt == 2:
                            raise
                        time.sleep(5)
                with handle, archive.open(source.name, "w", force_zip64=True) as entry:
                    shutil.copyfileobj(handle, entry, length=1024 * 1024)
        if snapshot(sorted(run.glob(f"{stem}_state*.csv"))) != expected:
            raise OSError("Source CSV set changed during compression")
        if not valid_zip(temp, expected):
            raise OSError("ZIP verification failed")
        temp.replace(target)
        return "DONE", "created"
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def main():
    jobs = {}
    pending = {}
    for case in sorted(ROOT.glob("seed_*/deg_*/*")):
        if not case.is_dir():
            continue
        run = case / "run"
        model = f"{case.name}_{case.parent.name}_{case.parent.parent.name}"
        for field in FIELDS:
            stem = f"{field}_{model}"
            target = ROOT / f"{stem}.zip"
            key = (str(case.relative_to(ROOT)), field, target.name)
            jobs[key] = (run, stem, target)
            pending[key] = (*key, "NOT_CHECKED", "")
    if not jobs:
        print("No Diamond cases found. Place the script in rho_*.")
        return 2
    save_pending(pending)
    # A second pass revisits failures after the other cases have been processed.
    for pass_number in (1, 2):
        for key in list(pending):
            if pass_number == 2 and pending[key][3] != "FAILED":
                continue
            try:
                status, detail = archive_field(*jobs[key])
            except (OSError, zipfile.BadZipFile, RuntimeError, ValueError) as exc:
                status, detail = "FAILED", str(exc)
            if status == "DONE":
                del pending[key]
            else:
                pending[key] = (*key, status, detail)
            print(f"[{pass_number}] {key[2]}: {status} - {detail}", flush=True)
            save_pending(pending)
    print(f"Finished: {len(jobs) - len(pending)}/{len(jobs)} verified; {len(pending)} pending")
    print(f"Pending log: {LOG}")
    return int(bool(pending))


if __name__ == "__main__":
    raise SystemExit(main())
