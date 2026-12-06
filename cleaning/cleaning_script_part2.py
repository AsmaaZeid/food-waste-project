"""
Member B - cleaning script, part 2: quantity conversion, category mapping, nutrient fixes, validation.
Always run part 1 first (it regenerates the inputs), then this file, from the project root:
    python cleaning/cleaning_script.py
    python cleaning/cleaning_script_part2.py
Reads  data/clean/* from part 1.  Rewrites fao_flw_clean.* and off_products_clean.jsonl,
writes the two category-key tables, appends "[Part 2]" rows to cleaning/cleaning_log.csv.
"""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

CLEAN = Path("data/clean")
BA = Path("cleaning/before_after")
log, checks = [], []


def add_log(dataset, issue, action, rows, why):
    log.append({"Dataset": dataset, "Issue found": "[Part 2] " + issue, "Action taken": action,
                "Rows affected": int(rows), "Justification": why})


def check(name, ok):
    checks.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name)


# ---- mapping tables ----
# FAO cpc_code -> OWID food_product. Anything not listed gets match_type 'none'.
EXACT = {
    "0112": "Maize", "23161.02": "Rice", "0115": "Barley", "01510": "Potatoes",
    "01520.01": "Cassava", "01234": "Tomatoes", "01341": "Apples", "01312": "Bananas",
    "0231": "Eggs", "02211": "Milk", "22251.01": "Cheese", "21113.01": "Pig Meat",
    "21115": "Lamb & Mutton", "21421": "Groundnuts", "23911": "Coffee", "24212.02": "Wine",
}
_GROUPS = {
    "Rice": ["0113", "23162", "23161.03", "23161.01"],
    "Wheat & Rye": ["0111", "0116", "23110"],
    "Barley": ["23140.04"],
    "Oatmeal": ["0117"],
    "Maize": ["23120.03"],
    "Root Vegetables": ["01251"],
    "Brassicas": ["01212", "01213"],
    "Onions & Leeks": ["01253.01", "01253.02", "01254"],
    "Other Vegetables": ["01232", "01233", "01214", "01235", "01239.01", "01241.90", "01243",
                         "01211", "01215", "01216", "01290.90", "01231"],
    "Citrus Fruit": ["01323", "01322", "01324", "01321", "01329"],
    "Berries & Grapes": ["01330", "01354", "01353.01", "01355.01", "01355.02", "01351.01", "01355.90"],
    "Other Fruit": ["01342.01", "01342.02", "01345", "01346", "01343", "01344.01", "01344.02",
                    "01316", "01317", "01318", "01311", "01315", "01314", "01359.01", "01359.90",
                    "01319", "01349.20", "01349.10", "01221", "01229", "01352"],
    "Other Pulses": ["01701", "01706", "01707", "01703", "01704", "01702", "01709.02", "01708", "01709.90"],
    "Peas": ["01705"],
    "Groundnuts": ["0142"],
    "Nuts": ["01371", "01374", "01376", "01372", "01375"],
    "Cane Sugar": ["23511.02"],
    "Pig Meat": ["21113.02"],
    "Poultry Meat": ["21121", "21124"],
    "Coffee": ["01610"],
}
GROUP = {code: product for product, codes in _GROUPS.items() for code in codes}
NOTES = {
    "0113": "FAO 'Rice' is paddy rice; OWID Rice is the finished product",
    "23162": "Husked rice, not fully milled", "23161.03": "Broken rice", "23161.01": "Milled (husked) rice",
    "0111": "Wheat grain; OWID item is Wheat & Rye", "0116": "Rye grain; OWID item is Wheat & Rye",
    "23110": "Wheat flour; OWID item is Wheat & Rye",
    "0117": "Oat grain; OWID item is Oatmeal", "23120.03": "Maize flour, processed form of maize",
    "01610": "Green (unroasted) coffee; OWID Coffee is the finished product",
    "21111.01": "No match: OWID splits beef into beef herd and dairy herd, FAO does not",
    "01802": "No match: sugar cane crop and refined sugar are not comparable per kg",
    "01801": "No match: sugar beet crop and refined sugar are not comparable per kg",
    "23520": "No match: cane or beet origin not stated",
    "2351f": "No match: cane or beet origin not stated",
    "0141": "No match: OWID has soy milk and tofu, not soybeans",
    "01530": "No match: tubers not clearly in OWID Root Vegetables",
    "01540": "No match: tubers not clearly in OWID Root Vegetables",
    "01591": "No match: tubers not clearly in OWID Root Vegetables",
    "01550": "No match: tubers not clearly in OWID Root Vegetables",
    "01520.02": "No match: dried cassava is not comparable to fresh cassava per kg",
    "01313": "No match: OWID has bananas only, not plantains",
}
# ---- end mapping tables ----

