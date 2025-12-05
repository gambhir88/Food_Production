# -*- coding: utf-8 -*-
#!/usr/bin/env python3
"""
Script: fig03_sankey_water_reallocation.py
Author: Gambhir Lamsal
Project: ch3_food
Purpose:
    Generate Figure 3 showing:
        (a) water savings generated for each crop
        (b) water utilized for reallocation for each crop including pools

Usage:
    python src/figures/fig3_sankey_reallocation.py
"""

# ================================================================
# Import libraries
# ================================================================
import os
import gc
import random
import warnings

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import seaborn as sns
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from pathlib import Path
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
final_product_cropYear_fp = Path(config["paths"]["outputs"]["hucCropYear_final_outputs"])      # contains merged HUC12 data with water savings

save_fig_fp = Path(config["paths"]["figures"]["figure3_fp"])         # output path for final figure
save_fig_fp.parent.mkdir(parents=True, exist_ok=True)

# ================================================================
# Dictionaries for Crop Simplification & Color Maps
# ================================================================
replace_crop_dict = {
    "Barley_g": "Other_g",
    "DurumWheat_g": "Wheat_g",
    "Potato_g": "Other_g",
    "Rice_g": "Other_g",
    "Sorghum_g": "Other_g",
    "SpringWheat_g": "Wheat_g",
    "Tomato_g": "Other_g",
    "WinterWheat_g": "Wheat_g",
    "Sunflower_g": "Other_g",
    "Sugarbeet_g": "Other_g",
    "Barley_r": "Other_r",
    "DurumWheat_r": "Other_r",
    "Potato_r": "Other_r",
    "Rice_r": "Other_r",
    "Sorghum_r": "Other_r",
    "SpringWheat_r": "Wheat_r",
    "Tomato_r": "Other_r",
    "WinterWheat_r": "Wheat_r",
    "Sunflower_r": "Other_r",
    "Sugarbeet_r": "Other_r",
}

node_color_dict_input = {
    "Other_g": '#1f77b4',
    "Other_r":'#1f77b4',
    "Wheat_g": "#aec7e8",
    "Wheat_r": "#aec7e8",
    "Barley_g": "#1f77b4",
    "Corn_g": "#ff7f0e",
    "Cotton_g": "#2ca02c",
    "DurumWheat_g": "#d62728",
    "Potato_g": "#9467bd",
    "Rice_g": "#8c564b",
    "Sorghum_g": "#e377c2",
    "Soybean_g": "#7f7f7f",
    "SpringWheat_g": "#bcbd22",
    "Tomato_g": "#17becf",
    "WinterWheat_g": "#aec7e8",
    "Sunflower_g": "#ffbb78",
    "Sugarbeet_g": "#98df8a",
    "Barley_r": "#1f77b4",
    "Corn_r": "#ff7f0e",
    "Cotton_r": "#2ca02c",
    "DurumWheat_r": "#d62728",
    "Potato_r": "#9467bd",
    "Rice_r": "#8c564b",
    "Sorghum_r": "#e377c2",
    "Soybean_r": "#7f7f7f",
    "SpringWheat_r": "#bcbd22",
    "Tomato_r": "#17becf",
    "WinterWheat_r": "#aec7e8",
    "Sunflower_r": "#ffbb78",
    "Sugarbeet_r": "#98df8a",
    "PrimaryPool": "#636efa",
    "SecondaryPool": "#ef553b",
    "WaterReleased": "#00cc96"
}

# ================================================================
# Helper Functions
# ================================================================
alpha = 0.7
def hex_to_rgba(hex_color, alpha_value):
    """Converts a HEX color string to an RGBA string with a given alpha."""
    hex_color = hex_color.lstrip('#')
    r, g, b = tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
    return f'rgba({r}, {g}, {b}, {alpha_value})'
node_color_dict = {key: hex_to_rgba(value, alpha_value=alpha) for key, value in node_color_dict_input.items()}

