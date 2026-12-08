-- Q1: Average food loss % by supply-chain stage group
-- Shows which stage of the supply chain loses the highest share of food
-- (regional aggregates such as World and Africa are excluded).
SELECT sg.group_name,
       ROUND(AVG(lr.loss_percentage), 2) AS avg_loss_pct,
       COUNT(*)                          AS records
FROM food_loss.loss_record  lr,
     food_loss.supply_stage ss,
     food_loss.stage_group  sg,
     food_loss.country      co
WHERE ss.stage_id       = lr.stage_id
  AND sg.stage_group_id = ss.stage_group_id
  AND co.m49_code       = lr.m49_code
  AND co.is_aggregate   = false
GROUP BY sg.group_name
ORDER BY avg_loss_pct DESC;



-- Q2: Top commodity in each stage GROUP
-- Q2: Top commodity by average loss % in each stage group
-- Shows which food is worst at each stage of the supply chain
-- (commodity-stage pairs with fewer than 10 records are left out as unreliable).
WITH commodity_stage AS (
    -- Step 1: average loss % for each (stage group, commodity) pair
    SELECT sg.group_name,
           c.commodity_name,
           ROUND(AVG(lr.loss_percentage), 2) AS avg_loss_pct,
           COUNT(*)                          AS records
    FROM food_loss.loss_record  lr
    JOIN food_loss.commodity    c  ON c.cpc_code        = lr.cpc_code
    JOIN food_loss.supply_stage ss ON ss.stage_id       = lr.stage_id
    JOIN food_loss.stage_group  sg ON sg.stage_group_id = ss.stage_group_id
    GROUP BY sg.group_name, c.commodity_name
    HAVING COUNT(*) >= 10
),
ranked AS (
    -- Step 2: rank commodities inside each stage group (1 = highest loss)
    SELECT group_name,
           commodity_name,
           avg_loss_pct,
           records,
           RANK() OVER (PARTITION BY group_name
                        ORDER BY avg_loss_pct DESC) AS rank_in_group
    FROM commodity_stage
)
-- Step 3: keep only the top commodity per group
SELECT group_name, commodity_name, avg_loss_pct, records
FROM ranked
WHERE rank_in_group = 1
ORDER BY avg_loss_pct DESC;


-- Q3: Arab world vs the rest of the world
-- Shows whether Arab League countries lose a larger share of food than other
-- countries. Only Arab countries with at least 10 records are counted (those
-- with fewer, e.g. Oman with 1, are left out of both groups); regional
-- aggregates are excluded.
WITH country_records AS (
    -- Step 1: number of loss records per country
    SELECT lr.m49_code, COUNT(*) AS n
    FROM food_loss.loss_record lr
    GROUP BY lr.m49_code
),
labelled AS (
    -- Step 2: label every record by group (Arab League members by M49 code)
    SELECT lr.loss_percentage,
           co.country_name,
           CASE
               WHEN co.m49_code IN (12, 48, 174, 262, 275, 368, 400, 414, 422, 434, 478,
                                    504, 512, 634, 682, 706, 729, 760, 784, 788, 818, 887)
               THEN CASE WHEN cr.n >= 10 THEN 'Arab world'
                         ELSE 'Arab (fewer than 10 records)' END
               ELSE 'Rest of the world'
           END AS region_group
    FROM food_loss.loss_record lr
    JOIN food_loss.country     co ON co.m49_code = lr.m49_code
    JOIN country_records       cr ON cr.m49_code = lr.m49_code
    WHERE co.is_aggregate = false
)
-- Step 3: compare the two groups
SELECT region_group,
       COUNT(DISTINCT country_name)   AS countries,
       COUNT(*)                       AS records,
       ROUND(AVG(loss_percentage), 2) AS avg_loss_pct
FROM labelled
WHERE region_group <> 'Arab (fewer than 10 records)'
GROUP BY region_group
HAVING COUNT(*) >= 30
ORDER BY avg_loss_pct DESC;




