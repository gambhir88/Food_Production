# -*- coding: utf-8 -*-
"""

Integrated HUC–Crop–Year Dataset
--------------------------------
Combines Tier 1 (Primary Pool), Tier 2 (Secondary Pool),
and Tier 3 (Water Release) outputs into a single panel.

@author: gambhir
"""

import pandas as pd
import os
import numpy as np
from pathlib import Path
import yaml
import warnings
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

yileds_wp = Path(config["paths"]["inputs"]["yields_wp"])
revenue_wp = Path(config["paths"]["inputs"]["revenue_wp"])

PRIMARY_POOL_FILE = Path(config["paths"]["outputs"]["Realloc_sameCrop_wp"])
SECONDARY_POOL_DIR = Path(config["paths"]["outputs"]["Realloc_differentCrop_fol"])
WATER_RELEASE_DIR = Path(config["paths"]["outputs"]["Realloc_landConversion_fol"])

OUTPUT_DIR = Path(config["paths"]["outputs"]["hucCropYear_final_outputs"])
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
output_file = Path(config["paths"]["outputs"]["huc_final_outputs"])

years = config["processing"]["years_list"]
croplist = config["processing"]["crop_list"]
crop_dict = config["processing"]["fris_cropname_map"]
# change croplist for harmonization 
CROPS = [crop_dict.get(item, item) for item in croplist]

# Read and process primary pool data

def flatten_col(col_tuple, exclude_name = 'value'):
    # keep only the parts that aren’t “Unnamed…”
    parts = [str(p).strip() for p in col_tuple if not str(p).startswith(exclude_name)]
    # join with underscore (or any separator you like)
    return ''.join(parts)

def melt_pp(df, value_columns):
    df_melt = pd.melt(df, 
                     id_vars = ['huc12','crop','Year'],
                     value_vars = value_columns).reset_index()
    df_melt['scenario'] = df_melt['variable'].apply(lambda x:x.split('_')[-1])
    df_melt['parameter'] = df_melt['variable'].apply(lambda x: '_'.join(x.split('_')[0:2]))
    return df_melt

def pivot_pp(df_melt ):
    df_pivot = df_melt.pivot_table(values = ['value'],
                               index = ['huc12','crop','Year','scenario'],
                               columns = ['parameter']).reset_index()
    df_pivot.columns = [flatten_col(col) for col in df_pivot.columns]
    return df_pivot

def read_pp(wp, scenario):
    # read data
    df = pd.read_csv(wp)
    assert (df.duplicated(subset = ['huc12','crop','Year'])).sum()==0,'Duplicate records exists'
    
    value_columns = []
    for col in df.columns:
        if col.endswith(scenario):
            value_columns.append(col)
            
    df_melt = melt_pp(df, value_columns)
    df_pivot = pivot_pp(df_melt)
    
    return df, df_melt, df_pivot

# Read and process secondary pool data

def flatten_col_sp(col_tuple, exclude_name = 'value'):
    # keep only the parts that aren’t “Unnamed…”
    parts = [str(p).strip() for p in col_tuple if not str(p).startswith(exclude_name)]
    # join with underscore (or any separator you like)
    return '_'.join(parts)

def melt_sp(df, value_columns):
    df_melt = pd.melt(df, 
                     id_vars = ['huc12','Year'],
                     value_vars = value_columns).reset_index()
    
    df_melt['crop'] = df_melt['variable'].apply(lambda x:x.split('_')[2])
    df_melt['scenario'] = df_melt['variable'].apply(lambda x:x.split('_')[1])
    df_melt['parameter'] = df_melt['variable'].apply(lambda x:x.split('_')[0])
    return df_melt

def pivot_sp(df_melt):
    df_pivot = df_melt.pivot_table(values = ['value'],
                               index = ['huc12','crop','Year','scenario'],
                               columns = ['parameter']).reset_index()
    df_pivot.columns = [flatten_col(col) for col in df_pivot.columns]
    return df_pivot

def read_sp(wp, scenario):
    # read data
    filename = "savings_diffCrop_" + scenario + ".zip"
    df = pd.read_csv(wp/filename, header = [0,1])
    df.columns = [flatten_col_sp(col,'Unnamed') for col in df.columns]
    columns_to_include = ['crop','Year','huc12','waterInSecondPool_' + scenario + '_allCrops']
    value_columns = []
    for crop in CROPS:
        value_columns.append('otherArea_' + scenario + "_" +crop)
        value_columns.append('poolUtilized_' + scenario + "_" + crop)
    #df = df.loc[:,columns_to_include]
    columns_to_include.extend(value_columns)

    df_melt = melt_sp(df, value_columns)
    df_pivot = pivot_sp(df_melt)

    return df, df_melt, df_pivot

# read and process water released data

def melt_tp(df, value_columns):
    df_melt = pd.melt(df, 
                     id_vars = ['huc12','Year'],
                     value_vars = value_columns).reset_index()
    
    df_melt['crop'] = df_melt['variable'].apply(lambda x:x.split('_')[3])
    df_melt['scenario'] = df_melt['variable'].apply(lambda x:x.split('_')[2])
    df_melt['parameter'] = df_melt['variable'].apply(lambda x:x.split('_')[0])
    df_melt['parameter'] = df_melt['parameter'].replace({'actExp':'NonAgToAg_m2',
                                                         'utilized':'secPoolUtilized_m3'})
    return df_melt