OFF_CATEGORIES = [
    # (category_key, OFF categories_tags value, OWID food product or None, match_type, note)
    ("cheese", "en:cheeses", "Cheese", "exact", "Same food"),
    ("bread", "en:breads", None, "none",
     "No bread item in OWID; 'Wheat & Rye' not used because it is unconfirmed whether it means bread or grain"),
    ("coffee", "en:coffees", "Coffee", "exact", "Same food"),
    ("dark_chocolate", "en:dark-chocolates", "Dark Chocolate", "exact", "Same food"),
]

# =====================================================================
# 1. FAO: quantity in kg
# =====================================================================
print("\n=== FAO quantity conversion ===")
fao = pd.read_csv(CLEAN / "fao_flw_clean.csv", low_memory=False, dtype={"cpc_code": str})
fao = fao.drop(columns=["loss_quantity_kg", "loss_quantity_basis"], errors="ignore")
QUESTIONNAIRE = "FAO's annual Agriculture Production Questionnaires"
NUM = re.compile(r"^(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?)\s*([A-Za-z/ ]*)$")
KG = {"kg", "kgs"}
TONNES = {"t", "tonne", "tonnes", "ton", "tons", "mt"}
QUINTAL = {"quintal", "quintals"}
THOUSAND_T = {"thousand ton", "thousand tons", "thousand tonne", "thousand tonnes"}
MILLION_T = {"million ton", "million tons", "million tonne", "million tonnes", "million metric tons"}


def to_kg(text, method):
    if pd.isna(text):
        return np.nan, None
    m = NUM.match(str(text))
    if not m:
        return np.nan, "not convertible (range or unusual format)"
    num = float(m.group(1).replace(",", "").replace(" ", ""))
    unit = " ".join(m.group(2).lower().split())
    if unit == "":
        if method == QUESTIONNAIRE:
            return num * 1000, "assumed tonnes (FAO questionnaire, unit not stated)"
        return np.nan, "unit not stated"
    if unit in KG:
        return num, "stated kg"
    if unit in TONNES:
        return num * 1000, "stated tonnes"
    if unit in QUINTAL:
        return num * 100, "converted from quintals"
    if unit in THOUSAND_T:
        return num * 1e6, "converted from thousand tonnes"
    if unit in MILLION_T:
        return num * 1e9, "converted from million tonnes"
    return np.nan, "not convertible (rate, area or count unit)"


res = [to_kg(t, m) for t, m in zip(fao["loss_quantity"], fao["method_data_collection"])]
fao["loss_quantity_kg"] = [r[0] for r in res]
fao["loss_quantity_basis"] = [r[1] for r in res]
basis = fao["loss_quantity_basis"].value_counts()
n_stated = int(basis.get("stated kg", 0) + basis.get("stated tonnes", 0))
n_converted = int(sum(v for k, v in basis.items() if k.startswith("converted")))
n_assumed = int(basis.get("assumed tonnes (FAO questionnaire, unit not stated)", 0))
n_left = int(fao["loss_quantity_basis"].str.startswith(("not convertible", "unit not stated"), na=False).sum())
q = fao.loc[fao["loss_quantity_basis"].eq("assumed tonnes (FAO questionnaire, unit not stated)"), "loss_quantity_kg"] / 1000

add_log("FAO", "Quantities in quintals, thousand tonnes, million tonnes",
        "Converted to kg in new column loss_quantity_kg (quintal = 100 kg; thousand/million tonnes)",
        n_converted, "Standard mass units with exact factors; original text kept in loss_quantity.")
add_log("FAO", "Quantities with no unit stated",
        f"Rows from the FAO annual Production Questionnaires assumed to be tonnes (x1000 into kg), "
        f"flagged loss_quantity_basis = 'assumed tonnes'. Unit-less rows from other methods left empty",
        n_assumed,
        f"Almost all unit-less numbers come from this questionnaire; as national totals they range "
        f"{q.min():,.0f} to {q.max():,.0f} (median {q.median():,.0f}), plausible as tonnes but implausibly small "
        f"as kg. ASSUMPTION: unit not documented in the file; confirm with the group.")
add_log("FAO", "Quantities that are rates, areas, counts, ranges or have no stated unit",
        "Left without loss_quantity_kg (basis explains why)", n_left,
        "kg/MT, ton/ha, head, ranges and similar are not amounts lost; converting them would invent numbers.")
