#!/bin/bash
echo "=== Running full ch3_food pipeline ==="
conda activate ch3_food
python src/preprocessing/zonal_stats.py
echo "=== Pipeline complete ==="