def pivot_tp(df_melt):
    df_pivot = df_melt.pivot_table(values = ['value'],
                               index = ['huc12','crop','Year','scenario'],
                               columns = ['parameter']).reset_index()
    df_pivot.columns = [flatten_col(col) for col in df_pivot.columns]
    return df_pivot

def read_tp(wp, scenario):
    # read data
    filename='savings_LandConversion_'  + scenario + '.zip'
    df = pd.read_csv(wp/filename)
    value_columns = []
    for crop in CROPS:
        value_columns.append('actExp_m2_' + scenario + "_" + crop)
        value_columns.append('utilized_m3_' + scenario + "_" + crop)
        

    df_melt = melt_tp(df, value_columns)
    df_pivot = pivot_tp(df_melt)

    
    return df, df_melt, df_pivot

def read_water_released(wp, scenario):
    col_name = 'waterReleased_m3_' + scenario + "_allcrops"
    filename='savings_LandConversion_'  + scenario + '.zip'
    df = pd.read_csv(wp/filename, usecols = ['huc12','Year', col_name])
    df = df.rename({col_name:'waterReleased_m3_allcrops'})
    return df

# Read yields data
yields = pd.read_csv(yileds_wp)
yields['Cropname'] = yields['Cropname'].replace(crop_dict)
yields = yields.pivot_table(values = 'Yields (Kg/hectares)',
                            index = ['huc12','Cropname','Year'],
                            columns = 'Irrigation Status').reset_index()

yields = yields.rename(columns = {'Cropname':'crop',
                                  'Irrigated':'IrrYields(kg/hectares)',
                                  'Non Irrigated':'NirYields(kg/hectares)'})

# read revenue data
revenue = pd.read_csv(revenue_wp, usecols = ['huc12','Cropname','Year','Price Received ($/t)'])
revenue = revenue.rename(columns = {'Cropname':'crop'})
revenue['crop'] = revenue['crop'].replace(crop_dict)

def process_yields(df, df2):
    df = df.merge(df2, on = ['huc12','crop','Year'], how = 'left')
    
    df['yields_increment_1_(kg)'] = (df['ActIrrExp_m2'] + df['otherArea'] )/10000 * (df['IrrYields(kg/hectares)'] - df['NirYields(kg/hectares)'])
    df['yields_increment_1_(kg)'] = df['yields_increment_1_(kg)'] .clip(lower = 0)
    
    df['yields_increment_2_(kg)'] = df['NonAgToAg_m2']/10000 * df['IrrYields(kg/hectares)']

    df['yields_increment_total_(kg)'] = df['yields_increment_1_(kg)'] + df['yields_increment_2_(kg)']
    
    return df

for scenario in ['efficient','mulch','efficientMulch']:
    for waterFrac in [25,50,75,100]:
        scenario_val = scenario + str(waterFrac)
        pp, pp_melt, pp_pivot = read_pp(PRIMARY_POOL_FILE,scenario_val)
        sp, sp_melt, sp_pivot = read_sp(SECONDARY_POOL_DIR, scenario_val)
        tp, tp_melt, tp_pivot = read_tp(WATER_RELEASE_DIR, scenario_val)
        water_released = read_water_released(WATER_RELEASE_DIR, scenario_val)
        merged = sp_pivot.merge(pp_pivot, 
                        on = ['huc12','crop','Year','scenario'],
                        how = 'inner').merge(tp_pivot,
                                            on = ['huc12','crop','Year','scenario'],
                                            how = 'inner').merge(water_released,
                                                                on = ['huc12','Year'],
                                                                how = 'outer')
        merged = process_yields(merged, yields)
        merged = merged.merge(revenue, on = ['huc12','crop','Year'], how = 'left')
        filename = 'hucCropYear_' + scenario_val + '.zip'
        merged.to_csv(OUTPUT_DIR/filename, index = None)
        
# combine all outputs and produce huc year scenario (non-crop-specific) values   

agg_dict = {'otherArea':'sum',
            'poolUtilized':'sum',
            'ActIrrExp_m2':'sum',
            'Excess_m3':'sum',
            'PotIrrExp_m2':'sum',
            'Utilized_m3':'sum',
            'allocation_m3':'sum',
            'NonAgToAg_m2':'sum',
            'secPoolUtilized_m3':'sum',
            'waterReleased_m3_allcrops':'max',
           'yields_increment_1_(kg)':'sum',
       'yields_increment_2_(kg)':'sum',
            'yields_increment_total_(kg)':'sum'}

df_huc_list = []
for file in os.listdir(OUTPUT_DIR):
    df = pd.read_csv(OUTPUT_DIR/file)
    df = df.rename(columns = {'waterReleased_m3_' + df['scenario'].unique()[0]+ '_allcrops':'waterReleased_m3_allcrops'})
    assert np.all(np.isclose(df['Utilized_m3'] + df['Excess_m3'], df['allocation_m3'], atol=0.1)), "Sum of col1 and col2 is not equal to col3 within tolerance"

    df_huc = df.drop(columns = 'crop').groupby(['huc12','Year','scenario']).agg(agg_dict).reset_index()
    df_huc_list.append(df_huc)
    
df_huc_full = pd.concat(df_huc_list)
df_huc_full.to_csv(output_file, index=False)





