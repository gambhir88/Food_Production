#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Monthly water balance of each HUC12, 2010-2019, for the three scenarios and the reallocation
shares. Volume (m3) = depth (mm) / 1000 x area (m2), per crop, then summed over crops.

Existing irrigated land (baseline minus scenario): dA applied water (Irr), dET (Es + Tr),
dRF return flow (RO + DP + AppLoss), ddS soil storage; dA = dET + dRF + ddS.
New irrigated land, k = ag (former rainfed cropland) or na (former non-agricultural land):
W_k applied water, ETn_k and dSn_k = irrigated minus rainfed ET and storage, RFn_k = W_k - ETn_k - dSn_k.
Real water saving: dD = (dA - W) + beta (RFn - dRF). The split into rivers and aquifers is made
in src/routing/routing_stress.py. The Budyko former ET is a check only; it is not used in dD.

Outputs (paths.rev2.huc12_balance): existing_<scenario>.parquet, new_<scenario><pct>.parquet
(m3 per HUC12, year and month), national.csv (km3/yr), checks.csv, budyko_check.csv.

Usage: python src/water_balance/huc12_balance.py
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import (BETA, CROPS, DEPTH_COLUMN, REALLOCATION_PCT, SCENARIO_NAME,  # noqa: E402
                    SCENARIO_STEM, YEARS, data_path, load_config, out_path)

# -------------------------------------------------
# 1. Load configuration
# -------------------------------------------------
config = load_config()
paths = config["paths"]

wp_irrdepth = out_path(paths["rev2"]["huc12_depths_irrigated"], mkdir=False)  # HUC12 irrigated depths
wp_rfdepth = out_path(paths["rev2"]["huc12_depths_rainfed"], mkdir=False)  # HUC12 rainfed depths
budyko_wp = out_path(paths["rev2"]["budyko_former_et"], mkdir=False)  # Budyko former ET
water_savings_fp = data_path(paths["outputs"]["water_savings"])  # irrigated area today
realloc_wp = data_path(paths["outputs"]["hucCropYear_final_outputs"])  # reallocation results
op_fol_balance = out_path(paths["rev2"]["huc12_balance"])  # output folder (created)

scenario_list = ["eff", "mulch", "effMulch"]
pct_list = REALLOCATION_PCT
year_list = YEARS
keys = ["huc12", "Year", "Month"]
existing_cols = ["dA", "dET", "dRF", "ddS"]
land_list = ["ag", "na"]
new_cols = [f"{v}_{k}" for k in land_list for v in ["W", "ETn", "dSn", "RFn"]]


# -------------------------------------------------
# 2. Read areas and depths
# -------------------------------------------------
def read_existing_area():
    """Irrigated area today (m2) per HUC12, crop and year."""
    df = pd.read_csv(water_savings_fp, usecols=["huc12", "crop", "Year", "area_irr"])
    df["Year"] = df["Year"].astype(int)
    return df[df.area_irr > 0]


def read_new_area(scenario, pct):
    """New irrigated area (m2) by former land use, and its utilized water (m3), from the reallocation."""
    fp = realloc_wp / f"hucCropYear_{SCENARIO_STEM[scenario]}{pct}.zip"
    df = pd.read_csv(fp, usecols=["huc12", "crop", "Year", "ActIrrExp_m2", "otherArea", "NonAgToAg_m2",
                                  "Utilized_m3", "poolUtilized", "secPoolUtilized_m3"]).fillna(0)
    assert not df.duplicated(["huc12", "crop", "Year"]).any()
    df["Year"] = df["Year"].astype(int)
    df["area_ag"] = df.ActIrrExp_m2 + df.otherArea                   # rainfed cropland (Tiers 1-2)
    df["area_na"] = df.NonAgToAg_m2                                  # non-agricultural land (Tier 3)
    df["utilized_ag"] = df.Utilized_m3 + df.poolUtilized
    df["utilized_na"] = df.secPoolUtilized_m3
    return df[["huc12", "crop", "Year", "area_ag", "area_na", "utilized_ag", "utilized_na"]]


def read_irrigated_depths(crop, scenario):
    """Irrigated depths (mm) for baseline and scenario, with ET and RF added."""
    cols = [f"{v}_{s}" for s in ["base", scenario] for v in ["Irr", "Es", "Tr", "RO", "DP", "AppLoss", "dS"]]
    df = pd.read_parquet(wp_irrdepth / f"{crop}.parquet", columns=["huc12", "crop", "Year", "Month"] + cols)
    for s in ["base", scenario]:
        df[f"ET_{s}"] = df[f"Es_{s}"] + df[f"Tr_{s}"]
        df[f"RF_{s}"] = df[f"RO_{s}"] + df[f"DP_{s}"] + df[f"AppLoss_{s}"]
    return df