-- Q4: Commodities whose average loss % is above the overall average
-- Shows which foods lose more than the typical record (subquery = overall
-- average); regional aggregates are excluded in both parts.
SELECT c.commodity_name,
       ROUND(AVG(lr.loss_percentage), 2) AS avg_loss_pct,
       COUNT(*)                          AS records
FROM food_loss.commodity c, food_loss.loss_record lr, food_loss.country co
WHERE c.cpc_code      = lr.cpc_code
  AND co.m49_code     = lr.m49_code
  AND co.is_aggregate = false
GROUP BY c.commodity_name
HAVING COUNT(*) >= 30
   AND AVG(lr.loss_percentage) > (SELECT AVG(lr2.loss_percentage)
                                  FROM food_loss.loss_record lr2,
                                       food_loss.country     co2
                                  WHERE co2.m49_code     = lr2.m49_code
                                    AND co2.is_aggregate = false)
ORDER BY avg_loss_pct DESC;



--Q5: Countries above the global average (excluding “World”, “Africa”, …)

-- Q5: Countries whose average loss % is above the global average
-- Shows which countries to prioritise (regional aggregates excluded).
SELECT co.country_name,
       ROUND(AVG(lr.loss_percentage), 2) AS avg_loss_pct,
       COUNT(*)                          AS records
FROM food_loss.loss_record lr
JOIN food_loss.country     co ON co.m49_code = lr.m49_code
WHERE co.is_aggregate = false
GROUP BY co.country_name
HAVING COUNT(*) >= 30
   AND AVG(lr.loss_percentage) > (
        SELECT AVG(lr2.loss_percentage)
        FROM food_loss.loss_record lr2
        JOIN food_loss.country     co2 ON co2.m49_code = lr2.m49_code
        WHERE co2.is_aggregate = false
   )
ORDER BY avg_loss_pct DESC;





