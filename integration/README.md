# integration/ – Phase 4: linking PostgreSQL and MongoDB

**Owner:** Asmaa (Lead + integration)

`integrate.py` reads live from both databases, joins them on the shared key `owid_food_product`, and saves two outputs:

| File | What it is |
|---|---|
| `combined_by_food_product.csv` | One row per OWID food product found in either database (31 rows): the 4 linked foods first, then foods found only in PostgreSQL, each group sorted by CO₂ wasted per kg produced |
| `integration_chart.png` | Four charts for the 4 food products found in both databases: CO₂, freshwater and land wasted per kg produced, and farm vs label CO₂ |

## How to run

From the project root, with both databases loaded (see `sql/README.md` and `mongodb/README.md`):

```
$env:PGPASSWORD = "<your postgres password>"
py integration/integrate.py
```

Defaults: PostgreSQL `localhost:5432`, database `food_loss`, user `postgres`; MongoDB `mongodb://localhost:27017`, database `food_waste`. Change them with `--pg-host`, `--pg-port`, `--pg-db`, `--pg-user`, `--mongo-uri`, `--mongo-db`.

## How the two stores are linked

- **PostgreSQL:** `loss_record` → `commodity` → `food_product`. `food_product.name` holds the OWID product name.
- **MongoDB:** `products.category_key` → `category_map` (via `$lookup`) → `owid_food_product`.
- The two results are joined with an **outer join**, so food products found in only one database stay visible (`found_in` column) instead of disappearing. Their MongoDB columns are blank because no shelf products were collected for them.

## Columns in `combined_by_food_product.csv`

| Column | Source | Meaning |
|---|---|---|
| `owid_food_product` | both | Shared key: OWID food product name (e.g. "Cheese", "Wheat & Rye") |
| `off_category` | MongoDB | Open Food Facts category linked to this food (bread, cheese, coffee, dark_chocolate) |
| `off_products` | MongoDB | Number of packaged products in that category |
| `off_label_co2_per_kg` | MongoDB | Average CO₂ per kg printed in the products' environmental-score data (Agribalyse), kg CO₂e/kg |
| `pct_nutriscore_d_or_e` | MongoDB | % of products with a known Nutri-Score that are graded D or E |
| `fao_loss_records` | PostgreSQL | Number of FAO loss records for this food (World and regional aggregates excluded) |
| `fao_countries` | PostgreSQL | Number of countries those records come from |
| `fao_avg_loss_pct` | PostgreSQL | Average loss percentage across those records (unweighted) |
| `farm_co2_per_kg` | PostgreSQL | Farm-level CO₂ per kg from OWID / Poore & Nemecek (2018), kg CO₂e/kg |
| `farm_water_l_per_kg` | PostgreSQL | Freshwater withdrawals per kg, litres |
| `farm_land_m2_per_kg` | PostgreSQL | Land use per kg, m² |
| `found_in` | computed | `both stores`, `PostgreSQL only` or `MongoDB only` |
| `co2_wasted_per_kg_produced` | computed (PostgreSQL inputs) | `fao_avg_loss_pct / 100 × farm_co2_per_kg`: kg of CO₂ thrown away with lost food for every kg produced |
| `water_wasted_l_per_kg_produced` | computed (PostgreSQL inputs) | `fao_avg_loss_pct / 100 × farm_water_l_per_kg`: litres of freshwater thrown away with lost food for every kg produced |
| `land_wasted_m2_per_kg_produced` | computed (PostgreSQL inputs) | `fao_avg_loss_pct / 100 × farm_land_m2_per_kg`: m² of land used for food that is lost, per kg produced |
| `farm_vs_label_co2_ratio` | computed (needs both stores) | `farm_co2_per_kg / off_label_co2_per_kg`: how many times higher the farm estimate is than the label figure |

## Results (9 Dec 2026)

| Food | Loss records | Avg loss % | CO₂ wasted (kg) | Water wasted (L) | Land wasted (m²) | Farm vs label CO₂ |
|---|---|---|---|---|---|---|
| Dark Chocolate | 7 | 7.76 | 3.62 | 42.0 | 5.35 | 2.6× |
| Coffee | 10 | 4.12 | 1.18 | 1.1 | 0.89 | 3.0× |
| Cheese | 14 | 0.54 | 0.13 | 30.3 | 0.47 | 4.2× |
| Wheat & Rye | 2,579 | 3.44 | 0.05 | 22.3 | 0.13 | 1.2× |

Wasted amounts are per kg of the food produced. **The ranking depends on the cost:** coffee wastes much CO₂ but almost no water, while cheese wastes little CO₂ but a lot of water.

## Note on the two metrics

The three *wasted per kg produced* metrics use only PostgreSQL columns, so they are filled for all 31 foods. Across all of them, **Lamb & Mutton** is highest on every cost (9.98 kg CO₂, 453 L water, 92.9 m² land per kg produced, from 13 records), and it has no packaged products in our MongoDB sample. `farm_vs_label_co2_ratio` is the metric that needs both stores, so it exists only for the 4 linked foods.

## Limitations

- **Small samples:** Dark Chocolate (7), Coffee (10) and Cheese (14) rest on few FAO records, so their averages can move a lot with one study. The chart shows `n=` on every bar for this reason.
- **Group matches:** bread → Wheat & Rye and cocoa beans → Dark Chocolate are approximate (`match_type = group`), not exact products.
- **Unweighted averages:** each FAO record counts equally, whatever the size of the study.
- **Two different footprint methods:** OWID covers the whole farm-to-retail chain from a global meta-analysis; the Open Food Facts label value comes from the French Agribalyse database per product. The gap between them is a finding, not an error.
