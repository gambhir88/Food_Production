#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Aggregate monthly grid-level depths of land BEFORE it becomes irrigated (rainfed) to HUC12,
with the irrigated scenario depths averaged over the same cells.

Under reallocation, saved water irrigates new land: rainfed cropland of the crop, or
non-agricultural land converted to it. The water this land used before (its former
evapotranspiration, runoff and percolation) comes from the rainfed AquaCrop runs (rf_no).
The change on new land is irrigated minus rainfed, so both are averaged over the same cells.
The aggregation follows huc12_depths_irrigated.py and src/analysis/grid_to_huc_depths.py
(same function names): depth x overlap area, summed per HUC12, divided by the summed area.
Differences from huc12_depths_irrigated.py:
    1. Paired cells only: cells kept by grid_depths_monthly.py that also have a rainfed run.
    2. A HUC12 that needs a rainfed depth but has no paired cell takes its nearest paired cell
       (distance from the overlap-weighted HUC12 centre); source = "nearest" in coverage.csv.
       A HUC12 needs one if it has rainfed land of the crop or converts rainfed or
       non-agricultural land to it in any reallocation scenario.
    3. <flux>_<scenario> here is the irrigated depth over the paired cells, not the
       huc12_depths_irrigated.py mean (which uses all irrigated cells).
The former use of converted non-agricultural land is the rainfed run of the same crop.
Applied water on new land stays huc12_depths_irrigated.py depth x new area; this file gives
the change per unit of new land.

Inputs  (config)
    paths.inputs.summary_v2_monthly   rainfed runs folder_<Crop>_rf_no.zip (read with
                                      grid_depths_monthly.load_run, incl. the 2019 gap fill)
    paths.rev2.grid_depths_monthly    irrigated cell depths
    paths.outputs.grid_depths         cell coordinates (efficientDepth_<first year>.csv)
    paths.outputs.water_savings       rainfed area of each crop today (area_nir)
    paths.outputs.hucCropYear_final_outputs   new irrigated land per reallocation scenario
    paths.outputs.intersection_area_huc12pid, paths.outputs.selected_hucs
Outputs (config: paths.rev2.huc12_depths_rainfed)
    <Crop>.parquet  huc12, crop, Year, Month, P, <RO|DP|Es|Tr|dS>_rf,
                    <flux>_<eff|mulch|effMulch> (mm), FilledShare (share of the HUC12's weight
                    in 2019 gap-filled months, irrigated or rainfed run)
    coverage.csv    per HUC12 and crop: paired cells, share of the HUC12's overlap area they
                    cover, source (overlap / nearest) and distance (km), whether needed
    checks.csv      per crop: paired cells, HUC12s, HUC12s needed, nearest-cell fills,
                    max closure error (mm/month) for rainfed and each scenario

Usage: python src/water_balance/huc12_depths_rainfed.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import CROPS, FLUXES, YEARS, data_path, load_config, out_path  # noqa: E402
from grid_depths_monthly import load_run  # noqa: E402

# -------------------------------------------------
# 1. Load configuration
# -------------------------------------------------
config = load_config()
paths = config["paths"]

wp_irrdepth = out_path(paths["rev2"]["grid_depths_monthly"], mkdir=False)  # grid-level monthly depths
wp_griddepth = data_path(paths["outputs"]["grid_depths"])  # cell coordinates
intersection_area_wp = data_path(paths["outputs"]["intersection_area_huc12pid"])  # HUC x PID intersection
selected_huc_wp = data_path(paths["outputs"]["selected_hucs"])  # selected HUCs
water_savings_wp = data_path(paths["outputs"]["water_savings"])  # rainfed area today
realloc_wp = data_path(paths["outputs"]["hucCropYear_final_outputs"])  # reallocation results
op_fol_huc_depth = out_path(paths["rev2"]["huc12_depths_rainfed"])  # output HUC-level depths (created)

# Depth columns (P, rainfed fluxes, irrigated fluxes per scenario, gap-fill flag) and year range
scenario_list = ["eff", "mulch", "effMulch"]
rainfed_list = ["RO", "DP", "Es", "Tr", "dS"]                 # rainfed land has no Irr or AppLoss
irrigated_cols = [f"{f}_{s}" for s in scenario_list for f in FLUXES]
col_list = ["P"] + [f"{f}_rf" for f in rainfed_list] + irrigated_cols + ["Filled"]
year_list = YEARS