ba = pd.DataFrame({"loss_quantity_basis": basis.index, "rows": basis.values})
ba.loc[len(ba)] = ["(before part 2) rows with a stated kg or tonnes quantity", int(fao["loss_quantity_unit"].isin(["kg", "tonnes"]).sum())]
ba.loc[len(ba)] = ["(after part 2) rows with loss_quantity_kg", int(fao["loss_quantity_kg"].notna().sum())]
ba.to_csv(BA / "fao_quantity_kg_before_after.csv", index=False)
print(basis.to_string())

# =====================================================================
# 2. FAO commodity -> OWID map
# =====================================================================
print("\n=== Category maps ===")
owid = pd.read_csv(CLEAN / "owid_footprints_clean.csv")
codes = set(fao["cpc_code"])
if set(EXACT) & set(GROUP):
    raise SystemExit(f"Codes in both EXACT and GROUP: {set(EXACT) & set(GROUP)}")
missing_codes = (set(EXACT) | set(GROUP)) - codes
if missing_codes:
    raise SystemExit(f"Mapped CPC codes not in the FAO data (typo?): {sorted(missing_codes)}")
bad_products = (set(EXACT.values()) | set(GROUP.values())) - set(owid["food_product"])
if bad_products:
    raise SystemExit(f"OWID products not found: {sorted(bad_products)}")

cmap = (fao.groupby(["cpc_code", "commodity"])
        .agg(fao_rows=("commodity", "size"), rows_with_quantity_kg=("loss_quantity_kg", "count"))
        .reset_index())
cmap["owid_food_product"] = cmap["cpc_code"].map({**GROUP, **EXACT})
cmap["match_type"] = np.where(cmap["cpc_code"].isin(EXACT), "exact",
                              np.where(cmap["cpc_code"].isin(GROUP), "group", "none"))
default_note = {"exact": "Same food", "group": "Member of OWID's broader category or a processed form",
                "none": "No OWID product for this food"}
cmap["note"] = [NOTES.get(c, default_note[t]) for c, t in zip(cmap["cpc_code"], cmap["match_type"])]
cmap = cmap[["cpc_code", "commodity", "owid_food_product", "match_type", "note",
             "fao_rows", "rows_with_quantity_kg"]].sort_values("cpc_code")
cmap.to_csv(CLEAN / "fao_commodity_owid_map.csv", index=False, encoding="utf-8")
by_type = cmap.groupby("match_type")[["fao_rows", "rows_with_quantity_kg"]].sum()
by_type.insert(0, "commodities", cmap.groupby("match_type").size())
print(by_type.to_string())
add_log("FAO / OWID", "FAO commodities (196 CPC codes) have no link to the OWID footprint products",
        "Built fao_commodity_owid_map.csv: match_type exact / group / none, one OWID product or blank per CPC code",
        len(cmap), "Only same-food or clear category-member matches; foods without an OWID product stay 'none' "
        "so no footprint is forced onto them.")
cov = (fao.merge(cmap[["cpc_code", "match_type"]], on="cpc_code")
       .groupby(["match_type", "loss_quantity_basis"], dropna=False).size().rename("rows").reset_index())
cov.to_csv(BA / "fao_quantity_mapping_coverage.csv", index=False)

# =====================================================================
# 3. OFF: nutrient fix + category keys
# =====================================================================
with open(CLEAN / "off_products_clean.jsonl", encoding="utf-8") as f:
    off = [json.loads(line) for line in f]
SKIP = ("energy", "footprint")


def is_mass_nutrient(n):
    return isinstance(n, dict) and n.get("unit") == "g" and isinstance(n.get("100g"), (int, float)) \
        and not any(s in (n.get("name") or "") for s in SKIP)


def invalid(n):
    return is_mass_nutrient(n) and not (0 <= n["100g"] <= 100)


skipped = sum(1 for d in off for n in (d.get("nutriments") or [])
              if isinstance(n, dict) and n.get("unit") == "g" and isinstance(n.get("100g"), (int, float))
              and any(s in (n.get("name") or "") for s in SKIP) and not (0 <= n["100g"] <= 100))
before_entries = [n.get("name") for d in off for n in (d.get("nutriments") or []) if invalid(n)]
affected = 0
for d in off:
    nut = d.get("nutriments")
    if isinstance(nut, list):
        keep = [n for n in nut if not invalid(n)]
        if len(keep) != len(nut):
            affected += 1
            d["nutriments"] = keep
