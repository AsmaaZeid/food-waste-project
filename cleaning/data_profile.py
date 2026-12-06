import json
import re
from pathlib import Path
import pandas as pd

RAW = Path("data/raw")
OUT = Path("cleaning/data_profile")
OUT.mkdir(parents=True, exist_ok=True)

def load_off(path):
    with open(path, encoding="utf-8") as f:
        return pd.DataFrame([json.loads(line) for line in f])

datasets = {
    "fao": pd.read_csv(RAW / "fao_flw_raw.csv", low_memory=False),
    "owid_ghg": pd.read_csv(RAW / "owid_ghg_per_kg_raw.csv"),
    "owid_land": pd.read_csv(RAW / "owid_land_use_per_kg_raw.csv"),
    "owid_water": pd.read_csv(RAW / "owid_water_withdrawals_per_kg_raw.csv"),
    "off": load_off(RAW / "off_products_raw.jsonl"),
}

def is_empty(v):
    if isinstance(v, str):
        return v.strip() == ""
    if isinstance(v, (list, dict)):
        return len(v) == 0
    return pd.isna(v)

def norm(s):
    return re.sub(r"\s+", " ", str(s)).strip().lower()

lines = []
def log(text=""):
    print(text)
    lines.append(text)

for name, df in datasets.items():
    log("=" * 70)
    log(f"DATASET: {name}")
    log(f"Rows: {len(df)}  Columns: {df.shape[1]}")
    log(f"Full-row duplicates: {int(df.astype(str).duplicated().sum())}")
    if name == "off" and "code" in df.columns:
        log(f"Duplicate product codes: {int(df['code'].astype(str).duplicated().sum())}")

    rows = []
    for c in df.columns:
        s = df[c]
        missing = int(s.map(is_empty).sum())
        first = s.dropna().iloc[0] if s.notna().any() else None
        info = {
            "column": c,
            "dtype": str(s.dtype),
            "value_type": type(first).__name__,
            "missing": missing,
            "missing_pct": round(100 * missing / len(df), 2),
        }
        try:
            info["n_unique"] = int(s.astype(str).nunique())
        except Exception:
            info["n_unique"] = None
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            info.update({
                "min": s.min(), "max": s.max(), "mean": round(s.mean(), 4),
                "median": s.median(), "std": round(s.std(), 4),
                "negatives": int((s < 0).sum()), "over_100": int((s > 100).sum()),
            })
        rows.append(info)
    cols = pd.DataFrame(rows)
    cols.to_csv(OUT / f"{name}_columns.csv", index=False)

    log("\nColumns with missing values (top 25 by missing %):")
    log(cols[cols.missing > 0].sort_values("missing_pct", ascending=False)
        [["column", "dtype", "missing", "missing_pct"]].head(25).to_string(index=False))

    num = cols[cols["min"].notna()] if "min" in cols else pd.DataFrame()
    if len(num):
        log("\nNumeric columns (range and invalid-value checks):")
        log(num[["column", "min", "max", "mean", "median", "negatives", "over_100"]]
            .head(40).to_string(index=False))

    log("\nCategorical columns with inconsistent spelling/whitespace/case:")
    found = False
    for c in df.columns:
        s = df[c].dropna()
        if len(s) == 0 or not isinstance(s.iloc[0], str):
            continue
        if s.nunique() > 5000:
            continue
        groups = s.astype(str).groupby(s.astype(str).map(norm)).agg(lambda x: sorted(set(x)))
        bad = groups[groups.map(len) > 1]
        if len(bad):
            found = True
            log(f"  {c}: {len(bad)} values with variants, e.g. {bad.head(3).tolist()}")
    if not found:
        log("  none found by whitespace/case check")

    if name != "off":
        log("\nValue counts for columns with 40 or fewer distinct values:")
        for c in df.columns:
            if df[c].nunique() <= 40:
                log(f"--- {c}")
                log(df[c].value_counts(dropna=False).to_string())

(OUT / "report.txt").write_text("\n".join(lines), encoding="utf-8")
print("\nSaved to cleaning/data_profile/")