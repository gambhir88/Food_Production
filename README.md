Project Title: Potential for increasing US food production by improving on-farm water management
Author: Gambhir Lamsal
Affiliation: Virginia Tech
Date: 2025

1. Overview
This repository contains all scripts, configuration files, and example data for the paper (under review). More details will be added once it is published.
The project evaluates irrigation water savings and potential agricultural expansion across the conterminous United States.

2. Repository Structure
ch3_food/
│
├── config/
│   └── config.yaml              # central file with paths and key parameters
│
├── data/
│   ├── inputs/                  # input shapefiles, rasters, reference data
│   ├── outputs/                 # model results and derived products
│   └── logs/                    # run time logs (optional)
│
├── src/
│   ├── preprocessing/           # data preparation scripts
│   │   ├── zonal_stats_huc12.py
│   │   ├── intersection_area.py
│   │   └── spatial_scope_huc.py
│   │
│   ├── postprocessing/          # compute water savings and related metrics
│   │   └── water_savings.py
│   │
│   ├── analysis/                # aggregate results and produce summaries
│   │   └── grid_to_huc_depths.py
│   │
│   └── figures/                 # reproducible figure scripts for the paper
│       ├── fig01_spatial_savings.py
│       ├── fig02_XX.py
│       ├── fig03_XX.py
│       ├── fig04_XX.py
│       └── table01_XX.py
│
├── figures/
│   └── outputs/                 # final publication figures
│
├── environment.yml              # conda environment with dependencies
├── Makefile                     # main workflow controller
└── README.txt                   # this file

3. Setup Instructions
a. Install Anaconda or Miniconda.  
b. Create the environment:
       conda env create -f environment.yml
       conda activate ch3_food
c. Make sure GNU make is installed:
       conda install -c conda-forge make
d. Optional: set up Jupytext and nbstripout for clean notebooks:
       pip install jupytext nbstripout
       nbstripout --install

4. Running the Workflow
The Makefile controls all steps.  
Run the following commands from the project root:

   make setup         # runs preprocessing (zonal stats, intersections, scope)
   make analysis      # runs water savings, aggregation, and figures
   make all           # runs the full pipeline
   make test          # quick test using one year of data
   make clean         # removes all output files
   make fig1          # regenerates Figure 1 only

5. Configuration
All file paths and parameters are defined in config/config.yaml.  
Key sections include:
   paths.inputs       : input shapefiles and rasters
   paths.outputs      : directories for processed data
   processing          : options such as CRS and years
   figures             : output paths and figure-specific parameters

6. Figures and Tables
Each figure or table in the paper has a paired script under src/figures/.
Example:
   Figure 1  →  src/figures/fig01_spatial_savings.py
   Output     →  figures/outputs/Figure1_spatial_savings.png

Run:
   make fig1

7. Data Requirements
List main input datasets here:
   - CDL cropland data layer (USDA NASS)
   - FRIS irrigation survey (USDA)
   - HUC12 watershed boundaries (USGS)
   - XX additional datasets

8. Outputs
Main derived products:
   - HUC12-level irrigation water savings
   - Aggregated irrigation depths
   - Final figures and tables for publication

9. Citation
Provide the preferred citation for this work:
   Author(s). Year. Title. Journal / Institution. DOI or URL: XX

10. Contact
For questions or collaborations, contact:
   Name: Gambhir Lamsal
   Email: gambhir@vt.edu

