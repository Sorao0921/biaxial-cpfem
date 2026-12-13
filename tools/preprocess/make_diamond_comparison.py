"""Build paired seed 1 decks on one mesh. Run once from the pipeline project."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.config.diamond_cases import OUTPUT_DIR
from src.make_model_process.diamond_common_mesh import common_mesh
from tools.preprocess.make_diamond_square import generate_cases
from tools.preprocess.prepare_diamond_windows import deploy_runner

DEST = OUTPUT_DIR.with_name("diamond_comparison")


def main():
    xy, faces, labels = common_mesh()
    for name, ids in zip(("staircase", "straight"), labels.T):
        dest = DEST / name
        generate_cases(dest, xy, list(zip(ids, faces)))
        deploy_runner(dest)


if __name__ == "__main__":
    main()
