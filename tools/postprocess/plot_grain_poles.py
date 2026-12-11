"""Plot a cubic {111} pole figure from Bunge Euler angles.

Run without arguments for the five example grains. For diamond orientation
CSVs (three headerless columns in radians), pass the path and --unit rad.
"""
import argparse
from src.dashboard.grain_poles import pole_figure

import matplotlib.pyplot as plt
import numpy as np


EXAMPLE = [
    (164.9, 48.7, 0.8),
    (172.4, 143.9, 185.2),
    (12.6, 124.0, 184.7),
    (342.9, 51.1, 16.7),
    (176.8, 129.8, 164.0),
]
VARIANTS = ["flipRDTD", "flipRD", "flipTD", "base", "flipRD"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", help="headerless phi1,Phi,phi2")
    parser.add_argument("--unit", choices=["deg", "rad"], default="deg",
                        help="input CSV unit (default: deg)")
    parser.add_argument("--output", help="save figure to this path")
    args = parser.parse_args()
    angles = np.asarray(EXAMPLE)
    if args.csv:
        angles = np.loadtxt(args.csv, delimiter=",", ndmin=2)
        if angles.shape[1] != 3 or not len(angles) or not np.isfinite(angles).all():
            parser.error("Expected three finite Euler angles per row.")
    if not args.csv or args.unit == "deg":
        angles = np.deg2rad(angles)

    fig = pole_figure(angles, None if args.csv else VARIANTS)
    if args.output:
        fig.savefig(args.output, dpi=300)
    else:
        plt.show()


if __name__ == "__main__":
    main()
