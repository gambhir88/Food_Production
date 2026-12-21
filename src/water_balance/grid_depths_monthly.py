#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Monthly water-balance depths (mm) per grid cell and crop for the baseline and the three
scenarios, 2010-2019.

This is the monthly version of src/preprocessing/water_savings.py: the same rules, applied to
every flux of the water balance instead of irrigation only.

Rules
    Lowest-irrigation rule: sprinkler never uses more water than flood, drip never more than
        sprinkler or flood, and mulch never more than no mulch. For each cell, crop and year,
        the run with the lowest ANNUAL irrigation is picked (common.RUN_FALLBACK), and every
        flux of every month is taken from that same run, so each depth set is one simulation
        and its water balance closes.
    AquaCrop runs: <system>_<mulch>, system fl = flood, sp = sprinkler, dr = drip (Cotton,
        Potato and Tomato only); mulch no = none, or = organic mulch.
    Scenarios (column suffix, name in the paper)
        base      Baseline: today's mix of irrigation systems, no mulch. Each cell's depth is
                  the mean of fl_no, sp_no and dr_no weighted by the cell's FRIS acres under
                  flood, sprinkler and drip (e.g. 70 % sprinkler and 30 % flood acres ->
                  0.7 x sp_no + 0.3 x fl_no). Same weights as gridDepths.
        eff       Technology: every acre switches to the crop's most efficient system
                  (config: processing.most_efficient), no mulch: sp_no for most crops,
                  fl_no for Rice (flooded), dr_no for Tomato.
        mulch     Mulching: today's mix of systems (same acre weights as base), with organic
                  mulch: weighted mean of fl_or, sp_or and dr_or.
        effMulch  Comprehensive: most efficient system plus mulch: sp_or for most crops,
                  dr_or for Tomato. Rice also uses sp_or here, as in Table 1.
        The water saving of a scenario is base minus the scenario (e.g. Irr_base - Irr_eff).
    AppLoss = (1 - application efficiency of the picked run) x Irr, before weighting.
    dS = S_end - S_end of the previous month within one run, before picking (the picked run
        can change between years).
    Fluxes are not capped (capping would break the water balance).
    Missing runs: a cell without output for any of a crop's runs is left out for that crop
        (listed in dropped.csv).
    Sunflower has FRIS drip acres but no drip runs as it does not cross the threshold: its weights use flood and sprinkler acres
        only, so its annual Irr differs from gridDepths (checks.csv).

2019 gap fill
    Some 2019 simulations stop at the last harvest, so later months are partly or wholly
    missing (ValidDays < days in month). These months are filled from the cell's own
    2010-2018 mean of the same calendar month: simulated days are kept, the mean is added for
    the missing days (mean x missing days / days in month), irrigation stays as simulated,
    and S_end is the 2010-2018 mean. Filled = 1 marks these months; they do not close against
    the actual 2019 rain.

Only cells that overlap a selected HUC12 are kept.

Inputs  (config)
    paths.inputs.summary_v2_monthly   AquaCrop monthly outputs, folder_<Crop>_<run>.zip
    paths.outputs.grid_depths         gridDepths (FRIS acres, most efficient system, annual depths)
    paths.outputs.selected_hucs, paths.outputs.intersection_area_huc12pid
    paths.rev2.cell_climate_monthly   monthly P (cell_climate_monthly.py)
Outputs (config: paths.rev2.grid_depths_monthly)
    <Crop>_<Year>.parquet   pid, Month, Filled, P, <flux>_<scenario>
    checks.csv              per crop and year: cells, dropped cells, filled months, share of
                            picks switched to another run, max closure error (mm/month) and
                            max |annual Irr - gridDepths| (mm)
    dropped.csv             cells left out (crop, run, pid)

