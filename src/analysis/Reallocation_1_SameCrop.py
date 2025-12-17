# -*- coding: utf-8 -*-
"""
Created on Wed Dec 17 13:21:49 2025

@author: gambhir
"""

import pandas as pd
import numpy as np
import os
from pathlib import Path
import yaml

# ================================================================
# Load configuration
# ================================================================
def load_config(config_path=None):
    """Load configuration YAML file."""
    if config_path is None:
        config_path = Path(__file__).resolve().parents[2] / "config" / "config.yaml"
    with open(config_path, "r") as f:
        return yaml.safe_load(f)

config = load_config()

water_savings_fp = Path(config["paths"]["outputs"]["water_savings"])

# output filepath
Realloc_sameCrop_wp = Path(config["paths"]["outputs"]["Realloc_sameCrop_wp"])
Realloc_sameCrop_wp.parent.mkdir(parents=True, exist_ok=True)

def compute_tier1_reallocation(
    df,
    scenario,
    water_frac,
    baseline_col,
    area_irr_col,
    area_nir_col):
    """
    Perform Tier-1 reallocation for a given scenario and water fraction.

    Logic:
    - Savings = (baselineDepth - scenarioDepth) * area_irr
    - Allocate a fraction of savings
    - Use allocated water to convert rainfed → irrigated area
    - Track utilized and excess water
    """
    scenario_depth_col = f"{scenario}Depth"
    suffix = f"_{scenario}{water_frac}"

    # --------------------------------------------------
    # Water savings times reallocation fraction (m3)
    # --------------------------------------------------
    df[f"allocation_m3{suffix}"] = (
        ((df[baseline_col] - df[scenario_depth_col]) / 1000)
        * df[area_irr_col]
    ).clip(lower=0) * (water_frac / 100)

    # --------------------------------------------------
    # Potential irrigated expansion (m2)
    # --------------------------------------------------
    df[f"PotIrrExp_m2{suffix}"] = (
        df[f"allocation_m3{suffix}"] / df[scenario_depth_col] * 1000
    ).where(df[scenario_depth_col] > 0, 0)

    # --------------------------------------------------
    # Actual expansion constrained by rainfed area
    # --------------------------------------------------
    df[f"ActIrrExp_m2{suffix}"] = df[
        [area_nir_col, f"PotIrrExp_m2{suffix}"]
    ].min(axis=1)

    # --------------------------------------------------
    # Water actually utilized (m3)
    # --------------------------------------------------
    df[f"Utilized_m3{suffix}"] = (
        df[f"ActIrrExp_m2{suffix}"] * df[scenario_depth_col] / 1000
    )

    # --------------------------------------------------
    # Excess (unused) water (m3)
    # --------------------------------------------------
    df[f"Excess_m3{suffix}"] = (
        df[f"allocation_m3{suffix}"] - df[f"Utilized_m3{suffix}"]
    ).clip(lower=0)

    return df


# ======================================================
# Main Workflow
# ======================================================
def main():
    """Run Tier-1 reallocation for all scenarios and fractions."""

    # Read input data
    savings = pd.read_csv(water_savings_fp)

    # Loop through scenarios and water fractions
    for scenario in ['efficient','mulch','efficientMulch']:
        for water_frac in [25,50,75,100]:
            savings = compute_tier1_reallocation(
                savings,
                scenario,
                water_frac,
                "baselineDepth",
                "area_irr",
               "area_nir",
            )

    # Save output
    savings.to_csv(Realloc_sameCrop_wp, index=False)
    print("Tier-1 reallocation completed successfully.")


# ======================================================
# Entry Point
# ======================================================
if __name__ == "__main__":
    main()
