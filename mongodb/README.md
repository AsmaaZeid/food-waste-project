# mongodb/ - Phase 3 (Part D)

| File | What it is |
| --- | --- |
| `schema_description.md` | Document schema, embed-vs-reference reasoning, indexes |
| `import_to_mongo.py` | Imports the 3 collections into database `food_waste` (pymongo) |
| `queries.js` | 9 commented queries + 2 indexes with `explain()` before/after |
| `queries_output.txt` | Output of `queries.js` as run |
| `export_and_integrate.py` | Exports 3 aggregation results to `exports/*.csv` for Power BI and runs the Phase 4 demo join |
| `exports/` | CSVs for Power BI + `integration_mongo_plus_fao.csv` |

## Reproduce
1. Install MongoDB Community Server (or use Atlas), the MongoDB Shell (mongosh) and run `pip install pymongo pandas`.
2. Use the cleaned datasets in `data/clean/` of this repository (they must include `off_products_clean.jsonl`, `off_category_owid_map.csv` and `owid_footprints_clean.csv`).
3. From the `mongodb/` folder: `python import_to_mongo.py --data ../data/clean`   (about 10 s; prints 14999 / 4 / 38)
4. `mongosh food_waste queries.js`
5. `python export_and_integrate.py --data ../data/clean`

Note: the two small CSV collections can also be loaded with `mongoimport`, but the script sets `_id` to the key
column, so use the script for consistency.

## Tested on
MongoDB 4.0.3 (legacy `mongo` shell, pymongo 4.6.3) during development, and re-run on MongoDB 9.0.8 with mongosh (Windows, Python 3.14), with the same results. Execution times in explain() differ per machine; the plans and documents-examined counts do not.

## AI-use statement (course policy)
Claude (Anthropic) was used to help draft and debug the queries and scripts, and draft the contribution write-up. All queries were run, checked against the data, and are understood by the author.
