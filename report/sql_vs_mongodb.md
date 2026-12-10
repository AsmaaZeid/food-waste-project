# SQL vs MongoDB — 1-page comparison

## Why each part of the data went where it did

**PostgreSQL: FAO loss records and OWID footprints.** Every record has the same columns and repeats the
same countries, commodities and stages thousands of times, and the parts must stay consistent with each
other (a loss record must point to a real country and commodity). That fits normalised tables with keys
and constraints. The schema `food_loss` has 11 tables in third normal form.

**MongoDB: Open Food Facts products.** Each product is one self-contained, irregular record: the number of
nutrients, packaging items, ingredients and languages differs from product to product, and many fields
are optional. That fits documents. The database `food_waste` holds 14,999 products, with the category
map and footprints in two small referenced collections.

The two stores are linked through the OWID food product name (`owid_food_product`).

| Task | Easier in | Evidence from this project |
|---|---|---|
| Keeping data valid | PostgreSQL | Constraints reject bad rows at load time (`loss_percentage BETWEEN 0 AND 100`); the load is one transaction |
| Joining related tables | PostgreSQL | Loss records joined to country, commodity, product and stage in a few lines; window functions and views |
| Irregular, nested records | MongoDB | Products with different fields import as they are |
| Counting items inside lists | MongoDB | `$unwind` on packaging gives materials per category in one pipeline |
| Text search | MongoDB | Text index on product names |
| Speed on large data | Both (indexes) | MongoDB index: 65 documents examined instead of 14,999 |

## Easier in SQL (notes from C)

The FAO data fitted naturally into tables with primary and foreign keys, joins combined losses with
countries, stages and footprints easily, and constraints blocked bad data at load time. The hard parts were
the bridge table needed for 3NF (activity lists such as "Drying, Harvesting"), `LEFT JOIN`s to stop rows
with missing values from silently disappearing, and a minimum of 30 records per group
(`HAVING COUNT(*) >= 30`) because small groups gave misleading averages.

## Easier in MongoDB (notes from D)

Products with different numbers of nutrients, packaging items and languages fitted into documents without
forcing a fixed table, and embedding meant that one read returned a whole product. The hard parts were
representation and vocabulary: the environmental score arrived as a JSON string and had to become a
sub-document before it could be queried, nulls had to be dropped, and 127 packaging tags in several
languages had to be grouped by hand into five families, because nothing in MongoDB enforces one vocabulary.

## Conclusion

The costs were the mirror image. PostgreSQL required the whole structure to be designed before any data was
loaded, but then guaranteed consistency and made joins short. MongoDB accepted irregular data as it was, but
also accepted the same packaging material in many spellings and languages, and its joins (`$lookup`) were
longer and harder to read than in SQL. Using each store for the data that fits it, and linking them on one
shared key, gave consistent loss figures and flexible product data in the same analysis.
