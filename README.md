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
│   └── logs/                     # optional runtime logs
│
├── src/
│   ├── preprocessing/            # data preparation scripts
│   │   ├── zonal_stats_huc12.py
│   │   ├── intersection_area.py
│   │   └── spatial_scope_huc.py
│   │
│   ├── postprocessing/           # compute irrigation water savings
│   │   └── water_savings.py
│   │
│   ├── analysis/                 # aggregate grid to HUC-level depths
│   │   └── grid_to_huc_depths.py
│   │
│   └── figures/                  # reproducible figure and table scripts
│       ├── fig01_spatial_savings.py
│       ├── fig02_XX.py
│       ├── fig03_XX.py
│       ├── fig04_XX.py
│       └── table01_XX.py
│
├── figures/
│   └── outputs/                  # final publication-quality figures
│
├── environment.yml               # conda environment definition
├── Makefile                      # workflow automation
└── README.md                     # project documentation

