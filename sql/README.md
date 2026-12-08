# Food Loss Database – Setup & Power BI Guide

How to set up the PostgreSQL database on your computer and connect Power BI to it.

---

## What you need

- **PostgreSQL 15 or newer** + **pgAdmin** (both come with the PostgreSQL installer)
- **Power BI Desktop**
- A copy of this repository. Everything needed is inside it:
  - `sql/schema.sql`, `sql/load.sql`, `sql/queries.sql`
  - `data/clean/` (the cleaned CSV files)

---

## 1. Set up the database (once)

**a) Create a database**
pgAdmin → right-click **Databases** → **Create → Database…** → name it `food_loss` → Save.

**b) Create the tables**
Right-click `food_loss` → **Query Tool** → open `schema.sql` → press **F5**.

**c) Load the data**
No editing needed: `load.sql` reads the CSVs from `data/clean/`, relative to the repository folder.
1. Open **PowerShell** and go to the repository folder (the one that contains `data/` and `sql/`):
   ```powershell
   cd "C:\path\to\food-waste-project"
   ```
2. Run the load script (type your PostgreSQL password when asked):
   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -d food_loss -f sql/load.sql
   ```
   Change `18` to your PostgreSQL version if different.
3. At the end you should see a table of row counts with **loss_record = 31281**.

It must be run **from the repository folder**; otherwise psql can't find `data/clean/...`.

**d) Create the Power BI views**
In the Query Tool, open `queries.sql` and press **F5** to run the whole file.
It creates the flat view (**Q10**) and the star schema views (**Q11**), and ends with a check table:
`fact_loss` = **31281**, and both "without a match / region" rows = **0**.

---

## 2. Connect Power BI

1. **Home → Get Data → More… → PostgreSQL database → Connect**
2. Server: `localhost` · Database: `food_loss` · Mode: **Import** → OK
3. Choose the **Database** tab → user `postgres` + your password → Connect
4. In the Navigator, tick the **star schema** views → **Load**:
   `fact_loss`, `dim_country`, `dim_commodity`, `dim_stage`, `dim_method`, `dim_year`
5. In **Model view**, check these relationships (Power BI usually creates them itself).
   All are **one-to-many**, **single** filter direction, dimension → fact:

   | From (one side) | To (many side) |
   |---|---|
   | `dim_country[m49_code]` | `fact_loss[m49_code]` |
   | `dim_commodity[cpc_code]` | `fact_loss[cpc_code]` |
   | `dim_stage[stage_key]` | `fact_loss[stage_key]` |
   | `dim_method[method_id]` | `fact_loss[method_id]` |
   | `dim_year[year]` | `fact_loss[year]` |

6. Set-up tips:
   - **Map:** use `dim_country[map_name]` and set its **Data category → Country/Region**.
   - **Supply-chain order:** select `dim_stage[stage_group]` → **Sort by column → `stage_group_order`**,
     so charts run from Farm to Households instead of alphabetically.
   - **MongoDB results:** relate them to `dim_commodity[food_product]` (same names as `owid_food_product`).

**SSL / certificate error?**
File → Options and settings → **Data source settings** → select the PostgreSQL source →
**Edit Permissions** → untick **Encrypt connections** → OK, then connect again.

> `v_loss_powerbi` (Q10) is the same data as one flat table. Use it for quick checks;
> use the star schema views for the dashboard.

---

## 3. The data

### Star schema

| View | One row per | Main columns |
|---|---|---|
| `fact_loss` | loss record (31,281) | keys (`m49_code`, `cpc_code`, `stage_key`, `method_id`, `year`) + measures below |
| `dim_country` | country (157) | `country_name`, `map_name`, `region` (UN M49: Africa, Americas, Asia, Europe, Oceania, or *Regional aggregate*), `is_aggregate`, `is_arab_world` (Arab League member with at least 10 records: 9 countries) |
| `dim_commodity` | commodity (196) | `commodity_name`, `food_product`, `match_type`, footprint per kg |
| `dim_stage` | stage (21) | `stage_name`, `stage_group`, `stage_group_order` (0 = *Not specified*) |
| `dim_method` | method (11) | `method_name`, `is_modelled` |
| `dim_year` | year (27) | `year` |

### Column meanings (flat view `v_loss_powerbi`; the same names are used in the star views)

One row = one food-loss measurement (31,281 rows).

| Column | Meaning |
|---|---|
| `loss_id` | Unique record ID |
| `year` | Year of the measurement (2000–2026) |
| `country_name` | Country (or region – see `is_aggregate`) |
| `is_aggregate` | `true` = a region such as *World* or *Africa*, not a country |
| `commodity_name` | FAO food item (e.g. *Rice*, *Tomatoes*) |
| `food_product` | Broader OWID food group used for the footprint (empty if no match) |
| `match_type` | How well the commodity matches the OWID food: `exact`, `group` or `none` |
| `stage` | Detailed supply-chain stage (e.g. *Harvest*, *Trader*) |
| `stage_group` | Broad stage (e.g. *Farm*, *Storage*, *Retail*) |
| `collection_method` | How the figure was produced (survey, modelled estimate, …) |
| `loss_percentage` | **% of the food lost** at that stage – the main measure |
| `loss_quantity_kg` | Amount lost in kg (only ~15% of records have it) |
| `quantity_class` | `confirmed unit` or `assumed unit` (unit assumed to be tonnes) |
| `overlap_flag` | `true` = overlaps another record |
| `in_total_scope` | `true` = safe to include in kg / CO₂ totals |
| `co2e_kg` | CO₂-equivalent of the lost food (kg) |
| `water_l` | Water used to produce the lost food (litres) |
| `land_m2` | Land used to produce the lost food (m²) |

---

## 4. Rules for correct results

1. **Average `loss_percentage`, never sum it.** In Power BI set its summarization to **Average**.
2. **For kg, CO₂, water or land totals**, filter `in_total_scope = true` – otherwise records are counted twice.
3. **For country comparisons or maps**, filter `is_aggregate = false` – removes *World*, *Africa*, etc.
4. **Show confirmed vs assumed units separately** when showing kg or CO₂ – most quantities use an assumed unit.
5. **Years after 2021 have very few records** – don't read trends from them.
6. Empty `co2e_kg`, `water_l`, `land_m2` values are normal (no kg value or no footprint match).

---

## 5. Common problems

| Problem | Fix |
|---|---|
| `syntax error at or near "\"` | `load.sql` must be run with **psql** (PowerShell command above), not the Query Tool |
| `could not find a "" to execute` (pgAdmin PSQL Tool) | Use the PowerShell command instead |
| `relation ... does not exist` | Run `schema.sql` first, and write table names as `food_loss.table_name` |
| Can't find the views in Power BI | Run the whole `queries.sql`, then refresh the Navigator |
| Countries missing on the map | Use `map_name` (not `country_name`) and set Data category → Country/Region |
| Row count is not 31281 | Re-run `schema.sql`, then `load.sql`, then the view |
