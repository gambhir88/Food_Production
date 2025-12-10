#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Aggregate grid-level irrigation depths to HUC12 using intersection-area weighting.

This script aggregates the grid-level irrigation depths (baseline and improved scenarios)
to HUC12 scale using intersection-area weights. It produces annual CSV outputs that
summarize irrigation depths per HUC, crop, and year.

All paths and parameters are read from config/config.yaml.
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path
import yaml
import warnings
import geopandas as gpd
import rasterio
import zipfile
from io import TextIOWrapper
warnings.filterwarnings("ignore", category=pd.errors.PerformanceWarning)

# -------------------------------------------------
# 1. Load configuration
# -------------------------------------------------
def load_config(config_path=None):
    """Load configuration file."""
    if config_path is None:
        config_path = Path(__file__).resolve().parents[2] / "config" / "config.yaml"
    with open(config_path, "r") as f:
        return yaml.safe_load(f)

config = load_config('/Users\\gambhir\\Desktop\\ch3_food\\config/config.yaml')

# ================================================================
# Define file paths
# ================================================================
final_product_fp = Path(config["paths"]["outputs"]["huc_final_outputs"])  
streamflow_fp = Path(config["paths"]["inputs"]["streamflow_fp"]) # folder containing daily streamflow for each HUC12
huc_fp = Path(config["paths"]["inputs"]["huc12_shp"]) # HUC12 boundaries
cdl_lanid_wp =  Path(config["paths"]["inputs"]["LANID_CDL"]) # used to define projection system
state_shapefile_fp = Path(config["paths"]["inputs"]["state_shp"]) # Used for plotting
streamflow_compare_fp = Path(config["paths"]["outputs"]["streamflow_compare_outputs"]) 
save_fig_fp = Path(config["paths"]["figures"]["figureStreamflow_fp"])         # output path for final figure
save_fig_fp.parent.mkdir(parents=True, exist_ok=True)

# ============================================================
# User inputs / configuration
# ============================================================
START_YEAR = 1981
END_YEAR = 2019
MIN_COVERAGE = 0.90

# Conversion constants
CFS_TO_M3_PER_S = 0.0283168
SECONDS_PER_DAY = 86400

# scenario_filter: Change the scenario to obtain results for different scenario
scenario_list = ['efficientMulch100']

# ================================================================
# Load datasets
# ================================================================
print("Reading datasets...")
# read CRS data to apply to all spatial datasets
src = rasterio.open(cdl_lanid_wp/ "lanid2010CDLirr.tif", 'r')

# ================================================================
# Read streamflow data
# ================================================================

# ============================================================
# Helper functions
# ============================================================
def extract_huc12_from_filename(path: Path) -> str:
    name = path.stem  # e.g., output_040101010101
    huc12 = name.split("_")[1]
    if len(huc12) != 12:
        raise ValueError(f"Invalid HUC12 in filename: {path.name}")
    return huc12

def iter_streamflow_from_zips(streamflow_fp: Path):
    """
    Iterate over all zipped streamflow files and yield (huc12, dataframe).
    """
    zip_files = sorted(streamflow_fp.glob("*.zip"))
    print(zip_files)

    if not zip_files:
        raise RuntimeError(f"No zip files found in {streamflow_fp}")

    for zfp in zip_files:
        print(f"Reading ZIP: {zfp.name}")

        with zipfile.ZipFile(zfp, "r") as z:
            for member in z.namelist():

                # only streamflow files
                if not member.endswith(".txt"):
                    continue

                try:
                    huc12 = extract_huc12_from_filename(Path(member))

                    with z.open(member) as f:
                        df = pd.read_csv(
                            TextIOWrapper(f),
                            sep=r"\s+"
                        )

                    yield huc12, df

                except Exception as e:
                    print(f"Skipping {member} in {zfp.name}: {e}")


