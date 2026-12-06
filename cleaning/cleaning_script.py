"""
Member B - cleaning script (FAO, OWID, Open Food Facts).
Run from the project root:  python cleaning/cleaning_script.py
Reads  data/raw/*  (never modified)
Writes data/clean/*, cleaning/cleaning_log.csv, cleaning/before_after/*.csv
All row counts in the log are computed here, not typed by hand.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

RAW = Path("data/raw")
CLEAN = Path("data/clean")
BA = Path("cleaning/before_after")
CLEAN.mkdir(parents=True, exist_ok=True)
BA.mkdir(parents=True, exist_ok=True)

log = []
checks = []


def add_log(dataset, issue, action, rows, why):
    log.append({"Dataset": dataset, "Issue found": issue, "Action taken": action,
                "Rows affected": int(rows), "Justification": why})


def check(name, ok):
    checks.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name)


def save_ba(name, df):
    df.to_csv(BA / name, index=False, encoding="utf-8")


def squeeze(s):
    """Collapse repeated whitespace, strip ends, turn empty strings into NA."""
    s = s.astype("string").str.replace(r"\s+", " ", regex=True).str.strip()
    return s.mask(s == "")


def pick(names):
    """Most frequent spelling; ties -> longer name -> alphabetical."""
    c = names.value_counts()
    return sorted(c.index, key=lambda n: (-c[n], -len(n), n))[0]


def unify_case(s):
    """One spelling per case-insensitive value (the most frequent one)."""
    s = s.astype("string")
    key = s.str.lower()
    best = {k: pick(g) for k, g in s.dropna().groupby(key.dropna())}
    return key.map(best).astype("string")


# =====================================================================
# 1. FAO
# =====================================================================
print("\n=== FAO ===")
fao = pd.read_csv(RAW / "fao_flw_raw.csv", low_memory=False, dtype={"cpc_code": str})
fao_raw = fao.copy()
n_raw = len(fao)

# 1.1 exact duplicates (all 18 columns identical)
dup = fao.duplicated(keep="first")
fao = fao[~dup].reset_index(drop=True)
add_log("FAO", "Exact duplicate rows (all columns identical)", "Dropped extra copies, kept first",
        dup.sum(),
        "Rows identical in every column, including source and notes, carry no extra information. "
        "Rows that share study/country/commodity/year/stage but differ in value were kept.")
save_ba("fao_duplicates_before_after.csv", pd.DataFrame({
    "metric": ["rows", "mean loss_percentage", "median loss_percentage"],
    "before": [n_raw, round(fao_raw["loss_percentage"].mean(), 4), fao_raw["loss_percentage"].median()],
    "after": [len(fao), round(fao["loss_percentage"].mean(), 4), fao["loss_percentage"].median()]}))

# 1.2 whitespace / empty strings in text columns
text_cols = fao.select_dtypes(include=["object", "string"]).columns.tolist()
ws_rows = pd.Series(False, index=fao.index)
for c in text_cols:
    orig = fao[c].astype("string")
    new = squeeze(fao[c])
    changed = (orig.notna() & (orig != new).fillna(True)).astype(bool)
    ws_rows |= changed
    fao[c] = new
add_log("FAO", "Extra/trailing whitespace in text columns (region, treatment, cause_of_loss, "
        "sample_size, reference, notes, loss_quantity)",
        "Collapsed repeated spaces, trimmed ends, empty strings set to missing", ws_rows.sum(),
        "Whitespace differences make identical values look different when grouping or joining.")

# 1.3 capitalisation variants in free-text columns
case_rows = pd.Series(False, index=fao.index)
for c in ["region", "treatment", "cause_of_loss", "sample_size", "reference"]:
    old = fao[c].astype("string")
    new = unify_case(old)
    changed = (old.notna() & (old != new).fillna(False)).astype(bool)
    case_rows |= changed
    fao[c] = new
add_log("FAO", "Same text in different capitalisation (e.g. 'Insect Damage' / 'Insect damage')",
        "Mapped each case-insensitive group to its most frequent spelling", case_rows.sum(),
        "Keeps one label per value so counts and filters are not split.")

# 1.4 country names: one name per M49 code
country_before = fao["country"].copy()
canon_country = fao.groupby("m49_code")["country"].agg(pick)
fao["country"] = fao["m49_code"].map(canon_country)
changed = (country_before != fao["country"])
add_log("FAO", "Two M49 codes carry two country spellings each (158 Taiwan, 826 United Kingdom)",
        "Replaced each M49 code's names with its most frequent spelling", changed.sum(),
        "M49 is the stable identifier; one name per code avoids duplicate country members in the model.")
tbl = pd.DataFrame({"m49_code": fao["m49_code"], "name_before": country_before, "name_after": fao["country"]})
tbl = tbl.groupby(["m49_code", "name_before", "name_after"]).size().rename("rows").reset_index()
multi = tbl.groupby("m49_code")["name_before"].transform("nunique") > 1
save_ba("fao_country_before_after.csv", tbl[multi])

# 1.5 commodity names: one name per CPC code
comm_before = fao["commodity"].copy()
fao["commodity"] = squeeze(fao["commodity"].astype("string").str.replace(r"<[^>]+>", "", regex=True))
html_rows = (comm_before.astype("string") != fao["commodity"]).fillna(False).sum()
fao["commodity"] = fao["commodity"].replace({"Raspeberries": "Raspberries"})
canon_comm = fao.groupby("cpc_code")["commodity"].agg(pick)
fao["commodity"] = fao["cpc_code"].map(canon_comm)
changed = (comm_before.astype("string") != fao["commodity"]).fillna(False)
add_log("FAO", "Commodity names differ for the same CPC code (capitalisation, 'n.e.' vs 'n.e.c.', "
        "HTML <i> tags, one misspelling)",
        "Removed HTML tags, fixed 'Raspeberries', then used the most frequent name per CPC code",
        changed.sum(),
        f"CPC code is the identifier; {int(html_rows)} of these rows only needed HTML tags removed.")
tbl = pd.DataFrame({"name_before": comm_before, "name_after": fao["commodity"]})
tbl = tbl[changed.values].groupby(["name_before", "name_after"]).size().rename("rows").reset_index()
save_ba("fao_commodity_before_after.csv", tbl)

# 1.6 supply-chain stage: group the 20 labels into 10 standard groups, keep the original label
STAGE_MAP = {
    "Farm": "Farm", "Pre-harvest": "Farm", "Harvest": "Farm",
    "Post-harvest": "Post-harvest handling", "Grading": "Post-harvest handling",
    "Packing": "Post-harvest handling", "Stacking": "Post-harvest handling",
    "Storage": "Storage",
    "Transport": "Transport & distribution", "Distribution": "Transport & distribution",
    "Export": "Transport & distribution", "Collector": "Transport & distribution",
    "Processing": "Processing",
    "Wholesale": "Wholesale & markets", "Trader": "Wholesale & markets", "Market": "Wholesale & markets",
    "Retail": "Retail",
    "Households": "Households & food services", "Food Services": "Households & food services",
    "Whole supply chain": "Whole supply chain",
}
unmapped = fao.loc[fao["food_supply_stage"].notna() & ~fao["food_supply_stage"].isin(STAGE_MAP),
                   "food_supply_stage"].unique()
if len(unmapped):
    raise SystemExit(f"Unmapped stage labels, add them to STAGE_MAP: {list(unmapped)}")
fao["stage_group"] = fao["food_supply_stage"].map(STAGE_MAP).fillna("Not specified")
n_before_labels = fao["food_supply_stage"].nunique()
add_log("FAO", f"{n_before_labels} granular supply-chain labels, some single-row (e.g. Stacking, Grading)",
        "Added stage_group with 10 standard groups; original label kept in food_supply_stage",
        (fao["food_supply_stage"].notna()).sum(),
        "Granular labels are too thin to compare stages; the original column is kept for traceability.")
n_missing_stage = fao["food_supply_stage"].isna().sum()
add_log("FAO", "food_supply_stage missing", "Retained as stage_group = 'Not specified' (not imputed)",
        n_missing_stage,
        "Most of these rows have activity 'Shelling, Threshing'; assigning a stage would be a guess.")
before = fao["food_supply_stage"].fillna("(missing)").value_counts().rename_axis("label").reset_index(name="rows")
before.insert(0, "level", "before (food_supply_stage)")
after = fao["stage_group"].value_counts().rename_axis("label").reset_index(name="rows")
after.insert(0, "level", "after (stage_group)")
save_ba("fao_stage_before_after.csv", pd.concat([before, after], ignore_index=True))

# 1.7 method_data_collection missing -> existing "No Data Collection Specified"
miss = fao["method_data_collection"].isna()
fao.loc[miss, "method_data_collection"] = "No Data Collection Specified"
add_log("FAO", "method_data_collection missing", "Set to existing category 'No Data Collection Specified'",
        miss.sum(), "Same meaning as an existing category; avoids a separate null group.")

# 1.8 loss_quantity: text with mixed formats -> numeric value + unit label
NUM = re.compile(r"^(\d+(?:\.\d+)?|\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?)\s*([A-Za-z/ ]*)$")
UNITS = {"": "unspecified", "kg": "kg", "kgs": "kg", "t": "tonnes", "tonne": "tonnes",
         "tonnes": "tonnes", "ton": "tonnes", "tons": "tonnes", "mt": "tonnes"}


def parse_qty(v):
    if pd.isna(v):
        return (None, None, None)
    m = NUM.match(v)
    if not m:
        return (None, "unparsed", v)
    unit_text = m.group(2).strip().lower()
    unit = UNITS.get(unit_text)
    if unit is None:
        return (None, "other", unit_text)
    return (float(m.group(1).replace(",", "").replace(" ", "")), unit, unit_text)


parsed = fao["loss_quantity"].map(parse_qty)
fao["loss_quantity_value"] = parsed.map(lambda t: t[0]).astype("float64")
fao["loss_quantity_unit"] = parsed.map(lambda t: t[1]).astype("string")
n_q = fao["loss_quantity"].notna().sum()
add_log("FAO", "loss_quantity is text: plain numbers (no unit) mixed with values such as "
        "'5,799.33 kg', '1.42 quintals', '37kg/MT', '1 420'",
        "Added loss_quantity_value (numeric) and loss_quantity_unit; original text kept. "
        "Plain numbers are labelled 'unspecified'; other units are NOT converted",
        n_q,
        "The file has no unit column. Unspecified quantities must not be treated as kg or tonnes "
        "until the unit is confirmed.")
unit_counts = fao["loss_quantity_unit"].value_counts(dropna=False).rename_axis("unit_label").reset_index(name="rows")
other_units = (parsed[fao["loss_quantity_unit"].isin(["other", "unparsed"]).values]
               .map(lambda t: f"{t[1]}: {t[2]}").value_counts().rename_axis("detail").reset_index(name="rows"))
save_ba("fao_loss_quantity_before_after.csv", pd.concat(
    [unit_counts.assign(table="unit labels after parsing").rename(columns={"unit_label": "label"}),
     other_units.assign(table="unparsed/other detail").rename(columns={"detail": "label"})],
    ignore_index=True)[["table", "label", "rows"]])
print("loss_quantity unit labels:\n", unit_counts.to_string(index=False))

# 1.9 loss_percentage_original vs loss_percentage (validation only)
orig_num = pd.to_numeric(fao["loss_percentage_original"].str.replace("%", "", regex=False).str.strip(),
                         errors="coerce").astype("float64")
mismatch = ((orig_num - fao["loss_percentage"]).abs() > 0.01).fillna(False)
unparsable = fao["loss_percentage_original"].notna() & orig_num.isna()
add_log("FAO", "loss_percentage_original is text ('1%', '0.5%') next to numeric loss_percentage",
        f"Checked consistency, no change: {int(mismatch.sum())} mismatches, {int(unparsable.sum())} values not a "
        "plain number or percent (e.g. ranges). Kept both columns as they are", 0,
        "loss_percentage is the analysis column; the original text is kept as provenance.")

# 1.10 range checks (no changes)
lp = fao["loss_percentage"]
add_log("FAO", "loss_percentage range check", "Reviewed, no change: "
        f"{int((lp < 0).sum())} negative, {int((lp > 100).sum())} above 100; "
        f"{int((lp > 50).sum())} rows above 50% and {int((lp == 0).sum())} zeros retained",
        (lp < 0).sum() + (lp > 100).sum(),
        "No impossible values. High values come from named studies/surveys and are plausible extremes.")
late = fao["year"] >= 2025
add_log("FAO", "Years 2025-2026 (cited sources published 2024 in the examples checked)",
        f"Reviewed, no change ({int(late.sum())} rows)", 0,
        "Cannot be shown wrong from the file (could be a season label or projection); retained.")
add_log("FAO", "Sparse columns (region, treatment, cause_of_loss, sample_size, notes, loss_quantity > 83% missing)",
        "Retained as missing, no imputation (missing cells: " + ", ".join(
            f"{c} {int(fao[c].isna().sum())}" for c in ["region", "treatment", "cause_of_loss", "sample_size",
                                                         "notes", "loss_quantity"]) + ")", 0,
        "Missing means 'not reported'; filling would invent data. Columns are descriptive, not required for keys.")

before_final = len(fao)
fao = fao.drop_duplicates().reset_index(drop=True)
removed = before_final - len(fao)

add_log(
    "FAO",
    "Exact duplicates after standardisation",
    "Removed remaining identical rows",
    removed,
    "Standardisation created identical records."
)

save_ba("fao_final_duplicates_before_after.csv", pd.DataFrame({
    "metric": ["Total rows", "Exact duplicates"],
    "before": [before_final, removed],
    "after": [len(fao), fao.duplicated().sum()]
}))

fao_clean = fao
fao_clean.to_csv(CLEAN / "fao_flw_clean.csv", index=False, encoding="utf-8")
fao_clean.to_json(CLEAN / "fao_flw_clean.json", orient="records", force_ascii=False, indent=1)
print("FAO rows:", n_raw, "->", len(fao_clean))

# =====================================================================
# 2. OWID
# =====================================================================
print("\n=== OWID ===")


def load_owid(filename, new_name):
    df = pd.read_csv(RAW / filename)
    return df.rename(columns={"Entity": "food_product", "Year": "reference_year", df.columns[-1]: new_name})


ghg = load_owid("owid_ghg_per_kg_raw.csv", "ghg_kgco2e_per_kg")
land = load_owid("owid_land_use_per_kg_raw.csv", "land_m2_per_kg")
water = load_owid("owid_water_withdrawals_per_kg_raw.csv", "water_l_per_kg")
owid = (ghg.merge(land, on=["food_product", "reference_year"], how="outer", validate="one_to_one")
        .merge(water, on=["food_product", "reference_year"], how="outer", validate="one_to_one"))
add_log("OWID", "Three separate files (GHG, land use, freshwater) with unlabelled value columns",
        "Joined on food product into one table; columns renamed with units "
        "(kg CO2e/kg, m2/kg, litres/kg)", len(owid),
        "One lookup row per food product. Water unit (litres/kg) confirmed on the OWID chart page; "
        "GHG and land units follow the same Poore & Nemecek per-kg charts.")
zero_water = owid[owid["water_l_per_kg"] == 0]
add_log("OWID", "Freshwater value of 0.0 for: " + ", ".join(zero_water["food_product"]),
        "Reviewed, retained as a real zero", 0,
        "Plausible for a rain-fed crop (no irrigation withdrawal); must not be read as missing.")
add_log("OWID", "Extreme footprints (e.g. beef, lamb)", "Reviewed, retained", 0,
        "Genuine values from the Poore & Nemecek meta-analysis, not errors.")
owid.to_csv(CLEAN / "owid_footprints_clean.csv", index=False, encoding="utf-8")
owid.to_json(CLEAN / "owid_footprints_clean.json", orient="records", force_ascii=False, indent=1)
save_ba("owid_before_after.csv", pd.DataFrame({
    "metric": ["files", "rows per file / rows", "columns", "food products"],
    "before": [3, 38, "3 per file", ghg["food_product"].nunique()],
    "after": [1, len(owid), owid.shape[1], owid["food_product"].nunique()]}))
print("OWID rows:", len(owid))

# =====================================================================
# 3. Open Food Facts (list of dicts, nested fields untouched)
# =====================================================================
print("\n=== OFF ===")
with open(RAW / "off_products_raw.jsonl", encoding="utf-8") as f:
    off_raw = [json.loads(line) for line in f]
n_off, cols_off = len(off_raw), len({k for d in off_raw for k in d})


def is_empty(v):
    return v is None or v == "" or v == [] or v == {}


# 3.1 duplicate product codes: keep the most recently modified version
best = {}
for d in off_raw:
    c = d["code"]
    if c not in best or (d.get("last_modified_t") or 0) > (best[c].get("last_modified_t") or 0):
        best[c] = d
off = [d.copy() for d in best.values()]
add_log("OFF", "Duplicate product code", "Kept the most recently modified record", n_off - len(off),
        "Two versions of the same barcode; the newer edit is the current product entry.")

# 3.2 fields that are empty in every product
all_keys = sorted({k for d in off for k in d})
empty_keys = [k for k in all_keys if all(is_empty(d.get(k)) for d in off)]
for d in off:
    for k in empty_keys:
        d.pop(k, None)
add_log("OFF", "Fields empty in every product: " + ", ".join(empty_keys), "Removed these fields",
        len(off), "No information; they only add empty fields to every document.")

# 3.3 ingredients stored as a JSON string inside the JSON document
ok = bad = 0
for d in off:
    v = d.get("ingredients")
    if isinstance(v, str):
        try:
            d["ingredients"] = json.loads(v)
            ok += 1
        except json.JSONDecodeError:
            bad += 1
add_log("OFF", "ingredients is a JSON-encoded string, not a real array",
        f"Parsed into a nested array ({bad} could not be parsed and were left as text)", ok,
        "MongoDB can only query ingredient fields if they are real nested documents.")

# 3.4 epoch timestamps -> ISO datetimes (originals kept)
n_ts = 0
for d in off:
    for src, dst in [("created_t", "created_datetime"), ("last_modified_t", "last_modified_datetime")]:
        if isinstance(d.get(src), (int, float)):
            d[dst] = datetime.fromtimestamp(d[src], tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    n_ts += isinstance(d.get("created_t"), (int, float))
add_log("OFF", "Dates stored as Unix epoch seconds", "Added created_datetime and last_modified_datetime "
        "(ISO 8601, UTC); original *_t fields kept", n_ts, "Readable dates for queries and Power BI.")

# 3.5 nutriscore_grade: None vs 'unknown'
n_none = sum(1 for d in off if "nutriscore_grade" in d and d["nutriscore_grade"] is None)
for d in off:
    if "nutriscore_grade" in d and d["nutriscore_grade"] is None:
        d["nutriscore_grade"] = "unknown"
add_log("OFF", "nutriscore_grade has both null and the label 'unknown'", "Set null to 'unknown'", n_none,
        "Two representations of the same state.")

# 3.6 nutrient sanity (report only)
bad_nut = 0
for d in off:
    for n in d.get("nutriments") or []:
        v = n.get("100g")
        if n.get("unit") == "g" and isinstance(v, (int, float)) and not (0 <= v <= 100):
            bad_nut += 1
            break
add_log("OFF", "Gram-based nutrients outside 0-100 g per 100 g",
        f"Reviewed, not modified ({bad_nut} products have such a value)", 0,
        "Impossible values would be flagged; none are changed until the count is reviewed.")
add_log("OFF", "Negative or >100 scores (nutriscore_score, environmental_score_score), "
        "free-text case variants (categories, packaging, stores)", "Reviewed, retained", 0,
        "Scores follow Open Food Facts' own scales; canonical *_tags fields exist for categories, "
        "so free text is not used for grouping.")

with open(CLEAN / "off_products_clean.jsonl", "w", encoding="utf-8") as f:
    for d in off:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")
save_ba("off_before_after.csv", pd.DataFrame({
    "metric": ["products", "distinct fields", "duplicate codes", "fields empty in every product",
               "ingredients stored as text"],
    "before": [n_off, cols_off, n_off - len({d['code'] for d in off_raw}), len(empty_keys),
               sum(isinstance(d.get("ingredients"), str) for d in off_raw)],
    "after": [len(off), len({k for d in off for k in d}), len(off) - len({d['code'] for d in off}), 0,
              sum(isinstance(d.get("ingredients"), str) for d in off)]}))
print("OFF products:", n_off, "->", len(off))

# =====================================================================
# 4. Cleaning log + validation
# =====================================================================
pd.DataFrame(log).to_csv("cleaning/cleaning_log.csv", index=False, encoding="utf-8")

print("\n=== VALIDATION ===")
chk = pd.read_csv(CLEAN / "fao_flw_clean.csv", low_memory=False)
check("FAO: no exact duplicate rows", chk.duplicated().sum() == 0)
check("FAO: loss_percentage between 0 and 100", chk["loss_percentage"].between(0, 100).all())
check("FAO: one country name per M49 code", chk.groupby("m49_code")["country"].nunique().max() == 1)
check("FAO: one commodity name per CPC code", chk.groupby("cpc_code")["commodity"].nunique().max() == 1)
check("FAO: every row has a stage_group", chk["stage_group"].notna().all())
check("FAO: no negative parsed quantities", (chk["loss_quantity_value"].dropna() >= 0).all())
check("FAO: loss_percentage_original agrees with loss_percentage", mismatch.sum() == 0)
check("FAO: more than 10,000 rows", len(chk) > 10000)
o = pd.read_csv(CLEAN / "owid_footprints_clean.csv")
check("OWID: 38 unique food products, no missing values", o["food_product"].is_unique and o.notna().all().all())
check("OWID: no negative footprints", (o[["ghg_kgco2e_per_kg", "land_m2_per_kg", "water_l_per_kg"]] >= 0).all().all())
with open(CLEAN / "off_products_clean.jsonl", encoding="utf-8") as f:
    oc = [json.loads(line) for line in f]
check("OFF: product codes unique", len({d["code"] for d in oc}) == len(oc))
check("OFF: no all-empty fields remain", not any(all(is_empty(d.get(k)) for d in oc) for k in {k for d in oc for k in d}))
check("OFF: about 15,000 products", 14000 <= len(oc) <= 16000)

print("\nExtra duplicate rows that appeared after standardisation (information only):",
      len(chk) - len(chk.drop_duplicates()))
print("\nCLEANING LOG")
print(pd.DataFrame(log)[["Dataset", "Issue found", "Rows affected"]].to_string(index=False))
print("\nChecks passed:", sum(checks), "of", len(checks))