Usage: python src/water_balance/grid_depths_monthly.py [Crop ...]
"""

import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as pc

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import (CROPS, DEPTH_COLUMN, DRIP_CROPS, EFFICIENCY, FLUXES,  # noqa: E402
                    RUN_FALLBACK, YEARS, data_path, load_config, out_path)

# Columns read from the AquaCrop monthly outputs
RAW = ["Irr", "RO", "DP", "Es", "Tr", "S_end"]
# Fluxes filled in 2019 gaps with the 2010-2018 mean (Irr stays as simulated; S_end is replaced)
GAP_FILL = ["RO", "DP", "Es", "Tr"]
N_MONTHS = 12 * len(YEARS)
# Days in each month; index 0 = December of the year before the first year
DAYS_IN_MONTH = np.array([31] + [pd.Period(f"{y}-{m:02d}").days_in_month for y in YEARS for m in range(1, 13)])

# -------------------------------------------------
# 1. Configuration
# -------------------------------------------------
config = load_config()
paths = config["paths"]
summary_dir = data_path(paths["inputs"]["summary_v2_monthly"])
grid_depths_dir = data_path(paths["outputs"]["grid_depths"])
selected_hucs_fp = data_path(paths["outputs"]["selected_hucs"])
intersection_fp = data_path(paths["outputs"]["intersection_area_huc12pid"])
climate_fp = out_path(paths["rev2"]["cell_climate_monthly"], mkdir=False)
output_dir = out_path(paths["rev2"]["grid_depths_monthly"])            # folder; created


# -------------------------------------------------
# 2. Read one AquaCrop run
# -------------------------------------------------
def fill_2019_gaps(x, valid_days):
    """Fill the months of the last year with missing days, in place. Returns the filled mask.

    x: (cell, 1 + N_MONTHS, RAW) monthly values; valid_days: (cell, 1 + N_MONTHS) simulated days.
    """
    missing = DAYS_IN_MONTH - valid_days                   # NaN where the month has no row
    last = slice(N_MONTHS - 11, N_MONTHS + 1)               # months of the last year
    assert not (missing[:, 1:N_MONTHS - 11] > 0).any(), "missing days before the last year"
    gap = missing[:, last] > 0                              # (cell, 12)
    if not gap.any():
        return np.zeros(gap.shape, bool)
    cells = np.flatnonzero(gap.any(1))
    # 2010-2018 mean of each calendar month, for the cells with a gap
    hist = x[cells, 1:N_MONTHS - 11].reshape(len(cells), len(YEARS) - 1, 12, len(RAW)).astype(np.float64)
    assert not np.isnan(hist).any(), "incomplete history behind a 2019 gap"
    mean = hist.mean(axis=1)                                # (gap cell, 12, RAW)
    frac = missing[cells, last] / DAYS_IN_MONTH[last]       # share of the month not simulated
    g = gap[cells]
    block = x[cells, last]                                  # copy, (gap cell, 12, RAW)
    for v in GAP_FILL:
        j = RAW.index(v)
        block[..., j] = np.where(g, np.nan_to_num(block[..., j]) + mean[..., j] * frac, block[..., j])
    j = RAW.index("S_end")
    block[..., j] = np.where(g, mean[..., j], block[..., j])
    x[cells, last] = block
    return gap


def load_run(crop, run, latlong):
    """Monthly fluxes of one AquaCrop run for the cells in `latlong` (pandas Index).

    Returns y (cell, N_MONTHS, FLUXES) float32, filled (cell, N_MONTHS) and have (cell):
    whether the cell was simulated.
    """
    fp = summary_dir / f"folder_{crop}_{run}.zip"
    x = np.full((len(latlong), N_MONTHS + 1, len(RAW)), np.nan, np.float32)   # month 0 = Dec of the year before
    valid = np.full((len(latlong), N_MONTHS + 1), np.nan, np.float32)
    types = {**{c: pa.float32() for c in RAW}, "Year": pa.int32(), "Month": pa.int32(), "ValidDays": pa.float32()}
    with zipfile.ZipFile(fp) as z, z.open(z.namelist()[0]) as fh:
        reader = pc.open_csv(
            fh, read_options=pc.ReadOptions(block_size=32 << 20, use_threads=False),
            convert_options=pc.ConvertOptions(include_columns=["Year", "Month", "latlong", "ValidDays"] + RAW,
                                              column_types=types))
        for batch in reader:
            b = pa.Table.from_batches([batch])
            enc = b["latlong"].combine_chunks().dictionary_encode()
            enc = enc.chunk(0) if isinstance(enc, pa.ChunkedArray) else enc
            c = latlong.get_indexer(enc.dictionary.to_pandas())[enc.indices.to_numpy()]
            k = (b["Year"].to_numpy() - YEARS[0]) * 12 + b["Month"].to_numpy()
            ok = (c >= 0) & (k >= 0) & (k <= N_MONTHS)
            for j, v in enumerate(RAW):
                x[c[ok], k[ok], j] = b[v].to_numpy()[ok]
            valid[c[ok], k[ok]] = b["ValidDays"].to_numpy()[ok]

    filled = np.zeros((len(latlong), N_MONTHS), bool)
    filled[:, -12:] = fill_2019_gaps(x, valid)
    have = ~np.isnan(x[:, 1:, 0]).all(1)
    assert not np.isnan(x[have]).any(), f"{fp.name}: month missing"

    y = np.empty((len(latlong), N_MONTHS, len(FLUXES)), np.float32)
    y[:, :, :5] = x[:, 1:, :5]                                          # Irr, RO, DP, Es, Tr
    y[:, :, 5] = (1 - EFFICIENCY[run[:2]]) * x[:, 1:, 0]                # AppLoss
    y[:, :, 6] = np.diff(x[:, :, 5], axis=1)                            # dS
    return y, filled, have


# -------------------------------------------------
# 3. Scenario depths per crop and year
# -------------------------------------------------
def main(crops):
    sel = pd.read_csv(selected_hucs_fp, usecols=["huc12"]).huc12
    ia = pd.read_csv(intersection_fp, usecols=["huc12", "pid"])
    pids = np.unique(ia[ia.huc12.isin(sel)].pid)

    cols = ["pid", "POINT_X", "POINT_Y", "crop", "Spr_acres", "Gravt_acres", "Drip_acres",
            "efficientTech"] + [DEPTH_COLUMN[s] for s in ["base", "eff", "mulch", "effMulch"]]
    grid = {}
    for year in YEARS:
        g = pd.read_csv(grid_depths_dir / f"efficientDepth_{year}.csv", usecols=cols)
        g = g[g.pid.isin(pids) & g.crop.isin(crops)]
        for crop, q in g.groupby("crop"):
            grid[crop, year] = q.sort_values("pid").reset_index(drop=True)

    cl = pd.read_parquet(climate_fp, columns=["latlong", "Year", "Month", "P"])
    cat = pd.Index(cl.latlong.cat.categories)
    P = np.full((len(cat), N_MONTHS), np.nan, np.float32)
    P[cl.latlong.cat.codes, (cl.Year.astype(int) - YEARS[0]) * 12 + cl.Month - 1] = cl.P
    del cl

    checks, dropped = [], []
    for crop in crops:
        t0 = time.time()
        q = grid[crop, YEARS[0]]
        pid = q.pid.to_numpy()
        latlong = pd.Index(q.POINT_X.map(repr) + "_" + q.POINT_Y.map(repr))
        runs = ["fl_no", "sp_no", "fl_or", "sp_or"] + (["dr_no", "dr_or"] if crop in DRIP_CROPS else [])
        with ThreadPoolExecutor(2) as ex:
            R = dict(zip(runs, ex.map(lambda r: load_run(crop, r, latlong), runs)))
        have = np.logical_and.reduce([R[r][2] for r in runs])
        filled = np.logical_or.reduce([R[r][1] for r in runs])
        for r in runs:
            dropped.append(pd.DataFrame({"crop": crop, "run": r, "pid": pid[~R[r][2]]}))
        ix = np.flatnonzero(have)
        p = P[cat.get_indexer(latlong)]

        for year in YEARS:
            g = grid[crop, year]
            assert (g.pid.to_numpy() == pid).all()
            s = slice((year - YEARS[0]) * 12, (year - YEARS[0] + 1) * 12)
            X = {r: R[r][0][ix, s] for r in runs}
            annual_irr = {r: X[r][:, :, 0].sum(1, dtype=float) for r in runs}

            def pick(run):
                """Lowest-annual-irrigation run among the fallbacks; share of cells switched."""
                order = [r for r in RUN_FALLBACK[run] if r in X]
                best, a = X[order[0]].copy(), annual_irr[order[0]].copy()
                switched = np.zeros(len(a), bool)
                for r in order[1:]:
                    low = annual_irr[r] < a - 1e-3
                    best[low], a[low] = X[r][low], annual_irr[r][low]
                    switched |= low
                return best, switched.mean()

            # FRIS acres per system = weights of today's mix (base and mulch scenarios).
            # Crops without drip runs use flood + sprinkler only (drops Sunflower's drip acres).
            w = {t: g.loc[ix, c].to_numpy(float)
                 for t, c in [("sp", "Spr_acres"), ("fl", "Gravt_acres"), ("dr", "Drip_acres")]}
            techs = ["sp", "fl"] + (["dr"] if crop in DRIP_CROPS else [])
            if crop != "Sunflower" and crop not in DRIP_CROPS:
                assert (w["dr"] == 0).all()
            total_w = sum(w[t] for t in techs)
            assert (total_w > 0).all()

            picked, switched = {}, {}
            for r in runs:
                picked[r], switched[r] = pick(r)

            def mix(mulch):
                """Today's mix of systems: acre-weighted mean of the picked runs (mulch 'no' or 'or')."""
                return sum(picked[f"{t}_{mulch}"] * (w[t] / total_w)[:, None, None] for t in techs).astype(np.float32)

            # e = the crop's most efficient system (sprinkler; flood for Rice; drip for Tomato)
            e = {"sprinkler": "sp", "flood": "fl", "drip": "dr"}[g.efficientTech.iloc[0]]
            scen = {
                "base": mix("no"),                                   # Baseline: today's mix, no mulch
                "eff": picked[e + "_no"],                            # Technology: efficient system, no mulch
                "mulch": mix("or"),                                  # Mulching: today's mix + mulch
                "effMulch": picked["dr_or" if e == "dr" else "sp_or"],  # Comprehensive (Rice: sp_or, as in Table 1)
            }

            fl, pp = filled[ix, s], p[ix, s]
            out = {"pid": np.repeat(pid[ix].astype(np.int32), 12),
                   "Month": np.tile(np.arange(1, 13, dtype=np.int8), len(ix)),
                   "Filled": fl.ravel(), "P": pp.ravel().round(2)}
            c = dict(crop=crop, Year=year, cells=len(ix), dropped=len(pid) - len(ix),
                     filled_months=int(fl.sum()),
                     pct_switched=" ".join(f"{r}:{100 * v:.1f}" for r, v in switched.items() if v > 0))
            for name, v in scen.items():
                residual = pp + v[:, :, 0] - v[:, :, 1:].sum(2)          # P + Irr - outflows - dS
                c["close_" + name] = float(np.abs(residual[~fl]).max())
                if name in DEPTH_COLUMN:
                    c["irr_" + name] = float(np.abs(v[:, :, 0].sum(1) - g.loc[ix, DEPTH_COLUMN[name]].to_numpy()).max())
                for j, f in enumerate(FLUXES):
                    out[f"{f}_{name}"] = v[:, :, j].ravel().round(2)
            d = pd.DataFrame(out)
            assert not d.isna().any().any()
            d.to_parquet(output_dir / f"{crop}_{year}.parquet", index=False, compression="zstd")
            checks.append(c)
        del R

        k = pd.DataFrame(checks)
        k = k[k.crop == crop]
        print(f"{crop}: {k.cells.iloc[0]:,} cells, {k.dropped.iloc[0]:,} dropped | "
              f"max |annual Irr - gridDepths| {k.filter(like='irr_').max().max():.3f} mm | "
              f"max closure error {k.filter(like='close_').max().max():.2f} mm/month | "
              f"{time.time() - t0:.0f} s", flush=True)

    tag = "" if len(crops) == len(CROPS) else "_" + "_".join(crops)
    pd.DataFrame(checks).to_csv(output_dir / f"checks{tag}.csv", index=False)
    pd.concat(dropped).to_csv(output_dir / f"dropped{tag}.csv", index=False)
    print("Done")


if __name__ == "__main__":
    main(sys.argv[1:] or CROPS)
