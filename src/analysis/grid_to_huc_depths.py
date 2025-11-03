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
from pathlib import Path
import yaml
import warnings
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

config = load_config()

paths = config["paths"]
proc = config["processing"]

# Define input/output paths using config values
wp_irrdepth = Path(paths["outputs"]["grid_depths"])  # grid-level depths
intersection_area_wp = Path(paths["outputs"]["intersection_area_huc12county"])  # HUC × PID intersection
selected_huc_wp = Path(paths["outputs"]["selected_hucs"])  # selected HUCs
op_fol_huc_depth = Path(paths["outputs"]["huc_depths"])  # output HUC-level depths

# Create output folders if they do not exist
op_fol_huc_depth.mkdir(parents=True, exist_ok=True)

# Define depth column names and year range
col_list = ["baselineDepth", "efficientDepth", "mulchDepth", "efficientMulchDepth"]
year_list = proc.get("year_list", list(range(2010, 2020)))

# -------------------------------------------------
# 2. Helper functions
# -------------------------------------------------
def read_intersection_area():
    """Reads intersection area file and computes count of PIDs per HUC."""
    df = pd.read_csv(intersection_area_wp)
    df = df.rename(columns={"id_a": "huc12", "id_b": "pid", 'intersection_area_m2':'intersection_area'})
    df["counts"] = df.groupby("huc12")["pid"].transform("count")
    return df


def read_selected_hucs(intersection_df):
    """Reads selected HUCs and merges with intersection data."""
    huc = pd.read_csv(selected_huc_wp, usecols=["huc12"])
    selected_hucs_list = list(huc['huc12'].unique())
    intersection_df = intersection_df[intersection_df['huc12'].isin(selected_hucs_list)]
    return intersection_df


def read_grid_data(year_val):
    """Reads grid-level irrigation depth file for a given year."""
    usecols = ["Year", "pid", "crop"] + col_list
    fp = wp_irrdepth / f"efficientDepth_{year_val}.csv"
    grid = pd.read_csv(fp, usecols=usecols)
    return grid


def merge_data(grid, huc):
    """
    Merges HUC and grid data based on PID.
    Drops rows missing any key or depth values.
    """
    huc_merged = huc.merge(grid, on="pid", how="left")
    drop_cols = ["Year", "pid", "crop"] + col_list
    huc_merged = huc_merged.dropna(subset=drop_cols)
    return huc_merged


def compute_weighted_values(df):
    """Computes weighted irrigation depths = depth × intersection_area."""
    for col in col_list:
        df[f"weighted_{col}"] = df["intersection_area"] * df[col]
    return df


def aggregate_weighted_values(df):
    """
    Aggregates weighted values and intersection area
    to HUC12 × crop × year level.
    """
    agg_cols = ["intersection_area"] + [f"weighted_{c}" for c in col_list]
    df_crop = df.groupby(["huc12", "crop", "Year"], as_index=False)[agg_cols].sum()
    return df_crop


def compute_huc_depths(df):
    """Computes final HUC12-level depth = weighted_sum / total_area."""
    for col in col_list:
        df[col] = df[f"weighted_{col}"] / df["intersection_area"]
    return df


def save_data(df, year_val):
    """Saves HUC12-level irrigation depths for a given year."""
    selected_cols = ["huc12", "crop", "Year"] + col_list
    out_fp = op_fol_huc_depth / f"hucDepth_{year_val}.csv"
    df[selected_cols].to_csv(out_fp, index=False)
    return out_fp


# -------------------------------------------------
# 3. Main computation loop
# -------------------------------------------------
if __name__ == "__main__":
    intersection_area = read_intersection_area()
    huc = read_selected_hucs(intersection_area)
    print(len(huc))

    for year_val in year_list[0:1]:
        try:
            print(f"Processing {year_val}...")
            grid = read_grid_data(year_val)
            huc_merged = merge_data(grid, huc.copy())
            huc_merged = compute_weighted_values(huc_merged)
            huc_crop = aggregate_weighted_values(huc_merged)
            huc_crop = compute_huc_depths(huc_crop)
            out_fp = save_data(huc_crop, year_val)
            print(f"Completed {year_val}: {out_fp}")
        except Exception as e:
            print(f"Error processing {year_val}: {e}")

