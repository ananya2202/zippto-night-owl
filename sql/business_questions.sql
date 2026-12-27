-- ============================================================================
-- Zippto Night Owl: All 12 Business Questions (SQLite / ANSI-style SQL)
-- Database: data/processed/zippto.db
--
-- Official definitions (data/questions.md & data/cost_sheet.json):
--   * Night = 00:00:00 to 03:59:59 IST (hour_ist IN (0, 1, 2, 3)).
--   * Day   = everything else (hour_ist NOT IN (0, 1, 2, 3)).
--   * Since launch = order placed on or after 2026-09-28 00:00:00 IST.
--   * Cleaned delivered orders: deduplicated by order_id (after city & IST fix),
--     test orders excluded, status = 'DELIVERED', refunds linked by base_order_id.
--   * Net revenue = 0.22 * (gmv - discount) + delivery_fee.
--   * Packaging cost = 7.0 INR/order. Rider cost from cost_rider_by_hour.
--   * Night store cost = 2,300 INR per night-enabled store per night since launch,
--     including store-nights with zero orders (16 stores x 56 nights = 896).
-- ============================================================================


-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
-- [Q1]
SELECT
    COUNT(*) AS delivered_orders_all_16_weeks
FROM orders_delivered_clean;


-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
-- [Q2]
SELECT
    RANK() OVER (ORDER BY SUM(gmv - refund_amount) DESC) AS city_rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv,
    ROUND(SUM(gmv - refund_amount), 2) AS net_gmv
FROM orders_delivered_clean
WHERE is_since_launch = 1
GROUP BY city
ORDER BY net_gmv DESC;


-- Q3: What share of orders since launch are night orders (%)?
-- [Q3]
SELECT
    SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(
        100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(*),
        2
    ) AS night_order_share_pct
FROM orders_delivered_clean
WHERE is_since_launch = 1;


-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
-- [Q4]
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS segment,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(AVG(gmv), 2) AS aov_gmv
FROM orders_delivered_clean
WHERE is_since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;


-- Q5: What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?
-- [Q5]
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS segment,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    COUNT(*) AS total_orders,
    ROUND(
        100.0 * SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) / COUNT(*),
        2
    ) AS on_time_pct
FROM orders_delivered_clean
WHERE is_since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;