# -------------------------------------------------
# 2. Helper functions (same as huc12_depths_irrigated.py)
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
    """Reads grid-level monthly irrigated depth file for a given crop and year."""
    usecols = ["pid", "Month", "P", "Filled"] + irrigated_cols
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
# 3. Rainfed runs and paired cells
# -------------------------------------------------
def read_cell_coordinates():
    """Cell coordinates (pid, POINT_X, POINT_Y)."""
    xy = pd.read_csv(wp_griddepth / f"efficientDepth_{year_list[0]}.csv", usecols=["pid", "POINT_X", "POINT_Y"])
    return xy.drop_duplicates("pid")


def read_irrigated_cells(crop):
    """Cells of the crop kept by grid_depths_monthly.py (same cells every year)."""
    return pd.read_parquet(wp_irrdepth / f"{crop}_{year_list[0]}.parquet", columns=["pid"]).pid.unique()


def read_rainfed_data(crop, cells, xy):
    """Monthly rainfed depths of `cells` in long form: pid, Year, Month, <flux>_rf, Filled_rf.

    Cells without a rainfed run are left out.
    """
    q = xy.set_index("pid").loc[cells]
    latlong = pd.Index(q.POINT_X.map(repr) + "_" + q.POINT_Y.map(repr))
    y, filled, have = load_run(crop, "rf_no", latlong)        # (cell, month, flux), 120 months
    assert (y[have][:, :, FLUXES.index("Irr")] == 0).all(), "irrigation in a rainfed run"
    n = int(have.sum())
    rf = pd.DataFrame({"pid": np.repeat(cells[have], len(year_list) * 12),
                       "Year": np.tile(np.repeat(year_list, 12), n),
                       "Month": np.tile(np.arange(1, 13), n * len(year_list))})
    for f in rainfed_list:
        rf[f + "_rf"] = y[have][:, :, FLUXES.index(f)].reshape(-1)
    rf["Filled_rf"] = filled[have].reshape(-1).astype(float)
    return rf


def merge_rainfed(grid, rf):
    """Irrigated and rainfed depths of the paired cells; a month counts as filled if either run was."""
    grid = grid.merge(rf, on=["pid", "Year", "Month"])
    grid["Filled"] = grid[["Filled", "Filled_rf"]].max(axis=1)
    return grid.drop(columns="Filled_rf")


# -------------------------------------------------
# 4. HUC12s that need a rainfed depth, and the nearest-cell fill
# -------------------------------------------------
def needed_hucs():
    """HUC12 x crop pairs that need a rainfed depth.

    kind = 'rf' (rainfed land of the crop today, or converted in any scenario) or 'nonag'
    (non-agricultural land converted to the crop).
    """
    ws = pd.read_csv(water_savings_wp, usecols=["huc12", "crop", "area_nir"])
    need = [ws[ws.area_nir > 0][["huc12", "crop"]].assign(kind="rf")]
    for fp in sorted(realloc_wp.glob("hucCropYear_*.zip")):
        d = pd.read_csv(fp, usecols=["huc12", "crop", "ActIrrExp_m2", "otherArea", "NonAgToAg_m2"]).fillna(0)
        rainfed_converted = d.ActIrrExp_m2 + d.otherArea
        need.append(d[rainfed_converted > 0][["huc12", "crop"]].assign(kind="rf"))
        need.append(d[d.NonAgToAg_m2 > 0][["huc12", "crop"]].assign(kind="nonag"))
    return pd.concat(need).drop_duplicates()


def huc12_centres(huc, xy):
    """Overlap-weighted centre (x, y) of each HUC12."""
    df = huc.merge(xy, on="pid")
    df["x"] = df.POINT_X * df.intersection_area
    df["y"] = df.POINT_Y * df.intersection_area
    df = df.groupby("huc12")[["x", "y", "intersection_area"]].sum()
    df["x"] = df.x / df.intersection_area
    df["y"] = df.y / df.intersection_area
    return df[["x", "y"]]


def nearest_cells(hucs, centres, cells_xy):
    """For each HUC12 in `hucs`, the nearest cell of `cells_xy` (pid, POINT_X, POINT_Y), area 1."""
    rows = []
    for h in hucs:
        c = centres.loc[h]
        km = np.hypot((cells_xy.POINT_X - c.x) * np.cos(np.radians(c.y)), cells_xy.POINT_Y - c.y) * 111.2
        i = km.to_numpy().argmin()
        rows.append((h, cells_xy.pid.iloc[i], 1.0, km.iloc[i]))
    return pd.DataFrame(rows, columns=["huc12", "pid", "intersection_area", "km"])


