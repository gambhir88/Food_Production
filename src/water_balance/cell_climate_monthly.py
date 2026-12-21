#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Monthly precipitation and reference evapotranspiration for every model grid cell, 2010-2019.

AquaCrop-OS was forced with daily gridMET (Abatzoglou, 2013): precipitation (pr) and
short-grass reference ET (pet). This script sums the daily gridMET values to months at each
model grid cell, giving the P and ETo terms of the monthly water balance. The model grid
cells sit on gridMET nodes (checked below), so no interpolation is needed.

Inputs  (config: paths.inputs)
    latlong_fp   model grid cells (POINT_X, POINT_Y)
    gridmet_dir  gridMET daily files {pr,pet}_{year}.nc, 2010-2019
                 (https://www.northwestknowledge.net/metdata/data/)
Output  (config: paths.rev2, under outputs_rev2)
    cell_climate_monthly  parquet: latlong ("<lon>_<lat>"), Year, Month,
                          P, ETo (mm/month), MissingDays (days with no gridMET value)

Usage: python src/water_balance/cell_climate_monthly.py
"""

import sys
from pathlib import Path

import netCDF4 as nc
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import YEARS, data_path, load_config, out_path  # noqa: E402

# output column -> (gridMET file prefix, netCDF variable name)
VARIABLES = {"P": ("pr", "precipitation_amount"),
             "ETo": ("pet", "potential_evapotranspiration")}

# -------------------------------------------------
# 1. Configuration
# -------------------------------------------------
config = load_config()
paths = config["paths"]
latlong_fp = data_path(paths["inputs"]["latlong_fp"])
gridmet_dir = data_path(paths["inputs"]["gridmet_dir"])
output_fp = out_path(paths["rev2"]["cell_climate_monthly"])


def gridmet_file(var, year):
    """Path of a gridMET daily file."""
    fp = gridmet_dir / f"{var}_{year}.nc"
    if not fp.exists():
        sys.exit(f"Missing {fp}: download it from https://www.northwestknowledge.net/metdata/data/")
    return fp


# -------------------------------------------------
# 2. Model grid cells -> gridMET node indices
# -------------------------------------------------
cells = pd.read_csv(latlong_fp, usecols=["POINT_X", "POINT_Y"])
lon = cells["POINT_X"].to_numpy()
lat = cells["POINT_Y"].to_numpy()
latlong = cells["POINT_X"].astype(str) + "_" + cells["POINT_Y"].astype(str)
print(f"{len(cells):,} grid cells")

with nc.Dataset(gridmet_file("pr", YEARS[0])) as d:
    glat, glon = d["lat"][:].data, d["lon"][:].data

# gridMET is a regular 1/24 degree grid; latitude descends, longitude ascends
ii = np.rint((glat[0] - lat) / (glat[0] - glat[1])).astype(int)
jj = np.rint((lon - glon[0]) / (glon[1] - glon[0])).astype(int)
assert ii.min() >= 0 and ii.max() < len(glat), "cell outside the gridMET latitudes"
assert jj.min() >= 0 and jj.max() < len(glon), "cell outside the gridMET longitudes"
offset = np.maximum(np.abs(glat[ii] - lat), np.abs(glon[jj] - lon))
assert offset.max() <= 0.001, f"cell centres not on gridMET nodes (max offset {offset.max():.4f} deg)"

# -------------------------------------------------
# 3. Daily gridMET -> monthly sums per cell
# -------------------------------------------------
frames = []
for year in YEARS:
    month_of_day = pd.date_range(f"{year}-01-01", f"{year}-12-31").month.to_numpy()
    sums = {col: np.zeros((12, len(cells))) for col in VARIABLES}
    missing = np.zeros((12, len(cells)), dtype=np.int16)

    for col, (var, name) in VARIABLES.items():
        with nc.Dataset(gridmet_file(var, year)) as d:
            v = d[name]
            v.set_auto_maskandscale(False)          # raw integers; scaled below
            assert v.shape[0] == len(month_of_day), (var, year, v.shape)
            scale, add = float(v.scale_factor), float(v.add_offset)
            fill = v.getncattr("_FillValue")
            for m in range(12):                     # one month at a time keeps memory low
                days = np.flatnonzero(month_of_day == m + 1)
                raw = v[days[0]:days[-1] + 1][:, ii, jj]        # (day, cell)
                miss = raw == fill
                sums[col][m] = np.where(miss, 0.0, raw * scale + add).sum(axis=0)
                missing[m] += miss.sum(axis=0).astype(np.int16)

    for m in range(12):
        frames.append(pd.DataFrame({
            "latlong": latlong,
            "Year": np.int16(year),
            "Month": np.int8(m + 1),
            "P": sums["P"][m].astype(np.float32),
            "ETo": sums["ETo"][m].astype(np.float32),
            "MissingDays": missing[m],
        }))
    print(year, "done")

# -------------------------------------------------
# 4. Save
# -------------------------------------------------
df = pd.concat(frames, ignore_index=True)
df["latlong"] = df["latlong"].astype("category")
df.to_parquet(output_fp, index=False)

annual = (df.groupby(["latlong", "Year"], observed=True)[["P", "ETo"]].sum()
          .groupby("latlong", observed=True).mean())
print(f"{len(df):,} rows; cells with missing days: "
      f"{df.loc[df.MissingDays > 0, 'latlong'].nunique():,}")
print(f"Mean annual P: median {annual.P.median():.0f} mm ({annual.P.min():.0f}-{annual.P.max():.0f}); "
      f"ETo: median {annual.ETo.median():.0f} mm ({annual.ETo.min():.0f}-{annual.ETo.max():.0f})")
print("Wrote", output_fp)
