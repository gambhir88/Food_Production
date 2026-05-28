# -*- coding: utf-8 -*-
#!/usr/bin/env python3
"""
Script: water_savings.py
Author: Gambhir Lamsal
Project: ch3_food
Purpose:
    Post-process modeled irrigation water use data to compute
    baseline and improved irrigation depths under multiple efficiency
    and mulching scenarios across all years (2010–2019).

Usage:
    python src/postprocessing/water_savings.py
"""

import pandas as pd
import numpy as np
import os
from pathlib import Path
import yaml


os.setcwd = '/Users\\gambhir\\Desktop\\ch3_food\\'
# ================================================================
# Load configuration
# ================================================================
def load_config(config_path=None):
    """Load configuration YAML file."""
    if config_path is None:
        config_path = Path(__file__).resolve().parents[2] / "config" / "config.yaml"
    with open(config_path, "r") as f:
        return yaml.safe_load(f)

config = load_config('/Users\\gambhir\\Desktop\\ch3_food\\config\\config.yaml')

# ================================================================
# Define paths and parameters
# ================================================================
inputs = Path(config["paths"]["inputs"]["waterUse_yearly"])
fris_fp = Path(config["paths"]["outputs"]["fris_filled"])
latlong_fp = Path(config["paths"]["inputs"]["latlong_fp"])
climate_fp = Path(config["paths"]["inputs"]["climate_region_fp"])
output_folder = Path(config["paths"]["outputs"]["grid_depths_SI"])
output_folder.mkdir(parents=True, exist_ok=True)

# From config file
years = config["processing"]["years_list"]
most_efficient = config["processing"]["most_efficient"]
fris_year_dict = config["processing"]["fris_year_map"]
fris_crop_map = config["processing"]["fris_cropname_map"]

print("Years:", years)
print("Using FRIS mapping and crop harmonization from config.")

# ================================================================
# Read static reference datasets
# ================================================================
print("Reading reference data...")

# Climate region data
cr = pd.read_excel(climate_fp, usecols=["State", "state_fips_code"])

# Lat-long ID data
latlong = pd.read_csv(latlong_fp)

# FRIS data
fris = pd.read_csv(fris_fp)

# Expand FRIS wheat categories
fris_list = [fris]
for wtype in ["Durum_Wheat", "Spring_Wheat", "Winter_Wheat"]:
    fcopy = fris[fris["Cropname"] == "Wheat"].copy()
    fcopy["Cropname"] = wtype
    fris_list.append(fcopy)
fris = pd.concat(fris_list)
fris = fris[fris["Cropname"] != "Wheat"]

# Harmonize crop names
fris["Cropname"] = fris["Cropname"].replace(fris_crop_map)

# Merge with climate regions
fris = fris.merge(cr, on="State", how="left")
fris = fris.rename(columns={"Cropname": "crop", "state_fips_code": "state"})

# ================================================================
# Helper function for a single year
# ================================================================
def process_year(year_val: int, variable_val: int):
    """Process irrigation water use and compute water savings for a given year."""
    print(f"\n=== Processing year {year_val} ===")

    water_use_fp = inputs / f"year_{year_val}.zip"
    if not water_use_fp.exists():
        print(f" Skipping {year_val}: file not found ({water_use_fp})")
        return

    # ------------------------------
    # Read and clean water use data
    # ------------------------------
    water_use = pd.read_csv(water_use_fp)
    water_use[variable_val] = water_use[variable_val].clip(lower=0)
    water_use = water_use.groupby(["Year", "latlong", "folder"]).max().reset_index()

    # Parse folder name
    water_use["crop"] = water_use["folder"].apply(lambda x: x.split("_")[1])
    water_use["irr_mulch"] = water_use["folder"].apply(
        lambda x: x.split("_")[2] + "_" + x.split("_")[3]
    )

    # Parse coordinates
    water_use[["POINT_X", "POINT_Y"]] = (
        water_use["latlong"].str.split("_", expand=True).astype(float).round(4)
    )

    # Merge with latlong reference
    water_use = water_use.merge(latlong, on=["POINT_X", "POINT_Y"], how="left")

    # Pivot irrigation data
    df = (
        water_use.pivot_table(
            values=variable_val,
            index=["Year", "GEOID", "state", "pid", "POINT_X", "POINT_Y", "crop"],
            columns="irr_mulch",
            fill_value=0,
        )
        .reset_index()
    )

    # ------------------------------
    # Merge with FRIS for that year
    # ------------------------------
    fris_year = fris_year_dict[year_val]  
    fris_sub = fris[fris["Year"] == fris_year]
    del fris_sub['Year']
    df = df.merge(fris_sub, on=["crop", "state"], how="left")

    # Assign most efficient tech from config
    df["efficientTech"] = df["crop"].replace(most_efficient)

    # ------------------------------
    # Adjust irrigation depths
    # ------------------------------
    for col in ["fl_or", "sp_or", "dr_or"]:
        df[col] = df[[col, col.replace("_or", "_no")]].min(axis=1)
    df["dr_no"] = df[["dr_no", "sp_no", "fl_no"]].min(axis=1)
    df["sp_no"] = df[["sp_no", "fl_no"]].min(axis=1)
    df["dr_or"] = df[["dr_or", "sp_or", "fl_or"]].min(axis=1)
    df["sp_or"] = df[["sp_or", "fl_or"]].min(axis=1)

    # ------------------------------
    # Compute water depths
    # ------------------------------
    df["baselineDepth"] = (
        df["Spr_acres"] * df["sp_no"]
        + df["Gravt_acres"] * df["fl_no"]
        + df["Drip_acres"] * df["dr_no"]
    ) / df["Total_acres"]

    df["efficientDepth"] = np.where(
        df["efficientTech"] == "drip",
        df["dr_no"],
        np.where(df["efficientTech"] == "sprinkler", df["sp_no"], df["fl_no"]),
    )

    df["mulchDepth"] = (
        df["Spr_acres"] * df["sp_or"]
        + df["Gravt_acres"] * df["fl_or"]
        + df["Drip_acres"] * df["dr_or"]
    ) / df["Total_acres"]

    df["efficientMulchDepth"] = np.where(
        df["efficientTech"] == "drip", df["dr_or"], df["sp_or"]
    )

    # ------------------------------
    # Save output
    # ------------------------------
    out_fp = output_folder / f"{variable_val}_{year_val}.csv"
    df.to_csv(out_fp, index=False)
    print(f"Saved: {out_fp}")


# ================================================================
# Run across all years
# ================================================================
for y in years[0:1]:
    process_year(y, 'irr')

print("\n All years processed successfully.")
