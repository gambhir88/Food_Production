# -*- coding: utf-8 -*-

#!/usr/bin/env python3
"""
Script: spatial_scope_huc.py
Author: Gambhir Lamsal
Project: ch3_food (Chapter 3 – Irrigation Water Savings)
Purpose:
    Define the spatial scope of analysis by identifying key HUC12s
    that collectively represent ~99% of total irrigated cropland area
    across multiple years.

Usage:
    python src/preprocessing/spatial_scope_huc.py

Inputs (from config.yaml):
    - paths.outputs.zonal_stats_huc12: Folder with zipped CSV files

Outputs:
    - CSV file in data/outputs/zonal_stats_huc12/
      named 
"""


import pandas as pd
from pathlib import Path
import yaml
from tqdm import tqdm

# ================================================================
# Load configuration
# ================================================================
def load_config(config_path=None):
    """Load configuration file."""
    if config_path is None:
        config_path = Path(__file__).resolve().parents[2] / "config" / "config.yaml"
    with open(config_path, "r") as f:
        return yaml.safe_load(f)

config = load_config()

# ================================================================
# Define paths
# ================================================================
wp_zonal_stats = Path(config["paths"]["outputs"]["zonal_stats_huc12"])
op_file_selected_huc = Path(config["paths"]["outputs"]["selected_hucs"])

# Set default parameters
year_list = config["processing"]["years_list"]
crop_list = config["processing"]["crop_list"]
threshold = config["processing"].get("irrigated_fraction_threshold", 0.99)

print(f"Processing years: {list(year_list)}")
print(f"Crop list: {crop_list}")
print(f"Irrigated area coverage threshold: {threshold}")

# ================================================================
# Helper function
# ================================================================
def read_area(year: int, spatial_unit: str = "huc12") -> pd.DataFrame:
    """Read zonal stats for a given year and merge irr/nir datasets."""
    all_area_list = []

    for irrtype in ["irr", "nir"]:
        filename = f"lanid{year}CDL{irrtype}huc12.zip"
        df = pd.read_csv(wp_zonal_stats / filename)

        col_list = [f"{crop}_{irrtype}" for crop in crop_list]
        df = df.groupby(spatial_unit)[col_list].sum().reset_index()
        all_area_list.append(df)

    merged = all_area_list[0].merge(all_area_list[1], on=spatial_unit, how="outer")
    merged = merged.fillna(0)
    merged["year"] = year
    return merged

# ================================================================
# Read and combine data across years
# ================================================================
print("Reading multi-year zonal stats...")
allyears_list = []
for year in tqdm(year_list, total=len(year_list)):
    single_df = read_area(year)
    allyears_list.append(single_df)

allyears = pd.concat(allyears_list, ignore_index=True)
print(f"Combined dataframe shape: {allyears.shape}")

# ================================================================
# Compute average irrigated area by HUC12
# ================================================================
allyears_avg = allyears.groupby("huc12").mean().reset_index()
allyears_avg["allcrops_irr"] = allyears_avg[[f"{crop}_irr" for crop in crop_list]].sum(axis=1)

# Sort by irrigated area and compute cumulative fraction
allyears_avg = allyears_avg.sort_values(by="allcrops_irr", ascending=False)
allyears_avg["cum_allcrops_irr"] = allyears_avg["allcrops_irr"].cumsum()
total_irrigated = allyears_avg["allcrops_irr"].sum()
allyears_avg["cum_percent"] = allyears_avg["cum_allcrops_irr"] / total_irrigated

# ================================================================
# Select HUC12s covering top X% irrigated area
# ================================================================
allyears_avg["selected"] = allyears_avg["cum_percent"] <= threshold
selected_hucs = allyears_avg.loc[allyears_avg["selected"], ["huc12", "allcrops_irr", "cum_percent"]]

print(f"Selected {len(selected_hucs)} HUC12s covering {threshold*100:.0f}% of total irrigated area.")

# ================================================================
# Save outputs
# ================================================================
op_file_selected_huc.parent.mkdir(parents=True, exist_ok=True)
selected_hucs.to_csv(op_file_selected_huc, index=False)

print(f"✅ Saved selected HUCs to: {op_file_selected_huc}")
