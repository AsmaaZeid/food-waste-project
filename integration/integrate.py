"""
integrate.py  -  Phase 4: link PostgreSQL and MongoDB through the shared key `owid_food_product`.

What it does
  1. PostgreSQL (Eiad's food_loss schema): for each OWID food product, how much of it is lost
     (average loss %, number of records and countries) and its farm-level footprint per kg.
  2. MongoDB (Kevin's food_waste database): for each OWID food product, what the packaged
     products on shelves look like (number of products, CO2 on the label, Nutri-Score).
  3. Joins the two results on owid_food_product and adds two metrics:
       - co2_wasted_per_kg_produced = avg loss % x farm CO2 per kg (both inputs from PostgreSQL)
         ("for every kg produced, how many kg of CO2 are thrown away with the lost food");
         water_wasted_l_per_kg_produced and land_wasted_m2_per_kg_produced the same way
         for freshwater (litres) and land use (m2), so all three costs in the guiding question are covered
       - farm_vs_label_co2_ratio = farm CO2 per kg (PostgreSQL/OWID) / label CO2 per kg (MongoDB/OFF)
         ("two lenses on the same food"; this one needs BOTH stores)
  4. Saves integration/combined_by_food_product.csv and integration/integration_chart.png,
     and prints which food products matched in both stores.

Run from the repository root (the folder that contains data/, sql/, mongodb/):
    $env:PGPASSWORD = "your postgres password"      # PowerShell, once per window
    py integration/integrate.py

Options: --pg-host --pg-port --pg-db --pg-user  (defaults: localhost 5432 food_loss postgres)
         --mongo-uri --mongo-db                 (defaults: mongodb://localhost:27017 food_waste)
Re-run it after Mohammed's mapping fixes are reloaded: new matches appear with no code change.
"""
import argparse
import os

import matplotlib
matplotlib.use("Agg")  # save the chart to a file, no window needed
import matplotlib.pyplot as plt
import pandas as pd
import psycopg2
from pymongo import MongoClient

OUT_DIR = "integration"

# ---------------------------------------------------------------------------------------------
# 1. PostgreSQL side: food loss per OWID food product
#    food_product.name is the shared key (it holds the same values as owid_food_product).
#    Regional aggregates (World, Africa...) are excluded, as in Eiad's queries.
# ---------------------------------------------------------------------------------------------
PG_QUERY = """
SELECT fp.name                               AS owid_food_product,
       COUNT(*)                              AS fao_loss_records,
       COUNT(DISTINCT lr.m49_code)           AS fao_countries,
       ROUND(AVG(lr.loss_percentage), 2)     AS fao_avg_loss_pct,
       fp.ghg_kgco2e_per_kg                  AS farm_co2_per_kg,
       fp.water_l_per_kg                     AS farm_water_l_per_kg,
       fp.land_m2_per_kg                     AS farm_land_m2_per_kg
FROM food_loss.loss_record   lr
JOIN food_loss.commodity     c  ON c.cpc_code         = lr.cpc_code
JOIN food_loss.food_product  fp ON fp.food_product_id = c.food_product_id
JOIN food_loss.country       co ON co.m49_code        = lr.m49_code
WHERE co.is_aggregate = false
GROUP BY fp.name, fp.ghg_kgco2e_per_kg, fp.water_l_per_kg, fp.land_m2_per_kg;
"""

# ---------------------------------------------------------------------------------------------
# 2. MongoDB side: packaged products per OWID food product
#    products.category_key -> category_map (lookup collection) -> owid_food_product.
# ---------------------------------------------------------------------------------------------
MONGO_PIPELINE = [
    # one summary row per product category
    {"$group": {
        "_id": "$category_key",
        "off_products": {"$sum": 1},
        "off_label_co2_per_kg": {"$avg": "$environmental_score_data.agribalyse.co2_total"},
        "known_nutriscore": {"$sum": {"$cond": [{"$in": ["$nutriscore_grade", ["a", "b", "c", "d", "e"]]}, 1, 0]}},
        "nutriscore_d_or_e": {"$sum": {"$cond": [{"$in": ["$nutriscore_grade", ["d", "e"]]}, 1, 0]}},
    }},
    # attach the shared key from the category_map collection (a reference, not embedded)
    {"$lookup": {"from": "category_map", "localField": "_id", "foreignField": "_id", "as": "m"}},
    {"$unwind": "$m"},
    {"$project": {"_id": 0, "off_category": "$_id", "owid_food_product": "$m.owid_food_product",
                  "off_products": 1, "off_label_co2_per_kg": 1, "known_nutriscore": 1, "nutriscore_d_or_e": 1}},
]


