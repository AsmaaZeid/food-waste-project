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


-- Q3: Middle East focus countries vs the rest of the world
-- Shows whether Jordan, Palestine, Egypt and Saudi Arabia lose a larger share
-- of food than other countries (regional aggregates excluded).
SELECT CASE
           WHEN co.country_name IN ('Jordan', 'Palestine', 'Egypt', 'Saudi Arabia')
           THEN 'Middle East (Jordan, Palestine, Egypt, Saudi Arabia)'
           ELSE 'Rest of the world'
       END                               AS region_group,
       COUNT(DISTINCT co.country_name)   AS countries,
       COUNT(*)                          AS records,
       ROUND(AVG(lr.loss_percentage), 2) AS avg_loss_pct
FROM food_loss.loss_record lr,
     food_loss.country     co
WHERE co.m49_code     = lr.m49_code
  AND co.is_aggregate = false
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