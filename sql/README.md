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

**d) Create the Power BI view**
In the Query Tool, open `queries.sql`, select the **Q10** `CREATE OR REPLACE VIEW ...` block and press **F5**.
Check it worked:
```sql
SELECT COUNT(*) FROM food_loss.v_loss_powerbi;   -- should return 31281
```

---

## 2. Connect Power BI

1. **Home → Get Data → More… → PostgreSQL database → Connect**
2. Server: `localhost` · Database: `food_loss` · Mode: **Import** → OK
3. Choose the **Database** tab → user `postgres` + your password → Connect
4. In the Navigator, tick **food_loss.v_loss_powerbi** → **Load**

**SSL / certificate error?**
File → Options and settings → **Data source settings** → select the PostgreSQL source →
**Edit Permissions** → untick **Encrypt connections** → OK, then connect again.

---

## 3. The data in `v_loss_powerbi`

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
| Can't find the view in Power BI | Run the Q10 block in `queries.sql`, then refresh the Navigator |
| Row count is not 31281 | Re-run `schema.sql`, then `load.sql`, then the view |
