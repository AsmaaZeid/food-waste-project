# Food Waste & Its Climate Cost — Intro to Data Science Sustainability Project

**Guiding question:** Where in the food supply chain is food lost, and which losses cost the planet the most in CO₂, water and land?

**Sub-questions:** 

1. At which supply-chain stage is the most food lost, and does it differ by region?
2. Which food groups have the highest loss percentages?
3. When losses are converted to CO₂, water and land, which food groups and countries cost the planet the most?
4. How do packaged products in each food group compare on environmental score?

## Team
| Role | Member | Owns |
|---|---|---|
| A. Lead + integration | Asmaa | Proposal, repo, integration, comparison, report, slides |
| B. Data + cleaning | Mohammed | Phase 1 cleaning; Power BI model + DAX |
| C. PostgreSQL | Eiad | Phase 2; Power BI pages + map |
| D. MongoDB | Kevin | Phase 3; limitations + recommendations |

## Data sources
1. FAO Food Loss and Waste Database — https://www.fao.org/platform-food-loss-waste/flw-data/en → PostgreSQL
2. Our World in Data, environmental impacts of food (Poore & Nemecek 2018) — https://ourworldindata.org/grapher/ghg-per-kg-poore → PostgreSQL
3. Open Food Facts product database — https://huggingface.co/datasets/openfoodfacts/product-database → MongoDB

Shared key between the two databases: `owid_food_product` (e.g. "Cheese", "Coffee"; see `data/clean/owid_footprints_clean.csv`).

## Repository layout
```
data/raw/        untouched downloads (never edited)
data/clean/      cleaned files produced by cleaning/
cleaning/        notebook + cleaning_log.csv
sql/             schema.sql, load.sql, queries.sql
mongodb/         schema.md, import commands, queries.js
integration/     joins one PostgreSQL result with one MongoDB result
powerbi/         .pbix + PDF export of each page
report/          report.pdf, slides.pdf, sql_vs_mongodb.md
```

## How to reproduce (fill in as each phase is finished)
1. Setup: _Python version, packages, PostgreSQL version, MongoDB Atlas connection_
2. Download raw data: _steps_
3. Run cleaning: _command_
4. Build PostgreSQL: _commands_
5. Build MongoDB: _commands_
6. Run integration: `$env:PGPASSWORD = "<your postgres password>"`, then `py integration/integrate.py` (needs both databases loaded; see integration/README.md)
7. Open the dashboard: `powerbi/*.pbix`

## Use of AI tools
_State where and how AI tools were used (required by the brief)._
