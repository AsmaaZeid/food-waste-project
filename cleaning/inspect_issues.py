import json
from pathlib import Path
import pandas as pd

pd.set_option("display.width", 220)
pd.set_option("display.max_colwidth", 70)
pd.set_option("display.max_rows", 200)

RAW = Path("data/raw")
out = []

def show(title, obj):
    out.append(f"\n--- {title}")
    out.append(obj.to_string() if hasattr(obj, "to_string") else str(obj))

# ---------------- FAO ----------------
out.append("===== FAO =====")
fao = pd.read_csv(RAW / "fao_flw_raw.csv", low_memory=False)

dup = fao.duplicated(keep="first")
show("exact duplicate rows (extra copies)", int(dup.sum()))
cols = ["country", "commodity", "year", "food_supply_stage", "loss_percentage", "reference"]
show("sample of duplicated rows", fao[fao.duplicated(keep=False)].sort_values(["m49_code", "cpc_code", "year"])[cols].head(6))

key = ["m49_code", "cpc_code", "year", "food_supply_stage", "activity",
       "method_data_collection", "reference", "region", "treatment", "cause_of_loss"]
g = fao.drop_duplicates().groupby(key, dropna=False)["loss_percentage"].nunique()
show("groups with same key but different loss_percentage", int((g > 1).sum()))

g = fao.groupby("m49_code")["country"].agg(lambda s: sorted(s.unique()))
show("m49_code with more than one country name", g[g.map(len) > 1])
g = fao.groupby("country")["m49_code"].nunique()
show("country names with more than one m49_code", g[g > 1])

g = fao.groupby("cpc_code")["commodity"].agg(lambda s: sorted(s.unique()))
show("cpc_code with more than one commodity name", g[g.map(len) > 1])
g = fao.groupby("commodity")["cpc_code"].nunique()
show("commodity names with more than one cpc_code", g[g > 1])
show("commodity row counts (top 40)", fao["commodity"].value_counts().head(40))

show("food_supply_stage (all labels)", fao["food_supply_stage"].value_counts(dropna=False))
show("activity (top 40)", fao["activity"].value_counts().head(40))
show("activity where stage is missing (top 15)", fao.loc[fao["food_supply_stage"].isna(), "activity"].value_counts(dropna=False).head(15))

orig = fao["loss_percentage_original"]
num = pd.to_numeric(orig, errors="coerce")
nonnum = num.isna()
show("loss_percentage_original non-numeric count", int(nonnum.sum()))
show("sample non-numeric loss_percentage_original", fao.loc[nonnum, ["loss_percentage_original", "loss_percentage"]].head(15))
diff = (num - fao["loss_percentage"]).abs() > 0.001
show("rows where numeric original != loss_percentage", int(diff.sum()))
show("sample of those rows", fao.loc[diff, ["loss_percentage_original", "loss_percentage"]].head(15))

lq = fao["loss_quantity"].dropna()
lqn = pd.to_numeric(lq, errors="coerce")
show("loss_quantity non-null count", len(lq))
show("loss_quantity non-numeric count", int(lqn.isna().sum()))
show("loss_quantity random sample of raw values", lq.sample(25, random_state=1))
show("loss_quantity numeric describe", lqn.describe())
show("loss_quantity negatives", int((lqn < 0).sum()))

lp = fao["loss_percentage"]
show("loss_percentage == 0", int((lp == 0).sum()))
show("loss_percentage > 50", int((lp > 50).sum()))
show("top 12 loss_percentage rows", fao.nlargest(12, "loss_percentage")[["country", "commodity", "year", "food_supply_stage", "method_data_collection", "loss_percentage"]])
show("rows with year >= 2024 (first 12)", fao[fao["year"] >= 2024][["country", "commodity", "year", "method_data_collection", "reference", "loss_percentage"]].head(12))

ws = {}
for c in fao.select_dtypes(include="object").columns:
    s = fao[c].astype("string")
    squeezed = s.str.replace(r"\s+", " ", regex=True).str.strip()
    ws[c] = int((s.notna() & (s != squeezed)).fillna(False).sum())
show("cells with extra/trailing whitespace per text column", pd.Series(ws))

# ---------------- OWID ----------------
out.append("\n===== OWID =====")
files = {"ghg": "owid_ghg_per_kg_raw.csv", "land": "owid_land_use_per_kg_raw.csv", "water": "owid_water_withdrawals_per_kg_raw.csv"}
owid = {k: pd.read_csv(RAW / v) for k, v in files.items()}
for k, df in owid.items():
    val = df.columns[-1]
    show(f"{k} columns", list(df.columns))
    show(f"{k} 3 smallest", df.nsmallest(3, val))
    show(f"{k} 3 largest", df.nlargest(3, val))
sets = {k: set(df["Entity"]) for k, df in owid.items()}
show("entities not present in all three files", sorted(set.union(*sets.values()) - set.intersection(*sets.values())))

# ---------------- OFF ----------------
out.append("\n===== OFF =====")
with open(RAW / "off_products_raw.jsonl", encoding="utf-8") as f:
    off = pd.DataFrame([json.loads(line) for line in f])

d = off[off["code"].duplicated(keep=False)]
show("rows sharing a duplicate code", d[[c for c in ["code", "created_t", "last_modified_t"] if c in off.columns]])
if len(d) == 2:
    a, b = d.iloc[0], d.iloc[1]
    show("columns that differ between the two duplicate rows", [c for c in off.columns if str(a[c]) != str(b[c])])

for c in ["code", "product_name", "brands", "categories_tags", "countries_tags", "nutriments",
          "ingredients", "quantity", "product_quantity", "nutriscore_grade"]:
    if c in off.columns:
        v = off[c].dropna()
        if len(v):
            out.append(f"\n[{c}] python type: {type(v.iloc[0]).__name__}")
            out.append(repr(v.iloc[0])[:400])

if "nutriscore_grade" in off.columns:
    show("nutriscore_grade counts", off["nutriscore_grade"].value_counts(dropna=False))
if "countries_tags" in off.columns:
    show("products tagged en:lebanon", int(off["countries_tags"].map(lambda v: isinstance(v, list) and "en:lebanon" in v).sum()))

all_empty = [c for c in off.columns if off[c].map(lambda v: v is None or (isinstance(v, (list, dict, str)) and len(v) == 0) or (isinstance(v, float) and pd.isna(v))).all()]
show("columns that are 100% empty", all_empty)

Path("cleaning/inspect_output.txt").write_text("\n".join(out), encoding="utf-8")
print("Saved cleaning/inspect_output.txt")