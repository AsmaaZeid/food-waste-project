"""
Member B - final validation and expected Power BI values.
Run from the project root after cleaning_script.py and cleaning_script_part2.py:
    python cleaning/final_validation.py
Prints (1) the handoff file manifest, (2) pass/fail checks, (3) the numbers the DAX measures must reproduce,
(4) where the environmental estimate depends on unconfirmed assumptions.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

pd.set_option("display.width", 220)
pd.set_option("display.max_colwidth", 60)
CLEAN = Path("data/clean")
checks = []


def check(name, ok):
    checks.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name)


def load_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


fao = pd.read_csv(CLEAN / "fao_flw_clean.csv", low_memory=False, dtype={"cpc_code": str})
with open(CLEAN / "fao_flw_clean.json", encoding="utf-8") as f:
    fao_json = json.load(f)
owid = pd.read_csv(CLEAN / "owid_footprints_clean.csv")
with open(CLEAN / "owid_footprints_clean.json", encoding="utf-8") as f:
    owid_json = json.load(f)
cmap = pd.read_csv(CLEAN / "fao_commodity_owid_map.csv", dtype={"cpc_code": str})
okey = pd.read_csv(CLEAN / "off_category_owid_map.csv")
off = load_jsonl(CLEAN / "off_products_clean.jsonl")

print("=== HANDOFF FILES (data/clean) ===")
manifest = [
    ("Member C", "fao_flw_clean.csv", len(fao), fao.shape[1]),
    ("Member C", "owid_footprints_clean.csv", len(owid), owid.shape[1]),
    ("Member C", "fao_commodity_owid_map.csv", len(cmap), cmap.shape[1]),
    ("Member D", "off_products_clean.jsonl", len(off), len({k for d in off for k in d})),
    ("Member D", "off_category_owid_map.csv", len(okey), okey.shape[1]),
]
print(pd.DataFrame([{"for": a, "file": b, "rows": c, "columns": d,
                     "MB": round((CLEAN / b).stat().st_size / 1e6, 2)} for a, b, c, d in manifest]).to_string(index=False))

print("\n=== CHECKS ===")
check("FAO: CSV and JSON have the same number of rows", len(fao) == len(fao_json))
check("OWID: CSV and JSON have the same number of rows", len(owid) == len(owid_json) == 38)
check("FAO: more than 10,000 rows", len(fao) > 10000)
check("FAO: no duplicate rows", fao.duplicated().sum() == 0)
key_cols = ["m49_code", "country", "cpc_code", "commodity", "year", "stage_group", "loss_percentage"]
check("FAO: key columns have no missing values", fao[key_cols].notna().all().all())
check("FAO: loss_percentage between 0 and 100", fao["loss_percentage"].between(0, 100).all())
check("FAO: years are whole numbers 2000-2026", fao["year"].between(2000, 2026).all() and (fao["year"] % 1 == 0).all())
check("FAO: one country per M49 code and one commodity per CPC code",
      fao.groupby("m49_code")["country"].nunique().max() == 1 and fao.groupby("cpc_code")["commodity"].nunique().max() == 1)
check("FAO: loss_quantity_kg never negative", (fao["loss_quantity_kg"].dropna() >= 0).all())
scope_cols = ["is_aggregate", "quantity_class", "overlap_flag", "in_total_scope"]
check("FAO: scope columns from part 3 are present", all(c in fao.columns for c in scope_cols))
if not all(c in fao.columns for c in scope_cols):
    raise SystemExit("Run cleaning_script_part3.py first.")
s_ = fao[fao["in_total_scope"] == 1]
check("FAO: in-scope rows are unique per country-commodity-year and not aggregates",
      not s_.duplicated(["m49_code", "cpc_code", "year"]).any() and (s_["is_aggregate"] == 0).all())
check("FAO: every FAO CPC code is in the map", set(fao["cpc_code"]) == set(cmap["cpc_code"]))
check("Map: every OWID product named exists in OWID", set(cmap["owid_food_product"].dropna()) <= set(owid["food_product"]))
check("OWID: 38 unique products, no missing, none negative",
      owid["food_product"].is_unique and owid.notna().all().all()
      and (owid[["ghg_kgco2e_per_kg", "land_m2_per_kg", "water_l_per_kg"]] >= 0).all().all())
check("OFF map: OWID products exist", set(okey["owid_food_product"].dropna()) <= set(owid["food_product"]))
check("OFF: codes unique", len({d["code"] for d in off}) == len(off))
check("OFF: every product has category_keys and created_datetime",
      all("category_keys" in d for d in off) and all("created_datetime" in d for d in off))
check("OFF: ingredients are arrays, not text", not any(isinstance(d.get("ingredients"), str) for d in off))
print(f"(info) CPC codes keep leading zeros as text: {fao['cpc_code'].str.startswith('0').any()}")

print("\n=== VALUES THE DAX MEASURES MUST REPRODUCE (no filters) ===")
j = (fao.merge(cmap[["cpc_code", "owid_food_product", "match_type"]], on="cpc_code", how="left")
     .merge(owid, left_on="owid_food_product", right_on="food_product", how="left"))
country_rows = j["is_aggregate"] == 0
vals = {
    "Observations": int(country_rows.sum()),
    "Avg Loss %": round(j.loc[country_rows, "loss_percentage"].mean() / 100, 6),
}
for cls, label in [("confirmed unit", "confirmed"), ("assumed unit", "assumed")]:
    m = (j["in_total_scope"] == 1) & (j["quantity_class"] == cls)
    qq = j.loc[m, "loss_quantity_kg"]
    vals[f"Reported Loss - {label} units (t)"] = round(qq.sum() / 1000, 2)
    vals[f"GHG - {label} (t CO2e)"] = round((qq * j.loc[m, "ghg_kgco2e_per_kg"]).sum() / 1000, 2)
    vals[f"Water - {label} (m3)"] = round((qq * j.loc[m, "water_l_per_kg"]).sum() / 1000, 2)
    vals[f"Land Use - {label} (m2)"] = round((qq * j.loc[m, "land_m2_per_kg"]).sum(), 2)
for k, v in vals.items():
    print(f"{k:<38}{v:>28,.6f}" if isinstance(v, float) else f"{k:<38}{v:>28,}")

print("\n=== WHAT THE IN-SCOPE ESTIMATE RESTS ON ===")
sc = j[j["in_total_scope"] == 1].copy()
sc["ghg_t"] = sc["loss_quantity_kg"] * sc["ghg_kgco2e_per_kg"] / 1000
print(f"in-scope quantity rows: {len(sc)} | with an OWID footprint: {int(sc['ghg_t'].notna().sum())} "
      f"| excluded as overlapping: {int((j['overlap_flag'] == 1).sum())} | aggregates: {int(j['is_aggregate'].sum())}")


def share(df, by):
    out = df.groupby(by, dropna=False)["ghg_t"].agg(["count", "sum"]).rename(columns={"count": "rows_with_footprint", "sum": "ghg_t"})
    out["share"] = (out["ghg_t"] / out["ghg_t"].sum()).round(3)
    return out.sort_values("ghg_t", ascending=False)


print("\nby quantity_class:\n" + share(sc, "quantity_class").to_string())
print("\nby match_type:\n" + share(sc, "match_type").to_string())
print("\nby method_data_collection:\n" + share(sc, "method_data_collection").to_string())
print("\nby stage_group:\n" + share(sc, "stage_group").to_string())
print("\ntop 8 OWID products by GHG estimate (t CO2e):\n" + sc.groupby("owid_food_product")["ghg_t"].sum().sort_values(ascending=False).head(8).round(1).to_string())
print("\n8 largest in-scope contributions:\n" + sc.nlargest(8, "ghg_t")[["country", "commodity", "year", "method_data_collection", "loss_quantity_basis", "ghg_t"]].round(1).to_string(index=False))

print("\nChecks passed:", sum(checks), "of", len(checks))