def read_rainfed_depths(crop, scenario):
    """Rainfed and irrigated ET and dS (mm) of the paired cells (former use of new land)."""
    cols = [f"{v}_{s}" for s in ["rf", scenario] for v in ["Es", "Tr", "dS"]]
    df = pd.read_parquet(wp_rfdepth / f"{crop}.parquet", columns=["huc12", "crop", "Year", "Month"] + cols)
    for s in ["rf", scenario]:
        df[f"ET_{s}"] = df[f"Es_{s}"] + df[f"Tr_{s}"]
    return df


# -------------------------------------------------
# 3. Volumes
# -------------------------------------------------
def merge_depth_and_area(area, depth, area_col):
    """Adds the 12 monthly depths to each area row; fails if any are missing."""
    area = area[area[area_col] > 0]
    df = area.merge(depth, on=["huc12", "crop", "Year"], how="left")
    assert not df.Month.isna().any(), f"{area_col}: HUC12 x crop x year without depths"
    assert (df.groupby(["huc12", "crop", "Year"]).size() == 12).all()
    return df


def existing_volumes(area, irr, scenario):
    """dA, dET, dRF, ddS (m3) = (baseline - scenario depth) x existing area, one crop."""
    df = merge_depth_and_area(area, irr, "area_irr")
    m3_per_mm = df.area_irr / 1000
    df["dA"] = (df.Irr_base - df[f"Irr_{scenario}"]) * m3_per_mm
    df["dET"] = (df.ET_base - df[f"ET_{scenario}"]) * m3_per_mm
    df["dRF"] = (df.RF_base - df[f"RF_{scenario}"]) * m3_per_mm
    df["ddS"] = (df.dS_base - df[f"dS_{scenario}"]) * m3_per_mm
    return df[keys + existing_cols]


def new_volumes(area, irr, rf, scenario):
    """W, ETn, dSn, RFn (m3) on new land, for ag and na, one crop."""
    depth = irr[["huc12", "crop", "Year", "Month", f"Irr_{scenario}"]].merge(
        rf[["huc12", "crop", "Year", "Month", f"ET_{scenario}", "ET_rf", f"dS_{scenario}", "dS_rf"]],
        on=["huc12", "crop", "Year", "Month"], how="left")
    out = []
    for k in land_list:
        df = merge_depth_and_area(area, depth, f"area_{k}")
        assert not df.ET_rf.isna().any(), f"area_{k}: HUC12 x crop without a rainfed depth"
        m3_per_mm = df[f"area_{k}"] / 1000
        v = df[keys].copy()
        v[f"W_{k}"] = df[f"Irr_{scenario}"] * m3_per_mm
        v[f"ETn_{k}"] = (df[f"ET_{scenario}"] - df.ET_rf) * m3_per_mm
        v[f"dSn_{k}"] = (df[f"dS_{scenario}"] - df.dS_rf) * m3_per_mm
        v[f"RFn_{k}"] = v[f"W_{k}"] - v[f"ETn_{k}"] - v[f"dSn_{k}"]
        out.append(v)
    return pd.concat(out)


def sum_over_crops(frames, cols):
    """Sums the crops to HUC12 x year x month."""
    df = pd.concat(frames).fillna(0)
    return df.groupby(keys, as_index=False)[cols].sum()


def compute_existing(area, scenario):
    """Existing land, all crops (loops existing_volumes)."""
    frames = []
    for crop in CROPS:
        irr = read_irrigated_depths(crop, scenario)
        frames.append(existing_volumes(area[area.crop == crop], irr, scenario))
    return sum_over_crops(frames, existing_cols)


def compute_new(area, scenario):
    """New land, all crops (loops new_volumes)."""
    frames = []
    for crop in CROPS:
        irr = read_irrigated_depths(crop, scenario)
        rf = read_rainfed_depths(crop, scenario)
        frames.append(new_volumes(area[area.crop == crop], irr, rf, scenario))
    return sum_over_crops(frames, new_cols)


def save_data(df, name):
    """Saves a volume table as parquet."""
    out_fp = op_fol_balance / f"{name}.parquet"
    df.to_parquet(out_fp, index=False, compression="zstd")
    return out_fp


# -------------------------------------------------
# 4. National summary and checks
# -------------------------------------------------
def km3_per_year(df, col):
    """National total, km3/yr."""
    return float(df[col].sum()) / 1e9 / len(year_list)


