# M3 – The 12 Business Questions (SQL Answer Table)

All queries live in [`sql/business_questions.sql`](../sql/business_questions.sql) and are executed verbatim against `data/processed/zippto.db` by `src/build_db_and_sql.py` (every answer cross-checked against independent Pandas calculations).

| # | Question | Verified Answer | SQL Reference |
|---|---|---|---|
| **Q1** | Delivered orders after cleaning (all 16 weeks) | **316,981** | `[Q1]` in `sql/business_questions.sql` |
| **Q2** | Net GMV (GMV − refunds) by city since launch, ranked | #1 Bengaluru: ₹32,123,771.74 | #2 Mumbai: ₹29,164,027.49 | #3 Gurugram: ₹17,017,372.66 | #4 Hyderabad: ₹16,815,852.52 | `[Q2]` in `sql/business_questions.sql` |
| **Q3** | Night order share since launch (%) | **16.89%** (29,343 / 173,726) | `[Q3]` in `sql/business_questions.sql` |
| **Q4** | AOV (GMV) night vs day since launch | **Night: ₹475.08** · **Day: ₹575.30** | `[Q4]` in `sql/business_questions.sql` |
| **Q5** | On-time % night vs day since launch | **Night: 80.31%** · **Day: 66.58%** | `[Q5]` in `sql/business_questions.sql` |
| **Q6** | Contribution margin / order (incl. zero-order store-nights) | **Night: ₹-21.52** · **Day: ₹97.17** | `[Q6]` in `sql/business_questions.sql` |
| **Q7** | City with most negative CM per night order | **Hyderabad** (**₹-52.14** / order; ₹-263,896.17 total) | `[Q7]` in `sql/business_questions.sql` |
| **Q8** | Night repeat rate (2+ / 1+ night customers) | **85.72%** (7,687 / 8,968) | `[Q8]` in `sql/business_questions.sql` |
| **Q9** | Refund rate (refunded GMV % of GMV) night vs day | **Night: 2.72%** · **Day: 1.81%** | `[Q9]` in `sql/business_questions.sql` |
| **Q10** | Duplicate order rows removed | **3,702** (dedupe-first; 3,685 non-test + 17 test; only 1,133 exact row dups) | `[Q10]` in `sql/business_questions.sql` |
| **Q11** | Raw rows with timestamps stamped in UTC | **102,224** (`legacy_pos`, 100% ending in `Z`) | `[Q11]` in `sql/business_questions.sql` |
| **Q12** | Experiment: night orders / assigned user & % lift | **Free delivery: 0.7467** (15,754 / 21,098) · **Control: 0.6501** (13,589 / 20,902) · **Lift: +14.85%** | `[Q12]` in `sql/business_questions.sql` |

---

## Full SQL Queries

### Q1
```sql
SELECT
    COUNT(*) AS delivered_orders_all_16_weeks
FROM orders_delivered_clean;
```

### Q2
```sql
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
```

### Q3
```sql
SELECT
    SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(
        100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(*),
        2
    ) AS night_order_share_pct
FROM orders_delivered_clean
WHERE is_since_launch = 1;
```

### Q4
```sql
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS segment,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(AVG(gmv), 2) AS aov_gmv
FROM orders_delivered_clean
WHERE is_since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q5
```sql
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
```

### Q6
```sql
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
```

### Q7
```sql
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
```

### Q8
```sql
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
```

### Q9
```sql
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS segment,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(SUM(refund_amount), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
FROM orders_delivered_clean
WHERE is_since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q10
```sql
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed,
    SUM(CASE WHEN is_test = 0 THEN 1 ELSE 0 END)
        - COUNT(DISTINCT CASE WHEN is_test = 0 THEN order_id END) AS non_test_duplicate_rows_removed
FROM orders_raw;
```

### Q11
```sql
SELECT
    COUNT(*) AS utc_raw_rows,
    SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS legacy_pos_rows,
    SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END) AS trailing_z_rows
FROM orders_raw
WHERE source_system = 'legacy_pos'
   OR created_at LIKE '%Z';
```

### Q12
```sql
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
```
