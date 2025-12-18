# -*- coding: utf-8 -*-
"""
Tier 2 Water Reallocation Script
--------------------------------
Reallocates excess irrigation water saved from Tier 1
across different crops within each HUC and year.

Logic:
1. Initialize irrigated & rainfed harvested area for each scenario
2. Pool excess water across crops (primary pool)
3. Iteratively reallocate pooled water to rainfed crops
4. Track utilized water, remaining pool, and secondary pool
5. Output crop-level and HUC-level results

"""

import pandas as pd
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

# ================================================================
# Define file paths
# ================================================================

years = config["processing"]["years_list"]
croplist = config["processing"]["crop_list"]
crop_dict = config["processing"]["fris_cropname_map"]

POOLED_WATER_FILE = Path(config["paths"]["outputs"]["Realloc_sameCrop_wp"])
# output filepath
OUTPUT_DIR = Path(config["paths"]["outputs"]["Realloc_differentCrop_fol"])
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# change croplist for harmonization 
CROPS = [crop_dict.get(item, item) for item in croplist]

# ============================================================
# Utility functions
# ============================================================

def pivot_pooled_water(df, allocation, utilized, excess, conversionSC, scenario):
    # clip covnersion area and excess water volume to zero. These values
    # cannot be negative
    df[allocation] = df[allocation].clip(lower=0)
    df[utilized] = df[utilized].clip(lower=0)
    df[excess] = df[excess].clip(lower=0)
    
    pivot_df = df.pivot_table(index = ['Year','huc12'], 
                                       columns = 'crop',
                                       values = ['area_irr','area_nir',allocation, utilized, excess, conversionSC, scenario + 'Depth'],
                                       fill_value = 0)
    
    return pivot_df


def fill_missing_columns(df, columns_list):
    for crop in CROPS:
        for column in columns_list:
            if not (column, crop) in df.columns:
                df[(column,crop)]=0
    return df

def update_harvest_grid(df, conversionSC, scenario_val):
    # initialize all crops irrigated and rainfed area to zero
    df[('area_irr_' + scenario_val,'allcrops')] = 0
    df[('area_nir_' + scenario_val,'allcrops')] = 0       
    
    for crop in CROPS:
        # irrigated harvest grid increases by the conversion value
        # rainfed area decrease by conversion value
        if not ('area_irr_' + scenario_val,crop) in df.columns: 
            # if there is no column, this is the first instance. 
            # for the first instance, use same values as harvestGRID
            df[('area_irr_' + scenario_val,crop)] = df[('area_irr',crop)]
            df[('area_nir_' + scenario_val,crop)] = (df[('area_nir',crop)])
            # selfArea is the change in area due to water savings in that crop itself
            df[('selfArea_' + scenario_val,crop)] = df[(conversionSC,crop)]
            
        df[('area_irr_' + scenario_val,crop)] += df[(conversionSC,crop)]
        df[('area_nir_' + scenario_val,crop)] -= df[(conversionSC,crop)] 
        
        # clip to zero
        df[('area_irr_' + scenario_val,crop)] = df[('area_irr_' + scenario_val,crop)].clip(lower = 0)
        df[('area_nir_' + scenario_val,crop)] = df[('area_nir_' + scenario_val,crop)].clip(lower = 0)
        # all crops irrigated and rainfed area
        df[('area_irr_' + scenario_val,'allcrops')] += df[('area_irr_' + scenario_val,crop)]
        df[('area_nir_' + scenario_val,'allcrops')] += df[('area_nir_' + scenario_val,crop)]
        
    return df

def compute_waterInPool(df, excess,scenario_val):
    df[('waterInPool_' + scenario_val,'allCrops')] = 0
    for crop in CROPS:
        df[('waterInPool_' + scenario_val,'allCrops')] = df[('waterInPool_' + scenario_val,'allCrops')]+ df[(excess,crop)]
        # once the water is added to the pool, excess water for a crop is set to zero
        df[(excess,crop)] = 0
    return df

def check_continue_loop(df, scenario, scenario_val):
    df[('PoolwaterExists_' + scenario,'')] = df[('waterInPool_' + scenario_val,'allCrops')]>1 
    df[('RFAreaExists_' + scenario, '')] = df[('area_nir_' + scenario_val,'allcrops')]>10
    #df[('ContinuteLoop_' + scenario, '')] = df[('PoolwaterExists_' + scenario,'')] * df[('RFAreaExists_' + scenario, '')]
    df[('ContinuteLoop_' + scenario, '')] = df[('PoolwaterExists_' + scenario,'')]
    return df

def compute_area_conversion(df, scenario, scenario_val, availableWater, conversionSC, excess):
    df[('poolUtilized_' + scenario_val,'allcrops')] = 0
    for crop in CROPS:
        df[('potExp_m2_' + scenario_val,crop)]  = df[(availableWater,crop)] / df[(scenario + 'Depth',crop)] * 1000
        df[(conversionSC, crop)] = df[[('potExp_m2_' + scenario_val,crop),('area_nir_' + scenario_val,crop)]].min(axis = 1)
        if not ('poolUtilized_' + scenario_val,crop) in df.columns:
            df[('poolUtilized_' + scenario_val,crop)] = 0
        df[('poolUtilized_' + scenario_val,crop)]+=df[(conversionSC, crop)]*df[(scenario + 'Depth',crop)]/1000
        df[(excess, crop)] = df[(availableWater, crop)] - df[(conversionSC, crop)]*df[(scenario + 'Depth',crop)]/1000
        df[(excess, crop)] = df[(excess, crop)].clip(lower = 0)
        
        df[('poolUtilized_' + scenario_val,'allcrops')]+=df[('poolUtilized_' + scenario_val,crop)]
        
    return df

