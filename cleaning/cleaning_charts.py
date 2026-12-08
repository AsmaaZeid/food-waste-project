from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

raw = pd.read_csv(
    "data/raw/fao_flw_raw.csv",
    low_memory=False,
    dtype={"cpc_code": str}
)

clean = pd.read_csv(
    "data/clean/fao_flw_clean.csv",
    low_memory=False,
    dtype={"cpc_code": str}
)

nutrients = pd.read_csv(
    "cleaning/before_after/off_nutrients_before_after.csv"
)

output = Path("cleaning/charts")
output.mkdir(parents=True, exist_ok=True)

def chart(title, before, after, ylabel, filename):
    fig, ax = plt.subplots(figsize=(7, 5))
    bars = ax.bar(
        ["Before Cleaning", "After Cleaning"],
        [before, after],
        color=["#D9534F", "#2E8B57"],
        width=0.5
    )
    ax.bar_label(bars, padding=5, fontsize=12)
    ax.set_title(title, fontsize=14, fontweight="bold")
    ax.set_ylabel(ylabel)
    ax.set_ylim(0, max(before, after, 1) * 1.2)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(output / filename, dpi=300)
    plt.close(fig)
    print(f"Created: {filename}")

chart(
    "FAO Duplicate Rows",
    int(raw.duplicated().sum()),
    int(clean.duplicated().sum()),
    "Duplicate rows",
    "fao_duplicates.png"
)

chart(
    "FAO Country Name Standardization",
    raw["country"].nunique(),
    clean["country"].nunique(),
    "Unique country labels",
    "fao_country_names.png"
)

chart(
    "Open Food Facts Invalid Nutrients",
    int(nutrients["invalid_entries_before"].sum()),
    int(nutrients["invalid_entries_after"].sum()),
    "Invalid mass nutrient entries",
    "off_invalid_nutrients.png"
)

print("All three charts generated successfully.")