#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Monthly water-balance depths (mm) per HUC12, crop and month on irrigated land, 2010-2019,
for the baseline and the three scenarios.

Aggregates the grid-cell depths of grid_depths_monthly.py to HUC12s. Each cell is weighted by
its overlap area with the HUC12 (as in src/analysis/grid_to_huc_depths.py), using only the
cells kept by grid_depths_monthly.py. One set of weights per HUC12 and crop is used for all
years, months, scenarios and fluxes, including P, so the water balance still closes at HUC12.

Every selected HUC12 and crop with at least one cell is written, also where the crop has no
irrigated area today: land newly irrigated under reallocation needs these depths too.

Inputs  (config)
    paths.rev2.grid_depths_monthly    <Crop>_<Year>.parquet and dropped.csv (grid_depths_monthly.py)
    paths.outputs.intersection_area_huc12pid, paths.outputs.selected_hucs
    paths.outputs.water_savings       published HUC12 annual depths (check only)
    paths.outputs.hucCropYear_final_outputs   reallocation results (coverage check only)
Outputs (config: paths.rev2.huc12_depths_irrigated)
    <Crop>.parquet  huc12, Year, Month, P, <flux>_<scenario> (mm), FilledShare (share of the
                    HUC12's weight in 2019 gap-filled months, grid_depths_monthly.py)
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

SCENARIOS = ["base", "eff", "mulch", "effMulch"]
VALUES = ["P"] + [f"{f}_{s}" for s in SCENARIOS for f in FLUXES]

# -------------------------------------------------
# 1. Configuration
# -------------------------------------------------
config = load_config()
paths = config["paths"]
grid_dir = out_path(paths["rev2"]["grid_depths_monthly"], mkdir=False)
intersection_fp = data_path(paths["outputs"]["intersection_area_huc12pid"])
selected_hucs_fp = data_path(paths["outputs"]["selected_hucs"])
water_savings_fp = data_path(paths["outputs"]["water_savings"])
realloc_dir = data_path(paths["outputs"]["hucCropYear_final_outputs"])
output_dir = out_path(paths["rev2"]["huc12_depths_irrigated"])           # folder; created


# -------------------------------------------------
# 2. Overlap-area weights
# -------------------------------------------------
def huc12_weights(overlap, pid):
    """Weights of the cells `pid` (sorted) in each HUC12.

    Returns cell row index per (HUC12, cell) pair, the sorted HUC12 codes, the start of each
    HUC12's block of pairs, and the weights (column vector, summing to 1 per HUC12).
    """
    x = overlap[overlap.pid.isin(pid)].sort_values(["huc12", "pid"])
    huc12, start = np.unique(x.huc12, return_index=True)
    cell_row = np.searchsorted(pid, x.pid)
    area = x.intersection_area_m2.to_numpy(float)
    total = np.add.reduceat(area, start)                                  # overlap area per HUC12
    weight = area / np.repeat(total, np.diff(np.r_[start, len(area)]))
    return cell_row, huc12, start, weight[:, None]


# -------------------------------------------------
# 3. Cell depths -> HUC12 depths, per crop
# -------------------------------------------------
def main():
    selected = pd.read_csv(selected_hucs_fp, usecols=["huc12"]).huc12.unique()
    overlap = pd.read_csv(intersection_fp)
    overlap = overlap[overlap.huc12.isin(selected)]
    assert not overlap.duplicated(["huc12", "pid"]).any()
    published = pd.read_csv(water_savings_fp)
    published["Year"] = published.Year.astype(int)
    dropped = pd.read_csv(grid_dir / "dropped.csv").drop_duplicates(["crop", "pid"])

    crops = [c for c in CROPS if (grid_dir / f"{c}_{YEARS[0]}.parquet").exists()]
    checks, pairs = [], []
    for crop in crops:
        out, weights = [], None
        # HUC12s that lost a cell: their annual Irr can differ from water_savings.csv
        touched = set(overlap[overlap.pid.isin(dropped[dropped.crop == crop].pid)].huc12)
        for year in YEARS:
            d = pd.read_parquet(grid_dir / f"{crop}_{year}.parquet", columns=["pid", "Month", "Filled"] + VALUES)
            pid = d.pid.to_numpy()[::12]
            assert (d.Month.to_numpy().reshape(-1, 12) == np.arange(1, 13)).all()
            assert (d.pid.to_numpy().reshape(-1, 12) == pid[:, None]).all()
            if weights is None:                                           # same cells every year
                assert (np.diff(pid) > 0).all()
                pid0 = pid
                cell_row, huc12, start, weights = huc12_weights(overlap, pid)
            assert (pid == pid0).all()

            # (cell, month, value) -> weighted sum over the cells of each HUC12
            X = np.column_stack([d[VALUES].to_numpy(np.float64), d.Filled.to_numpy(np.float64)])
            X = X.reshape(len(pid), 12, -1)
            h = np.stack([np.add.reduceat(X[cell_row, m] * weights, start, axis=0) for m in range(12)], axis=1)
            h = h.reshape(len(huc12) * 12, -1)
            o = pd.DataFrame(h.astype(np.float32), columns=VALUES + ["FilledShare"])
            o.insert(0, "Month", np.tile(np.arange(1, 13, dtype=np.int8), len(huc12)))
            o.insert(0, "Year", np.int16(year))
            o.insert(0, "huc12", np.repeat(huc12, 12))
            assert not o.isna().any().any()
            out.append(o)

            # Check 1: annual Irr against the published HUC12 depths
            annual = pd.DataFrame(h[:, [VALUES.index("Irr_" + s) for s in SCENARIOS]].reshape(len(huc12), 12, 4).sum(1),
                                  index=huc12, columns=SCENARIOS)
            pub = published[(published.crop == crop) & (published.Year == year)].set_index("huc12")
            both = pub.index.intersection(annual.index)
            diff = annual.loc[both].to_numpy() - pub.loc[both, [DEPTH_COLUMN[s] for s in SCENARIOS]].to_numpy()
            clean = ~both.isin(touched)
            c = dict(crop=crop, Year=year, huc12=len(huc12), touched=int((~clean).sum()),
                     in_ws_no_cell=len(pub.index.difference(annual.index)))
            for i, s in enumerate(SCENARIOS):
                c["clean_" + s] = np.abs(diff[clean, i]).max()
                c["touched_" + s] = np.abs(diff[~clean, i]).max() if (~clean).any() else 0
                # Check 2: P + Irr = RO + DP + Es + Tr + AppLoss + dS (months without gap fill)
                residual = o.P + o["Irr_" + s] - sum(o[f"{f}_{s}"] for f in FLUXES[1:])
                c["close_" + s] = float(residual[o.FilledShare == 0].abs().max())
            checks.append(c)

        pd.concat(out, ignore_index=True).to_parquet(output_dir / f"{crop}.parquet", index=False, compression="zstd")
        pairs.append(pd.DataFrame({"huc12": huc12, "crop": crop}))
        k = pd.DataFrame(checks)
        k = k[k.crop == crop]
        print(f"{crop:<12} {len(huc12):5d} HUC12s ({k.touched.iloc[0]:4d} with a dropped cell) | "
              f"annual Irr - water_savings: max {k.filter(like='clean_').max().max():.3f} mm, "
              f"{k.filter(like='touched_').max().max():.0f} mm with a dropped cell | "
              f"closure {k.filter(like='close_').max().max():.2f} mm/month", flush=True)
    pd.DataFrame(checks).to_csv(output_dir / "checks.csv", index=False)

    # -------------------------------------------------
    # 4. Coverage: every HUC12 x crop that is (or becomes) irrigated has depths
    # -------------------------------------------------
    pairs = pd.concat(pairs).assign(ok=True)
    need = [published[published.area_irr > 0].groupby(["huc12", "crop"]).area_irr.mean()
            .rename("area_m2").reset_index().assign(source="existing")]
    for fp in sorted(realloc_dir.glob("hucCropYear_*.zip")):
        d = pd.read_csv(fp, usecols=["huc12", "crop", "ActIrrExp_m2", "otherArea", "NonAgToAg_m2"]).fillna(0)
        d["area_m2"] = d.ActIrrExp_m2 + d.otherArea + d.NonAgToAg_m2      # new irrigated land, all tiers
        g = d.groupby(["huc12", "crop"]).area_m2.sum().div(len(YEARS)).reset_index()
        need.append(g[g.area_m2 > 0].assign(source=fp.stem.replace("hucCropYear_", "")))
    need = pd.concat(need).merge(pairs, on=["huc12", "crop"], how="left")
    missing = need[need.ok.isna()].drop(columns="ok")
    missing.to_csv(output_dir / "no_cell.csv", index=False)
    print(f"HUC12 x crop needed: {len(need[['huc12', 'crop']].drop_duplicates()):,} | "
          f"without depths: {len(missing[['huc12', 'crop']].drop_duplicates()):,}")
    print("Done")


if __name__ == "__main__":
    main()
