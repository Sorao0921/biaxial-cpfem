"""Transfer staged 2.5 data after verifying every copy. Never overwrite HDD files."""

import filecmp
import os
import shutil
from pathlib import Path

from src.config.pipeline_paths import OUTPUTS_DIR, RESULTS_DIR


def transfer(stage: Path, outputs: Path):
    if not stage.exists():
        return 0
    if stage.resolve().is_relative_to(
        outputs.resolve()
    ) or outputs.resolve().is_relative_to(stage.resolve()):
        raise ValueError("Source and destination must be independent")
    if not outputs.is_dir() or not any(outputs.glob("rho_*")):
        raise FileNotFoundError(f"Connect the research drive: {outputs}")
    entries = list(stage.rglob("*"))
    if any(p.is_symlink() for p in entries):
        raise ValueError("Unexpected symlink in staging directory")
    files = [p for p in entries if p.is_file()]
    for src in files:
        dst = outputs / src.relative_to(stage)
        if not dst.resolve().is_relative_to(outputs.resolve()):
            raise ValueError(dst)
        if dst.exists() and not filecmp.cmp(src, dst, shallow=False):
            raise FileExistsError(f"Conflicting HDD file: {dst}")
    for src in files:
        dst = outputs / src.relative_to(stage)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            with dst.open("xb") as writer:
                try:
                    with src.open("rb") as reader:
                        shutil.copyfileobj(reader, writer, 1024 * 1024)
                    writer.flush()
                    os.fsync(writer.fileno())
                except BaseException:
                    dst.unlink(missing_ok=True)
                    raise
            shutil.copystat(src, dst)
        if not filecmp.cmp(src, dst, shallow=False):
            raise IOError(f"Verification failed: {dst}")
    # A disconnected drive or a changed source must leave the local copy intact.
    filecmp.clear_cache()
    for src in files:
        if not filecmp.cmp(src, outputs / src.relative_to(stage), shallow=False):
            raise IOError(f"Source changed during transfer: {src}")
        src.unlink()
    for directory in sorted((p for p in entries if p.is_dir()), reverse=True):
        directory.rmdir()
    stage.rmdir()
    return len(files)


if __name__ == "__main__":
    print(
        "Verified and moved",
        transfer(RESULTS_DIR / "pending_outputs", OUTPUTS_DIR),
        "files",
    )
