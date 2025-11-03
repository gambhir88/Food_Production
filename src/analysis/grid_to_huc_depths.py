# -*- coding: utf-8 -*-
#!/usr/bin/env python3
"""
Script: grid_to_huc_depths.py
Author: Gambhir Lamsal
Project: ch3_food
Purpose:
    Aggregate grid-level irrigation depth data to HUC-level
    (HUC12 or HUC8) by computing area-weighted averages.

Usage:
    python src/analysis/grid_to_huc_depths.py
"""

import pandas as pd
import numpy as np
from pathlib import Path
import yaml
from tqdm import tqdm

# ================================================================
# Load configuration
# ================================================================
def load_config(config_path=None):
    """Load YAML config file."""
    if config_path is None:
        config_path = Path(__file__).resolve().parents[2] / "config" / "config.yaml"
    with open(config_path, "r") as f:
        return yaml.safe_load(f)

config = load_config()

# ================================================================
# Define paths
# ================================================================
grid_depths_dir = Path(config["paths"]["outputs"]["grid_depths"])
intersection_fp = Path(config["paths"]["outputs"]["intersection_area_huc12county"])
output_dir = Path(config["paths"]["outputs"]["huc_depths"])
output_dir.mkdir(parents=True, exist_ok=True)
selected_hucs_fp = Path(config["paths"]["outputs"]["selected_hucs"])
huc_level = config["processing"].get("huc_level", "huc12")

# ================================================================
# Read intersection area table
# ================================================================
print("Reading intersection area file...")
inter = pd.read_csv(intersection_fp)
print(f"Loaded {len(inter)} records from {intersection_fp.name}")

# Standardize column names (grid ID & HUC code)
inter.rename(columns={"id_a": "huc12", "id_b": "pid"}, inplace=True)
# filter by selected hucs
selected_huc12_list = list(pd.read_csv(selected_hucs_fp)['huc12'].unique())
inter = inter[inter['huc12'].isin(selected_huc12_list)]

# ================================================================
# Read yearly grid-level depths
# ================================================================
all_years_data = []
for file in tqdm(sorted(grid_depths_dir.glob("efficientDepth_*.csv"))):
    year = int(file.stem.split("_")[1])
    print(f"\nProcessing {file.name} (Year: {year})")

    df = pd.read_csv(file)

    # Merge with intersection areas
    merged = df.merge(inter, on="pid", how="inner")
    merged["weighted_depth"] = merged["baselineDepth"] * merged["intersection_area_m2"]

    # Aggregate by HUC
    group_col = "huc12"
    grouped = (
        merged.groupby([group_col, "year",'crop'], as_index=False)
        .agg(
            total_area_m2=("intersection_area_m2", "sum"),
            weighted_depth_sum=("weighted_depth", "sum"),
        )
    )
    grouped["area_weighted_depth_mm"] = grouped["weighted_depth_sum"] / grouped["total_area_m2"]
    
    # ------------------------------
    # Save output
    # ------------------------------
    out_fp = output_dir / f"efficientDepth_{year}.csv"
    grouped.to_csv(out_fp, index=False)
    print(f"Saved: {out_fp}")