def process_data_for_sankey(df):
    """Generate sankey flow data"""
    data_list = []
    
    for i,row in df.iterrows():
        cropname = row['crop']
        # same crop water transfer
        data = [cropname + '_g', cropname + '_r', row['Utilized_m3']]
        data_list.append(data)
        # excess water to primary pool
        data = [cropname + '_g', 'PrimaryPool', row['Excess_m3']]
        data_list.append(data)
        # water from primary pool to final crop
        data = ['PrimaryPool', cropname + '_r', row['poolUtilized']]
        data_list.append(data)
        # water from secondary pool to final crop
        data = ['SecondaryPool', cropname + '_r', row['secPoolUtilized_m3']]
        data_list.append(data)
    # water from primary pool to secondary pool
    primary_to_secondary = df['Excess_m3'].sum() - df['poolUtilized'].sum()
    secondary_to_release = primary_to_secondary - df['secPoolUtilized_m3'].sum()
    data_list.append(['PrimaryPool','SecondaryPool',primary_to_secondary])
    data_list.append(['SecondaryPool','WaterReleased',secondary_to_release])
    df_sankey = pd.DataFrame(data_list, columns=["Giving Crop", "Receiving Crop", "Water Transfer"])
    return df_sankey

def simplify_crops(df):
    """Collapse crop categories into broader groups."""
    df['Giving Crop'] = df['Giving Crop'].replace(replace_crop_dict)
    df['Receiving Crop'] = df['Receiving Crop'].replace(replace_crop_dict)
    df = df.groupby(['Giving Crop','Receiving Crop'])['Water Transfer'].sum().reset_index()

    return df

def create_sankey_diagram(df, filename):
    nodes = list(pd.unique(df[["Giving Crop", "Receiving Crop"]].values.ravel('K')))
    node_indices = {node: i for i, node in enumerate(nodes)}  # Map node names to indices

    # Convert crop names to indices for Sankey diagram
    df["Source"] = df["Giving Crop"].map(node_indices)
    df["Target"] = df["Receiving Crop"].map(node_indices)
    
    def random_color():
        return f'rgba({random.randint(50, 200)}, {random.randint(50, 200)}, {random.randint(50, 200)}, 0.5)'
    
    #node_colors = {node: random_color() for node in nodes}
    node_colors = node_color_dict
    link_colors = [node_colors[df.iloc[i]["Giving Crop"]] for i in range(len(df))]

    #  Create the Sankey Diagram
    sankey_fig = go.Figure(go.Sankey(
        arrangement ='perpendicular',
        orientation = 'h',
        node=dict(
            pad=25, thickness=20, line=dict(color="black", width=0.5),
            label=nodes, 
            color=[node_colors[node] for node in nodes],
        ),
        link=dict(
            source=df["Source"], target=df["Target"], value=df["Water Transfer"],
            color=link_colors ,
        )
    ))

    sankey_fig.update_layout(
    width=1500,
    height=800,
    margin=dict(l=50, r=50, t=50, b=50))

    sankey_fig.update_layout(title_text="Crop Water Transfer" + filename, font_size=15)
    sankey_fig.write_html(os.path.join(save_fig_fp , filename , '.html'))
    sankey_fig.write_image(os.path.join(save_fig_fp , filename , '.jpeg'), format="jpeg", width=1200, height=800)
    return None


def process_all_files():
    for file in os.listdir(final_product_cropYear_fp):
        df = pd.read_csv(os.path.join(final_product_cropYear_fp , file))
        filename = file.split("_")[1].split(".")[0]
        # Temporal average by HUC , then aggregate by crop/scenario
        df_avg = df.groupby(['huc12','crop','scenario']).mean().reset_index()
        df_sum = df_avg.groupby(['crop','scenario']).sum().reset_index()
        #Generrate sankey diagram
        sankey_data = process_data_for_sankey(df_sum)
        sankey_data.to_csv(os.path.join(save_fig_fp , filename , '.csv'), index = None)
        sankey_data = simplify_crops(sankey_data)
        create_sankey_diagram(sankey_data, filename)
        

# ================================================================
# Run Script
# ================================================================
if __name__ == "__main__":
    process_all_files()










