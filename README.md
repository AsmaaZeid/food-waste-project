# Food Waste & Its Climate Cost — Intro to Data Science Sustainability Project

**📊 Live dashboard (Power BI):** [Open the dashboard](https://app.powerbi.com/view?r=eyJrIjoiMzRjYzdkODctYTM1OC00YWI5LWJjZGEtMjY4MmMyNjQ0OTE2IiwidCI6IjliYjIxYWU4LWM0ZTctNDlhMS1hYmM5LTE5YTE1NTM2YTQ2OSIsImMiOjl9)

**Guiding question:** Where in the food supply chain is food lost, and which losses cost the planet the most in CO₂, water and land?

**Sub-questions:**

1. At which supply-chain stage is the most food lost, and does it differ by region?
2. Which food groups have the highest loss percentages?
3. When losses are converted to CO₂, water and land, which food groups and countries cost the planet the most?
4. How do packaged products in each food group compare on environmental score?

## Team
| Role | Member | Owns |
|---|---|---|
| A. Lead + integration | Asmaa | Repo, integration, SQL vs MongoDB comparison, report, slides |
| B. Data + cleaning | Mohammed | Phase 1 cleaning; Power BI model + DAX |
| C. PostgreSQL | Eiad | Phase 2; Power BI pages + map |
| D. MongoDB | Kevin | Phase 3; limitations + recommendations |

## Data sources
| # | Source | Records (after cleaning) | Stored in | Why this store |
|---|---|---|---|---|
| 1 | [FAO Food Loss and Waste Database](https://www.fao.org/platform-food-loss-waste/flw-data/en) | 31,281 | PostgreSQL | Every record has the same columns, and countries, commodities and stages repeat thousands of times, so they fit normalised tables with keys and constraints |
| 2 | [Our World in Data, environmental impacts of food](https://ourworldindata.org/grapher/ghg-per-kg-poore) (Poore & Nemecek 2018) | 38 | PostgreSQL | A small fixed table (CO₂, land, water per kg) that FAO records join to |
| 3 | [Open Food Facts product database](https://huggingface.co/datasets/openfoodfacts/product-database) | 14,999 | MongoDB | Each product is one nested, irregular record (lists of categories, ingredients and packaging; many optional fields), so it fits documents |

Shared key between the two databases: `owid_food_product` (e.g. "Cheese", "Coffee"; see `data/clean/owid_footprints_clean.csv`).

## Repository layout
```
data/raw/        untouched FAO and OWID downloads; download link for the Open Food Facts subset
data/clean/      cleaned files produced by cleaning/ (products zipped: off_products_clean.zip)
cleaning/        cleaning scripts, data_profile/, cleaning_log.csv, before_after/, charts/
sql/             schema.sql, load.sql, queries.sql, er_diagram/
mongodb/         schema_description.md, import_to_mongo.py, queries.js, queries_output.txt, exports/
integration/     integrate.py: joins one PostgreSQL result with one MongoDB result (see its README)
powerbi/         .pbix + PDF export of each page
report/          sql_vs_mongodb.md, report.pdf, slides.pdf
```

## How to reproduce

All commands run in **Windows PowerShell from the repository root** (the folder that contains `data/`, `sql/`, `mongodb/`). On Windows, `py` and `python` both work.

### 0. Requirements
- Python 3.10 or newer (tested with 3.14), then:
  ```
  py -m pip install pandas numpy duckdb pyarrow openpyxl matplotlib pymongo psycopg2-binary
  ```
- PostgreSQL 15 or newer (tested with 18), running on `localhost:5432`
- MongoDB Community Server running on `localhost:27017` (tested with 9.0), plus `mongosh`
- Power BI Desktop (Windows)

### 1. Raw data
FAO and OWID raw files are already in `data/raw/`. The raw Open Food Facts subset is too large for GitHub: download it from the link in `data/raw/README.md`.

**Shortcut:** the cleaned data is already in `data/clean/`, so steps 1–2 can be skipped to go straight to the databases.

### 2. Cleaning (Mohammed)
```
py cleaning/data_profile.py
py cleaning/cleaning_script.py
py cleaning/cleaning_script_part2.py
py cleaning/cleaning_script_part3.py
py cleaning/final_validation.py
py cleaning/cleaning_charts.py
```
Outputs go to `data/clean/`; the log, profile, before/after tables and charts go to `cleaning/`. The final validation runs 47 checks.

### 3. Unzip the products file
```
Expand-Archive data/clean/off_products_clean.zip -DestinationPath data/clean -Force
```
`data/clean/off_products_clean.jsonl` (about 265 MB) must sit next to the CSV files.

### 4. PostgreSQL (Eiad)
Set your password once per PowerShell window, then run the scripts in order (change `18` if your version differs):
```
$env:PGPASSWORD = "<your postgres password>"
& "C:\Program Files\PostgreSQL\18\bin\createdb.exe" -U postgres food_loss
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -d food_loss -f sql/schema.sql
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -d food_loss -f sql/load.sql
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -d food_loss -P pager=off -f sql/queries.sql
```
Expected: `loss_record = 31281` after the load; `queries.sql` prints the results of the analysis queries (Q1–Q9) and creates the Power BI views (Q10 flat view, Q11 star schema; `fact_loss = 31281`). Details and troubleshooting: `sql/README.md`.

### 5. MongoDB (Kevin)
```
py mongodb/import_to_mongo.py --data data/clean
mongosh food_waste mongodb/queries.js
```
Expected: `14999 / 4 / 38` documents imported into the `food_waste` database. Details: `mongodb/README.md`.

### 6. Integration (Asmaa)
Needs both databases loaded and `$env:PGPASSWORD` set:
```
py integration/integrate.py
```
Expected: `linked to PostgreSQL: 4`. Writes `integration/combined_by_food_product.csv` and `integration/integration_chart.png`. Details: `integration/README.md`.

### 7. Dashboard (Mohammed, Eiad)
Open `powerbi/food_loss_model.pbix` in Power BI Desktop. To refresh the data, go to Transform data → Data source settings: point the PostgreSQL source to `localhost`, database `food_loss` (untick "Encrypt connections" if Power BI reports an SSL error), and point the CSV source to your copy of `integration/combined_by_food_product.csv`. The PDF export of the three pages is `powerbi/food_loss_dashboard.pdf`.

## Use of AI tools
_To be completed by all members before submission: where and how AI tools were used, by whom, and confirmation that each member can explain their own work._