def compute_coverage(crop, huc_crop, huc, cells, near, need_rf, need_all):
    """Per HUC12: paired cells, share of the overlap area of all irrigated cells they cover,
    source (overlap / nearest) and distance, and whether a rainfed depth is needed."""
    cv = huc_crop.groupby("huc12").agg(cells=("pid", "count"), area=("intersection_area", "sum"))
    total = huc[huc.pid.isin(cells)].groupby("huc12").intersection_area.sum()
    cv["cover"] = cv.area / total.reindex(cv.index)
    cv = cv.drop(columns="area").reset_index()
    cv.insert(1, "crop", crop)
    cv["source"] = np.where(cv.huc12.isin(near.huc12), "nearest", "overlap")
    cv.loc[cv.source == "nearest", "cover"] = 0
    cv = cv.merge(near[["huc12", "km"]], on="huc12", how="left")
    cv["needed_rf"] = cv.huc12.isin(need_rf)
    cv["needed"] = cv.huc12.isin(need_all)
    return cv


# -------------------------------------------------
# 5. Check
# -------------------------------------------------
def check_closure(huc_crop):
    """Max |residual| (mm/month) of each balance, months without 2019 gap fill only.
    Rainfed: P = RO + DP + Es + Tr + dS. Irrigated: P + Irr = RO + DP + Es + Tr + AppLoss + dS."""
    df = huc_crop[huc_crop.Filled == 0]
    c = {"close_rf": (df.P - sum(df[f + "_rf"] for f in rainfed_list)).abs().max()}
    for s in scenario_list:
        residual = df.P + df["Irr_" + s] - sum(df[f"{f}_{s}"] for f in FLUXES[1:])
        c["close_" + s] = residual.abs().max()
    return c


# -------------------------------------------------
# 6. Main computation loop
# -------------------------------------------------
if __name__ == "__main__":
    intersection_area = read_intersection_area()
    huc = read_selected_hucs(intersection_area)
    xy = read_cell_coordinates()
    centres = huc12_centres(huc, xy)
    need = needed_hucs()

    coverage, checks = [], []
    for crop in CROPS:
        print(f"Processing {crop}...", flush=True)
        cells = read_irrigated_cells(crop)
        rf = read_rainfed_data(crop, cells, xy)
        paired = rf.pid.unique()

        # weights: overlap areas of the paired cells, plus the nearest paired cell where none overlaps
        need_all = need[need.crop == crop].huc12.unique()
        need_rf = need[(need.crop == crop) & (need.kind == "rf")].huc12.unique()
        huc_crop = huc[huc.pid.isin(paired)]
        lacking = np.setdiff1d(need_all, huc_crop.huc12)
        near = nearest_cells(lacking, centres, xy[xy.pid.isin(paired)])
        huc_crop = pd.concat([huc_crop, near.drop(columns="km")])
        cv = compute_coverage(crop, huc_crop, huc, cells, near, need_rf, need_all)
        coverage.append(cv)

        out = []
        for year_val in year_list:
            grid = merge_rainfed(read_grid_data(crop, year_val), rf[rf.Year == year_val])
            huc_merged = merge_data(grid, huc_crop.copy())
            huc_merged = compute_weighted_values(huc_merged)
            huc_year = aggregate_weighted_values(huc_merged)
            huc_year = compute_huc_depths(huc_year)
            out.append(huc_year)
        huc_depths = pd.concat(out, ignore_index=True)
        assert not huc_depths[col_list].isna().any().any()
        out_fp = save_data(huc_depths, crop)

        close = check_closure(huc_depths)
        checks.append(dict(crop=crop, rf_cells=len(paired), huc12=huc_depths.huc12.nunique(), needed=len(need_all),
                           nearest=len(lacking), **close))
        cn = cv[cv.needed]
        print(f"Completed {crop}: {out_fp.name} | paired cells {len(paired):6,} | HUC12s needed {len(need_all):5,}, "
              f"nearest-cell {len(lacking):3d} (max {near.km.max() if len(near) else 0:.0f} km) | median cover "
              f"{cn.cover.median():.2f}, <50%: {(cn.cover < .5).sum()} | closure {max(close.values()):.2f} mm/month",
              flush=True)

    coverage = pd.concat(coverage)
    coverage.to_csv(op_fol_huc_depth / "coverage.csv", index=False)
    pd.DataFrame(checks).to_csv(op_fol_huc_depth / "checks.csv", index=False)
    nonag = need[need.kind == "nonag"].merge(coverage[["huc12", "crop", "cells"]], on=["huc12", "crop"], how="left")
    print(f"Non-agricultural conversion HUC12 x crop: {len(nonag):,}, with a rainfed depth: {nonag.cells.notna().sum():,}")
    print("Done")
