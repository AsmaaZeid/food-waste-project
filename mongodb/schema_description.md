# MongoDB document schema (Phase 3, Part D)

**Database:** `food_waste`  **Collections:** `products` (14,999 docs), `category_map` (4), `footprints` (38)

## Why MongoDB for this data
The Open Food Facts (OFF) products are *variable records*: one product lists 12 nutrients, another 3; some have
ingredients, packaging and eco-scores, many have none; product names exist in up to 15 languages. In a relational
table this becomes 100+ mostly-empty columns or a dozen child tables. As a document, each product simply carries
the fields it has. The FAO loss data is regular (same columns on every row), so it stays in PostgreSQL.

## `products` - one document per barcode (EMBEDDED design)
```
{
  _id: "79660020",                       // barcode (unique in the file)
  category_key: "cheese",                // reference -> category_map._id   (scalar copy of category_keys[0])
  category_keys: ["cheese"],             // array (3 products belong to two categories)
  product_name: [ {lang:"main", text:"..."}, {lang:"it", text:"..."} ],   // embedded array
  brands: "Comellini",  countries_tags: ["en:italy"],  nutriscore_grade: "d",  nova_group: 3,
  nutriments: [                          // embedded array of sub-documents
     {name:"sugars", "100g": 1.3, unit:"g"}, {name:"energy-kj", "100g": 1126.4, unit:"kJ"}, ...],
  packagings: [ {material:"en:plastic", shape:"en:bag", recycling:"en:recycle", number_of_units:1} ],
  ingredients: [ {id:"en:milk", text:"...", percent_estimate:60, vegan:"no", ...} ],
  environmental_score_data: { agribalyse: { co2_total: 5.14, co2_agriculture: 4.42, ... }, grade:"c", ... },  // embedded sub-document
  created_at: ISODate(...), product_quantity: 200, ...
}
```
## Lookup collections (REFERENCED design)
* `category_map` `{_id:"cheese", off_category_tag:"en:cheeses", owid_food_product:"Cheese", match_type:"exact"}`
* `footprints` `{_id:"Cheese", ghg_kgco2e_per_kg:23.88, land_m2_per_kg:87.79, water_l_per_kg:5605.2, reference_year:2010}`

## Embed vs reference - the reasoning
| Data | Choice | Why |
| --- | --- | --- |
| nutriments, packagings, ingredients, product_name, environmental_score_data | **Embed** | Always read together with the product, never queried on their own, small (a few to ~40 items), and they differ per product. One read returns everything; no joins. |
| category_map, footprints | **Reference** | Shared by thousands of products and by other parts of the project (the same `owid_food_product` key links to the FAO / PostgreSQL side). Embedding would copy each footprint into ~3,750 documents, and a correction would mean updating them all. Joined with `$lookup` only when needed. |

## Representation changes made at import (content unchanged)
1. `_id` = barcode. 2. `category_key` scalar added. 3. `null` values omitted (the document model stores "absent", not "null").
4. `environmental_score_data` was a JSON *string*; it is now a real sub-document so `environmental_score_data.agribalyse.co2_total` can be queried.
5. `created_datetime` -> Date (`created_at`); `product_quantity` string -> number.

## Indexes
| Index | Purpose | Effect (explain) |
| --- | --- | --- |
| `{category_key:1, nutriscore_grade:1, completeness:-1}` | filter + sort in one index | COLLSCAN+SORT, 14,999 docs examined -> IXSCAN, 65 examined |
| `{countries_tags:1}` (multikey) | search inside an array | COLLSCAN, 14,999 examined -> IXSCAN, 4 examined |
| text index on `product_name.text`, `brands` | `$text` search | enables Q7 |
