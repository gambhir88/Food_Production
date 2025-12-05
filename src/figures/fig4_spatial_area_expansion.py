# -*- coding: utf-8 -*-
#!/usr/bin/env python3
"""
Script: fig04_spatial_area_expansion.py
Author: Gambhir Lamsal
Project: ch3_food
Purpose:
    Generate Figure 4 showing:
        (a) Spatial distribution of irrigated area expansion across the CONUS
        (b) Histogram of irrigated area expansion

Usage:
    python src/figures/fig4_spatial_savings.py
"""

# ================================================================
# Import libraries
# ================================================================
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns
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
save_fig_fp = Path(config["paths"]["figures"]["figure4_fp"])         # output path for final figure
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


# ================================================================
# Initialize figure layout
# ================================================================

fig, axes = plt.subplots(2,2, figsize = (8,8))
plt.subplots_adjust(wspace = 0.1, hspace = 0.1)

fontsize = 11
fontsize_small = 8

scenario_val_list = ['efficientMulch100','efficient100','mulch100','']

title_dict = {'efficient100':'Technology100',
              'mulch100': 'Mulching100',
              'efficientMulch100':'Comprehensive100'}

axes = axes.flatten()
variable_list = ['TotalAreaExpansion_m2']

merged['TotalAreaExpansion_m2'] = merged['ActIrrExp_m2'] + merged['otherArea']  + merged['NonAgToAg_m2']

max_val = int(np.log10(merged[variable_list].max().max()))
min_val = 3

legend_kwds = {'orientation':'horizontal',
               'shrink':1, 'pad':0.01,
               'label':'Total irrigated area expansion (m$^2$ in log10 scale)'}
k = 0
for i,scenario_val in enumerate(scenario_val_list):
    for j,variable in enumerate(variable_list):
        if scenario_val=='':
            continue
        ax = axes[i]
        merged_copy = merged.copy()
        merged_fil = merged_copy[merged_copy['scenario']==scenario_val]
        merged_fil['log10' + variable] = np.log10(merged_fil[variable]+1)
        merged_fil.plot(ax = ax, column = 'log10' + variable, legend = True, linewidth = 0.01, cmap = 'RdYlBu',
                        legend_kwds = legend_kwds,
                        vmin = min_val, vmax = max_val)

        ax.set_title(title_dict[scenario_val])
        ax.axis('off')
        states.boundary.plot(ax = ax, linewidth = 0.1, color = 'gray')
        us_national.boundary.plot(ax = ax, linewidth = 0.7, color = 'black')

# plot histogram
ax = axes[3]
plt.tight_layout()
pos = ax.get_position()
# Shrink it slightly to match other panels with colorbars
ax.set_position([pos.x0 + 0.06, pos.y0 + 0.07, pos.width * 0.8, pos.height * 0.7])

merged_copy = merged.copy()
merged_fil = merged_copy[merged_copy['scenario'].isin(['efficient100','mulch100','efficientMulch100'])]
merged_fil['scenario'] = merged_fil['scenario'].replace(title_dict)
# adding a small value so that taking a log will not be infinite
merged_fil['TotalAreaExpansion_m2'] = merged_fil['TotalAreaExpansion_m2'] + 0.01
ax_histplot = sns.histplot(data = merged_fil, x = 'TotalAreaExpansion_m2', hue = 'scenario', element="poly",log_scale=True, ax = ax, legend = True)
ax.set_xlim(left = 1)
ax.set_ylim(top = 1000)
ax.set_xlabel('Total irrigated area expansion (m$^2$)')
ax.set_ylabel('Count of subwatersheds')
#sns.move_legend(ax_histplot, 'upper left',fontsize = fontsize_small, bbox_to_anchor = (0.01,0.7,0.3,0.3))
#ax.text(-0.1, 0.94, s = 'd)', transform=ax.transAxes)

# panel labels
text = ['a)','b)','c)','d)']
for i in range(4):
    ax = axes[i]
    ax.text(0.01, 0.9, s = text[i], transform=ax.transAxes)

# ================================================================
# Save figure
# ================================================================
print(f"Saving figure to: {save_fig_fp}")
plt.savefig(save_fig_fp, dpi=900, bbox_inches="tight")
plt.close(fig)

print("\n=== Figure 4 generated successfully ===")




