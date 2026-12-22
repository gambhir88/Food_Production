#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Average-annual former ET of land before it becomes irrigated, from climate with the Fu form of
the Budyko curve, per HUC12, 2010-2019. Check only: the main estimate of former ET is the
rainfed AquaCrop runs (huc12_depths_rainfed.py); this gives an independent, climate-only
estimate for the sensitivity reported in the SI.

Per grid cell, from the gridMET P and short-grass reference ET (PET) of
cell_climate_monthly.py, averaged over the annual sums 2010-2019:

    ET_old = P [1 + PET/P - (1 + (PET/P)^w)^(1/w)],   w = BUDYKO_OMEGA (2.6, Budyko's curve)

Per HUC12: overlap-area weighted mean of the cells' ET_old, with the same weights and function
names as huc12_depths_irrigated.py and src/analysis/grid_to_huc_depths.py.

Inputs  (config)
    paths.rev2.cell_climate_monthly   monthly P and ETo per cell (cell_climate_monthly.py)
    paths.inputs.latlong_fp           cell id (pid) and coordinates
    paths.outputs.intersection_area_huc12pid, paths.outputs.selected_hucs
Output  (config: paths.rev2.budyko_former_et)
    csv: huc12, n_cells, P_mm, PET_mm, ET_old_mm (mm/yr), ET_old_over_P

Usage: python src/water_balance/budyko_former_et.py
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import BUDYKO_OMEGA, YEARS, data_path, load_config, out_path  # noqa: E402

# -------------------------------------------------
# 1. Load configuration
# -------------------------------------------------
config = load_config()
paths = config["paths"]

climate_wp = out_path(paths["rev2"]["cell_climate_monthly"], mkdir=False)  # monthly P, ETo per cell
latlong_wp = data_path(paths["inputs"]["latlong_fp"])  # cell id and coordinates
intersection_area_wp = data_path(paths["outputs"]["intersection_area_huc12pid"])  # HUC x PID intersection
selected_huc_wp = data_path(paths["outputs"]["selected_hucs"])  # selected HUCs
op_fp_budyko = out_path(paths["rev2"]["budyko_former_et"])  # output csv (folder created)

col_list = ["P_mm", "PET_mm", "ET_old_mm"]
year_list = YEARS


# -------------------------------------------------
# 2. Helper functions
# -------------------------------------------------
def read_intersection_area():
    """Reads intersection area file."""
    df = pd.read_csv(intersection_area_wp)
    df = df.rename(columns={"intersection_area_m2": "intersection_area"})
    return df


def read_selected_hucs(intersection_df):
    """Reads selected HUCs and keeps their rows of the intersection data."""
    huc = pd.read_csv(selected_huc_wp, usecols=["huc12"])
    selected_hucs_list = list(huc["huc12"].unique())
    intersection_df = intersection_df[intersection_df["huc12"].isin(selected_hucs_list)]
    return intersection_df


def read_climate():
    """Mean annual P and PET (mm/yr) per cell, 2010-2019, with the cell id (pid)."""
    df = pd.read_parquet(climate_wp, columns=["latlong", "Year", "P", "ETo"])
    df = df[df.Year.isin(year_list)]
    df["latlong"] = df["latlong"].astype(str)
    annual = df.groupby(["latlong", "Year"])[["P", "ETo"]].sum()
    mean = annual.groupby("latlong").mean()
    assert (annual.groupby("latlong").size() == len(year_list)).all(), "a cell lacks a year"
    cells = pd.read_csv(latlong_wp, usecols=["pid", "POINT_X", "POINT_Y"])
    cells["latlong"] = cells.POINT_X.map(repr) + "_" + cells.POINT_Y.map(repr)
    grid = cells.merge(mean, left_on="latlong", right_index=True)
    assert len(grid) == len(cells), "a cell has no climate"
    grid = grid.rename(columns={"P": "P_mm", "ETo": "PET_mm"})
    return grid[["pid", "P_mm", "PET_mm"]]


def fu_budyko(P, PET, w=BUDYKO_OMEGA):
    """Fu (1981) form of the Budyko curve: mean annual ET (mm/yr) from P and PET (mm/yr)."""
    x = PET / P
    return P * (1 + x - (1 + x ** w) ** (1 / w))


def merge_data(grid, huc):
    """
    Merges HUC and grid data based on PID.
    Drops rows missing any key or depth values.
    """
    huc_merged = huc.merge(grid, on="pid", how="left")
    huc_merged = huc_merged.dropna(subset=["pid"] + col_list)
    return huc_merged


def compute_weighted_values(df):
    """Computes weighted values = value x intersection_area."""
    for col in col_list:
        df[f"weighted_{col}"] = df["intersection_area"] * df[col]
    return df


def aggregate_weighted_values(df):
    """Aggregates weighted values, intersection area and number of cells to HUC12 level."""
    agg_cols = ["intersection_area"] + [f"weighted_{c}" for c in col_list]
    df_huc = df.groupby("huc12", as_index=False)[agg_cols].sum()
    df_huc["n_cells"] = df.groupby("huc12").pid.count().to_numpy()
    return df_huc


def compute_huc_depths(df):
    """Computes final HUC12-level value = weighted_sum / total_area."""
    for col in col_list:
        df[col] = df[f"weighted_{col}"] / df["intersection_area"]
    df["ET_old_over_P"] = df["ET_old_mm"] / df["P_mm"]
    return df


def save_data(df):
    """Saves HUC12-level Budyko ET."""
    selected_cols = ["huc12", "n_cells"] + col_list + ["ET_old_over_P"]
    df[selected_cols].round({"P_mm": 1, "PET_mm": 1, "ET_old_mm": 1, "ET_old_over_P": 3}).to_csv(op_fp_budyko, index=False)
    return op_fp_budyko


# -------------------------------------------------
# 3. Main computation
# -------------------------------------------------
if __name__ == "__main__":
    intersection_area = read_intersection_area()
    huc = read_selected_hucs(intersection_area)

    grid = read_climate()
    grid["ET_old_mm"] = fu_budyko(grid.P_mm, grid.PET_mm)          # per cell, before averaging
    print(f"cells {len(grid):,}; median P {grid.P_mm.median():.0f}, PET {grid.PET_mm.median():.0f}, "
          f"ET_old {grid.ET_old_mm.median():.0f} mm/yr")

    huc_merged = merge_data(grid, huc.copy())
    huc_merged = compute_weighted_values(huc_merged)
    huc_budyko = aggregate_weighted_values(huc_merged)
    huc_budyko = compute_huc_depths(huc_budyko)
    out_fp = save_data(huc_budyko)

    missing = set(huc.huc12) - set(huc_budyko.huc12)
    print(f"HUC12s {len(huc_budyko):,} (selected without a value: {len(missing)}); ET_old percentiles "
          f"(5/25/50/75/95): {huc_budyko.ET_old_mm.quantile([.05, .25, .5, .75, .95]).round(0).tolist()}")
    print(f"Completed: {out_fp}")
