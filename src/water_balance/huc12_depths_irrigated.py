#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Aggregate monthly grid-level water-balance depths to HUC12 using intersection-area weighting.

Monthly version of src/analysis/grid_to_huc_depths.py, with the same steps: each grid cell's
depth is weighted by its overlap area with the HUC12, summed per HUC12, and divided by the
summed overlap area. Differences from the annual script:
    - input: the monthly depths of grid_depths_monthly.py (all fluxes, not only irrigation;
      only the cells that script keeps), one file per crop and year
    - grouped by HUC12, crop, year and month; output: one file per crop
    - checks: annual Irr against water_savings.csv, monthly closure, and coverage
The same cells, and so the same weights, are used for every year, month, scenario and flux
(including P), so the water balance still closes at HUC12. Every selected HUC12 and crop
with at least one cell is written, also where the crop has no irrigated area today: land
newly irrigated under reallocation needs these depths too.

Inputs  (config)
    paths.rev2.grid_depths_monthly    <Crop>_<Year>.parquet and dropped.csv (grid_depths_monthly.py)
    paths.outputs.intersection_area_huc12pid, paths.outputs.selected_hucs
    paths.outputs.water_savings       published HUC12 annual depths (check only)
    paths.outputs.hucCropYear_final_outputs   reallocation results (coverage check only)
