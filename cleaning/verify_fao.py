import pandas as pd

fao = pd.read_csv("data/raw/fao_flw_raw.csv", low_memory=False)

print(fao.shape)
print(fao.columns.tolist())
print(fao.dtypes)
print(fao.head(3).T)