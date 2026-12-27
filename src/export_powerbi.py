"""
M5 - Export clean, star-schema CSV tables optimized for Power BI Desktop.

Outputs (written to powerbi_data/):
    - fact_orders_since_launch.csv   (173,726 rows, post-launch delivered orders)
    - fact_store_nights.csv          (896 rows, every night-enabled store x night)
    - dim_date.csv                   (56 rows, post-launch calendar dates)
    - dim_hour.csv                   (24 rows, IST hours 0-23 + rider & store costs)
    - dim_city.csv                   (4 rows)
    - dim_store.csv                  (28 rows)
    - dim_experiment_users.csv       (8 rows, city x experiment_group assigned users)
    - fact_weekly_experiment.csv     (8 rows, W9-W16 lift, CIs & p-values)
    - fact_daily_city_night.csv      (224 rows, date x city night trend)

Note: Keeping fact_orders_since_launch lean lets Power BI import in seconds
and guarantees zero Power Query cleanup errors.

Usage:
    python src/export_powerbi.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data"
PROC_DIR = RAW_DIR / "processed"
OUT_DIR = ROOT / "powerbi_data"


def export_powerbi_tables() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    orders = pd.read_parquet(PROC_DIR / "orders_delivered_enriched.parquet")
    stores = pd.read_csv(RAW_DIR / "stores.csv")
    customers = pd.read_csv(RAW_DIR / "customers.csv")
    experiment = pd.read_csv(RAW_DIR / "experiment_assignment.csv")
    cost_rider = pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv")
    store_night = pd.read_csv(PROC_DIR / "unit_economics" / "store_night_economics.csv")
    weekly_exp = pd.read_csv(PROC_DIR / "experiment" / "weekly_experiment_effects.csv")

    # 1. Fact: Post-launch delivered orders (lean, clean types)
    sl = orders.loc[orders["is_since_launch"]].copy()
    fact_orders = sl[[
        "order_id",
        "customer_id",
        "store_id",
        "city",
        "order_date_ist",
        "hour_ist",
        "week_num",
        "experiment_group",
        "is_night",
        "is_on_time",
        "is_refunded",
        "gmv",
        "discount",
        "delivery_fee",
        "refund_amount",
        "net_gmv",
        "net_revenue",
        "rider_cost",
        "packaging_cost",
        "cm_before_store",
        "promised_minutes",
        "delivered_minutes",
    ]].copy()
    fact_orders["segment"] = fact_orders["is_night"].map({True: "Night", False: "Day"})
    fact_orders["is_night"] = fact_orders["is_night"].astype(int)
    fact_orders["is_on_time"] = fact_orders["is_on_time"].astype(int)
    fact_orders["is_refunded"] = fact_orders["is_refunded"].astype(int)
    fact_orders.to_csv(OUT_DIR / "fact_orders_since_launch.csv", index=False)

    # 2. Fact: Complete store-night grid (896 rows, incl. zero-order nights)
    fact_store_nights = store_night[[
        "store_id",
        "city",
        "order_date_ist",
        "week_num",
        "night_orders",
        "night_gmv",
        "night_net_revenue",
        "night_cm_before_store",
        "store_night_fixed_cost",
        "store_night_cm",
        "is_zero_order_night",
    ]].copy()
    fact_store_nights["is_zero_order_night"] = fact_store_nights["is_zero_order_night"].astype(int)
    fact_store_nights.to_csv(OUT_DIR / "fact_store_nights.csv", index=False)

    # 3. Dim: Date (56 post-launch dates)
    dates = pd.DataFrame({"order_date_ist": sorted(sl["order_date_ist"].unique())})
    dt = pd.to_datetime(dates["order_date_ist"])
    dates["week_num"] = ((dt - pd.Timestamp("2026-08-03")).dt.days // 7) + 1
    dates["exp_week"] = dates["week_num"] - 8
    dates["week_label"] = "W" + dates["week_num"].astype(str)
    dates["day_name"] = dt.dt.day_name()
    dates["day_of_week_num"] = dt.dt.dayofweek + 1  # 1=Mon..7=Sun
    dates["is_weekend"] = (dt.dt.dayofweek >= 5).astype(int)
    dates.to_csv(OUT_DIR / "dim_date.csv", index=False)

    # 4. Dim: Hour (0-23 IST)
    def hour_band(h: int) -> str:
        if h <= 3:
            return "00-03 Night"
        if h <= 5:
            return "04-05 Early Morning"
        if h <= 11:
            return "06-11 Morning"
        if h <= 16:
            return "12-16 Afternoon"
        if h <= 21:
            return "17-21 Evening"
        return "22-23 Late Evening"

    dim_hour = cost_rider.rename(columns={"hour": "hour_ist"}).copy()
    dim_hour["hour_label"] = dim_hour["hour_ist"].map(lambda h: f"{h:02d}:00")
    dim_hour["hour_band"] = dim_hour["hour_ist"].map(hour_band)
    dim_hour["is_night"] = (dim_hour["hour_ist"] <= 3).astype(int)
    dim_hour["segment"] = dim_hour["is_night"].map({1: "Night", 0: "Day"})
    dim_hour["even_fixed_store_cost_per_store_hr"] = dim_hour["is_night"].map({1: 575.0, 0: 0.0})
    dim_hour.to_csv(OUT_DIR / "dim_hour.csv", index=False)

    # 5. Dim: City (4 rows)
    dim_city = pd.DataFrame({
        "city": ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"],
        "city_tier": ["Tier A (Near Break-Even)", "Tier A (Near Break-Even)", "Tier B (Deep Loss)", "Tier B (Deep Loss)"],
    })
    dim_city.to_csv(OUT_DIR / "dim_city.csv", index=False)

    # 6. Dim: Store (28 rows)
    dim_store = stores.copy()
    dim_store["night_enabled"] = dim_store["night_enabled"].astype(int)
    dim_store.to_csv(OUT_DIR / "dim_store.csv", index=False)

    # 7. Dim: Experiment assigned users by City x Group (8 rows)
    # Lets Power BI compute exact Orders/Assigned User even under City slicers!
    cust_exp = customers.merge(experiment, on="customer_id", how="inner")
    dim_exp_users = (
        cust_exp.groupby(["city", "experiment_group"], as_index=False)
        .agg(assigned_users=("customer_id", "nunique"))
    )
    dim_exp_users.to_csv(OUT_DIR / "dim_experiment_users.csv", index=False)

    # 8. Fact: Weekly experiment effects (W9-W16)
    weekly_exp["week_label"] = "W" + weekly_exp["week_num"].astype(str)
    weekly_exp.to_csv(OUT_DIR / "fact_weekly_experiment.csv", index=False)

    # 9. Fact: Daily x City Night Summary (for clean trend charts)
    daily_city_night = (
        sl.loc[sl["is_night"]]
        .groupby(["order_date_ist", "city", "week_num"], as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_cm_before_store=("cm_before_store", "sum"),
        )
    )
    daily_city_night.to_csv(OUT_DIR / "fact_daily_city_night.csv", index=False)

    print("Exported Power BI CSVs to:", OUT_DIR)
    for p in sorted(OUT_DIR.glob("*.csv")):
        size_mb = p.stat().st_size / (1024 * 1024)
        print(f"  {p.name:35s} {size_mb:6.2f} MB")


if __name__ == "__main__":
    export_powerbi_tables()