def read_postgres(a):
    conn = psycopg2.connect(host=a.pg_host, port=a.pg_port, dbname=a.pg_db, user=a.pg_user,
                            password=os.environ.get("PGPASSWORD"))
    try:
        with conn.cursor() as cur:
            cur.execute(PG_QUERY)
            cols = [d[0] for d in cur.description]
            df = pd.DataFrame(cur.fetchall(), columns=cols)
    finally:
        conn.close()
    num = [c for c in cols if c != "owid_food_product"]
    df[num] = df[num].astype(float)
    return df


def read_mongo(a):
    db = MongoClient(a.mongo_uri)[a.mongo_db]
    df = pd.DataFrame(list(db.products.aggregate(MONGO_PIPELINE)))
    df["pct_nutriscore_d_or_e"] = (100 * df.nutriscore_d_or_e / df.known_nutriscore).round(1)
    df["off_label_co2_per_kg"] = df["off_label_co2_per_kg"].astype(float).round(2)
    return df.drop(columns=["known_nutriscore", "nutriscore_d_or_e"])


def combine(pg, mongo):
    # outer join: keeps food products found in only one store, so missing links stay visible
    both = mongo.merge(pg, on="owid_food_product", how="outer", indicator="found_in")
    both["found_in"] = both["found_in"].astype(str).map({"both": "both stores", "left_only": "MongoDB only",
                                             "right_only": "PostgreSQL only"})
    # metric 1 (PostgreSQL inputs only): kg CO2 wasted for every kg of this food produced
    both["co2_wasted_per_kg_produced"] = (both.fao_avg_loss_pct / 100 * both.farm_co2_per_kg).round(3)
    # same idea for the other two costs named in the guiding question
    both["water_wasted_l_per_kg_produced"] = (both.fao_avg_loss_pct / 100 * both.farm_water_l_per_kg).round(1)
    both["land_wasted_m2_per_kg_produced"] = (both.fao_avg_loss_pct / 100 * both.farm_land_m2_per_kg).round(3)
    # metric 2 (needs both stores): farm-level footprint vs footprint printed on shelf products
    both["farm_vs_label_co2_ratio"] = (both.farm_co2_per_kg / both.off_label_co2_per_kg).round(1)
    for c in ("off_products", "fao_loss_records", "fao_countries"):
        both[c] = both[c].astype("Int64")  # whole numbers, blank where the store has no data
    return both


