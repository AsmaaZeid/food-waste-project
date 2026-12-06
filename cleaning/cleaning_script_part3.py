"""
Member B - cleaning script, part 3: flags that keep quantity totals honest.
Run after part 1 and part 2, from the project root:
    python cleaning/cleaning_script.py
    python cleaning/cleaning_script_part2.py
    python cleaning/cleaning_script_part3.py
Adds is_aggregate, quantity_class, overlap_flag, in_total_scope to fao_flw_clean.csv/.json.
No rows are removed.
"""
import re
from pathlib import Path

import pandas as pd

CLEAN = Path("data/clean")
log, checks = [], []


def add_log(dataset, issue, action, rows, why):
    log.append({"Dataset": dataset, "Issue found": "[Part 3] " + issue, "Action taken": action,
                "Rows affected": int(rows), "Justification": why})


def check(name, ok):
    checks.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name)


# UN M49 codes that are regions or groups of countries, not countries
M49_AGGREGATES = {
    1, 2, 5, 9, 11, 13, 14, 15, 17, 18, 19, 21, 29, 30, 34, 35, 39, 53, 54, 57, 61,
    142, 143, 145, 150, 151, 154, 155, 199, 202, 419, 432, 722,
}
CONFIRMED = {"stated kg", "stated tonnes", "converted from quintals",
             "converted from thousand tonnes", "converted from million tonnes"}
ASSUMED = "assumed tonnes (FAO questionnaire, unit not stated)"

fao = pd.read_csv(CLEAN / "fao_flw_clean.csv", low_memory=False, dtype={"cpc_code": str})
fao = fao.drop(columns=["is_aggregate", "quantity_class", "overlap_flag", "in_total_scope"], errors="ignore")
n_rows = len(fao)

# 1. regions / World mixed in with countries
fao["is_aggregate"] = fao["m49_code"].isin(M49_AGGREGATES).astype(int)
ents = (fao.groupby(["m49_code", "country"])
        .agg(rows=("country", "size"), rows_with_quantity=("loss_quantity_kg", "count"),
             flagged=("is_aggregate", "max")).reset_index())
print("=== Entities flagged as aggregates ===")
print(ents[ents["flagged"] == 1].to_string(index=False) if ents["flagged"].any() else "none")
pattern = re.compile(r"world|africa|asia|europe|america|oceania|caribbean|union|income|developed|developing|countries|region", re.I)
review = ents[(ents["flagged"] == 0) & ents["country"].str.contains(pattern)]
print("\n=== Names to eyeball (NOT flagged; countries such as South Africa are expected here) ===")
print(review[["m49_code", "country", "rows", "rows_with_quantity"]].to_string(index=False))
add_log("FAO", "World / regional aggregates (M49 region codes) sit beside countries",
        "Added is_aggregate (1 = aggregate). Rows kept; excluded from counts, averages and quantity totals "
        "in the Power BI measures", fao["is_aggregate"].sum(),
        "An aggregate such as 'World' overlaps with the countries it contains, so adding both double counts.")

# 2. confirmed vs assumed units
basis = fao["loss_quantity_basis"]
fao["quantity_class"] = basis.map(lambda b: "confirmed unit" if b in CONFIRMED
                                  else ("assumed unit" if b == ASSUMED else None))
add_log("FAO", "Quantities whose unit is stated or converted exactly vs a unit that is only assumed",
        "Added quantity_class: 'confirmed unit' or 'assumed unit' (empty when there is no usable quantity)",
        fao["quantity_class"].notna().sum(),
        "Keeps quantities with a stated unit apart from questionnaire numbers assumed to be tonnes.")

# 3. several quantity records for the same country, commodity and year
has_q = fao["loss_quantity_kg"].notna() & (fao["is_aggregate"] == 0)
size = fao[has_q].groupby(["m49_code", "cpc_code", "year"])["loss_quantity_kg"].transform("size")
fao["overlap_flag"] = 0
fao.loc[has_q, "overlap_flag"] = (size > 1).astype(int)
fao["in_total_scope"] = (has_q & (fao["overlap_flag"] == 0)).astype(int)
add_log("FAO", "Several quantity records for one country-commodity-year (study samples, separate stages, "
        "whole-chain plus stage rows)", "Added overlap_flag. Rows kept for loss percentages; excluded from "
        "quantity and impact totals through in_total_scope", fao["overlap_flag"].sum(),
        "Samples and stage rows are not additive national totals; summing them could count the same "
        "food twice or present a sample as a total.")
add_log("FAO", "Largest converted quantities (e.g. China potatoes '16 Million Ton' at 20%, World mixed grain "
        "'60 million metric tons', Saudi Arabia 2019 modelled values)",
        "Reviewed, kept", 0,
        "Quantity divided by loss percentage gives an implied production of national scale in the cases "
        "checked; not verified against production statistics. Several are Expert Opinion or Modelled "
        "Estimates, which stay filterable by method_data_collection.")

fao.to_csv(CLEAN / "fao_flw_clean.csv", index=False, encoding="utf-8")
fao.to_json(CLEAN / "fao_flw_clean.json", orient="records", force_ascii=False, indent=1)

logf = Path("cleaning/cleaning_log.csv")
old = pd.read_csv(logf)
old = old[~old["Issue found"].str.startswith("[Part 3]")]
pd.concat([old, pd.DataFrame(log)], ignore_index=True).to_csv(logf, index=False, encoding="utf-8")

print("\n=== Summary ===")
print("rows:", n_rows, "| aggregate rows:", int(fao["is_aggregate"].sum()),
      "| rows with quantity:", int(fao["loss_quantity_kg"].notna().sum()),
      "| overlap rows:", int(fao["overlap_flag"].sum()), "| in total scope:", int(fao["in_total_scope"].sum()))
print(fao[fao["in_total_scope"] == 1]["quantity_class"].value_counts().to_string())

print("\n=== VALIDATION ===")
f2 = pd.read_csv(CLEAN / "fao_flw_clean.csv", low_memory=False, dtype={"cpc_code": str})
check("FAO: row count unchanged", len(f2) == n_rows)
check("Flags are 0/1 integers", all(set(f2[c].unique()) <= {0, 1} for c in ["is_aggregate", "overlap_flag", "in_total_scope"]))
s = f2[f2["in_total_scope"] == 1]
check("In-scope rows have a quantity, are not aggregates and have a class",
      s["loss_quantity_kg"].notna().all() and (s["is_aggregate"] == 0).all() and s["quantity_class"].notna().all())
check("In-scope rows: one quantity record per country-commodity-year", not s.duplicated(["m49_code", "cpc_code", "year"]).any())
check("Overlap flag only on rows with a quantity", f2.loc[f2["overlap_flag"] == 1, "loss_quantity_kg"].notna().all())
print("\nChecks passed:", sum(checks), "of", len(checks))