-- Q6: What is the contribution margin per order for night and for day orders since launch
--     (net revenue after discounts, minus rider cost, packaging and night store cost,
--     including store-nights with no orders)?
-- [Q6]
WITH order_economics AS (
    SELECT
        o.is_night,
        o.order_id,
        (0.22 * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        r.rider_cost_per_order AS rider_cost,
        7.0 AS packaging_cost
    FROM orders_delivered_clean o
    INNER JOIN cost_rider_by_hour r
        ON o.hour_ist = r.hour
    WHERE o.is_since_launch = 1
),
total_night_store_cost AS (
    -- Every (night-enabled store x post-launch date), including zero-order store-nights
    SELECT
        COUNT(*) * 2300.0 AS fixed_night_store_cost,
        COUNT(*) AS store_nights
    FROM store_night_grid
)
SELECT
    CASE WHEN oe.is_night = 1 THEN 'Night' ELSE 'Day' END AS segment,
    COUNT(*) AS orders,
    ROUND(SUM(oe.net_revenue), 2) AS net_revenue,
    ROUND(SUM(oe.rider_cost), 2) AS rider_cost,
    ROUND(SUM(oe.packaging_cost), 2) AS packaging_cost,
    ROUND(CASE WHEN oe.is_night = 1 THEN tsc.fixed_night_store_cost ELSE 0.0 END, 2) AS night_store_cost,
    ROUND(
        SUM(oe.net_revenue - oe.rider_cost - oe.packaging_cost)
        - CASE WHEN oe.is_night = 1 THEN tsc.fixed_night_store_cost ELSE 0.0 END,
        2
    ) AS total_contribution_margin,
    ROUND(
        (
            SUM(oe.net_revenue - oe.rider_cost - oe.packaging_cost)
            - CASE WHEN oe.is_night = 1 THEN tsc.fixed_night_store_cost ELSE 0.0 END
        ) / COUNT(*),
        2
    ) AS contribution_margin_per_order
FROM order_economics oe
CROSS JOIN total_night_store_cost tsc
GROUP BY oe.is_night, tsc.fixed_night_store_cost
ORDER BY oe.is_night DESC;


-- Q7: Which city has the most negative contribution margin per night order?
-- [Q7]
WITH city_night_orders AS (
    SELECT
        o.city,
        COUNT(*) AS night_orders,
        SUM(0.22 * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        SUM(r.rider_cost_per_order) AS rider_cost,
        SUM(7.0) AS packaging_cost
    FROM orders_delivered_clean o
    INNER JOIN cost_rider_by_hour r
        ON o.hour_ist = r.hour
    WHERE o.is_since_launch = 1
      AND o.is_night = 1
    GROUP BY o.city
),
city_store_nights AS (
    -- Complete grid ensures zero-order store-nights are included per city
    SELECT
        city,
        COUNT(*) AS store_nights,
        COUNT(*) * 2300.0 AS night_store_cost
    FROM store_night_grid
    GROUP BY city
)
SELECT
    cno.city,
    cno.night_orders,
    csn.store_nights,
    ROUND(csn.night_store_cost, 2) AS night_store_cost,
    ROUND(cno.net_revenue - cno.rider_cost - cno.packaging_cost - csn.night_store_cost, 2) AS total_night_cm,
    ROUND((cno.net_revenue - cno.rider_cost - cno.packaging_cost - csn.night_store_cost) / cno.night_orders, 2) AS cm_per_night_order
FROM city_night_orders cno
INNER JOIN city_store_nights csn
    ON cno.city = csn.city
ORDER BY cm_per_night_order ASC;


-- Q8: What is the night repeat rate: of customers with at least one night order since launch,
--     what % placed 2 or more?
-- [Q8]
WITH customer_night_counts AS (
    SELECT
        customer_id,
        COUNT(*) AS night_order_count
    FROM orders_delivered_clean
    WHERE is_since_launch = 1
      AND is_night = 1
    GROUP BY customer_id
)
SELECT
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    COUNT(*) AS total_night_customers,
    ROUND(
        100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*),
        2
    ) AS night_repeat_rate_pct
FROM customer_night_counts;


-- Q9: What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?
-- [Q9]
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS segment,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
FROM orders_delivered_clean
WHERE is_since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;


-- Q10: How many duplicate order rows did you remove?
--      (Deduplicating by order_id after city & timestamp normalization removes 3,702 rows:
--       3,685 non-test + 17 test. Filtering test orders first would remove 3,685 duplicates.)
-- [Q10]
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed,
    SUM(CASE WHEN is_test = 0 THEN 1 ELSE 0 END)
        - COUNT(DISTINCT CASE WHEN is_test = 0 THEN order_id END) AS non_test_duplicate_rows_removed
FROM orders_raw;


-- Q11: How many raw rows have timestamps stamped in UTC?
-- [Q11]
SELECT
    COUNT(*) AS utc_raw_rows,
    SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS legacy_pos_rows,
    SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END) AS trailing_z_rows
FROM orders_raw
WHERE source_system = 'legacy_pos'
   OR created_at LIKE '%Z';


-- Q12: Experiment: how many night orders per assigned user did the free-delivery group
--      and the control group place since launch, and what is the % lift?
-- [Q12]
WITH group_users AS (
    SELECT
        experiment_group,
        COUNT(DISTINCT customer_id) AS assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
group_night_orders AS (
    SELECT
        e.experiment_group,
        COUNT(o.order_id) AS night_orders,
        COUNT(DISTINCT o.customer_id) AS night_buyers
    FROM experiment_assignment e
    LEFT JOIN orders_delivered_clean o
        ON e.customer_id = o.customer_id
       AND o.is_since_launch = 1
       AND o.is_night = 1
    GROUP BY e.experiment_group
),
metrics AS (
    SELECT
        u.experiment_group,
        u.assigned_users,
        g.night_buyers,
        g.night_orders,
        1.0 * g.night_orders / u.assigned_users AS night_orders_per_user
    FROM group_users u
    INNER JOIN group_night_orders g
        ON u.experiment_group = g.experiment_group
)
SELECT
    m.experiment_group,
    m.assigned_users,
    m.night_buyers,
    m.night_orders,
    ROUND(m.night_orders_per_user, 4) AS night_orders_per_user,
    ROUND(
        100.0 * (
            m.night_orders_per_user
            - (SELECT night_orders_per_user FROM metrics WHERE experiment_group = 'control')
        ) / (SELECT night_orders_per_user FROM metrics WHERE experiment_group = 'control'),
        2
    ) AS pct_lift_vs_control
FROM metrics m
ORDER BY m.experiment_group DESC;
