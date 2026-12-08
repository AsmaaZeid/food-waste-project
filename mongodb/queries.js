// =============================================================================
// Phase 3 - MongoDB queries (Part D)           Database: food_waste
// Run:  mongosh food_waste queries.js   (or the legacy `mongo food_waste queries.js`)
// Collections: products (14,999 docs) | category_map (4) | footprints (38)
// Guiding question: where in the food chain is food lost, and which products
// carry the biggest CO2 / water / land cost?  The OFF products supply the
// product-level side: nutrition, packaging and environmental data per category.
// =============================================================================
db = db.getSiblingDB("food_waste");
function show(title, result) {
  print("\n=== " + title + " ===");
  (result.toArray ? result.toArray() : result).forEach(function (d) { printjson(d); });
}

// ---------------------------------------------------------------------------
// Q1. FIND - comparison + logical operators, projection, sorting
// Healthy-looking French cheeses: Nutri-Score A/B (or score <= 5), not ultra-processed
// (NOVA <= 3), sold in France; best documented products first.
// ---------------------------------------------------------------------------
show("Q1 healthy French cheeses", db.products.find(
  {
    category_key: "cheese",
    $or: [ { nutriscore_grade: { $in: ["a", "b"] } }, { nutriscore_score: { $lte: 5 } } ],
    nova_group: { $lte: 3 },
    countries_tags: "en:france"                      // matches inside an array
  },
  { "product_name.text": 1, brands: 1, nutriscore_grade: 1, nova_group: 1, completeness: 1 }
).sort({ completeness: -1, _id: 1 }).limit(5));

// ---------------------------------------------------------------------------
// Q2. FIND with $elemMatch on an embedded array
// Very sugary dark chocolate (> 50 g sugars per 100 g): the condition must hold on
// ONE nutriment element (name = sugars AND 100g > 50), which is why $elemMatch is used.
// ---------------------------------------------------------------------------
show("Q2 sugary 'dark' chocolate - count + top 3 by worst Nutri-Score", [
  { matching_products: db.products.count({
      category_key: "dark_chocolate",
      nutriments: { $elemMatch: { name: "sugars", "100g": { $gt: 50 } } } }) }
]);
show("Q2b top 3", db.products.find(
  { category_key: "dark_chocolate",
    nutriments: { $elemMatch: { name: "sugars", "100g": { $gt: 50 } } } },
  { "product_name.text": 1, brands: 1, nutriscore_score: 1, nutriscore_grade: 1 }
).sort({ nutriscore_score: -1, _id: 1 }).limit(3));

// ---------------------------------------------------------------------------
// Q3. AGGREGATION with $unwind on the embedded nutriments array
// Average sugars / saturated fat / salt / proteins per 100 g, per category.
// $round needs MongoDB 4.2+, so rounding is done with $trunc (works everywhere).
// ---------------------------------------------------------------------------
show("Q3 average nutrients per 100 g by category", db.products.aggregate([
  { $unwind: "$nutriments" },
  { $match: { "nutriments.name": { $in: ["sugars", "saturated-fat", "salt", "proteins"] },
              "nutriments.100g": { $exists: true } } },
  { $group: { _id: { category: "$category_key", nutrient: "$nutriments.name" },
              avg_per_100g: { $avg: "$nutriments.100g" }, products: { $sum: 1 } } },
  { $project: { _id: 0, category: "$_id.category", nutrient: "$_id.nutrient", products: 1,
                avg_per_100g: { $divide: [ { $trunc: { $multiply: ["$avg_per_100g", 100] } }, 100 ] } } },
  { $sort: { category: 1, nutrient: 1 } }
]));

// ---------------------------------------------------------------------------
// Q4. AGGREGATION $match / $group / $sort
// Nutri-Score distribution (known grades only) per category, with % share.
// ---------------------------------------------------------------------------
show("Q4 Nutri-Score distribution per category", db.products.aggregate([
  { $match: { nutriscore_grade: { $in: ["a", "b", "c", "d", "e"] } } },
  { $group: { _id: { category: "$category_key", grade: "$nutriscore_grade" }, n: { $sum: 1 } } },
  { $group: { _id: "$_id.category", total: { $sum: "$n" },
              grades: { $push: { grade: "$_id.grade", n: "$n" } } } },
  { $unwind: "$grades" },
  { $project: { _id: 0, category: "$_id", grade: "$grades.grade", n: "$grades.n",
                pct: { $divide: [ { $trunc: { $multiply: [ { $divide: ["$grades.n", "$total"] }, 1000 ] } }, 10 ] } } },
  { $sort: { category: 1, grade: 1 } }
]));

// ---------------------------------------------------------------------------
// Q5. $lookup (two hops) - products -> category_map -> footprints
// Compares the product-level carbon footprint in Open Food Facts (Agribalyse
// co2_total, kg CO2e per kg of product) with the OWID footprint of the same food.
// owid_food_product is the shared key that also links to the FAO / PostgreSQL side.
// preserveNullAndEmptyArrays keeps 'bread', which has no OWID match.
// ---------------------------------------------------------------------------
show("Q5 OFF vs OWID carbon footprint per category", db.products.aggregate([
  { $match: { "environmental_score_data.agribalyse.co2_total": { $exists: true } } },
  { $group: { _id: "$category_key", products_with_co2: { $sum: 1 },
              off_avg_co2_per_kg: { $avg: "$environmental_score_data.agribalyse.co2_total" } } },
  { $lookup: { from: "category_map", localField: "_id", foreignField: "_id", as: "map" } },
  { $unwind: "$map" },
  { $lookup: { from: "footprints", localField: "map.owid_food_product", foreignField: "_id", as: "fp" } },
  { $unwind: { path: "$fp", preserveNullAndEmptyArrays: true } },
  { $project: { _id: 0, category: "$_id", owid_food_product: "$map.owid_food_product",
                products_with_co2: 1,
                off_avg_co2_per_kg: { $divide: [ { $trunc: { $multiply: ["$off_avg_co2_per_kg", 100] } }, 100 ] },
                owid_ghg_per_kg: "$fp.ghg_kgco2e_per_kg",
                owid_land_m2_per_kg: "$fp.land_m2_per_kg",
                owid_water_l_per_kg: "$fp.water_l_per_kg" } },
  { $sort: { category: 1 } }
]));

