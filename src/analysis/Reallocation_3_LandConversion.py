# -*- coding: utf-8 -*-
"""
Tier 3 Water Reallocation: Release to Convertible Land
-----------------------------------------------------
Handles water remaining after Tier 2 reallocation.
Allocates secondary-pool water to crops subject to
convertible land constraints and computes final release.

Author: Gambhir Lamsal
"""

import pandas as pd
from pathlib import Path
import yaml
import warnings
import os
warnings.simplefilter(action='ignore', category=pd.errors.PerformanceWarning)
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

years = config["processing"]["years_list"]
croplist = config["processing"]["crop_list"]
crop_dict = config["processing"]["fris_cropname_map"]

convertable_lands = {'Barren':'convertible','Fallow':'convertible','Grassland':'convertible',
                 'Pasture ':'convertible','PastureHay':'convertible','Shrubland':'convertible'}

POOLED_WATER_DIR = Path(config["paths"]["outputs"]["Realloc_differentCrop_fol"])
AREA_DIR = Path(config["paths"]["outputs"]["irrigated_CDL"])
# output filepath
OUTPUT_DIR = Path(config["paths"]["outputs"]["Realloc_landConversion_fol"])
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# change croplist for harmonization 
CROPS = [crop_dict.get(item, item) for item in croplist]


# Define a small helper to combine the tuple of column-levels
def flatten_col(col_tuple):
    # keep only the parts that aren’t “Unnamed…”
    parts = [str(p).strip() for p in col_tuple if not str(p).startswith('Unnamed')]
    # join with underscore (or any separator you like)
    return '_'.join(parts)

def read_pooledwater(filename, scenario, scenario_val):
    df = pd.read_csv(POOLED_WATER_DIR/filename, header = [0,1])
    df.columns = [flatten_col(col) for col in df.columns]
    columns_to_include = ['Year','huc12','waterInSecondPool_' + scenario_val + '_allCrops']
    for crop in CROPS:
        columns_to_include.append(scenario + 'Depth_' + crop)
    df = df.loc[:,columns_to_include]
    #df = df.rename(columns = {'crop_Year':'Year'})
    return df

def read_area(AREA_DIR):
    area_list = []
    for file in os.listdir(AREA_DIR):
        df = pd.read_csv(AREA_DIR/file)
        df['simplified_crop'] = df['crop'].replace(convertable_lands)
        df = df.groupby(['huc12','simplified_crop'])[['area_nir','area_irr']].sum().reset_index()
        df = df.rename(columns = {'simplified_crop':'crop'})
        all_landuse = CROPS.copy()
        all_landuse.append('convertible')
        df = df[df['crop'].isin(all_landuse)]
        df['area_total'] = df['area_irr'] + df['area_nir']
        
        df = df.pivot_table(index ='huc12',columns = 'crop', values = ['area_total'], fill_value = 0)
        df.columns = df.columns.droplevel(0)
        df = df.reset_index()
        df['Year'] = int(file[5:9])
        area_list.append(df)
    area = pd.concat(area_list)
    return area

def compute_total_area(df):
    # initialize all crops irrigated and rainfed area to zero
    df['area_total_allcrops'] = 0       
    
    for crop in CROPS:
        # all crops irrigated and rainfed area
        df['area_total_allcrops'] += df[crop]
        
    return df

def compute_water_available(df,scenario_val, availableWater):
    for crop in CROPS:
        # pool water is proportionally divided to each crop based on the remaining rainfed area
        # if all crops rainfed area equals to zero, water available for each crop is zero
        df[availableWater + "_" + crop] = (df[crop]/df['area_total_allcrops']*df['waterInSecondPool_' + scenario_val + '_allCrops']).where(df['area_total_allcrops']>=10,0)
    
    return df

def compute_area_conversion(df, scenario, scenario_val, availableWater):
    df['potExp_m2_' + scenario_val + "_allcrops"] = 0
    for crop in CROPS:
        df['potExp_m2_' + scenario_val + "_" + crop]  = (df[availableWater + "_" + crop] / df[scenario + 'Depth_' + crop] * 1000).where(df[scenario + 'Depth_' + crop]!=0,0)
        df['potExp_m2_' + scenario_val + "_allcrops"] += df['potExp_m2_' + scenario_val + "_" + crop]
    return df

def area_adjustment(df, scenario,scenario_val):
    df['adjustment_' + scenario_val] = (df['convertible']/df['potExp_m2_' + scenario_val + "_allcrops"]).where(df['potExp_m2_' + scenario_val + "_allcrops"]!=0,1)
    df['adjustment_' + scenario_val] = df['adjustment_' + scenario_val].clip(upper = 1)
    df['utilized_m3_' + scenario_val + "_allcrops"] = 0
    for crop in CROPS:
        df['actExp_m2_' + scenario_val + "_" + crop] = df['potExp_m2_' + scenario_val + "_" + crop] * df['adjustment_' + scenario_val]
    for crop in CROPS:
        df['utilized_m3_' + scenario_val + "_" + crop] = df['actExp_m2_' + scenario_val + "_" + crop] * df[scenario + 'Depth_' + crop]/1000
        df['utilized_m3_' + scenario_val + "_allcrops"] += df['utilized_m3_' + scenario_val + "_" + crop]
    df['waterReleased_m3_' + scenario_val + "_allcrops"] = df['waterInSecondPool_' + scenario_val + '_allCrops'] - df['utilized_m3_' + scenario_val + "_allcrops"] 
    
    return df

for scenario in ['efficient','mulch','efficientMulch']:
    for waterFrac in [25,50,75,100]:
        scenario_val = scenario + str(waterFrac)
        filename = 'savings_diffCrop_' + scenario + str(waterFrac) + '.zip'
        availableWater = 'waterAvailable_' + scenario_val
        conversionCL = 'ConversionCL_m2_' + scenario + str(waterFrac)

        pooledwater = read_pooledwater(filename, scenario, scenario_val)
        area = read_area(AREA_DIR)
        pooledwater = pooledwater.merge(area, on = ['huc12','Year'], how = 'left')
        pooledwater = compute_total_area(pooledwater)
        pooledwater = compute_water_available(pooledwater, scenario_val, availableWater)
        pooledwater = compute_area_conversion(pooledwater, scenario, scenario_val, availableWater)
        pooledwater = area_adjustment(pooledwater, scenario, scenario_val)
        pooledwater.to_csv(
                OUTPUT_DIR/f"savings_LandConversion_{scenario_val}.zip", index=False
            )