Outputs (config: paths.rev2.huc12_depths_irrigated)
    <Crop>.parquet  huc12, crop, Year, Month, P, <flux>_<scenario> (mm), FilledShare (share
                    of the HUC12's weight in 2019 gap-filled months, grid_depths_monthly.py)
    checks.csv      per crop and year: number of HUC12s; HUC12s with a dropped cell; max
                    |annual Irr - water_savings.csv| in HUC12s without and with a dropped cell
                    (mm); max closure error (mm/month)
    no_cell.csv     HUC12 x crop with irrigated area today or new irrigated land in any
                    reallocation scenario but no depths (expected: none)

Usage: python src/water_balance/huc12_depths_irrigated.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import (CROPS, DEPTH_COLUMN, FLUXES, YEARS, data_path,  # noqa: E402
                    load_config, out_path)

# -------------------------------------------------
# 1. Load configuration
# -------------------------------------------------
config = load_config()
paths = config["paths"]

wp_irrdepth = out_path(paths["rev2"]["grid_depths_monthly"], mkdir=False)  # grid-level monthly depths
intersection_area_wp = data_path(paths["outputs"]["intersection_area_huc12pid"])  # HUC x PID intersection
selected_huc_wp = data_path(paths["outputs"]["selected_hucs"])  # selected HUCs
water_savings_wp = data_path(paths["outputs"]["water_savings"])  # published HUC12 depths (check)
realloc_wp = data_path(paths["outputs"]["hucCropYear_final_outputs"])  # reallocation results (check)
op_fol_huc_depth = out_path(paths["rev2"]["huc12_depths_irrigated"])  # output HUC-level depths (created)

# Depth columns (P, then each flux per scenario, then the gap-fill flag) and year range
scenario_list = ["base", "eff", "mulch", "effMulch"]
col_list = ["P"] + [f"{f}_{s}" for s in scenario_list for f in FLUXES] + ["Filled"]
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


def read_grid_data(crop, year_val):
    """Reads grid-level monthly depth file for a given crop and year."""
    usecols = ["pid", "Month"] + col_list
    fp = wp_irrdepth / f"{crop}_{year_val}.parquet"
    grid = pd.read_parquet(fp, columns=usecols)
    grid["Filled"] = grid["Filled"].astype(float)                     # 1 = gap-filled month
    grid.insert(1, "crop", crop)
    grid.insert(2, "Year", year_val)
    return grid


def merge_data(grid, huc):
    """
    Merges HUC and grid data based on PID.
    Drops rows missing any key or depth values (cells without depths for this crop).
    """
    huc_merged = huc.merge(grid, on="pid", how="left")
    drop_cols = ["Year", "Month", "pid", "crop"] + col_list
    huc_merged = huc_merged.dropna(subset=drop_cols)
    return huc_merged


def compute_weighted_values(df):
    """Computes weighted depths = depth x intersection_area."""
    for col in col_list:
        df[f"weighted_{col}"] = df["intersection_area"] * df[col]
    return df


def aggregate_weighted_values(df):
    """
    Aggregates weighted values and intersection area
    to HUC12 x crop x year x month level.
    """
    agg_cols = ["intersection_area"] + [f"weighted_{c}" for c in col_list]
    df_crop = df.groupby(["huc12", "crop", "Year", "Month"], as_index=False)[agg_cols].sum()
    return df_crop


def compute_huc_depths(df):
    """Computes final HUC12-level depth = weighted_sum / total_area."""
    for col in col_list:
        df[col] = df[f"weighted_{col}"] / df["intersection_area"]
    return df


def save_data(df, crop):
    """Saves HUC12-level monthly depths of one crop (all years)."""
    selected_cols = ["huc12", "crop", "Year", "Month"] + col_list
    df = df[selected_cols].rename(columns={"Filled": "FilledShare"})
    df = df.astype({c: np.float32 for c in col_list[:-1] + ["FilledShare"]} | {"Year": np.int16, "Month": np.int8})
    out_fp = op_fol_huc_depth / f"{crop}.parquet"
    df.to_parquet(out_fp, index=False, compression="zstd")
    return out_fp


# -------------------------------------------------
# 3. Checks
# -------------------------------------------------
def check_published(huc_crop, published, touched):
    """Max |annual Irr - water_savings.csv| (mm) per scenario, in HUC12s without and with a
    dropped cell (touched). The second can differ: the published depths count a missing run as 0 mm."""
    annual = huc_crop.groupby(["huc12", "crop", "Year"])[["Irr_" + s for s in scenario_list]].sum()
    df = annual.reset_index().merge(published, on=["huc12", "crop", "Year"])
    df["touched"] = df.huc12.isin(touched)
    c = {"touched": int(df.touched.sum())}
    for s in scenario_list:
        diff = (df["Irr_" + s] - df[DEPTH_COLUMN[s]]).abs()
        c["clean_" + s] = diff[~df.touched].max()
        c["touched_" + s] = diff[df.touched].max() if df.touched.any() else 0
    return c


def check_closure(huc_crop):
    """Max |P + Irr - RO - DP - Es - Tr - AppLoss - dS| (mm/month) per scenario, months
    without 2019 gap fill only."""
    df = huc_crop[huc_crop.Filled == 0]
    c = {}
    for s in scenario_list:
        residual = df.P + df["Irr_" + s] - sum(df[f"{f}_{s}"] for f in FLUXES[1:])
        c["close_" + s] = residual.abs().max()
    return c


def check_coverage(published, pairs):
    """HUC12 x crop that is (or becomes) irrigated but has no depths."""
    need = [published[published.area_irr > 0].groupby(["huc12", "crop"]).area_irr.mean()
            .rename("area_m2").reset_index().assign(source="existing")]
    for fp in sorted(realloc_wp.glob("hucCropYear_*.zip")):
        d = pd.read_csv(fp, usecols=["huc12", "crop", "ActIrrExp_m2", "otherArea", "NonAgToAg_m2"]).fillna(0)
        d["area_m2"] = d.ActIrrExp_m2 + d.otherArea + d.NonAgToAg_m2      # new irrigated land, all tiers
        g = d.groupby(["huc12", "crop"]).area_m2.sum().div(len(year_list)).reset_index()
        need.append(g[g.area_m2 > 0].assign(source=fp.stem.replace("hucCropYear_", "")))
    need = pd.concat(need).merge(pairs.assign(ok=True), on=["huc12", "crop"], how="left")
    missing = need[need.ok.isna()].drop(columns="ok")
    return need, missing


# -------------------------------------------------
# 4. Main computation loop
# -------------------------------------------------
if __name__ == "__main__":
    intersection_area = read_intersection_area()
    huc = read_selected_hucs(intersection_area)
    published = pd.read_csv(water_savings_wp)
    published["Year"] = published.Year.astype(int)
    dropped = pd.read_csv(wp_irrdepth / "dropped.csv")

    crop_list = [c for c in CROPS if (wp_irrdepth / f"{c}_{year_list[0]}.parquet").exists()]
    checks, pairs = [], []
    for crop in crop_list:
        print(f"Processing {crop}...", flush=True)
        # HUC12s that lost a cell: their annual Irr can differ from water_savings.csv
        touched = huc[huc.pid.isin(dropped[dropped.crop == crop].pid)].huc12.unique()
        out = []
        for year_val in year_list:
            grid = read_grid_data(crop, year_val)
            huc_merged = merge_data(grid, huc.copy())
            huc_merged = compute_weighted_values(huc_merged)
            huc_crop = aggregate_weighted_values(huc_merged)
            huc_crop = compute_huc_depths(huc_crop)
            out.append(huc_crop)
            checks.append({"crop": crop, "Year": year_val, "huc12": huc_crop.huc12.nunique(),
                           **check_published(huc_crop, published, touched), **check_closure(huc_crop)})
        huc_crop = pd.concat(out, ignore_index=True)
        out_fp = save_data(huc_crop, crop)
        pairs.append(huc_crop[["huc12", "crop"]].drop_duplicates())
        k = pd.DataFrame(checks)
        k = k[k.crop == crop]
        print(f"Completed {crop}: {out_fp.name} | {k.huc12.iloc[0]:5d} HUC12s ({k.touched.iloc[0]:4d} with a "
              f"dropped cell) | annual Irr - water_savings: max {k.filter(like='clean_').max().max():.3f} mm, "
              f"{k.filter(like='touched_').max().max():.0f} mm with a dropped cell | "
              f"closure {k.filter(like='close_').max().max():.2f} mm/month", flush=True)
    pd.DataFrame(checks).to_csv(op_fol_huc_depth / "checks.csv", index=False)

    need, missing = check_coverage(published, pd.concat(pairs))
    missing.to_csv(op_fol_huc_depth / "no_cell.csv", index=False)
    print(f"HUC12 x crop needed: {len(need[['huc12', 'crop']].drop_duplicates()):,} | "
          f"without depths: {len(missing[['huc12', 'crop']].drop_duplicates()):,}")
    print("Done")
