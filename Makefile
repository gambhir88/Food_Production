# ==================================================
# Makefile for ch3_food Project (Modular Phases)
# ==================================================

.PHONY: all setup analysis preprocess intersect spatialscope watersavings hucdepths figures test clean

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
analysis: watersavings hucdepths figures
	@echo "=== Analysis phase complete (water savings + HUC aggregation + figures) ==="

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
