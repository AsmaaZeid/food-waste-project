# Raw Dataset Sources

Prepared by Masri

## 1. FAO Food Loss and Waste

Source: https://www.fao.org/platform-food-loss-waste/flw-data/en

File: `fao_flw_raw.csv`

- Original records: 31,465
- Original columns: 18

The original CSV snapshot will be included in this directory.

## 2. Our World in Data (OWID)

Environmental footprint datasets based on Poore and Nemecek.

Download sources:

- GHG emissions: https://ourworldindata.org/grapher/ghg-per-kg-poore.csv
- Land use: https://ourworldindata.org/grapher/land-use-per-kg-poore.csv
- Freshwater withdrawals: https://ourworldindata.org/grapher/water-withdrawals-per-kg-poore.csv

Required filenames:

- `owid_ghg_per_kg_raw.csv`
- `owid_land_use_per_kg_raw.csv`
- `owid_water_withdrawals_per_kg_raw.csv`

The original CSV snapshots will be included in this directory.

## 3. Open Food Facts

The original Parquet file is approximately 7.7 GB and is not stored on GitHub due to file size limitations.

Original source:
https://huggingface.co/datasets/openfoodfacts/product-database/resolve/main/food.parquet

Raw extracted subset (15,000 products):
https://drive.google.com/file/d/19U_SjZfHCxQ0aGNGb31Ehf8mwGnJivrp/view?usp=drive_link

Cleaned subset (14,999 products):
https://drive.google.com/file/d/1XQqdlh-5o3_obTQPZTs8Yu95PHVxhyE-/view?usp=drive_link

### Download instructions

1. Download `off_products_raw.zip` from Google Drive.
2. Extract `off_products_raw.jsonl` into `data/raw/`.
3. For direct use of the cleaned dataset, download `off_products_clean.zip` and extract its JSONL file into `data/clean/`.

Alternatively, download the original Parquet file into `data/raw/food.parquet` and run `python cleaning/extract_off.py` from the project root.

The original online dataset is updated regularly. Use the archived raw subset to reproduce the original cleaning results.

## 4. Reproducing the preprocessing

Install the required Python packages:

`python -m pip install pandas numpy duckdb pyarrow openpyxl matplotlib`

Run the following scripts in order from the project root:

1. `python cleaning/data_profile.py`
2. `python cleaning/cleaning_script.py`
3. `python cleaning/cleaning_script_part2.py`
4. `python cleaning/cleaning_script_part3.py`
5. `python cleaning/final_validation.py`
6. `python cleaning/cleaning_charts.py`

The preprocessing scripts preserve the original raw datasets and generate cleaned files in `data/clean/`.

Cleaning logs, data profiles, validation results and before-and-after evidence are stored in the `cleaning/` directory.

## 5. Before-and-after charts

The following charts are generated in `cleaning/charts/`:

- fao_duplicates.png
- fao_country_names.png
- off_invalid_nutrients.png

These charts demonstrate the results of the preprocessing operations.