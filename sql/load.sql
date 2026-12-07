-- =====================================================================
-- load.sql  -  Load the cleaned CSV files into the food_loss schema
--
-- Run AFTER schema.sql, with psql or pgAdmin's "PSQL Tool"
-- (NOT the normal Query Tool: \copy is a psql command).
--
-- Run it FROM THE REPOSITORY ROOT (the folder that contains data/ and sql/):
--   psql -U postgres -d food_loss -f sql/load.sql
-- The CSV paths below (data/clean/...) are relative to that folder, so the
-- script works on any laptop without editing.
--
-- How it works:
--   1. \copy each CSV, unchanged, into a TEMP staging table (all TEXT).
--   2. Fill the normalized tables with INSERT ... SELECT DISTINCT,
--      lookups first, then loss_record, then the bridge table.
--   3. Print row counts to check against the expected numbers.
-- Everything runs in one transaction: if any step fails, nothing is
-- saved and the tables stay as they were.
-- =====================================================================

\set ON_ERROR_STOP on

SET search_path TO food_loss;

BEGIN;

-- Empty all tables first so the script can be re-run safely.
-- RESTART IDENTITY resets the SERIAL counters back to 1.
TRUNCATE loss_activity, loss_record, activity, quantity_basis, source,
         collection_method, supply_stage, stage_group, commodity,
         food_product, country
RESTART IDENTITY CASCADE;


-- ---------------------------------------------------------------------
-- STEP 1: staging tables (TEMP = deleted automatically at session end)
-- Every column is TEXT so the raw file always loads; types are cast
-- in step 2, where bad values would raise a clear error.
-- ---------------------------------------------------------------------
CREATE TEMP TABLE stg_fao (
    m49_code TEXT, country TEXT, region TEXT, cpc_code TEXT, commodity TEXT,
    year TEXT, loss_percentage TEXT, loss_percentage_original TEXT,
    loss_quantity TEXT, activity TEXT, food_supply_stage TEXT, treatment TEXT,
    cause_of_loss TEXT, sample_size TEXT, method_data_collection TEXT,
    reference TEXT, url TEXT, notes TEXT, stage_group TEXT,
    loss_quantity_value TEXT, loss_quantity_unit TEXT, loss_quantity_kg TEXT,
    loss_quantity_basis TEXT, is_aggregate TEXT, quantity_class TEXT,
    overlap_flag TEXT, in_total_scope TEXT,
    row_no SERIAL            -- file row number, becomes loss_record.loss_id
);

CREATE TEMP TABLE stg_owid (
    food_product TEXT, reference_year TEXT, ghg_kgco2e_per_kg TEXT,
    land_m2_per_kg TEXT, water_l_per_kg TEXT
);

CREATE TEMP TABLE stg_map (
    cpc_code TEXT, commodity TEXT, owid_food_product TEXT, match_type TEXT,
    note TEXT, fao_rows TEXT, rows_with_quantity_kg TEXT
);

-- The column list on stg_fao leaves out row_no, so it is auto-numbered.
\copy stg_fao (m49_code, country, region, cpc_code, commodity, year, loss_percentage, loss_percentage_original, loss_quantity, activity, food_supply_stage, treatment, cause_of_loss, sample_size, method_data_collection, reference, url, notes, stage_group, loss_quantity_value, loss_quantity_unit, loss_quantity_kg, loss_quantity_basis, is_aggregate, quantity_class, overlap_flag, in_total_scope) FROM 'data/clean/fao_flw_clean.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy stg_owid FROM 'data/clean/owid_footprints_clean.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')
\copy stg_map  FROM 'data/clean/fao_commodity_owid_map.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')


-- ---------------------------------------------------------------------
-- STEP 2: fill the normalized tables (parents before children)
-- ---------------------------------------------------------------------

-- country: one row per M49 code ('1' in the CSV means TRUE)
INSERT INTO country (m49_code, country_name, is_aggregate)
SELECT DISTINCT m49_code::INTEGER, country, is_aggregate = '1'
FROM stg_fao;

-- food_product: the 38 OWID foods
INSERT INTO food_product (name, reference_year, ghg_kgco2e_per_kg,
                          land_m2_per_kg, water_l_per_kg)
SELECT food_product, reference_year::INTEGER, ghg_kgco2e_per_kg::NUMERIC,
       land_m2_per_kg::NUMERIC, water_l_per_kg::NUMERIC
FROM stg_owid;

-- commodity: FAO commodities + their OWID match
-- LEFT JOIN keeps commodities with no OWID match (food_product_id = NULL).
-- fao_rows / rows_with_quantity_kg are not loaded: they are derived counts.
INSERT INTO commodity (cpc_code, commodity_name, food_product_id,
                       match_type, mapping_note)
SELECT m.cpc_code, m.commodity, fp.food_product_id, m.match_type, m.note
FROM stg_map m
LEFT JOIN food_product fp ON fp.name = m.owid_food_product;

