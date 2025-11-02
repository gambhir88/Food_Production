# -*- coding: utf-8 -*-
#!/usr/bin/env python3

"""
Script: zonal_stats_huc12.py
Author: Gambhir Lamsal
Project: ch3_food  (Chapter 3 – Irrigation Water Savings)
Purpose:
    Compute zonal statistics of CDL-based land-use rasters (LANID + CDL)
    aggregated by hydrologic units (HUC12) for the
    continental United States.

Usage (command line interface):
    python src/preprocessing/zonal_stats_huc12.py --year 2018 --irrtype irr

Inputs (from config.yaml):
    - paths.outputs.LANID_CDL: Folder with LANID/CDL raster files
    - paths.inputs.huc12_shp: Shapefile of HUC12 boundaries
    - paths.inputs.cdl_crosswalk: Excel file mapping CDL codes to crop names

Outputs:
    - zipped CSV file in data/outputs/zonal_stats_huc12/
      named lanid<year>CDL<irrtype>_huc12.zip
"""

# ================================================================
# 1. Imports
# ================================================================
import argparse
import gc
import time
import warnings
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import bounds, Window
from rasterstats import zonal_stats
from shapely.geometry import box
from tqdm import tqdm
from pandas.errors import PerformanceWarning

warnings.simplefilter("ignore", PerformanceWarning)

# ================================================================
# 2. Utility to load configuration
# ================================================================
import yaml

def load_config(config_path=None):
    """Load the main configuration YAML file."""
    if config_path is None:
        config_path = Path(__file__).resolve().parents[2] / "config" / "config.yaml"
    with open(config_path, "r") as f:
        return yaml.safe_load(f)
    
    
# ================================================================
# 3. Core helper functions
# ================================================================
def read_huc_shapefile(huc_fp, target_crs):
    """
    Read HUC12 shapefile

    Parameters
    ----------
    huc_fp : str or Path
        Filepath to HUC12 shapefile.
    target_crs : CRS
        Coordinate reference system to project to (matches raster CRS).

    Returns
    -------
    huc12 : GeoDataFrames
    """
    huc12 = gpd.read_file(huc_fp)[["huc12", "geometry"]]
    huc12 = huc12.to_crs(target_crs)
    huc12["huc12"] = huc12["huc12"].astype(np.int64)
    huc12['area_m2'] = huc12.geometry.area


    return huc12

# Define window
def create_windows_list(src, tile_size = 5000):

    nrows, ncols = src.height, src.width
    # store all data for window in windows
    windows = []
    for i in range(0, nrows, tile_size):
        for j in range(0, ncols, tile_size):
            window = Window(col_off = j, row_off = i, width = tile_size, height = tile_size)
            windows.append(window)
    return windows


def filter_zones_for_window(zones, window, src):
    """Return subset of zones intersecting a given raster window."""
    left, bottom, right, top = bounds(window, src.transform)
    win_poly = box(left, bottom, right, top)
    # Fast bounding-box filter, then precise intersection
    subset = zones.cx[left:right, bottom:top]
    return subset[subset.geometry.intersects(win_poly)]


def compute_zonal_stats_for_window(src, window, zones_sub):
    """Compute categorical zonal statistics for a raster window."""
    data = src.read(1, window=window, masked=True)
    affine = src.window_transform(window)
    nodata = src.nodatavals[0]

    zs = zonal_stats(
        zones_sub,
        data,
        affine=affine,
        nodata=nodata,
        categorical=True,
        geojson_out=True,
    )
    gdf = gpd.GeoDataFrame.from_features(zs, crs=zones_sub.crs)
    gdf["win_col_off"] = window.col_off
    gdf["win_row_off"] = window.row_off
    return gdf


def pad_crop_columns(df, codes):
    """Ensure all possible CDL crop codes are present as columns."""
    for c in codes:
        if c not in df.columns:
            df[c] = 0
    return df.copy()
    
   
# ================================================================
# 4. Main computation
# ================================================================
def main(year, irrtype):
    """
    Main routine for computing zonal statistics by HUC12.

    Parameters
    ----------
    year : int
        Raster year (e.g., 2018)
    irrtype : str
        Irrigation type: 'irr' (irrigated) or 'nir' (non-irrigated)
    """
    start = time.time()
    print(f"\n▶ Starting zonal stats for {year} ({irrtype})")

    # --- Load configuration and paths ---
    config = load_config()
    cdl_dir = Path(config["paths"]["inputs"]["LANID_CDL"])
    output_dir = Path(config["paths"]["outputs"]["zonal_stats_huc12"])
    huc_fp = Path(config["paths"]["inputs"]["huc12_shp"])
    crosswalk_fp = Path(config["paths"]["inputs"]["cdl_crosswalk"])

    output_dir.mkdir(parents=True, exist_ok=True)
    input_fp = cdl_dir / f"lanid{year}CDL{irrtype}.tif"
    output_fp = output_dir / f"lanid{year}CDL{irrtype}_huc12.csv"

    # --- Read raster and shapefile ---
    src = rasterio.open(input_fp)
    huc12 = read_huc_shapefile(huc_fp, src.crs)

    # --- Load CDL crosswalk (crop code dictionary) ---
    crosswalk = pd.read_excel(crosswalk_fp)
    crop_dict = crosswalk.groupby("simplified_cropname")["crop_code"].apply(list).to_dict()
    all_codes = list(np.arange(0, 256))
    
    # generate list of windows
    windows_list = create_windows_list(src, tile_size = 5000)

    # --- Iterate through raster windows ---
    results = []
    for window in tqdm(windows_list, desc="Processing raster windows"):
        try:
            subset = filter_zones_for_window(huc12, window, src)
            if subset.empty:
                continue
            gdf = compute_zonal_stats_for_window(src, window, subset)
            results.append(gdf)
            gc.collect()
        except Exception as e:
            print(f"Error on window {window}: {e}")

    # --- Merge and pad missing columns ---
    all_df = pd.concat(results, ignore_index=True)
    all_df = pad_crop_columns(all_df, all_codes)

    # --- Aggregate to simplified crop names ---
    for crop, codes in crop_dict.items():
        all_df[f"{crop}_{irrtype}"] = all_df[codes].sum(axis=1, skipna=True)

    # --- Save output ---
    all_df.to_csv(output_fp, index=False)
    print(f"Completed {year}-{irrtype}: {output_fp}")
    print(f" Runtime: {(time.time() - start) / 60:.1f} minutes")

# ================================================================
# 5. CLI entry point
# ================================================================
if __name__ == "__main__":
    # CLI = "Command Line Interface"
    # This block lets you run the script from a terminal.
    # If imported as a module (e.g., in a notebook), it won't execute main().
    parser = argparse.ArgumentParser(description="Compute zonal statistics for LANID-CDL rasters by HUC12.")
    parser.add_argument("--year", type=int, required=True, help="Year of raster, e.g., 2018")
    parser.add_argument("--irrtype", type=str, required=True, choices=["irr", "nir"], help="Irrigation type")
    args = parser.parse_args()
    main(args.year, args.irrtype)    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    
    