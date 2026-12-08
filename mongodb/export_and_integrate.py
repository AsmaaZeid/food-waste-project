"""
Part D support scripts
 1) Exports three MongoDB aggregation results to CSV for Power BI (exports/).
 2) Phase 4 demo: joins one MongoDB result with the FAO loss data through the shared key
    `owid_food_product` (the FAO side is read from the cleaned CSV here; the same join is
    done on the PostgreSQL tables by the SQL part of the team).

Usage: python export_and_integrate.py --data ./data
"""
import argparse, os
import pandas as pd
from pymongo import MongoClient

ap = argparse.ArgumentParser()
ap.add_argument("--data", default=".")
ap.add_argument("--uri", default="mongodb://localhost:27017")
a = ap.parse_args()
db = MongoClient(a.uri)["food_waste"]
os.makedirs("exports", exist_ok=True)

# ---- 1a. per-category summary (nutrition + OFF carbon + OWID footprint via $lookup) -------------
nutr = pd.DataFrame(db.products.aggregate([
    {"$unwind": "$nutriments"},
    {"$match": {"nutriments.name": {"$in": ["sugars", "saturated-fat", "salt", "proteins"]},
                "nutriments.100g": {"$exists": True}}},
    {"$group": {"_id": {"c": "$category_key", "n": "$nutriments.name"}, "v": {"$avg": "$nutriments.100g"}}},
])).pipe(lambda d: d.assign(category_key=d["_id"].map(lambda x: x["c"]), nutrient=d["_id"].map(lambda x: x["n"]))
        ).pivot(index="category_key", columns="nutrient", values="v").add_prefix("avg_").add_suffix("_g_per_100g")

core = pd.DataFrame(db.products.aggregate([
    {"$group": {"_id": "$category_key", "products": {"$sum": 1},
                "products_with_co2": {"$sum": {"$cond": [{"$gt": ["$environmental_score_data.agribalyse.co2_total", None]}, 1, 0]}},
                "off_avg_co2_kgco2e_per_kg": {"$avg": "$environmental_score_data.agribalyse.co2_total"},
                "known_nutriscore": {"$sum": {"$cond": [{"$in": ["$nutriscore_grade", ["a", "b", "c", "d", "e"]]}, 1, 0]}},
                "grade_d_or_e": {"$sum": {"$cond": [{"$in": ["$nutriscore_grade", ["d", "e"]]}, 1, 0]}}}},
    {"$lookup": {"from": "category_map", "localField": "_id", "foreignField": "_id", "as": "m"}},
    {"$unwind": "$m"},
    {"$lookup": {"from": "footprints", "localField": "m.owid_food_product", "foreignField": "_id", "as": "f"}},
    {"$unwind": {"path": "$f", "preserveNullAndEmptyArrays": True}},
    {"$project": {"_id": 0, "category_key": "$_id", "owid_food_product": "$m.owid_food_product", "products": 1,
                  "products_with_co2": 1, "off_avg_co2_kgco2e_per_kg": 1, "known_nutriscore": 1, "grade_d_or_e": 1,
                  "owid_ghg_kgco2e_per_kg": "$f.ghg_kgco2e_per_kg", "owid_land_m2_per_kg": "$f.land_m2_per_kg",
                  "owid_water_l_per_kg": "$f.water_l_per_kg"}},
])).set_index("category_key")
summary = core.join(nutr).reset_index().sort_values("category_key")
summary["pct_nutriscore_d_or_e"] = (100 * summary.grade_d_or_e / summary.known_nutriscore).round(1)
summary = summary.drop(columns=["grade_d_or_e"]).round(2)
summary.to_csv("exports/mongo_category_summary.csv", index=False)

# ---- 1b. Nutri-Score distribution, 1c. packaging materials ---------------------------------------
pd.DataFrame(db.products.aggregate([
    {"$match": {"nutriscore_grade": {"$in": ["a", "b", "c", "d", "e"]}}},
    {"$group": {"_id": {"category_key": "$category_key", "grade": "$nutriscore_grade"}, "products": {"$sum": 1}}},
    {"$project": {"_id": 0, "category_key": "$_id.category_key", "grade": "$_id.grade", "products": 1}},
    {"$sort": {"category_key": 1, "grade": 1}}])).to_csv("exports/mongo_nutriscore_distribution.csv", index=False)
pd.DataFrame(db.products.aggregate([
    {"$unwind": "$packagings"}, {"$match": {"packagings.material": {"$exists": True}}},
    {"$group": {"_id": {"category_key": "$category_key", "material": "$packagings.material"}, "products": {"$sum": 1}}},
    {"$project": {"_id": 0, "category_key": "$_id.category_key", "material": "$_id.material", "products": 1}},
    {"$sort": {"category_key": 1, "products": -1}}])).to_csv("exports/mongo_packaging_materials.csv", index=False)

# ---- 2. Phase 4 demo: MongoDB result  +  FAO loss % through the shared key owid_food_product ------
fao = pd.read_csv(os.path.join(a.data, "fao_flw_clean.csv"), dtype={"cpc_code": str}, low_memory=False)
cmap = pd.read_csv(os.path.join(a.data, "fao_commodity_owid_map.csv"), dtype={"cpc_code": str})
fao = fao.merge(cmap[["cpc_code", "owid_food_product"]], on="cpc_code", how="inner").dropna(subset=["owid_food_product"])
fao = fao[(fao.is_aggregate == 0) & fao.loss_percentage.notna()]
fao_s = fao.groupby("owid_food_product").agg(fao_loss_records=("loss_percentage", "size"),
                                             fao_avg_loss_pct=("loss_percentage", "mean")).round(2).reset_index()
integ = summary[["category_key", "owid_food_product", "products", "off_avg_co2_kgco2e_per_kg",
                 "owid_ghg_kgco2e_per_kg"]].merge(fao_s, on="owid_food_product", how="left")
integ.to_csv("exports/integration_mongo_plus_fao.csv", index=False)
print(summary.to_string(index=False)); print(); print(integ.to_string(index=False))