// ---------------------------------------------------------------------------
// Q6. $unwind on packagings + second $group: top 3 packaging materials per category
// ---------------------------------------------------------------------------
show("Q6 top 3 packaging materials per category", db.products.aggregate([
  { $unwind: "$packagings" },
  { $match: { "packagings.material": { $exists: true } } },
  { $group: { _id: { category: "$category_key", material: "$packagings.material" }, n: { $sum: 1 } } },
  { $sort: { n: -1 } },
  { $group: { _id: "$_id.category", materials: { $push: { material: "$_id.material", n: "$n" } } } },
  { $project: { _id: 0, category: "$_id", top3: { $slice: ["$materials", 3] } } },
  { $sort: { category: 1 } }
]));

// ---------------------------------------------------------------------------
// Q7. TEXT search (text index on product name + brand) with relevance ranking
// ---------------------------------------------------------------------------
db.products.createIndex({ "product_name.text": "text", brands: "text" }, { name: "text_name_brand" });
show("Q7 text search 'espresso arabica' - top 5 by relevance", db.products.find(
  { $text: { $search: "espresso arabica" }, category_key: "coffee" },
  { score: { $meta: "textScore" }, "product_name.text": 1, brands: 1 }
).sort({ score: { $meta: "textScore" } }).limit(5));

// ---------------------------------------------------------------------------
// Q8. $unwind on an array of scalars (countries_tags): where are the products sold?
// ---------------------------------------------------------------------------
show("Q8 top 8 countries by number of products", db.products.aggregate([
  { $unwind: "$countries_tags" },
  { $group: { _id: "$countries_tags", products: { $sum: 1 } } },
  { $sort: { products: -1 } }, { $limit: 8 }
]));

// ---------------------------------------------------------------------------
// Q9. DATA COMPLETENESS (variable records): how many documents carry each field?
// Feeds the "limitations" section: the document model simply omits missing fields
// (packagings is stored as an array, so "present" there means a non-empty array).
// ---------------------------------------------------------------------------
function has(f) { return { $sum: { $cond: [ { $eq: [ { $type: f }, "missing" ] }, 0, 1 ] } }; }
show("Q9 field coverage per category", db.products.aggregate([
  { $group: { _id: "$category_key", products: { $sum: 1 },
              with_ingredients: has("$ingredients"),
              with_packagings: { $sum: { $cond: [ { $gt: [ { $size: { $ifNull: ["$packagings", []] } }, 0 ] }, 1, 0 ] } },
              with_agribalyse_co2: has("$environmental_score_data.agribalyse.co2_total"),
              with_nova_group: has("$nova_group") } },
  { $sort: { _id: 1 } }
]));

// ---------------------------------------------------------------------------
// INDEXES + explain()
// Query: Nutri-Score 'a' cheeses ordered by completeness.
// Before: COLLSCAN reads every document. After: the compound index answers the
// filter AND the sort (no in-memory SORT stage).
// ---------------------------------------------------------------------------
function dropIfExists(name) {   // newer shells throw if the index does not exist
  try { db.products.dropIndex(name); } catch (e) { /* not there yet - fine */ }
}
function plan(label, cursor) {
  var e = cursor.explain("executionStats"), s = e.executionStats, st = e.queryPlanner.winningPlan, stages = [];
  st = st.queryPlan || st;   // newer server versions wrap the classic plan in queryPlan
  while (st) { stages.push(st.stage + (st.indexName ? "(" + st.indexName + ")" : "")); st = st.inputStage; }
  print(label + " | plan: " + stages.join(" <- ") + " | nReturned=" + s.nReturned +
        " keysExamined=" + s.totalKeysExamined + " docsExamined=" + s.totalDocsExamined +
        " time_ms=" + s.executionTimeMillis);
}
print("\n=== INDEX 1: compound index on category_key + nutriscore_grade + completeness ===");
dropIfExists("idx_cat_grade_completeness");   // reset so the script can be re-run
var q1 = function () { return db.products.find({ category_key: "cheese", nutriscore_grade: "a" }).sort({ completeness: -1 }); };
plan("BEFORE index", q1());
db.products.createIndex({ category_key: 1, nutriscore_grade: 1, completeness: -1 }, { name: "idx_cat_grade_completeness" });
plan("AFTER  index", q1());

print("\n=== INDEX 2: multikey index on countries_tags (array field) ===");
dropIfExists("idx_countries");
var q2 = function () { return db.products.find({ countries_tags: "en:lebanon" }); };
plan("BEFORE index", q2());
db.products.createIndex({ countries_tags: 1 }, { name: "idx_countries" });
plan("AFTER  index", q2());
print("\nindexes now on products:");
db.products.getIndexes().forEach(function (i) { print("  " + i.name + " " + JSON.stringify(i.key)); });