def national_summary(scenario, pct, existing, new=None):
    """National totals and dD for each beta (km3/yr); new = None for no reallocation."""
    r = {"scenario": SCENARIO_NAME[scenario], "pct": pct}
    for c in existing_cols:
        r[c] = km3_per_year(existing, c)
    for c in new_cols:
        r[c] = km3_per_year(new, c) if new is not None else 0.0
    W = r["W_ag"] + r["W_na"]
    RFn = r["RFn_ag"] + r["RFn_na"]
    r["net_ET_saving"] = r["dET"] - r["ETn_ag"] - r["ETn_na"]
    for b in BETA:
        r[f"dD_b{b}"] = (r["dA"] - W) + b * (RFn - r["dRF"])
    return r


def check_existing(scenario, existing):
    """Check: dA vs the published water_savings.csv, and dA vs dET + dRF + ddS."""
    ws = pd.read_csv(water_savings_fp)
    ws = ws[ws.area_irr > 0]
    published = ((ws[DEPTH_COLUMN["base"]] - ws[DEPTH_COLUMN[scenario]]) / 1000 * ws.area_irr).sum() / 1e9 / len(year_list)
    dA = km3_per_year(existing, "dA")
    parts = sum(km3_per_year(existing, c) for c in ["dET", "dRF", "ddS"])
    return [{"scenario": SCENARIO_NAME[scenario], "pct": 0, "check": "dA vs published", "value": dA, "reference": published},
            {"scenario": SCENARIO_NAME[scenario], "pct": 0, "check": "dA vs dET + dRF + ddS", "value": dA, "reference": parts}]


def check_new(scenario, pct, new, area):
    """Check: W vs the reallocation's utilized water."""
    return [{"scenario": SCENARIO_NAME[scenario], "pct": pct, "check": f"W_{k} vs utilized_{k}",
             "value": km3_per_year(new, f"W_{k}"), "reference": km3_per_year(area, f"utilized_{k}")}
            for k in land_list]


def budyko_check(scenario, area, budyko):
    """Check only: ET of new land at 100 % (km3/yr), former ET from rainfed AquaCrop vs Budyko."""
    rows = []
    for crop in CROPS:
        rf = read_rainfed_depths(crop, scenario)
        annual = rf.groupby(["huc12", "Year"])[[f"ET_{scenario}", "ET_rf"]].sum().groupby("huc12").mean()
        for k in land_list:
            a = area[area.crop == crop].groupby("huc12")[f"area_{k}"].sum() / len(year_list)
            a = a[a > 0]
            df = annual.reindex(a.index).join(budyko).assign(area=a)
            assert not df.isna().any().any()
            rows.append({"scenario": SCENARIO_NAME[scenario], "land": k, "crop": crop, "area_kha": a.sum() / 1e7,
                         "ET_irr": float((df[f"ET_{scenario}"] * df.area).sum()) / 1e12,
                         "ET_rainfed": float((df.ET_rf * df.area).sum()) / 1e12,
                         "ET_budyko": float((df.ET_old_mm * df.area).sum()) / 1e12})
    return rows


# -------------------------------------------------
# 5. Main computation loop
# -------------------------------------------------
if __name__ == "__main__":
    area_existing = read_existing_area()
    budyko = pd.read_csv(budyko_wp, usecols=["huc12", "ET_old_mm"]).set_index("huc12")
    national, checks, budyko_rows = [], [], []

    for scenario in scenario_list:
        print(f"Processing {SCENARIO_NAME[scenario]}...", flush=True)

        # existing irrigated land, no reallocation (pct 0)
        existing = compute_existing(area_existing, scenario)
        save_data(existing, f"existing_{scenario}")
        national.append(national_summary(scenario, 0, existing))
        checks += check_existing(scenario, existing)

        # new irrigated land, for each reallocation share
        for pct in pct_list:
            area_new = read_new_area(scenario, pct)
            new = compute_new(area_new, scenario)
            save_data(new, f"new_{SCENARIO_STEM[scenario]}{pct}")
            national.append(national_summary(scenario, pct, existing, new))
            checks += check_new(scenario, pct, new, area_new)

        budyko_rows += budyko_check(scenario, read_new_area(scenario, 100), budyko)
        print(f"Completed {SCENARIO_NAME[scenario]}", flush=True)

    national = pd.DataFrame(national)
    national.to_csv(op_fol_balance / "national.csv", index=False)
    pd.DataFrame(checks).to_csv(op_fol_balance / "checks.csv", index=False)
    pd.DataFrame(budyko_rows).to_csv(op_fol_balance / "budyko_check.csv", index=False)
    print(national[["scenario", "pct", "dA", "dET", "W_ag", "W_na", "net_ET_saving", "dD_b0.75"]].round(2).to_string(index=False))
    print("Done")
