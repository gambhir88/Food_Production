# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
#!/usr/bin/env python3
"""
Script: fig02_spatial_savings.py
Author: Gambhir Lamsal
Project: ch3_food
Purpose:
    Generate Figure 2 showing:
        (a) Spatial distribution of irrigation water savings across the CONUS
        (b) Lorenz curve of cumulative water savings across HUC12 subwatersheds

Usage:
    python src/figures/fig02_spatial_savings.py
"""

# ================================================================
# Import libraries
# ================================================================
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path
import rasterio
import yaml

plt.rcParams.update({
    "font.size": 10,
    "axes.labelsize": 10,
    "axes.titlesize": 11,
    "figure.dpi": 300
})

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

# ================================================================
# Define file paths
# ================================================================
final_product_fp = Path(config["paths"]["outputs"]["huc_final_outputs"])      # contains merged HUC12 data with water savings
huc_fp = Path(config["paths"]["inputs"]["huc12_shp"]) # HUC12 boundaries
cdl_lanid_wp =  Path(config["paths"]["inputs"]["LANID_CDL"])
state_shapefile_fp = Path(config["paths"]["inputs"]["state_shp"])   # U.S. state boundaries
save_fig_fp = Path(config["paths"]["figures"]["figure2_fp"])         # output path for final figure
save_fig_fp.parent.mkdir(parents=True, exist_ok=True)

# ================================================================
# Load datasets
# ================================================================
print("Reading datasets...")
# read CRS data to apply to all spatial datasets
src = rasterio.open(cdl_lanid_wp/ "lanid2010CDLirr.tif", 'r')

huc12 = gpd.read_file(huc_fp)
huc12 = huc12.loc[:,['huc12','geometry']] # select only required columns
huc12 = huc12.to_crs(src.crs) # project to same CRS
huc12['huc12'] = huc12['huc12'].astype(np.int64) 


# HUC12-level water savings
huc_year = pd.read_csv(final_product_fp)
huc_avg = huc_year.groupby(['huc12','scenario']).mean().reset_index() # taking temporal average
merged = huc12.merge(huc_avg, on = ['huc12'], how = 'right') # merge with HUC12 boundary

print('Total unique HUC12s: ',len(merged['huc12'].unique()))
# U.S. state boundaries
states = gpd.read_file(state_shapefile_fp)
states = states[~(states['STATEFP'].isin(['02','66','72','78','69','60','15']))]
states = states.to_crs(src.crs)
us_national = states.dissolve()

# Filter or rename columns as needed
if "allocation_m3" not in merged.columns:
    raise KeyError("Column 'allocation_m3' not found in merged dataset.")


# ================================================================
# Helper: Lorenz curve computation
# ================================================================
def get_lorentz_curve(df):
    """
    Compute Lorenz curve and Gini coefficient for irrigation water savings.

    Parameters
    ----------
    df : pandas.DataFrame
        Must contain column 'allocation_m3'.

    Returns
    -------
    cum_alloc : np.ndarray
        Cumulative share of total savings.
    cum_pop : np.ndarray
        Cumulative share of HUC12 subwatersheds.
    Gini : float
        Gini coefficient (0 = equality, 1 = inequality).
    """
    df_sorted = df.sort_values(by = 'allocation_m3')
    allocations = df_sorted['allocation_m3'].values

    # Step 2: Compute cumulative shares
    cum_alloc = np.cumsum(allocations)
    cum_alloc = cum_alloc / cum_alloc[-1]  # normalize to 1
    cum_pop = np.arange(1, len(allocations) + 1) / len(allocations)

    B = np.trapz(cum_alloc, cum_pop)  # Area under Lorenz curve
    Gini = np.round(1 - 2 * B,2)

    return cum_alloc, cum_pop, Gini

# ================================================================
# Initialize figure layout
# ================================================================
fig, axes = plt.subplots(2,2, figsize = (8,8))
plt.subplots_adjust(wspace = 0.1, hspace = 0.01)
fontsize = 11
fontsize_small = 9

scenario_val_list = ['efficientMulch100','efficient100','mulch100','']

title_dict = {'efficient100':'Technology',
              'mulch100': 'Mulching',
              'efficientMulch100':'Comprehensive'}

legend_kwds = {'orientation':'horizontal',
               'shrink':0.9, 'pad':0.01,
               'label':'Water savings (m$^3$ in log10 scale)'}


k = 0
for i in range(2):
    for j in range(2):
        ax = axes[i,j]
        scenario_val = scenario_val_list[k]
        k = k+1
        if scenario_val!='':
            
            merged_fil = merged[merged['scenario']==scenario_val]
            merged_fil['log10_allocation_m3'] = np.log10(merged_fil['allocation_m3']+1)
            merged_fil.plot(ax = ax, column = 'log10_allocation_m3', legend = True, cmap = 'viridis',
                            legend_kwds = legend_kwds,
                            vmin = 3, vmax = 8, edgecolor = None)

            ax.set_title(title_dict[scenario_val], pad = 0)
            ax.axis('off')
            # add reference boundaries
            states.boundary.plot(ax = ax, linewidth = 0.1, color = 'gray')
            us_national.boundary.plot(ax = ax, linewidth = 0.7, color = 'black')
            
            #compute Lornez curve for this scenario
            cum_alloc, cum_pop, gini = get_lorentz_curve(merged_fil)
            axes[1,1].plot(cum_pop, cum_alloc, label= title_dict[scenario_val] + ": " + str(gini))

plt.tight_layout()

# ================================================================
# Format Lorenz curve panel (bottom right)
# ================================================================

ax = axes[1,1]
pos = ax.get_position()

# Shrink it slightly to match other panels with colorbars
ax.set_position([pos.x0 + 0.06, pos.y0 + 0.07, pos.width * 0.8, pos.height * 0.7])

ax.plot([0, 1], [0, 1], linestyle='--', color='gray')
ax.plot([0, 1,1], [0,0, 1], linestyle='--', color='red')
ax.set_title('Lorenz Curve')
ax.legend(title ='GINI Index',bbox_to_anchor=(0.06, 0.99), loc='upper left', fontsize = fontsize_small)
ax.set_xlabel('Cummulative proportion of subwatersheds')
ax.set_ylabel('Cummulative proportion of water savings')

# Panel labels (a–d)
text = [['a)','b)'],['c)','d)']]
for i in range(2):
    for j in range(2):
        ax = axes[i,j]
        ax.text(0.01, 0.9, s = text[i][j], transform=ax.transAxes, fontsize = fontsize)


# ================================================================
# Save figure
# ================================================================
print(f"Saving figure to: {save_fig_fp}")
plt.savefig(save_fig_fp, dpi=900, bbox_inches="tight")
plt.close(fig)

print("\n=== Figure 2 generated successfully ===")



