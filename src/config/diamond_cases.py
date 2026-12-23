"""Shared defaults for five-grain orientation, material and merge stages."""
SEEDS = list(range(1, 51))
CATALOG_SEEDS = range(1, 16)  # Analysis only; keep model generation independent.
DEGREES = [5, 15, 25]
TEXTURES = ['cube', 'goss', 'brass', 'copper', 's']
SAMPLES_PER_SEED = 1
VARIANT_SAMPLING = 'balanced'

from src.config.pipeline_paths import DIAMOND_INPUTS_DIR, DIAMOND_MODELS_DIR
ORIENTATION_DIR = DIAMOND_INPUTS_DIR / 'orientation'
PARTSMAT_DIR = DIAMOND_INPUTS_DIR / 'partsmat'
KEYWORDS_DIR = DIAMOND_INPUTS_DIR / 'keywords'
OUTPUT_DIR = DIAMOND_MODELS_DIR
