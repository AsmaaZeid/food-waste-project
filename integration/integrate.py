"""Phase 4: link PostgreSQL and MongoDB through the shared key food_group.

Fill in the two queries once C and D finish their databases.
Connection details come from environment variables, never hard-coded passwords.
"""
import os

import pandas as pd
import psycopg2
from pymongo import MongoClient

PG_DSN = os.environ.get("PG_DSN", "dbname=foodwaste user=postgres host=localhost")
MONGO_URI = os.environ["MONGO_URI"]  # Atlas connection string from D


def postgres_result() -> pd.DataFrame:
    # TODO (from C): e.g. CO2 cost of food loss per food_group
    sql = "SELECT food_group, co2_cost_t FROM v_loss_impact_by_group;"
    with psycopg2.connect(PG_DSN) as conn:
        return pd.read_sql(sql, conn)


def mongo_result() -> pd.DataFrame:
    # TODO (from D): e.g. average environmental score of products per food_group
    db = MongoClient(MONGO_URI)["foodwaste"]
    pipeline = [
        {"$group": {"_id": "$food_group", "avg_env_score": {"$avg": "$environmental_score"}}},
        {"$project": {"_id": 0, "food_group": "$_id", "avg_env_score": 1}},
    ]
    return pd.DataFrame(list(db.products.aggregate(pipeline)))


if __name__ == "__main__":
    combined = postgres_result().merge(mongo_result(), on="food_group", how="inner")
    print(combined)
    combined.to_csv("integration/combined_by_food_group.csv", index=False)
