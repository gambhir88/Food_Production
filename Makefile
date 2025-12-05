# ==================================================
# Makefile for ch3_food Project (Modular Phases)
# ==================================================

.PHONY: all setup analysis preprocess intersect spatialscope watersavings hucdepths test clean figures_tables fig1 fig2 fig3 fig4 table1 

# --------------------------------------------------
# Default target: run both phases
# --------------------------------------------------
all: setup analysis
	@echo "=== Full pipeline (setup + analysis) completed successfully ==="

# --------------------------------------------------
# 1️⃣ SETUP PHASE: Preprocessing
# --------------------------------------------------
setup: preprocess intersect spatialscope
	@echo "=== Setup phase complete (preprocess + intersect + spatialscope) ==="

preprocess:
	@echo "=== Running zonal statistics for all years and irrigation types ==="
	for year in 2010 2011 2012 2013 2014 2015 2016 2017 2018 2019; do \
		echo "Processing year $$year ..."; \
		python src/preprocessing/zonal_stats_huc12.py --year $$year --irrtype irr; \
		python src/preprocessing/zonal_stats_huc12.py --year $$year --irrtype nir; \
	done
	@echo "=== Zonal statistics completed successfully ==="

intersect:
	@echo "=== Computing intersection areas between HUC12 and County polygons ==="
	python src/preprocessing/intersection_area.py
	@echo "=== Intersection area computation complete ==="

spatialscope:
	@echo "=== Identifying HUC12s representing top irrigated area ==="
	python src/preprocessing/spatial_scope_huc.py
	@echo "=== Spatial scope selection complete ==="

# --------------------------------------------------
# 2️⃣ ANALYSIS PHASE
# --------------------------------------------------
analysis: watersavings hucdepths 
	@echo "=== Analysis phase complete (water savings + HUC aggregation) ==="

watersavings:
	@echo "=== Computing baseline and improved irrigation depths for all years ==="
	python src/postprocessing/water_savings.py
	@echo "=== Water savings computation complete ==="

hucdepths:
	@echo "=== Aggregating grid-level depths to HUC12 scale ==="
	python src/analysis/grid_to_huc_depths.py
	@echo "=== HUC-level aggregation complete ==="

# --------------------------------------------------
# 3️⃣ Test Mode (quick single-year run)
# --------------------------------------------------
test:
	@echo "=== Running TEST MODE (2018, irrigated only) ==="
	$(MAKE) preprocess
	$(MAKE) intersect
	$(MAKE) spatialscope
	python src/postprocessing/water_savings.py --year 2018
	python src/analysis/grid_to_huc_depths.py
	@echo "=== Test run complete ==="

# ------------------------------------------------
# Main target: generate all figures and tables
# ------------------------------------------------
figures_tables: fig1 fig2 fig3 fig4 table1
	@echo "=== All figures and tables generated successfully ==="

# ------------------------------------------------
# Figure 1: Spatial water savings + Lorenz curve
# ------------------------------------------------
fig1:
	@echo "=== Generating Figure 1 (Spatial water savings) ==="
	python src/figures/fig1_spatial_savings.py

# ------------------------------------------------
# Figure 2: Placeholder for water allocation or expansion map
# ------------------------------------------------
fig2:
	@echo "=== Generating Figure 2 (Water allocation / expansion potential) ==="
	python src/figures/fig2_spatial_area_expansion.py

# ------------------------------------------------
# Figure 3: Placeholder for scenario comparison or crop-level summary
# ------------------------------------------------
fig3:
	@echo "=== Generating Figure 3 (Scenario comparison or crop-level results) ==="
	python src/figures/fig3_crop_summary.py

# ------------------------------------------------
# Figure 4: Placeholder for regional or policy implications figure
# ------------------------------------------------
fig4:
	@echo "=== Generating Figure 4 (Regional/policy summary) ==="
	python src/figures/fig4_policy_summary.py

# ------------------------------------------------
# Table 1: Placeholder for numerical summary (e.g., total savings by region)
# ------------------------------------------------
table1:
	@echo "=== Generating Table 1 (Summary of savings and potential expansion) ==="
	python src/figures/table1_summary.py

# --------------------------------------------------
# 4️⃣ Clean Output Folders
# --------------------------------------------------
clean:
	@echo "Cleaning output directories..."
	rm -rf data/outputs/zonal_stats_huc12/*
	rm -rf data/outputs/intersection_area/*
	rm -rf data/outputs/spatial_scope/*
	rm -rf data/outputs/pooled_water/*
	rm -rf data/outputs/huc_depths/*
	rm -rf figures/outputs/*
	@echo "Clean complete."
