# ==================================================
# Makefile for ch3_food Project (All Phony)
# ==================================================

.PHONY: all preprocess intersect spatialscope test clean

# --------------------------------------------------
# Default target: run preprocessing and intersections
# --------------------------------------------------
all: preprocess intersect
	@echo "=== All preprocessing steps completed successfully ==="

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
# 3️⃣ Test Mode (quick single run)
# --------------------------------------------------
test:
	@echo "=== Running TEST MODE (2018, irrigated only) ==="
	python src/preprocessing/zonal_stats_huc12.py --year 2018 --irrtype irr
	python src/preprocessing/intersection_area.py
	@echo "=== Test run complete ==="

# --------------------------------------------------
# 4️⃣ Clean Output Folders
# --------------------------------------------------
clean:
	@echo "Cleaning output directories..."
	rm -rf data/outputs/zonal_stats_huc12/*
	rm -rf data/outputs/intersection_area/*
	@echo "Clean complete."