def save_chart(rows, path):
    rows = rows.sort_values("co2_wasted_per_kg_produced", ascending=True).copy()
    # show how many FAO loss records each bar rests on, so small samples are visible
    rows["label"] = [f"{n} (n={r})" for n, r in zip(rows.owid_food_product, rows.fao_loss_records)]
    fig, axes = plt.subplots(2, 2, figsize=(11, 6.8))
    (ax1, ax2), (ax3, ax4) = axes
    blue, orange = "#2f6f9f", "#e0a030"
    ax1.barh(rows.label, rows.co2_wasted_per_kg_produced, color=blue)
    ax1.set_title("CO\u2082 wasted per kg produced\n(avg loss % \u00d7 farm CO\u2082 per kg)", fontsize=10)
    ax1.set_xlabel("kg CO\u2082e lost per kg produced")
    ax2.barh(rows.label, rows.water_wasted_l_per_kg_produced, color=blue)
    ax2.set_title("Freshwater wasted per kg produced\n(avg loss % \u00d7 farm water per kg)", fontsize=10)
    ax2.set_xlabel("litres lost per kg produced")
    ax3.barh(rows.label, rows.land_wasted_m2_per_kg_produced, color=blue)
    ax3.set_title("Land wasted per kg produced\n(avg loss % \u00d7 farm land per kg)", fontsize=10)
    ax3.set_xlabel("m\u00b2 lost per kg produced")
    y = range(len(rows))
    ax4.barh([i + 0.2 for i in y], rows.farm_co2_per_kg, height=0.4, label="Farm studies (OWID)", color=blue)
    ax4.barh([i - 0.2 for i in y], rows.off_label_co2_per_kg, height=0.4, label="Product labels (Open Food Facts)",
             color=orange)
    ax4.set_yticks(list(y), rows.label)
    ax4.set_title("Two lenses on the same food\n(kg CO\u2082e per kg)", fontsize=10)
    ax4.legend(fontsize=8, loc="lower right")
    for ax in (ax1, ax2, ax3, ax4):
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pg-host", default="localhost")
    ap.add_argument("--pg-port", default="5432")
    ap.add_argument("--pg-db", default="food_loss")
    ap.add_argument("--pg-user", default="postgres")
    ap.add_argument("--mongo-uri", default="mongodb://localhost:27017")
    ap.add_argument("--mongo-db", default="food_waste")
    a = ap.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)

    pg, mongo = read_postgres(a), read_mongo(a)
    both = combine(pg, mongo)

    # report what linked: only the MongoDB side is shown in full; PostgreSQL has 38 food products
    linked = both[both.found_in == "both stores"].sort_values("co2_wasted_per_kg_produced", ascending=False)
    unlinked = both[both.found_in == "MongoDB only"]
    print(f"PostgreSQL food products with loss data: {len(pg)}")
    print(f"MongoDB product categories: {len(mongo)}  ->  linked to PostgreSQL: {len(linked)}")
    if len(unlinked):
        print("Not linked yet (no shared key value in PostgreSQL):",
              ", ".join(f"{r.off_category} ({r.owid_food_product if isinstance(r.owid_food_product, str) else 'no OWID match'})"
                        for r in unlinked.itertuples()))
    cols = ["owid_food_product", "off_category", "off_products", "fao_loss_records", "fao_countries",
            "fao_avg_loss_pct", "farm_co2_per_kg", "off_label_co2_per_kg", "farm_vs_label_co2_ratio",
            "co2_wasted_per_kg_produced", "water_wasted_l_per_kg_produced", "land_wasted_m2_per_kg_produced"]
    print()
    print(linked[cols].to_string(index=False))

    # CSV layout: linked foods first, then PostgreSQL-only; columns grouped by source
    order = {"both stores": 0, "PostgreSQL only": 1, "MongoDB only": 2}
    both = both.assign(_o=both.found_in.map(order)).sort_values(["_o", "co2_wasted_per_kg_produced"],
                                                                 ascending=[True, False]).drop(columns="_o")
    csv_cols = ["owid_food_product", "found_in",
                "co2_wasted_per_kg_produced", "water_wasted_l_per_kg_produced",           # computed metrics
                "land_wasted_m2_per_kg_produced", "farm_vs_label_co2_ratio",
                "fao_loss_records", "fao_countries", "fao_avg_loss_pct",                   # PostgreSQL
                "farm_co2_per_kg", "farm_water_l_per_kg", "farm_land_m2_per_kg",           # PostgreSQL
                "off_category", "off_products", "off_label_co2_per_kg", "pct_nutriscore_d_or_e"]  # MongoDB
    out_csv = os.path.join(OUT_DIR, "combined_by_food_product.csv")
    both[csv_cols].to_csv(out_csv, index=False)
    print(f"\nSaved {out_csv} ({len(both)} rows: every food product from either store)")
    if len(linked):
        out_png = os.path.join(OUT_DIR, "integration_chart.png")
        save_chart(linked, out_png)
        print(f"Saved {out_png}")


if __name__ == "__main__":
    main()