def process_single_huc(huc12: str, df: pd.DataFrame) -> dict | None:

    df["date"] = pd.to_datetime(df["date"])
    df["year"] = df["date"].dt.year

    # Restrict to target period
    df = df[(df["year"] >= START_YEAR) & (df["year"] <= END_YEAR)].copy()
    if df.empty:
        return None

    # Ensemble mean (cfs)
    df["Q_ens_cfs"] = df[["NNDAR", "MCDAR", "OKDAR"]].mean(axis=1)

    annual_volumes = []
    annual_coverages = []

    for year, g in df.groupby("year"):
        valid_days = g["Q_ens_cfs"].notna().sum()
        coverage = valid_days / 365

        if coverage < MIN_COVERAGE:
            continue

        # Convert daily mean discharge to daily volume (m3)
        daily_vol_m3 = g["Q_ens_cfs"] * CFS_TO_M3_PER_S * SECONDS_PER_DAY
        annual_volume_m3 = daily_vol_m3.sum()

        annual_volumes.append(annual_volume_m3)
        annual_coverages.append(coverage)

    if not annual_volumes:
        return None

    return {
        "huc12": huc12,
        "mean_annual_flow_m3_per_year": float(np.mean(annual_volumes)),
        "n_valid_years": len(annual_volumes)
    }

def process_all_hucs():
    results = []

    for huc12, df in iter_streamflow_from_zips(streamflow_fp):

        try:
            out = process_single_huc(huc12, df)

            if out is not None:
                results.append(out)

        except Exception as e:
            print(f"Error processing HUC12 {huc12}: {e}")

    if not results:
        raise RuntimeError("No valid HUC12s processed.")

    streamflow_df = pd.DataFrame(results)
    streamflow_df['huc12'] = streamflow_df['huc12'].astype(np.int64)

    return streamflow_df

# ================================================================
# Read shapefiles
# ================================================================
def read_shapefiles():
    # huc12 boundary
    huc12 = gpd.read_file(huc_fp)
    huc12 = huc12.loc[:,['huc12','geometry']] # select only required columns
    huc12 = huc12.to_crs(src.crs) # project to same CRS
    huc12['huc12'] = huc12['huc12'].astype(np.int64) 

    # U.S. state boundaries
    states = gpd.read_file(state_shapefile_fp)
    states = states[~(states['STATEFP'].isin(['02','66','72','78','69','60','15']))]
    states = states.to_crs(src.crs)
    us_national = states.dissolve()
    
    return huc12, states, us_national

def read_water_released(huc12):
    # Read water released data
    huc_year = pd.read_csv(final_product_fp)
    huc_avg = huc_year.groupby(['huc12','scenario']).mean().reset_index() # taking temporal average
    huc_avg = huc_avg[huc_avg['scenario'].isin(scenario_list)]
    return huc_avg

# plot for testing
def save_data(merged, states, us_national):    
    fig, ax = plt.subplots(1,1)
    merged['log10_released_m3'] = np.log10(merged['waterReleased_m3_allcrops']+1)
    merged.plot(column = 'log10_released_m3', legend = True, cmap = 'viridis',
                    vmin = 3, vmax = 8, edgecolor = None)
    
    ax.axis('off')
    # add reference boundaries
    states.boundary.plot(ax = ax, linewidth = 0.1, color = 'gray')
    us_national.boundary.plot(ax = ax, linewidth = 0.7, color = 'black')
    
    plt.tight_layout()
    print(f"Saving figure to: {save_fig_fp}")
    plt.savefig(save_fig_fp, dpi=900, bbox_inches="tight")
    plt.close(fig)

def main():
    streamflow_df = process_all_hucs()
    huc12, states, us_national = read_shapefiles()
    huc_avg = read_water_released(huc12)
    merged = huc_avg.merge(streamflow_df, on = ['huc12'], how = 'left')
    merged['PercentOfStreamflow (%)'] = np.round(merged['waterReleased_m3_allcrops']/merged['mean_annual_flow_m3_per_year']*100,2)
    merged.to_csv(streamflow_compare_fp, index = None)
    #merged = huc12.merge(huc_avg, on = ['huc12'], how = 'right') # merge with HUC12 boundary
    #save_data(merged, states, us_national)


if __name__ == "__main__":
    main()
