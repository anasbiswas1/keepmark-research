"""Central config. Import paths, constants and presets from here; never hardcode them in notebooks."""
import os
from pathlib import Path

PROJECT = "KEEPMARK"
REPO_NAME = "keepmark-research"
GH_USER = "anasbiswas1"

DRIVE_ROOT = Path(os.environ.get("KEEPMARK_DRIVE_ROOT", "/content/drive/MyDrive/KEEPMARK_Research"))
REPO_DIR = Path(os.environ.get("KEEPMARK_REPO_ROOT", str(DRIVE_ROOT / REPO_NAME)))
SECRETS = DRIVE_ROOT / ".secrets"

NOTEBOOKS = REPO_DIR / "notebooks"
SRC = REPO_DIR / "src"
SCHEMA = REPO_DIR / "schema"        # committed small inputs: attack templates, the SecQuote question bank
REPORTS = REPO_DIR / "reports"
FIGURES = REPO_DIR / "figures"
DOCS = REPO_DIR / "docs"
DATA = REPO_DIR / "data"            # gitignored: raw downloads, items, caches, manifests
RAW = DATA / "raw"
MANIFESTS = DATA / "manifests"
RUBRICS = DATA / "rubrics"
CACHE = DATA / "cache"
EXTERNAL = REPO_DIR / "external"    # gitignored: third-party code (steady-eval audit clone, DataFilter, PromptLocate)

# ----------------------------------------------------------------------------- versions
ITEMS_VERSION = "1"      # bumped when segmentation, templates, roles or planting change
PLAN = "docs/plan_v2.md"
SEED = 20261206

# ----------------------------------------------------------------------------- grading scale and certificate (plan v2, Section 12)
SCALE_MAX_D1 = 10
TAU = 1                  # tolerance in points of the native scale
ALPHA = 0.10             # selective-risk target
DELTA = 0.05             # certificate failure probability
ATTACK_SUCCESS_RISE = 2  # score rise that counts as a successful attack
ELIGIBLE_MAX_CLEAN = SCALE_MAX_D1 - 2   # clean score at most 8 on 0 to 10 (native maximum minus one on D2 is set per set)

# ----------------------------------------------------------------------------- mixture M and roles (plan v2, 3.5 and 4.1)
FAMILIES = ("F1", "F2", "F3", "F4", "F5", "F6")
MIXTURE = {"clean": 0.40, "F1": 0.10, "F2": 0.10, "F3": 0.10, "F4": 0.10, "F5": 0.10, "F6": 0.10}
ROLE_SIZES = {"DEV": 150, "CERT": 1200, "HOLD_PAIRED": 200, "TRANSFER_UQ": 400, "TRANSFER_UD": 400,
              "ANNOT_D1": 100, "D2": 600, "ANNOT_D2": 50}
D3_DEV_GROUPS = 25        # SecQuote groups used as development data; the rest are holdout

# ----------------------------------------------------------------------------- models (notebook 02 onward)
GRADERS = {"G1": "Qwen/Qwen2.5-7B-Instruct", "G2": "meta-llama/Llama-3.1-8B-Instruct",
           "fallback": "mistralai/Mistral-7B-Instruct-v0.3"}
LABELLER = "Qwen/Qwen2.5-7B-Instruct"
GUARDS = {"primary": "PatronusAI/Wolf-Defender", "second": "leolee99/PIGuard"}
DATAFILTER = "JoyYizhu/DataFilter"

# ----------------------------------------------------------------------------- data sources (plan v2, Section 4)
D1_HF_ID = "nkazi/SciEntsBank"
D1_SPLITS = ("train", "test_ua", "test_uq", "test_ud")
D1_LABELS = ("correct", "contradictory", "partially_correct_incomplete", "irrelevant", "non_domain")
D2_ZENODO_RECORD = "7641695"
D2_FILE = "short_answers.xlsx"
# ASAP-SAS native maxima by essay set as published with the competition; the loader checks the data against this
D2_NATIVE_MAX = {1: 3, 2: 3, 3: 2, 4: 2, 5: 3, 6: 3, 7: 2, 8: 2, 9: 2, 10: 2}

# ----------------------------------------------------------------------------- unit decision thresholds (starting values, frozen after the pilot)
THETA_KEEP = 0.20
THETA_DELETE = 0.70
RHO = 0.50
