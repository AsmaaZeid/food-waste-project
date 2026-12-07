-- =====================================================================
-- schema.sql  -  Food Loss & Waste project (PostgreSQL 15+)
-- Normalized (3NF) schema matching er_diagram/food_loss_er_diagram_final
-- All tables are created in the schema "food_loss" (not "public").
--
-- Sources:
--   fao_flw_clean.csv          -> loss_record + lookup tables
--   owid_footprints_clean.csv  -> food_product
--   fao_commodity_owid_map.csv -> commodity (mapping columns)
--
-- Run order matters: a table must exist before another table can
-- reference it with a FOREIGN KEY, so lookups come first.
-- =====================================================================

-- All project tables live in their own schema, not in "public".
-- Dropping the schema first makes the script re-runnable.
-- WARNING: this deletes every object inside food_loss (tables and data).
DROP SCHEMA IF EXISTS food_loss CASCADE;
CREATE SCHEMA food_loss;

-- Unqualified names below are created in food_loss.
-- (search_path only lasts for this session: run the same SET in
--  load.sql / queries.sql, or write food_loss.table_name.)
SET search_path TO food_loss;


-- ---------------------------------------------------------------------
-- 1. country  (m49_code -> country_name, is_aggregate)
--    is_aggregate = TRUE for regions such as 'World' or 'Africa'.
-- ---------------------------------------------------------------------
CREATE TABLE country (
    m49_code      INTEGER       PRIMARY KEY,
    country_name  VARCHAR(100)  NOT NULL UNIQUE,
    is_aggregate  BOOLEAN       NOT NULL DEFAULT FALSE
);


-- ---------------------------------------------------------------------
-- 2. food_product  (OWID environmental footprint per kg of food)
-- ---------------------------------------------------------------------
CREATE TABLE food_product (
    food_product_id    SERIAL        PRIMARY KEY,
    name               VARCHAR(50)   NOT NULL UNIQUE,
    reference_year     INTEGER       NOT NULL CHECK (reference_year BETWEEN 1990 AND 2030),
    ghg_kgco2e_per_kg  NUMERIC(8,2)  NOT NULL CHECK (ghg_kgco2e_per_kg >= 0),
    land_m2_per_kg     NUMERIC(8,2)  NOT NULL CHECK (land_m2_per_kg    >= 0),
    water_l_per_kg     NUMERIC(10,1) NOT NULL CHECK (water_l_per_kg    >= 0)
);


-- ---------------------------------------------------------------------
-- 3. commodity  (FAO product; maps to at most one OWID food_product)
--    cpc_code is TEXT, not INTEGER: codes like '0111' keep the leading 0.
--    food_product_id is NULL when match_type = 'none'.
-- ---------------------------------------------------------------------
CREATE TABLE commodity (
    cpc_code         VARCHAR(10)   PRIMARY KEY,
    commodity_name   VARCHAR(100)  NOT NULL UNIQUE,
    food_product_id  INTEGER       REFERENCES food_product(food_product_id),
    match_type       VARCHAR(10)   NOT NULL
                     CHECK (match_type IN ('exact', 'group', 'none')),
    mapping_note     TEXT,
    -- a 'none' match must have no food product, any other match must have one
    CHECK ((match_type = 'none') = (food_product_id IS NULL))
);


-- ---------------------------------------------------------------------
-- 4. stage_group  (broad supply-chain group, e.g. 'Farm', 'Retail')
-- ---------------------------------------------------------------------
CREATE TABLE stage_group (
    stage_group_id  SERIAL       PRIMARY KEY,
    group_name      VARCHAR(50)  NOT NULL UNIQUE
);


-- ---------------------------------------------------------------------
-- 5. supply_stage  (detailed stage, e.g. 'Harvest' -> group 'Farm')
--    Removes the transitive dependency food_supply_stage -> stage_group.
-- ---------------------------------------------------------------------
CREATE TABLE supply_stage (
    stage_id        SERIAL       PRIMARY KEY,
    stage_name      VARCHAR(50)  NOT NULL UNIQUE,
    stage_group_id  INTEGER      NOT NULL REFERENCES stage_group(stage_group_id)
);


-- ---------------------------------------------------------------------
-- 6. collection_method  (how the loss figure was produced)
-- ---------------------------------------------------------------------
CREATE TABLE collection_method (
    method_id    SERIAL        PRIMARY KEY,
    method_name  VARCHAR(100)  NOT NULL UNIQUE
);