-- stage_group: rows with no stage are left out ('Not specified' is not
-- a real group; those records get stage_id = NULL instead)
INSERT INTO stage_group (group_name)
SELECT DISTINCT stage_group
FROM stg_fao
WHERE food_supply_stage IS NOT NULL
ORDER BY stage_group;

-- supply_stage: each detailed stage with its group
INSERT INTO supply_stage (stage_name, stage_group_id)
SELECT DISTINCT s.food_supply_stage, g.stage_group_id
FROM stg_fao s
JOIN stage_group g ON g.group_name = s.stage_group
WHERE s.food_supply_stage IS NOT NULL
ORDER BY s.food_supply_stage;

-- collection_method
INSERT INTO collection_method (method_name)
SELECT DISTINCT method_data_collection
FROM stg_fao
ORDER BY 1;

-- source: each distinct (reference, url) pair; skip rows with neither
INSERT INTO source (reference, url)
SELECT DISTINCT reference, url
FROM stg_fao
WHERE reference IS NOT NULL OR url IS NOT NULL;

-- quantity_basis: each basis with its class (class is NULL when the
-- quantity could not be converted to kg)
INSERT INTO quantity_basis (basis, quantity_class)
SELECT DISTINCT loss_quantity_basis, quantity_class
FROM stg_fao
WHERE loss_quantity_basis IS NOT NULL;

-- activity: split lists like 'Drying, Harvesting' into single names
INSERT INTO activity (activity_name)
SELECT DISTINCT TRIM(a)
FROM stg_fao,
     regexp_split_to_table(activity, ',') AS a
WHERE activity IS NOT NULL AND TRIM(a) <> ''
ORDER BY 1;

-- loss_record: one row per CSV row.
-- loss_id is set to the file row number so the bridge table below can
-- find each record again. Names are swapped for foreign-key ids with
-- joins; LEFT JOIN where the foreign key is optional (may be NULL).
INSERT INTO loss_record (
    loss_id, m49_code, cpc_code, method_id, stage_id, source_id, basis,
    year, loss_percentage, loss_quantity_kg,
    region, treatment, cause_of_loss, sample_size, notes,
    overlap_flag, in_total_scope)
SELECT
    s.row_no,
    s.m49_code::INTEGER,
    s.cpc_code,
    cm.method_id,
    st.stage_id,
    src.source_id,
    s.loss_quantity_basis,
    s.year::INTEGER,
    s.loss_percentage::NUMERIC,
    s.loss_quantity_kg::NUMERIC,
    s.region, s.treatment, s.cause_of_loss, s.sample_size, s.notes,
    s.overlap_flag   = '1',
    s.in_total_scope = '1'
FROM stg_fao s
JOIN      collection_method cm ON cm.method_name = s.method_data_collection
LEFT JOIN supply_stage      st ON st.stage_name  = s.food_supply_stage
-- IS NOT DISTINCT FROM treats NULL = NULL as a match (plain = does not)
LEFT JOIN source           src ON src.reference IS NOT DISTINCT FROM s.reference
                              AND src.url       IS NOT DISTINCT FROM s.url
ORDER BY s.row_no;

-- loss_id was filled by hand above, so move the SERIAL counter past it;
-- otherwise the next normal INSERT would try to reuse id 1.
SELECT setval(pg_get_serial_sequence('loss_record', 'loss_id'),
              (SELECT MAX(loss_id) FROM loss_record));

-- loss_activity: one row per (record, activity) pair
INSERT INTO loss_activity (loss_id, activity_id)
SELECT DISTINCT s.row_no, a.activity_id
FROM stg_fao s,
     regexp_split_to_table(s.activity, ',') AS part
JOIN activity a ON a.activity_name = TRIM(part)
WHERE s.activity IS NOT NULL;

COMMIT;


-- ---------------------------------------------------------------------
-- STEP 3: check the row counts
-- Expected: country 157, food_product 38, commodity 196, stage_group 9,
-- supply_stage 20, collection_method 11, source 1221, quantity_basis 9,
-- activity 50, loss_record 31281, loss_activity 33369
-- ---------------------------------------------------------------------
SELECT 'country' AS table_name, COUNT(*) AS row_count FROM country
UNION ALL SELECT 'food_product',      COUNT(*) FROM food_product
UNION ALL SELECT 'commodity',         COUNT(*) FROM commodity
UNION ALL SELECT 'stage_group',       COUNT(*) FROM stage_group
UNION ALL SELECT 'supply_stage',      COUNT(*) FROM supply_stage
UNION ALL SELECT 'collection_method', COUNT(*) FROM collection_method
UNION ALL SELECT 'source',            COUNT(*) FROM source
UNION ALL SELECT 'quantity_basis',    COUNT(*) FROM quantity_basis
UNION ALL SELECT 'activity',          COUNT(*) FROM activity
UNION ALL SELECT 'loss_record',       COUNT(*) FROM loss_record
UNION ALL SELECT 'loss_activity',     COUNT(*) FROM loss_activity;
