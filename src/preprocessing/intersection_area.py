# -*- coding: utf-8 -*-

#!/usr/bin/env python3
"""
Script: intersection_area.py
Author: Gambhir Lamsal
Project: ch3_food (Chapter 3 – Irrigation Water Savings)
Purpose:
    Compute intersection areas between hydrologic units (HUC12)
    and another polygon dataset (e.g., counties or aquifers).

Usage:
    python src/preprocessing/intersection_area.py

Inputs (from config.yaml):
    - paths.inputs.huc12_shp: HUC12 shapefile
    - paths.inputs.county_shp: County shapefile (or alternate polygon layer)
    - paths.outputs.intersection_area: Output CSV location
    
Outputs:
    - CSV file in data/outputs/intersection_area
      named intersection_area_huc12_county.csv
"""

import geopandas as gpd
import pandas as pd
import numpy as np
from tqdm import tqdm
from pathlib import Path
import yaml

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
huc_fp = Path(config["paths"]["inputs"]["huc12_shp"])
county_fp = Path(config["paths"]["inputs"]["county_shp"])
output_fp = Path(config["paths"]["outputs"]["intersection_area_huc12county"])

epsg = config["processing"]["crs"] if "crs" in config["processing"] else 5070

# ================================================================
# Load shapefiles
# ================================================================
print("Loading input shapefiles...")
gdf_a = gpd.read_file(huc_fp)[["huc12", "geometry"]].to_crs(epsg=epsg)
gdf_a["huc12"] = gdf_a["huc12"].astype(np.int64)
gdf_a["id_a_area"] = gdf_a.geometry.area

gdf_b = gpd.read_file(county_fp).to_crs(epsg=epsg)
gdf_b["id_b_area"] = gdf_b.geometry.area

print(f"Loaded {len(gdf_a)} HUC12 polygons and {len(gdf_b)} county polygons.")

# ================================================================
# Spatial intersection (using spatial index for efficiency)
# ================================================================
sindex_b = gdf_b.sindex
results = []

print("Computing intersections...")
for idx_a, geom_a in tqdm(zip(gdf_a.index, gdf_a.geometry), total=len(gdf_a)):
    name_a = gdf_a.loc[idx_a, "huc12"]
    possible_idx = list(sindex_b.intersection(geom_a.bounds))

    for idx_b in possible_idx:
        geom_b = gdf_b.loc[idx_b].geometry
        inter = geom_a.intersection(geom_b)
        if not inter.is_empty:
            name_b = gdf_b.loc[idx_b].get("GEOID", idx_b)
            results.append((name_a, name_b, inter.area))

df_results = pd.DataFrame(results, columns=["huc12", "id_b", "intersection_area_m2"])
print(f"Found {len(df_results)} intersections.")

# ================================================================
# Save output
# ================================================================
output_fp.parent.mkdir(parents=True, exist_ok=True)
df_results.to_csv(output_fp, index=False)
print(f"Saved intersection results to: {output_fp}")
