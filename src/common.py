#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Shared configuration loader and constants for the revision (round 2) scripts.

Scripts are run from the repository root (e.g. `python src/water_balance/huc12_balance.py`),
so they import this module after adding `src/` to the path:

    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from common import load_config, data_path, out_path, CROPS

Paths
-----
All paths in config/config.yaml are relative to `data_root` (the folder that holds `data/`).
`data_root` defaults to the repository root. To point the scripts at data stored elsewhere,
create config/local.yaml (git-ignored) with, for example:

    data_root: /path/to/project
    outputs_rev2: /path/to/outputs_rev2

Values in local.yaml override those in config.yaml. Revision outputs are written under
`outputs_rev2`, separate from the submitted results in data/outputs, so a rerun never
overwrites them.
"""

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = REPO_ROOT / "config"

# -------------------------------------------------
# 1. Configuration
# -------------------------------------------------
_config = None


def _merge(base, extra):
    """Recursively update dict `base` with dict `extra`."""
    for key, val in extra.items():
        if isinstance(val, dict) and isinstance(base.get(key), dict):
            _merge(base[key], val)
        else:
            base[key] = val
    return base


def load_config(config_path=None):
    """Load config/config.yaml, then apply config/local.yaml if it exists.

    The result is cached; pass `config_path` to read a different file instead.
    """
    global _config
    if config_path is not None:
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    if _config is None:
        with open(CONFIG_DIR / "config.yaml", "r", encoding="utf-8") as f:
            _config = yaml.safe_load(f)
        local = CONFIG_DIR / "local.yaml"
        if local.exists():
            with open(local, "r", encoding="utf-8") as f:
                _merge(_config, yaml.safe_load(f) or {})
    return _config


def _resolve(value, base):
    """Absolute path as is; relative path joined to `base`."""
    p = Path(value).expanduser()
    return p if p.is_absolute() else base / p


def data_root():
    """Folder that holds `data/` (default: the repository root)."""
    return _resolve(load_config().get("data_root", "."), REPO_ROOT)


def data_path(rel):
    """Path of an input or a submitted output, given relative to data_root."""
    return _resolve(rel, data_root())


def out_path(*parts, mkdir=True):
    """Path under the revision output folder; creates the parent folder by default."""
    root = _resolve(load_config().get("outputs_rev2", "data/outputs_rev2"), data_root())
    p = root.joinpath(*parts)
    if mkdir:
        (p if not p.suffix else p.parent).mkdir(parents=True, exist_ok=True)
    return p


# -------------------------------------------------
# 2. Study design
# -------------------------------------------------
YEARS = list(range(2010, 2020))

# AquaCrop crop names (the FRIS spellings are mapped in config: processing.fris_cropname_map)
CROPS = ["Barley", "Corn", "Cotton", "DurumWheat", "Potato", "Rice", "Sorghum",
         "Soybean", "SpringWheat", "Sugarbeet", "Sunflower", "Tomato", "WinterWheat"]

# Crops with drip-irrigation simulations
DRIP_CROPS = ["Cotton", "Potato", "Tomato"]

# Application efficiency by irrigation system (fl = flood, sp = sprinkler, dr = drip, rf = rainfed)
EFFICIENCY = {"fl": 0.60, "sp": 0.75, "dr": 0.90, "rf": 1.0}

# AquaCrop runs: <system>_<mulch>, no = no mulch, or = organic mulch.
# Fallback order: a run's own result is used first; another run listed here is taken
# only if its annual irrigation is lower.
RUN_FALLBACK = {
    "fl_no": ["fl_no"],
    "sp_no": ["sp_no", "fl_no"],
    "dr_no": ["dr_no", "sp_no", "fl_no"],
    "fl_or": ["fl_or", "fl_no"],
    "sp_or": ["sp_or", "sp_no", "fl_or", "fl_no"],
    "dr_or": ["dr_or", "dr_no", "sp_or", "sp_no", "fl_or", "fl_no"],
}

# Monthly water-balance fluxes per cell (mm): irrigation, runoff, deep percolation,
# soil evaporation, transpiration, application loss, change in soil storage
FLUXES = ["Irr", "RO", "DP", "Es", "Tr", "AppLoss", "dS"]

# -------------------------------------------------
# 3. Scenarios
# -------------------------------------------------
# Short key -> file-name stem used in the pipeline outputs
SCENARIO_STEM = {"eff": "efficient", "mulch": "mulch", "effMulch": "efficientMulch"}

# Short key -> name used in the paper
SCENARIO_NAME = {"eff": "Technology", "mulch": "Mulching", "effMulch": "Comprehensive"}

# Short key -> depth column in gridDepths / hucDepths
DEPTH_COLUMN = {"base": "baselineDepth", "eff": "efficientDepth",
                "mulch": "mulchDepth", "effMulch": "efficientMulchDepth"}

# Share of the saved water reallocated to production (%). The 0 % case (all saved water
# left unwithdrawn) is added where needed: `[0] + REALLOCATION_PCT`.
REALLOCATION_PCT = [25, 50, 75, 100]

# Recoverable share of return flow (beta), run as a sensitivity range
BETA = [0, 0.25, 0.5, 0.75, 1]

# -------------------------------------------------
# 4. Routing and water stress
# -------------------------------------------------
# States treated as prior-appropriation in the "no agricultural reallocation in
# prior-appropriation states" scenario: no reallocation in HUC12s touching any of them.
PRIOR_APPROPRIATION_STATES = {"AK", "AZ", "CA", "CO", "ID", "KS", "MT", "ND", "NE",
                              "NM", "NV", "OK", "OR", "SD", "TX", "UT", "WA", "WY"}

# NWAA surface-water use index (SUI) class edges: <=0.2 very low ... >0.8 severe
SUI_CLASS_EDGES = [0.2, 0.4, 0.6, 0.8]

# Fu-Budyko parameter (omega) for the ET check of land before irrigation
BUDYKO_OMEGA = 2.6
