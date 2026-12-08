"""
Phase 3 - MongoDB import (Part D)
Loads the cleaned semi-structured data into MongoDB database `food_waste`.

Usage:
    python import_to_mongo.py --data ./data --uri mongodb://localhost:27017

Collections created
    products      <- off_products_clean.jsonl        (14,999 Open Food Facts documents)
    category_map  <- off_category_owid_map.csv       (4 docs, lookup table)
    footprints    <- owid_footprints_clean.csv       (38 docs, lookup table)

Representation changes made while importing (content is NOT changed):
    1. _id            = barcode (`code`), which is already unique in the file
    2. category_key   = first element of category_keys (scalar copy used for joins)
    3. null values    -> field omitted (document model: "absent" instead of "null")
    4. environmental_score_data: JSON *string* -> real embedded sub-document
    5. created_datetime string -> BSON Date (created_at); product_quantity string -> number
"""
import argparse, csv, json, os
from datetime import datetime
from pymongo import MongoClient

def strip_nulls(x):
    if isinstance(x, dict):
        return {k: strip_nulls(v) for k, v in x.items() if v is not None}
    if isinstance(x, list):
        return [strip_nulls(v) for v in x]
    return x

def transform(d):
    doc = strip_nulls(d)
    doc["_id"] = doc["code"]
    doc["category_key"] = doc["category_keys"][0]
    esd = doc.get("environmental_score_data")
    if isinstance(esd, str):
        try:
            doc["environmental_score_data"] = strip_nulls(json.loads(esd))
        except ValueError:
            doc.pop("environmental_score_data")
    if "created_datetime" in doc:
        try:
            doc["created_at"] = datetime.fromisoformat(doc["created_datetime"].replace("Z", "+00:00"))
        except ValueError:
            pass
    if "product_quantity" in doc:
        try:
            doc["product_quantity"] = float(doc["product_quantity"])
        except ValueError:
            doc.pop("product_quantity")
    return doc

def load_csv(path, key, numeric=()):
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r = {k: (v if v != "" else None) for k, v in r.items()}
            for c in numeric:
                if r.get(c) is not None:
                    r[c] = float(r[c])
            r["_id"] = r[key]
            yield strip_nulls(r)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=".")
    ap.add_argument("--uri", default="mongodb://localhost:27017")
    ap.add_argument("--db", default="food_waste")
    a = ap.parse_args()
    db = MongoClient(a.uri)[a.db]

    for name in ("products", "category_map", "footprints"):
        db[name].drop()

    batch, n = [], 0
    with open(os.path.join(a.data, "off_products_clean.jsonl"), encoding="utf-8") as f:
        for line in f:
            batch.append(transform(json.loads(line)))
            if len(batch) == 1000:
                db.products.insert_many(batch, ordered=False); n += len(batch); batch = []
    if batch:
        db.products.insert_many(batch, ordered=False); n += len(batch)
    print("products inserted:", n)

    cm = list(load_csv(os.path.join(a.data, "off_category_owid_map.csv"), "category_key", ("products_in_subset",)))
    db.category_map.insert_many(cm); print("category_map inserted:", len(cm))
    fp = list(load_csv(os.path.join(a.data, "owid_footprints_clean.csv"), "food_product",
                       ("reference_year", "ghg_kgco2e_per_kg", "land_m2_per_kg", "water_l_per_kg")))
    db.footprints.insert_many(fp); print("footprints inserted:", len(fp))
