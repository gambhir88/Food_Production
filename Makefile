# ==================================================
# Makefile for ch3_food Project (Modular Phases)
# ==================================================

.PHONY: all setup analysis preprocess intersect spatialscope watersavings hucdepths watersavings hucdepths volumetricSavings Reallocation_tier1 Reallocation_tier2 Reallocation_tier3 Combine_outputs streamflowComparison test clean figures fig2 fig3 fig4 fig5 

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
analysis: watersavings hucdepths volumetricSavings Reallocation_tier1 Reallocation_tier2 Reallocation_tier3 Combine_outputs streamflowComparison
	@echo "=== Analysis phase complete (water savings + HUC aggregation) ==="

watersavings:
	@echo "=== Computing baseline and improved irrigation depths for all years ==="
	python src/preprocesing/water_savings.py
	@echo "=== Water savings computation complete ==="

hucdepths:
	@echo "=== Aggregating grid-level depths to HUC12 scale ==="
	python src/analysis/grid_to_huc_depths.py
	@echo "=== HUC-level aggregation complete ==="

volumetricSavings:
	@echo "=== Computing volumetric savings and land area ==="
	python src/analysis/volumetric_water_savings.py
	@echo "=== Done. Saved files ==="

Reallocation_tier1:
	@echo "=== Computing tier 1 (same crop) reallocation ==="
	python src/analysis/Reallocation_1_SameCrop.py
	@echo "=== Done. Saved files ==="

Reallocation_tier2:
	@echo "=== Computing tier 2 (different crop) reallocation ==="
	python src/analysis/Reallocation_2_DifferentCrop.py
	@echo "=== Done. Saved files ==="

Reallocation_tier3:
	@echo "=== Computing tier 3 (Land conversion) reallocation ==="
	python src/analysis/Reallocation_3_LandConversion.py
	@echo "=== Done. Saved files ==="

Combine_outputs:
	@echo "=== Combine all outputs into single panel "
	python src/analysis/build_huc_crop_year_dataset.py
	@echo "=== Done. Saved files ==="

# ------------------------------------------------
#  Streamflow comparison
# ------------------------------------------------
streamflowComparison:
	@echo "=== Preparing data for streamflow comparison ==="
	python src/analysis/streamflow_comparison.py
	@echo "=== Saved file ==="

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
figures: fig2 fig3 fig4 fig5
	@echo "=== All figures and tables generated successfully ==="


# ------------------------------------------------
# Figure 2: Spatial water savings + Lorenz curve
# ------------------------------------------------
fig2:
	@echo "=== Generating Figure 2 (Spatial water savings) ==="
	python src/figures/fig2_spatial_savings.py

# ------------------------------------------------
# Figure 3: Sankey diagram
# ------------------------------------------------
fig3:
	@echo "=== Generating Figure 3 (Scenario comparison or crop-level results) ==="
	python src/figures/fig3_sankey_reallocation.py

# ------------------------------------------------
# Figure 4: Total area expansion
# ------------------------------------------------
fig4:
	@echo "=== Generating Figure 4 (total area expansion potential) ==="
	python src/figures/fig4_spatial_area_expansion.py

fig_SI:
	@echo "=== Computing necessary data for supplementary figure ==="
	python src/figures/fig_SI1.py
	@echo "=== Done ==="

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
