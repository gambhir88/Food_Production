# ---
# jupyter:
#   jupytext:
#     formats: ipynb,py:percent
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.18.1
#   kernelspec:
#     display_name: ch3_food
#     language: python
#     name: ch3_food
# ---

# %%
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
from pathlib import Path
import yaml

# Load config
config_fp = Path("../..") / "config" / "config.yaml"
with open(config_fp, "r") as f:
    config = yaml.safe_load(f)

output_dir = Path("../..") / config["paths"]["outputs"]["zonal_stats_huc12"]
huc_fp = Path("../..") / config["paths"]["inputs"]["huc12_shp"]

print("Output dir:", output_dir)


# %%
wp_zonal_stats = Path(config["paths"]["outputs"]["zonal_stats_huc12"])
fraction_include_opfile = Path(config["paths"]["outputs"]["selected_hucs_fraction"])
op_file_selected_huc = Path(config["paths"]["outputs"]["selected_hucs"])

# Set default parameters
year_list = config["processing"]["years_list"]
crop_list = config["processing"]["crop_list"]
threshold = config["processing"].get("irrigated_fraction_threshold", 0.99)

# %%
years = config["processing"]["years_list"]
most_efficient = config["processing"]["most_efficient"]
fris_year_dict = config["processing"]["fris_year_map"]
fris_crop_map = config["processing"]["fris_cropname_map"]

# %%
fris_year_dict

# %%
fris_year_dict[2010] 

# %%
# Example: Read one output CSV
year, irrtype = 2018, "irr"
fp = output_dir / f"lanid{year}CDL{irrtype}_huc12.csv"
df = pd.read_csv(fp)
print(df.shape)
df.head()

# %%
# Join tabular data with HUC polygons for visualization
huc = gpd.read_file(huc_fp)
merged = huc.merge(df, on="huc12", how="left")
merged = merged.to_crs(epsg=5070)
merged.head()


# %%
fig, ax = plt.subplots(1, 1, figsize=(8, 6))
merged.plot(
    column="Corn_irr", cmap="YlGn", ax=ax,
    legend=True, legend_kwds={'label': "Corn irrigated pixels"}
)
ax.set_title("Irrigated Corn Fraction (2018)")
ax.axis("off")
plt.show()


# %%
print("Non-null cells per crop:")
cols = [c for c in merged.columns if "_irr" in c or "_nir" in c]
merged[cols].count().sort_values(ascending=False)


# %%
out_fp = output_dir / "sample_huc12_crop_map.png"
fig.savefig(out_fp, dpi=300, bbox_inches="tight")
print(f"Saved: {out_fp}")


# %%

# %%
df_1.columns[200:]

# %%
usecols = ['huc12','area_m2','Aquaculture_irr', 'Barley_irr', 'Barren_irr', 'Clouds_irr',
       'Corn_irr', 'Cotton_irr', 'Developed_irr', 'DurumWheat_irr',
       'Fallow_irr', 'Forest_irr', 'Grassland_irr', 'Ice_irr', 'Nonag_irr',
       'OtherCrops_irr', 'Pasture _irr', 'PastureHay_irr', 'Potatoes_irr',
       'Rice_irr', 'Shrubland_irr', 'Sorghum_irr', 'Soybeans_irr',
       'SpringWheat_irr', 'Sugarbeets_irr', 'Sunflower_irr', 'Tomatoes_irr',
       'Water_irr', 'Wetlands_irr', 'WinterWheat_irr']

# %%
df_1 = pd.read_csv('/Users/gambhir/Desktop/ch3_food/data/outputs/zonal_stats_huc12/lanid2018CDLirr_huc12.csv'
                   , usecols = usecols)
df_1.head()

# %%
df_2 = pd.read_csv('/Users/gambhir/Desktop/chapter_3/Chapter_3/data/outputs/zonal_stats_huc8/lanid2019CDLirrhuc12.zip', usecols = usecols)
df_2.head()

# %%
np.allclose(df_1.values, df_2.values, equal_nan=True)

# %%
import numpy as np

# %%