-- Q6: Average loss % per year with a 3-year moving average
-- Shows whether food loss is rising or falling over time; the moving
-- average smooths out year-to-year noise. Regional aggregates excluded,
-- and years with fewer than 30 records are dropped as unreliable.
WITH yearly AS (
    -- Step 1: one row per year with its average loss %
    SELECT lr.year,
           AVG(lr.loss_percentage) AS avg_loss,
           COUNT(*)                AS records
    FROM food_loss.loss_record lr
    JOIN food_loss.country     co ON co.m49_code = lr.m49_code
    WHERE co.is_aggregate = false
    GROUP BY lr.year
    HAVING COUNT(*) >= 30
)
-- Step 2: add the moving average over the current and 2 previous years
SELECT year,
       ROUND(avg_loss, 2) AS avg_loss_pct,
       records,
       ROUND(AVG(avg_loss) OVER (ORDER BY year
                                 ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2)
           AS moving_avg_3yr
FROM yearly
ORDER BY year;





-- Q7: Environmental cost of lost food by food product (confirmed vs assumed units)
-- Shows the CO2e, water and land embedded in the lost food. Only records
-- flagged in_total_scope are summed (no overlaps, no regional aggregates).
SELECT fp.name                                                         AS food_product,
       qb.quantity_class,
       COUNT(*)                                                        AS records,
       ROUND(SUM(lr.loss_quantity_kg) / 1000)                          AS lost_tonnes,
       ROUND(SUM(lr.loss_quantity_kg * fp.ghg_kgco2e_per_kg) / 1000)   AS co2e_tonnes,
       ROUND(SUM(lr.loss_quantity_kg * fp.water_l_per_kg) / 1e9, 1)    AS water_million_m3,
       ROUND(SUM(lr.loss_quantity_kg * fp.land_m2_per_kg) / 1e6, 1)    AS land_km2
FROM food_loss.loss_record    lr
JOIN food_loss.commodity      c  ON c.cpc_code         = lr.cpc_code
JOIN food_loss.food_product   fp ON fp.food_product_id = c.food_product_id
JOIN food_loss.quantity_basis qb ON qb.basis           = lr.basis
WHERE lr.in_total_scope = true
GROUP BY fp.name, qb.quantity_class
ORDER BY co2e_tonnes DESC
LIMIT 10;






--Q8: Activities with the highest loss (Drying, Threshing, Storage…)
-- Shows which handling activities are linked to the highest average share of
-- food lost (through the bridge table loss_activity; aggregates excluded).
SELECT a.activity_name,   ROUND(AVG(lr.loss_percentage), 2) AS avg_loss_pct
FROM food_loss.activity a, food_loss.loss_record lr, food_loss.loss_activity la,
     food_loss.country co
WHERE a.activity_id = la.activity_id  AND la.loss_id = lr.loss_id
  AND co.m49_code = lr.m49_code  AND co.is_aggregate = false
GROUP BY a.activity_name
HAVING COUNT(*)>=30
ORDER BY avg_loss_pct DESC;


--Q9: Loss % by data collection method
-- Shows whether reported losses differ by how the data was collected, e.g.
-- modelled estimates vs surveys (aggregates and methods with < 30 records excluded).
SELECT cm.method_name,   ROUND(AVG(lr.loss_percentage), 2) AS avg_loss_pct , COUNT(*) AS records

FROM food_loss.collection_method cm, food_loss.loss_record lr, food_loss.country co

WHERE cm.method_id = lr.method_id
  AND co.m49_code = lr.m49_code  AND co.is_aggregate = false

GROUP BY cm.method_name
HAVING COUNT(*)>=30
ORDER BY avg_loss_pct DESC;






-- Q10: View for Power BI - one flat row per loss record
-- Joins every lookup table so Power BI gets names instead of ids, plus the
-- environmental cost of each record. LEFT JOINs keep records with no stage,
-- quantity basis or food-product match.
CREATE OR REPLACE VIEW food_loss.v_loss_powerbi AS
SELECT lr.loss_id,
       lr.year,
       co.country_name,
       co.is_aggregate,
       c.commodity_name,
       fp.name                                    AS food_product,
       c.match_type,
       COALESCE(ss.stage_name, 'Not specified')   AS stage,
       COALESCE(sg.group_name, 'Not specified')   AS stage_group,
       cm.method_name                             AS collection_method,
       lr.loss_percentage,
       lr.loss_quantity_kg,
       qb.quantity_class,
       lr.overlap_flag,
       lr.in_total_scope,
       lr.loss_quantity_kg * fp.ghg_kgco2e_per_kg AS co2e_kg,
       lr.loss_quantity_kg * fp.water_l_per_kg    AS water_l,
       lr.loss_quantity_kg * fp.land_m2_per_kg    AS land_m2
FROM food_loss.loss_record            lr
JOIN food_loss.country                co ON co.m49_code        = lr.m49_code
JOIN food_loss.commodity              c  ON c.cpc_code         = lr.cpc_code
JOIN food_loss.collection_method      cm ON cm.method_id       = lr.method_id
LEFT JOIN food_loss.food_product      fp ON fp.food_product_id = c.food_product_id
LEFT JOIN food_loss.supply_stage      ss ON ss.stage_id        = lr.stage_id
LEFT JOIN food_loss.stage_group       sg ON sg.stage_group_id  = ss.stage_group_id
LEFT JOIN food_loss.quantity_basis    qb ON qb.basis           = lr.basis;




-- Check: one row per loss record
SELECT COUNT(*) FROM food_loss.v_loss_powerbi;      -- must be 31281

-- Look at a few rows
SELECT * FROM food_loss.v_loss_powerbi LIMIT 10;



-- =====================================================================
-- Q11: Star schema views for Power BI (1 fact view + 5 dimension views)
-- The 3NF tables stay as they are for storage; these views reshape them
-- into a star for reporting: one fact view with the measures and keys,
-- and small dimension views with the labels used for slicers and axes.
-- Power BI relationships (all one-to-many, single direction):
--   dim_country[m49_code]   -> fact_loss[m49_code]
--   dim_commodity[cpc_code] -> fact_loss[cpc_code]
--   dim_stage[stage_key]    -> fact_loss[stage_key]
--   dim_method[method_id]   -> fact_loss[method_id]
--   dim_year[year]          -> fact_loss[year]
-- =====================================================================

-- Fact: one row per loss record, with keys to every dimension and the measures.
-- stage_key 0 = 'Not specified' (records with no stage), so every row
-- finds a match in dim_stage.
CREATE OR REPLACE VIEW food_loss.fact_loss AS
SELECT lr.loss_id,
       lr.m49_code,
       lr.cpc_code,
       COALESCE(lr.stage_id, 0)                   AS stage_key,
       lr.method_id,
       lr.year,
       lr.loss_percentage,
       lr.loss_quantity_kg,
       qb.quantity_class,
       lr.overlap_flag,
       lr.in_total_scope,
       lr.loss_quantity_kg * fp.ghg_kgco2e_per_kg AS co2e_kg,
       lr.loss_quantity_kg * fp.water_l_per_kg    AS water_l,
       lr.loss_quantity_kg * fp.land_m2_per_kg    AS land_m2
FROM food_loss.loss_record         lr
JOIN food_loss.commodity           c  ON c.cpc_code         = lr.cpc_code
LEFT JOIN food_loss.food_product   fp ON fp.food_product_id = c.food_product_id
LEFT JOIN food_loss.quantity_basis qb ON qb.basis           = lr.basis;

-- Country dimension: name, a map-friendly name, UN M49 region, and flags
-- (is_aggregate; is_arab_world = Arab League member with >= 10 records).
-- region follows the UN M49 continental regions (by M49 code).
-- map_name shortens official UN names that map visuals may not recognise.
CREATE OR REPLACE VIEW food_loss.dim_country AS
SELECT co.m49_code,
       co.country_name,
       CASE co.m49_code
           WHEN 68  THEN 'Bolivia'
           WHEN 158 THEN 'Taiwan'
           WHEN 364 THEN 'Iran'
           WHEN 408 THEN 'North Korea'
           WHEN 410 THEN 'South Korea'
           WHEN 418 THEN 'Laos'
           WHEN 643 THEN 'Russia'
           WHEN 704 THEN 'Vietnam'
           WHEN 760 THEN 'Syria'
           WHEN 792 THEN 'Turkey'
           WHEN 807 THEN 'North Macedonia'
           WHEN 826 THEN 'United Kingdom'
           WHEN 834 THEN 'Tanzania'
           WHEN 840 THEN 'United States'
           WHEN 862 THEN 'Venezuela'
           ELSE co.country_name
       END AS map_name,
       CASE
           WHEN co.is_aggregate THEN 'Regional aggregate'
           WHEN co.m49_code IN (12, 24, 72, 108, 120, 148, 180, 204, 231, 232, 266,
                                270, 288, 324, 384, 404, 426, 430, 450, 454, 466,
                                478, 480, 504, 508, 516, 562, 566, 624, 646, 686,
                                694, 706, 710, 716, 728, 729, 748, 768, 788, 800,
                                818, 834, 854, 894)                    THEN 'Africa'
           WHEN co.m49_code IN (32, 68, 76, 124, 152, 170, 188, 192, 218, 222, 320,
                                328, 332, 340, 388, 484, 558, 591, 600, 604, 659,
                                662, 780, 840, 862)                    THEN 'Americas'
           WHEN co.m49_code IN (4, 31, 48, 50, 51, 104, 116, 144, 156, 158, 268,
                                275, 356, 360, 364, 376, 392, 398, 400, 408, 410,
                                417, 418, 422, 458, 496, 512, 524, 586, 608, 626,
                                682, 704, 760, 762, 764, 792, 860)     THEN 'Asia'
           WHEN co.m49_code IN (8, 40, 56, 112, 191, 208, 233, 246, 250, 276, 300,
                                348, 372, 380, 428, 440, 442, 528, 578, 616, 620,
                                642, 643, 688, 703, 724, 752, 756, 804, 807, 826)
                                                                       THEN 'Europe'
           WHEN co.m49_code IN (36, 242, 540, 554)                     THEN 'Oceania'
           ELSE 'Unassigned'
       END AS region,
       co.is_aggregate,
       -- Arab League member (by M49 code) with at least 10 loss records
       co.m49_code IN (12, 48, 174, 262, 275, 368, 400, 414, 422, 434, 478,
                       504, 512, 634, 682, 706, 729, 760, 784, 788, 818, 887)
       AND (SELECT COUNT(*)
            FROM food_loss.loss_record lr
            WHERE lr.m49_code = co.m49_code) >= 10
           AS is_arab_world
FROM food_loss.country co;

-- Commodity dimension: FAO commodity with its OWID food product and footprint.
-- food_product is the shared key with the MongoDB results (owid_food_product).
CREATE OR REPLACE VIEW food_loss.dim_commodity AS
SELECT c.cpc_code,
       c.commodity_name,
       COALESCE(fp.name, 'No OWID match') AS food_product,
       c.match_type,
       fp.ghg_kgco2e_per_kg,
       fp.water_l_per_kg,
       fp.land_m2_per_kg
FROM food_loss.commodity         c
LEFT JOIN food_loss.food_product fp ON fp.food_product_id = c.food_product_id;

-- Stage dimension: detailed stage + stage group (flattened for the star),
-- with an order number so charts follow the supply chain from farm to fork.
-- Row 0 'Not specified' catches records that have no stage.
CREATE OR REPLACE VIEW food_loss.dim_stage AS
SELECT ss.stage_id   AS stage_key,
       ss.stage_name,
       sg.group_name AS stage_group,
       CASE sg.group_name
           WHEN 'Farm'                       THEN 1
           WHEN 'Post-harvest handling'      THEN 2
           WHEN 'Storage'                    THEN 3
           WHEN 'Transport & distribution'   THEN 4
           WHEN 'Processing'                 THEN 5
           WHEN 'Wholesale & markets'        THEN 6
           WHEN 'Retail'                     THEN 7
           WHEN 'Households & food services' THEN 8
           WHEN 'Whole supply chain'         THEN 9
           ELSE 10
       END AS stage_group_order
FROM food_loss.supply_stage ss
JOIN food_loss.stage_group  sg ON sg.stage_group_id = ss.stage_group_id
UNION ALL
SELECT 0, 'Not specified', 'Not specified', 10;

-- Method dimension: how each figure was produced.
CREATE OR REPLACE VIEW food_loss.dim_method AS
SELECT cm.method_id,
       cm.method_name,
       cm.method_name = 'Modelled Estimates' AS is_modelled
FROM food_loss.collection_method cm;

-- Year dimension: every year that has records.
CREATE OR REPLACE VIEW food_loss.dim_year AS
SELECT DISTINCT lr.year
FROM food_loss.loss_record lr;

-- Checks: row counts (expected: fact 31281, country 157, commodity 196,
-- stage 21, method 11, year 27), and no fact row without a matching dimension
-- or country without a region (both must be 0).
SELECT 'fact_loss'     AS view_name, COUNT(*) AS row_count FROM food_loss.fact_loss
UNION ALL SELECT 'dim_country',   COUNT(*) FROM food_loss.dim_country
UNION ALL SELECT 'dim_commodity', COUNT(*) FROM food_loss.dim_commodity
UNION ALL SELECT 'dim_stage',     COUNT(*) FROM food_loss.dim_stage
UNION ALL SELECT 'dim_method',    COUNT(*) FROM food_loss.dim_method
UNION ALL SELECT 'dim_year',      COUNT(*) FROM food_loss.dim_year
UNION ALL SELECT 'facts without a stage match', COUNT(*)
          FROM food_loss.fact_loss f
          LEFT JOIN food_loss.dim_stage d ON d.stage_key = f.stage_key
          WHERE d.stage_key IS NULL
UNION ALL SELECT 'countries without a region', COUNT(*)
          FROM food_loss.dim_country WHERE region = 'Unassigned';
