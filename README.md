# ch3_food: Irrigation Water Savings Analysis (Chapter 3)

This repository contains the code, configuration, and workflows for
Chapter 3 of Gambhir Lamsal's dissertation on U.S. agricultural water management.

---

## ?? Project Structure

ch3_food/
¦
+-- config/ # Configuration files
¦ +-- config.yaml
¦
+-- src/
¦ +-- preprocessing/
¦ +-- zonal_stats_huc12.py
¦
+-- data/
¦ +-- inputs/ # Input rasters & shapefiles
¦ +-- intermediate/ # Temporary data (gitignored)
¦ +-- outputs/ # Model results
¦
+-- notebooks/
¦ +-- exploratory/
¦ +-- zonal_stats_validation.ipynb
¦
+-- scripts/
¦ +-- run_all.sh
¦
+-- Makefile