"""Scratch script (not a deliverable): facts needed to build the category mapping.
Run from the project root: python cleaning/step12_review.py
Reads data/clean/*, writes cleaning/step12_review.txt"""
import json
from pathlib import Path
import pandas as pd

pd.set_option("display.width", 220)
pd.set_option("display.max_rows", 600)
pd.set_option("display.max_colwidth", 70)
CLEAN = Path("data/clean")
out = []


def show(title, obj):
    out.append(f"\n--- {title}")
    out.append(obj.to_string() if hasattr(obj, "to_string") else str(obj))


fao = pd.read_csv(CLEAN / "fao_flw_clean.csv", low_memory=False, dtype={"cpc_code": str})
owid = pd.read_csv(CLEAN / "owid_footprints_clean.csv")

show("OWID food products", owid.sort_values("food_product").reset_index(drop=True))

unit = fao["loss_quantity_unit"]
per_commodity = (fao.assign(explicit_kg_or_tonnes=unit.isin(["kg", "tonnes"]),
                            unit_not_given=unit.eq("unspecified").fillna(False))
                 .groupby(["cpc_code", "commodity"])
                 .agg(rows=("commodity", "size"),
                      explicit_kg_or_tonnes=("explicit_kg_or_tonnes", "sum"),
                      unit_not_given=("unit_not_given", "sum"))
                 .reset_index().sort_values("rows", ascending=False))
show(f"FAO commodities ({len(per_commodity)}) with quantity coverage", per_commodity.to_string(index=False))

show("loss_quantity_unit by method_data_collection",
     pd.crosstab(fao["method_data_collection"], unit.fillna("(no quantity)")))
show("loss_quantity_value by unit", fao.groupby("loss_quantity_unit")["loss_quantity_value"]
     .describe()[["count", "min", "50%", "max"]])

with open(CLEAN / "off_products_clean.jsonl", encoding="utf-8") as f:
    off = [json.loads(line) for line in f]
tags = {k: sum(any(k in t for t in (d.get("categories_tags") or [])) for d in off)
        for k in ["cheese", "bread", "coffee", "dark-chocolate", "chocolate", "rice"]}
show("OFF products whose categories_tags contain the word", pd.Series(tags))

bad = []
for d in off:
    for n in d.get("nutriments") or []:
        v = n.get("100g")
        if n.get("unit") == "g" and isinstance(v, (int, float)) and not (0 <= v <= 100):
            bad.append({"code": d["code"], "nutrient": n.get("name"), "value_per_100g": v})
bad = pd.DataFrame(bad)
show("OFF nutrient values outside 0-100 g per 100 g", bad if len(bad) else "none")
if len(bad):
    show("which nutrients", bad["nutrient"].value_counts())

Path("cleaning/step12_review.txt").write_text("\n".join(out), encoding="utf-8")
print("Saved cleaning/step12_review.txt")