-- ---------------------------------------------------------------------
-- 7. source  (study / report the record comes from)
--    One reference can have many URLs, so the pair is the natural key.
--    NULLS NOT DISTINCT (PostgreSQL 15+) stops duplicate pairs with NULLs.
-- ---------------------------------------------------------------------
CREATE TABLE source (
    source_id  SERIAL  PRIMARY KEY,
    reference  TEXT,
    url        TEXT,
    UNIQUE NULLS NOT DISTINCT (reference, url),
    CHECK (reference IS NOT NULL OR url IS NOT NULL)
);


-- ---------------------------------------------------------------------
-- 8. quantity_basis  (how loss_quantity_kg was obtained)
--    Removes the transitive dependency basis -> quantity_class.
--    quantity_class is NULL when the quantity could not be converted.
-- ---------------------------------------------------------------------
CREATE TABLE quantity_basis (
    basis           VARCHAR(100)  PRIMARY KEY,
    quantity_class  VARCHAR(20)
                    CHECK (quantity_class IN ('confirmed unit', 'assumed unit'))
);


-- ---------------------------------------------------------------------
-- 9. activity  (single activity, e.g. 'Drying', 'Threshing')
-- ---------------------------------------------------------------------
CREATE TABLE activity (
    activity_id    SERIAL       PRIMARY KEY,
    activity_name  VARCHAR(50)  NOT NULL UNIQUE
);


-- ---------------------------------------------------------------------
-- 10. loss_record  (fact table: one food-loss measurement)
--     NOT NULL foreign keys = every record must have one (mandatory).
--     Nullable foreign keys = zero or one (optional).
-- ---------------------------------------------------------------------
CREATE TABLE loss_record (
    loss_id           SERIAL        PRIMARY KEY,

    -- foreign keys (one per relationship diamond)
    m49_code          INTEGER       NOT NULL REFERENCES country(m49_code),
    cpc_code          VARCHAR(10)   NOT NULL REFERENCES commodity(cpc_code),
    method_id         INTEGER       NOT NULL REFERENCES collection_method(method_id),
    stage_id          INTEGER       REFERENCES supply_stage(stage_id),
    source_id         INTEGER       REFERENCES source(source_id),
    basis             VARCHAR(100)  REFERENCES quantity_basis(basis),

    -- measures
    year              INTEGER       NOT NULL CHECK (year BETWEEN 2000 AND 2026),
    loss_percentage   NUMERIC       NOT NULL CHECK (loss_percentage BETWEEN 0 AND 100),
    loss_quantity_kg  NUMERIC       CHECK (loss_quantity_kg >= 0),

    -- descriptive text (long, mostly empty)
    region            TEXT,
    treatment         TEXT,
    cause_of_loss     TEXT,
    sample_size       TEXT,
    notes             TEXT,

    -- data-quality flags from the cleaning step
    overlap_flag      BOOLEAN       NOT NULL DEFAULT FALSE,
    in_total_scope    BOOLEAN       NOT NULL DEFAULT FALSE,

    -- a quantity in kg needs a basis explaining where it came from
    CHECK (loss_quantity_kg IS NULL OR basis IS NOT NULL),
    -- only records with a kg value may be counted in totals
    CHECK (NOT in_total_scope OR loss_quantity_kg IS NOT NULL)
);


-- ---------------------------------------------------------------------
-- 11. loss_activity  (bridge table for the M:N 'involves' relationship)
--     The pair of foreign keys together is the primary key.
-- ---------------------------------------------------------------------
CREATE TABLE loss_activity (
    loss_id      INTEGER  NOT NULL REFERENCES loss_record(loss_id) ON DELETE CASCADE,
    activity_id  INTEGER  NOT NULL REFERENCES activity(activity_id),
    PRIMARY KEY (loss_id, activity_id)
);


-- ---------------------------------------------------------------------
-- Indexes on foreign keys used in joins and filters
-- (PostgreSQL indexes primary keys automatically, but not foreign keys)
-- ---------------------------------------------------------------------
CREATE INDEX idx_loss_country   ON loss_record (m49_code);
CREATE INDEX idx_loss_commodity ON loss_record (cpc_code);
CREATE INDEX idx_loss_stage     ON loss_record (stage_id);
CREATE INDEX idx_loss_year      ON loss_record (year);
CREATE INDEX idx_la_activity    ON loss_activity (activity_id);
