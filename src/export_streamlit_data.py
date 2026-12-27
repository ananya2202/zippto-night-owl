"""
Build ultra-compact, 100%-exact aggregated data cubes in dashboard/data/
so dashboard/app.py runs blazing fast on Streamlit Community Cloud without
needing raw 37 MB CSVs committed to Git.

Usage:
    python src/export_streamlit_data.py
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data"
PROC_DIR = RAW_DIR / "processed"
OUT_DIR = ROOT / "dashboard" / "data"


def export_streamlit_cubes() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    orders = pd.read_parquet(PROC_DIR / "orders_delivered_enriched.parquet")
    customers = pd.read_csv(RAW_DIR / "customers.csv")
    experiment = pd.read_csv(RAW_DIR / "experiment_assignment.csv")
    store_night = pd.read_csv(PROC_DIR / "unit_economics" / "store_night_economics.csv")
    weekly_exp = pd.read_csv(PROC_DIR / "experiment" / "weekly_experiment_effects.csv")
    city_exp = pd.read_csv(PROC_DIR / "experiment" / "city_experiment_effects.csv")
    scenarios = pd.read_csv(PROC_DIR / "unit_economics" / "cfo_scenarios.csv")
    city_cf = pd.read_csv(PROC_DIR / "unit_economics" / "city_counterfactual_25fee.csv")

    sl = orders.loc[orders["is_since_launch"]].copy()

    # Helper hour band label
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

    sl["hour_band"] = sl["hour_ist"].map(hour_band)
    sl["segment"] = sl["is_night"].map({True: "Night", False: "Day"})

    # 1. Exact multidimensional cube: city x week_num x hour_ist x experiment_group
    cube = (
        sl.groupby(
            ["city", "week_num", "hour_ist", "hour_band", "is_night", "segment", "experiment_group"],
            as_index=False,
        )
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
            refund_amount=("refund_amount", "sum"),
            net_gmv=("net_gmv", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            cm_before_store=("cm_before_store", "sum"),
            on_time_orders=("is_on_time", "sum"),
            refunded_orders=("is_refunded", "sum"),
            promised_min_sum=("promised_minutes", "sum"),
            delivered_min_sum=("delivered_minutes", "sum"),
        )
    )
    cube["is_night"] = cube["is_night"].astype(int)
    cube.to_csv(OUT_DIR / "agg_orders_cube.csv", index=False)

    # 2. Exact store x week_num night-enabled summary (896 store-nights rolled up by week!)
    sn_week = (
        store_night.groupby(["store_id", "city", "week_num"], as_index=False)
        .agg(
            store_nights=("order_date_ist", "count"),
            zero_order_nights=("is_zero_order_night", "sum"),
            fixed_store_cost=("store_night_fixed_cost", "sum"),
        )
    )
    sn_week.to_csv(OUT_DIR / "agg_store_nights_week.csv", index=False)

    # 3. Exact night store x week x hour x experiment_group orders for drill-down!
    night_store_cube = (
        sl.loc[sl["is_night"]]
        .groupby(["store_id", "city", "week_num", "hour_ist", "experiment_group"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            cm_before_store=("cm_before_store", "sum"),
            refund_amount=("refund_amount", "sum"),
            on_time_orders=("is_on_time", "sum"),
        )
    )
    night_store_cube.to_csv(OUT_DIR / "agg_night_store_cube.csv", index=False)

    # 4. Exact night buyers (for exact repeat rate & conversion under City / Group filters!)
    night_buyers = (
        sl.loc[sl["is_night"]]
        .groupby(["customer_id", "city", "experiment_group"], as_index=False)
        .agg(night_orders=("order_id", "count"))
    )
    # Compact anonymised bucket table (no customer_ids needed on cloud!)
    nb_bucket = (
        night_buyers.assign(is_repeat=(night_buyers["night_orders"] >= 2).astype(int))
        .groupby(["city", "experiment_group"], as_index=False)
        .agg(
            night_buyers=("customer_id", "nunique"),
            repeat_night_buyers=("is_repeat", "sum"),
            night_orders=("night_orders", "sum"),
        )
    )
    nb_bucket.to_csv(OUT_DIR / "agg_night_buyers.csv", index=False)

    # 5. Daily trend cube (date x city x segment x experiment_group)
    daily_cube = (
        sl.groupby(["order_date_ist", "week_num", "city", "segment", "experiment_group"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            cm_before_store=("cm_before_store", "sum"),
            on_time_orders=("is_on_time", "sum"),
            refund_amount=("refund_amount", "sum"),
        )
    )
    daily_cube.to_csv(OUT_DIR / "agg_daily_cube.csv", index=False)

    # 6. Assigned users by city x experiment_group
    cust_exp = customers.merge(experiment, on="customer_id", how="inner")
    dim_exp_users = (
        cust_exp.groupby(["city", "experiment_group"], as_index=False)
        .agg(assigned_users=("customer_id", "nunique"))
    )
    dim_exp_users.to_csv(OUT_DIR / "dim_exp_users.csv", index=False)

    # 7. Copy pre-computed verified summary tables
    weekly_exp.to_csv(OUT_DIR / "weekly_experiment.csv", index=False)
    city_exp.to_csv(OUT_DIR / "city_experiment.csv", index=False)
    scenarios.to_csv(OUT_DIR / "cfo_scenarios.csv", index=False)
    city_cf.to_csv(OUT_DIR / "city_counterfactual_25fee.csv", index=False)

    # 8. Copy compact JSON summaries for Ask-the-Data & Q1-Q12 tab
    for src_name, dst_name in [
        ("cleaning_summary.json", "cleaning_summary.json"),
        ("sql_answers.json", "sql_answers.json"),
        ("experiment/experiment_summary.json", "experiment_summary.json"),
    ]:
        shutil.copy2(PROC_DIR / src_name, OUT_DIR / dst_name)

    # 9. Verify exact totals match
    assert int(cube["orders"].sum()) == 173726
    assert int(cube.loc[cube["is_night"] == 1, "orders"].sum()) == 29343
    assert int(sn_week["store_nights"].sum()) == 896
    assert int(dim_exp_users["assigned_users"].sum()) == 42000

    total_bytes = sum(p.stat().st_size for p in OUT_DIR.iterdir())
    print(f"Exported Streamlit cubes to {OUT_DIR} (total: {total_bytes / 1024:.1f} KB)")
    for p in sorted(OUT_DIR.iterdir()):
        print(f"  {p.name:35s} {p.stat().st_size / 1024:7.1f} KB")


if __name__ == "__main__":
    export_streamlit_cubes()
