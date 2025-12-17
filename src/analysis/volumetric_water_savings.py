#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
compute volumetric water savings for the selected HUC12.
compute crop-specific areas for the selected HUC12s for each crop and land usetype
"""

import os
import gc
import yaml
import numpy as np
import pandas as pd
from pathlib import Path
# -------------------------------------------------
# 1. Load configuration
# -------------------------------------------------
def load_config(config_path=None):
    """Load configuration file."""
    if config_path is None:
        config_path = Path(__file__).resolve().parents[2] / "config" / "config.yaml"
    with open(config_path, "r") as f:
        return yaml.safe_load(f)

config = load_config()

# ================================================================
# Define file paths
# ================================================================

years = config["processing"]["years_list"]
croplist = config["processing"]["crop_list"]
crop_dict = config["processing"]["fris_cropname_map"]
crop_dict_finallist = config["processing"]["crop_dict_map"]

landuse_list = ['Aquaculture','Barley','Barren','Clouds','Corn','Cotton',
                 'Developed','DurumWheat','Fallow','Forest','Grassland',
                 'Ice', 'Nonag','OtherCrops','Pasture ','PastureHay','Potatoes',
                 'Rice','Shrubland','Sorghum','Soybeans','SpringWheat','Sugarbeets',
                 'Sunflower','Tomatoes','Water','Wetlands','WinterWheat']

wp_irr = Path(config["paths"]["outputs"]["zonal_stats_huc12"])
wp_nir = Path(config["paths"]["outputs"]["zonal_stats_huc12"])
selected_huc_wp = Path(config["paths"]["outputs"]["selected_hucs"])
wp_irrdepth = Path(config["paths"]["outputs"]["huc_depths"])
fris_crop_map = config["processing"]["fris_cropname_map"]

# output filepath
water_savings_fp = Path(config["paths"]["outputs"]["water_savings"])
irrigated_CDL_fol = Path(config["paths"]["outputs"]["irrigated_CDL"])

water_savings_fp.parent.mkdir(parents=True, exist_ok=True)
irrigated_CDL_fol.mkdir(parents=True, exist_ok=True)
# ======================================================
# Utility Functions
# ======================================================

def read_selected_hucs(filepath):
    """Read selected HUC12 list."""
    df = pd.read_csv(filepath, usecols=["huc12"])
    return df["huc12"].unique().tolist()

def read_irrigation_depth(depth_path, year):
    """Read irrigation depth file for a given year."""
    return pd.read_csv(os.path.join(depth_path, f"hucDepth_{year}.csv"))

def read_area(filepath, landuse_list, irrtype, groupby_col):
    """
    Read and process irrigated or rainfed area data.
    """
    df = pd.read_csv(filepath)

    col_list = [f"{lu}_{irrtype}" for lu in landuse_list]
    count_col = f"{irrtype}_count"

    df = df.groupby(groupby_col)[col_list].sum().reset_index()

    df = df.melt(
        id_vars=groupby_col,
        value_vars=col_list,
        var_name="crop_irrtype",
        value_name=count_col,
    )

    df["crop"] = df["crop_irrtype"].str.replace(f"_{irrtype}", "")
    df[f"area_{irrtype}"] = df[count_col] * 900  # pixel to m²

    return df[[groupby_col, "crop", f"area_{irrtype}"]]

def process_area(df_nir, df_irr, year, crop_dict, selected_hucs, croplist):
    """
    Merge irrigated and rainfed areas and apply filters.
    """
    area = df_nir.merge(df_irr, on=["huc12", "crop"], how="outer")

    # Harmonize crop names
    area["crop"] = area["crop"].replace(crop_dict)
    area["crop"] = area["crop"].replace(crop_dict_finallist)

    # Filter selected HUCs
    area = area[area["huc12"].isin(selected_hucs)]
    
    # save area
    area.to_csv(
        os.path.join(irrigated_CDL_fol, f"area_{year}.zip"),
        index=False,
    )

    # Crop filtering
    area = area[area["crop"].isin(croplist)]
    area["area_total"] = area["area_irr"] + area["area_nir"]

    min_area = 900 # 1 pixel
    area = area[area["area_irr"] >= min_area]

    return area

def merge_depth_and_area(area, irrdepth):
    """Merge irrigation depth with crop area."""
    return area.merge(irrdepth, on=["huc12", "crop"], how="left")

# ======================================================
# Main Workflow
# ======================================================
def main():

    savings_all_years = []

    for year in years:
        
        selected_hucs = read_selected_hucs(selected_huc_wp)
        print(f"Processing year: {year}")

        irrdepth = read_irrigation_depth(wp_irrdepth, year)

        df_nir = read_area(
            filepath=os.path.join(wp_nir, f"lanid{year}CDLnirhuc12.zip"),
            landuse_list= landuse_list,
            irrtype="nir",
            groupby_col="huc12",
        )

        df_irr = read_area(
            filepath=os.path.join(wp_irr, f"lanid{year}CDLirrhuc12.zip"),
            landuse_list=landuse_list,
            irrtype="irr",
            groupby_col="huc12",
        )

        area = process_area(df_nir, df_irr, year, crop_dict, selected_hucs, croplist)
        savings_year = merge_depth_and_area(area, irrdepth)
        savings_all_years.append(savings_year)
        gc.collect()

    savings = pd.concat(savings_all_years, ignore_index=True)

    savings.to_csv(water_savings_fp, index=False)
    print("Processing completed successfully.")


# ======================================================
# Entry Point
# ======================================================
if __name__ == "__main__":
    main()























