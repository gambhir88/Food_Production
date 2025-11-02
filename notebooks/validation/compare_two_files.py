# ---
# jupyter:
#   jupytext:
#     formats: ipynb,py:percent
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.18.1
#   kernelspec:
#     display_name: ch3_food
#     language: python
#     name: ch3_food
# ---

# %%
import pandas as pd
import numpy as np
pd.set_option('display.max_columns',200)

# %%
filepath_1 = '/Users/gambhir/Desktop/ch3_food/data/outputs/hucDepths/efficientDepth_2010.csv'
filepath_2 = '/Users/gambhir/Desktop/chapter_3/Chapter_3/data/outputs/pooled_water/hucDepths/hucDepth_2010.csv'

# %%
df_1 = pd.read_csv(filepath_1)
df_2 = pd.read_csv(filepath_2)

# %%
df_1.equals(df_2)

# %%
df_1.head()

# %%
df_2.head()

# %%
