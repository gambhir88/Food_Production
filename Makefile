# ==================================================
# Makefile for ch3_food Project (All Phony)
# ==================================================

.PHONY: all preprocess intersect spatialscope watersavings hucdepths figures test clean

# --------------------------------------------------
# Default target: full processing pipeline
# --------------------------------------------------
all: preprocess intersect spatialscope watersavings hucdepths
	@echo "=== All data processing steps completed successfully ==="

# --------------------------------------------------
# 1️⃣ Zonal Statistics (HUC12-level crop area extraction)
# --------------------------------------------------
preprocess:
	@echo "=== Running zonal statistics for all years and irrigation types ==="
	for year in 2010 2011 2012 2013 2014 2015 2016 2017 2018 2019; do \
		echo "Processing year $$year ..."; \
		python src/preprocessing/zonal_stats_huc12.py --year $$year --irrtype irr; \
		python src/preprocessing/zonal_stats_huc12.py --year $$year --irrtype nir; \
	done
	@echo "=== Zonal statistics completed successfully ==="

# --------------------------------------------------
# 2️⃣ Intersection Areas (HUC–County or HUC–Aquifer)
# --------------------------------------------------
intersect:
	@echo "=== Computing intersection areas between HUC12 and County polygons ==="
	python src/preprocessing/intersection_area.py
	@echo "=== Intersection area computation complete ==="

# --------------------------------------------------
# 3️⃣ Define Spatial Scope (Select key HUC12s)
# --------------------------------------------------
spatialscope:
	@echo "=== Identifying HUC12s representing top irrigated area ==="
	python src/preprocessing/spatial_scope_huc.py
	@echo "=== Spatial scope selection complete ==="

# --------------------------------------------------
# 4️⃣ Compute Water Savings (grid-level)
# --------------------------------------------------
watersavings:
	@echo "=== Computing baseline and improved irrigation depths for all years ==="
	python src/postprocessing/water_savings.py
	@echo "=== Water savings computation complete ==="

# --------------------------------------------------
# 5️⃣ Aggregate Grid to HUC Depths (analysis-level)
# --------------------------------------------------
hucdepths:
	@echo "=== Aggregating grid-level depths to HUC12 scale ==="
	python src/analysis/grid_to_huc_depths.py
	@echo "=== HUC-level aggregation complete ==="

# --------------------------------------------------
# 6️⃣ Generate Figures (optional notebook execution)
# --------------------------------------------------
figures:
	@echo "=== Generating figures from HUC-level results ==="
	jupyter nbconvert --to notebook --execute src/figures/fig_grid_to_huc_depths.ipynb --output results_figures.ipynb
	@echo "=== Figure generation complete ==="

# --------------------------------------------------
# 7️⃣ Test Mode (quick single-year run)
# --------------------------------------------------
test:
	@echo "=== Running TEST MODE (2018, irrigated only) ==="
	python src/preprocessing/zonal_stats_huc12.py --year 2018 --irrtype irr
	python src/preprocessing/intersection_area.py
	python src/preprocessing/spatial_scope_huc.py
	python src/postprocessing/water_savings.py --year 2018
	python src/analysis/grid_to_huc_depths.py
	@echo "=== Test run complete ==="

# --------------------------------------------------
# 8️⃣ Clean Output Folders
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