def compute_water_available(df,scenario_val):
    for crop in CROPS:
        # pool water is proportionally divided to each crop based on the remaining rainfed area
        # if all crops rainfed area equals to zero, water available for each crop is zero
        df[('waterAvailable_' + scenario_val,crop)] = (df[('area_nir_' + scenario_val,crop)]/df[('area_nir_' + scenario_val,'allcrops')]*df[('waterInPool_' + scenario_val,'allCrops')]).where(df[('area_nir_' + scenario_val,'allcrops')]>=10,0)
    if not ('waterInSecondPool_' + scenario_val,'allCrops') in df.columns:
        df[('waterInSecondPool_' + scenario_val,'allCrops')] = 0
    df[('waterInSecondPool_' + scenario_val,'allCrops')] = (df[('waterInPool_' + scenario_val,'allCrops')] + df[('waterInSecondPool_' + scenario_val,'allCrops')]).where(df[('area_nir_' + scenario_val,'allcrops')]<=10,0)
    # water in the pool is set to zero because water in the pool is transferred either to individual crops or secondary pool
    df[('waterInPool_' + scenario_val,'allCrops')] = 0
    return df

def compute_otherCrop(df, scenario_val):
    for crop in CROPS:
        df[('otherArea_' + scenario_val,crop)] = df[('area_irr_' + scenario_val,crop)] - df[('area_irr',crop)]  - df[('selfArea_' + scenario_val,crop)]
        df[('otherArea_' + scenario_val,crop)] = df[('otherArea_' + scenario_val,crop)].clip(lower = 0)
    return df
# ============================================================
# Main driver
# ============================================================

def main():
    pooledWater = pd.read_csv(POOLED_WATER_FILE)
    for scenario in ['efficient','mulch','efficientMulch']:
        for waterFrac in [25,50,75,100]:
            scenario_val = scenario + str(waterFrac)
            allocation = 'allocation_m3_' + scenario + str(waterFrac)
            availableWater = 'waterAvailable_' + scenario_val
            utilized = 'Utilized_m3_' + scenario + str(waterFrac)
            excess = 'Excess_m3_' + scenario + str(waterFrac)
            conversionSC = 'ActIrrExp_m2_' + scenario + str(waterFrac)
    
            pivot_pooled = pivot_pooled_water(pooledWater, allocation, utilized, excess, conversionSC, scenario)
            # check for missing columns and fill values by zero
            pivot_pooled = fill_missing_columns(pivot_pooled,['area_irr','area_nir',allocation, utilized, excess, conversionSC,scenario + 'Depth'])
            
            pivot_pooled = update_harvest_grid(pivot_pooled, conversionSC,scenario_val)
            pivot_pooled = compute_waterInPool(pivot_pooled, excess, scenario_val)
            pivot_pooled = check_continue_loop(pivot_pooled, scenario, scenario_val)
            
            counter = 0
            print(counter,
                  'pooled water : %.4e' % pivot_pooled[('waterInPool_' + scenario_val,'allCrops')].sum(),
                  'count of remaining : ', pivot_pooled[('ContinuteLoop_' + scenario, '')].sum())
            
            while((pivot_pooled[('ContinuteLoop_' + scenario, '')].sum()>=1) and (counter<10)):
                        pivot_pooled = compute_water_available(pivot_pooled, scenario_val)
                        pivot_pooled = compute_area_conversion(pivot_pooled, scenario, scenario_val, availableWater, conversionSC, excess)
                        pivot_pooled = update_harvest_grid(pivot_pooled, conversionSC,scenario_val)
                        pivot_pooled = compute_waterInPool(pivot_pooled, excess, scenario_val)
                        pivot_pooled = check_continue_loop(pivot_pooled, scenario, scenario_val)
                        counter+=1
                        
                        print(counter,
                              'pooled water : %.4e' % pivot_pooled[('waterInPool_' + scenario_val,'allCrops')].sum(),
                              'pooled water utilized : %.4e' % pivot_pooled[('poolUtilized_' + scenario_val,'allcrops')].sum(),
                              'rainfed area : %.4e' % pivot_pooled[('area_nir_' + scenario_val,'allcrops')].sum(),
                              'secondary pool : %.4e' % pivot_pooled[('waterInSecondPool_' + scenario_val,'allCrops')].sum(),
                             'count of remaining : ', pivot_pooled[('ContinuteLoop_' + scenario, '')].sum())
            pivot_pooled = compute_otherCrop(pivot_pooled, scenario_val)
            pivot_pooled = pivot_pooled.reset_index()
        
            pivot_pooled.reset_index().to_csv(
                OUTPUT_DIR/f"savings_diffCrop_{scenario_val}.zip", index=False
            )

# ============================================================
# Entry point
# ============================================================

if __name__ == "__main__":
    main()