add_log("OFF", "Mass nutrients below 0 or above 100 g per 100 g (impossible)",
        f"Removed the {len(before_entries)} invalid nutrient entries; product kept with its other nutrients",
        affected, "A nutrient cannot be negative or exceed 100 g in 100 g. Treated as not reported. "
        f"{skipped} energy-from-fat/carbon-footprint entries labelled 'g' were left unchanged: they are not mass fractions.")
pd.DataFrame({"nutrient": pd.Series(before_entries).value_counts().index,
              "invalid_entries_before": pd.Series(before_entries).value_counts().values,
              "invalid_entries_after": 0}).to_csv(BA / "off_nutrients_before_after.csv", index=False)

counts, multi = {}, 0
for d in off:
    tags = d.get("categories_tags") or []
    d["category_keys"] = [k for k, tag, *_ in OFF_CATEGORIES if tag in tags]
    multi += len(d["category_keys"]) > 1
none_cat = sum(1 for d in off if not d["category_keys"])
okey = pd.DataFrame(OFF_CATEGORIES, columns=["category_key", "off_category_tag", "owid_food_product",
                                              "match_type", "note"])
okey["products_in_subset"] = [sum(k in d["category_keys"] for d in off) for k in okey["category_key"]]
okey.to_csv(CLEAN / "off_category_owid_map.csv", index=False, encoding="utf-8")
print(okey[["category_key", "off_category_tag", "owid_food_product", "products_in_subset"]].to_string(index=False))
print(f"products with more than one category key: {multi}; with none: {none_cat}")
add_log("OFF", "Products carry no shared category label to link them to the FAO/OWID data",
        "Added category_keys (array: cheese, bread, coffee, dark_chocolate) from categories_tags; "
        "wrote off_category_owid_map.csv", len(off) - none_cat,
        "Lets MongoDB group products by the same food categories used in the FAO-OWID map. "
        "Bread has no OWID match and is left 'none'.")

# =====================================================================
# 4. Write, log, validate
# =====================================================================
fao.to_csv(CLEAN / "fao_flw_clean.csv", index=False, encoding="utf-8")
fao.to_json(CLEAN / "fao_flw_clean.json", orient="records", force_ascii=False, indent=1)
with open(CLEAN / "off_products_clean.jsonl", "w", encoding="utf-8") as f:
    for d in off:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")
logf = Path("cleaning/cleaning_log.csv")
old = pd.read_csv(logf)
old = old[~old["Issue found"].str.startswith("[Part 2]")]
pd.concat([old, pd.DataFrame(log)], ignore_index=True).to_csv(logf, index=False, encoding="utf-8")

print("\n=== VALIDATION ===")
f2 = pd.read_csv(CLEAN / "fao_flw_clean.csv", low_memory=False, dtype={"cpc_code": str})
m2 = pd.read_csv(CLEAN / "fao_commodity_owid_map.csv", dtype={"cpc_code": str})
check("FAO: still no duplicate rows", f2.duplicated().sum() == 0)
check("FAO: loss_quantity_kg never negative", (f2["loss_quantity_kg"].dropna() >= 0).all())
check("FAO: every loss_quantity_kg has a basis", f2.loc[f2["loss_quantity_kg"].notna(), "loss_quantity_basis"].notna().all())
check("Map: one row per FAO CPC code, none missing", m2["cpc_code"].is_unique and set(m2["cpc_code"]) == set(f2["cpc_code"]))
check("Map: every OWID product exists in the OWID table", set(m2["owid_food_product"].dropna()) <= set(owid["food_product"]))
check("Map: match_type only exact/group/none", set(m2["match_type"]) <= {"exact", "group", "none"})
check("Map: 'none' rows have no OWID product, others have one",
      m2.loc[m2["match_type"] == "none", "owid_food_product"].isna().all()
      and m2.loc[m2["match_type"] != "none", "owid_food_product"].notna().all())
with open(CLEAN / "off_products_clean.jsonl", encoding="utf-8") as f:
    o2 = [json.loads(line) for line in f]
check("OFF: product codes unique", len({d["code"] for d in o2}) == len(o2))
check("OFF: no impossible mass nutrients remain",
      not any(invalid(n) for d in o2 for n in (d.get("nutriments") or [])))
check("OFF: every category key has products", (okey["products_in_subset"] > 0).all())
check("OFF: map keys exist in OWID or are 'none'",
      set(okey["owid_food_product"].dropna()) <= set(owid["food_product"]))
print("\nChecks passed:", sum(checks), "of", len(checks))
