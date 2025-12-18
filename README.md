# Potential for increasing US food production by improving on-farm water management
**Author:** Gambhir Lamsal
**Affiliation:** Virginia Tech
**Date:** 2025

---

## 📘 Overview
This repository contains all scripts, configuration files, and reproducible workflows for the paper (in review). More details to be added once it is published  
The study evaluates irrigation water savings and the potential for agricultural expansion across the conterminous United States (CONUS) due to reallocation of the saved water.  

---

## 🧭 Quickstart

```bash
# Create and activate environment
conda env create -f environment.yml
conda activate ch3_food

# Run the full workflow
make all

# Run setup phase only (zonal stats, intersections, scope)
make setup

# Run analysis phase (water savings, aggregation, figures)
make analysis

# Generate Figure 1 only
make fig1

# Clean all outputs
make clean

   
   
   
ch3_food/
├── config/
│   └── config.yaml               # configuration file with paths and options
│
├── data/
│   ├── inputs/                   # raw shapefiles, rasters, reference data
│   ├── outputs/                  # processed results and derived products
│
├── src/
│   ├── preprocessing/            # data preparation scripts
│   │   ├── zonal_stats_huc12.py # compute irrigated and rainfed areas
│   │   ├── intersection_area.py # intersection between grid and HUC12. This intersection area is used as a conversion factor to change grid depths to HUC dephts
│   │   └── spatial_scope_huc.py     # study area
│   │   └── water_savings.py # grid level irrigation depths for various management scenarios
│   │
│   ├── analysis/                 
│   │   └── grid_to_huc_depths.py # aggregate grid to HUC-level depths
│   │   └── volumetric_water_savings.py # compute volumetric water savings for each HUC12
│   │   └── Reallocation_1_SameCrop.py
│   │   └── Reallocation_2_DifferentCrop.py
│   │   └── Reallocation_3_LandConversion.py
│   │   └── build_huc_crop_year_dataset.py # combine all outputs 
│   │   └── streamflow_comparison.py # compare streamflow and water savings at the outlet of each HUC12
│   │
│   └── figures/                  # reproducible figure and table scripts
│       ├── fig2_spatial_savings.py
│       ├── fig3_sankey_reallocation.py
│       ├── fig4_spatial_area_expansion.py
│
├── figures/
│   └── outputs/                  # final publication-quality figures
│
├── environment.yml               # conda environment definition
├── Makefile                      # workflow automation
└── README.md                     # project documentation

