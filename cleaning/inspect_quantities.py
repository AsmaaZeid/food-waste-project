
import pandas as pd

pd.set_option("display.width", 220)
pd.set_option("display.max_colwidth", 45)

f = pd.read_csv(
    "data/clean/fao_flw_clean.csv",
    low_memory=False,
    dtype={"cpc_code": str}
)

cols = [
    "country", "commodity", "year",
    "food_supply_stage", "method_data_collection",
    "loss_quantity", "loss_quantity_kg",
    "loss_percentage"
]

big = f[f.loss_quantity_basis.isin([
    "converted from million tonnes",
    "converted from thousand tonnes"
])]

print("LARGEST QUANTITY CONVERSIONS\n")

print(big.sort_values(
    "loss_quantity_kg", ascending=False
).head(10)[cols].to_string(index=False))

q = f[f.loss_quantity_kg.notna()]

k = ["m49_code", "cpc_code", "year"]

d = q[q.duplicated(k, keep=False)].sort_values(k)

print("\nREPEATED COUNTRY-COMMODITY-YEAR RECORDS\n")
print("Total records:", len(d))

print(d[[
    "country", "commodity", "year",
    "food_supply_stage", "loss_quantity",
    "loss_quantity_basis", "loss_percentage"
]].head(40).to_string(index=False))
