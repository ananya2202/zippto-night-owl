"""
M2 - Unit Economics & Contribution Margin Engine for Zippto Night Owl.

Implements exact cost_sheet.json and cost_rider_by_hour.csv formulas:
    net_revenue = gross_margin_on_goods * (gmv - discount) + delivery_fee
    contribution_margin_before_store = net_revenue - rider_cost - packaging_cost
    night_store_cost = 2300 INR per night-enabled store per night (00:00-03:59 IST)
                       since launch (2026-09-28 to 2026-11-22), INCLUDING store-nights
                       with zero orders.

Also computes refund-adjusted sensitivity so analysts can see both exact
cost_sheet.json figures and post-refund downside.

Usage:
    python src/metrics.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data"
PROC_DIR = RAW_DIR / "processed"
OUT_DIR = PROC_DIR / "unit_economics"


def load_cost_config() -> tuple[dict, pd.DataFrame]:
    with open(RAW_DIR / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)
    rider_costs = pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv")
    return cost_sheet, rider_costs


def compute_unit_economics() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cost_sheet, rider_costs = load_cost_config()
    stores = pd.read_csv(RAW_DIR / "stores.csv")
    orders = pd.read_parquet(PROC_DIR / "orders_delivered_clean.parquet")

    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    pkg_cost = float(cost_sheet["packaging_cost_per_order"])
    store_cost_per_night = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

    # Join rider cost by IST hour
    orders = orders.merge(
        rider_costs.rename(columns={"hour": "hour_ist", "rider_cost_per_order": "rider_cost"}),
        on="hour_ist",
        how="left",
        validate="many_to_one",
    )
    assert orders["rider_cost"].notna().all(), "Missing rider cost for some hour_ist."

    # Order-level unit economics (exact cost_sheet.json spec)
    orders["net_revenue"] = gm_rate * (orders["gmv"] - orders["discount"]) + orders["delivery_fee"]
    orders["packaging_cost"] = pkg_cost
    orders["cm_before_store"] = orders["net_revenue"] - orders["rider_cost"] - orders["packaging_cost"]

    # Refund-adjusted sensitivity (two views: margin-on-goods lost vs full refund absorbed)
    orders["net_revenue_post_refund_margin"] = (
        gm_rate * (orders["gmv"] - orders["discount"] - orders["refund_amount"])
        + orders["delivery_fee"]
    )
    orders["cm_before_store_post_refund_margin"] = (
        orders["net_revenue_post_refund_margin"] - orders["rider_cost"] - orders["packaging_cost"]
    )
    orders["cm_before_store_post_full_refund"] = (
        orders["cm_before_store"] - orders["refund_amount"]
    )

    # Filter to since launch (Week 9 - Week 16)
    sl = orders.loc[orders["is_since_launch"]].copy()
    sl_dates = sorted(sl["order_date_ist"].unique())
    night_stores = stores.loc[stores["night_enabled"], ["store_id", "city"]].copy()

    # Complete Cartesian grid of night-enabled stores x post-launch dates
    store_night_grid = (
        night_stores.assign(_k=1)
        .merge(pd.DataFrame({"order_date_ist": sl_dates, "_k": 1}), on="_k")
        .drop(columns=["_k"])
    )
    actual_night_sn = (
        sl.loc[sl["is_night"]]
        .groupby(["store_id", "order_date_ist"], as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_net_revenue=("net_revenue", "sum"),
            night_cm_before_store=("cm_before_store", "sum"),
        )
    )
    store_night = store_night_grid.merge(
        actual_night_sn, on=["store_id", "order_date_ist"], how="left"
    )
    store_night["night_orders"] = store_night["night_orders"].fillna(0).astype(int)
    store_night["night_gmv"] = store_night["night_gmv"].fillna(0.0)
    store_night["night_net_revenue"] = store_night["night_net_revenue"].fillna(0.0)
    store_night["night_cm_before_store"] = store_night["night_cm_before_store"].fillna(0.0)
    store_night["store_night_fixed_cost"] = store_cost_per_night
    store_night["is_zero_order_night"] = store_night["night_orders"] == 0
    store_night["store_night_cm"] = (
        store_night["night_cm_before_store"] - store_night["store_night_fixed_cost"]
    )
    store_night["week_num"] = (
        ((pd.to_datetime(store_night["order_date_ist"]) - pd.Timestamp("2026-08-03")).dt.days // 7) + 1
    ).astype(int)

    # Order-level allocated store cost (for non-zero store-nights only; zero-order nights tracked in store_night!)
    sn_cost_per_order = store_night.loc[~store_night["is_zero_order_night"], ["store_id", "order_date_ist", "night_orders"]].copy()
    sn_cost_per_order["night_store_cost_alloc"] = store_cost_per_night / sn_cost_per_order["night_orders"]
    orders = orders.merge(
        sn_cost_per_order[["store_id", "order_date_ist", "night_store_cost_alloc"]],
        on=["store_id", "order_date_ist"],
        how="left",
    )
    orders["night_store_cost_alloc"] = np.where(
        orders["is_since_launch"] & orders["is_night"],
        orders["night_store_cost_alloc"].fillna(0.0),
        0.0,
    )
    orders["cm_order_alloc"] = orders["cm_before_store"] - orders["night_store_cost_alloc"]

    # Re-slice since launch with allocated costs attached
    sl = orders.loc[orders["is_since_launch"]].copy()

    # Save enriched order-level table & store-night grid
    orders.to_parquet(PROC_DIR / "orders_delivered_enriched.parquet", index=False)
    store_night.to_csv(OUT_DIR / "store_night_economics.csv", index=False)

    # Total fixed night store cost (including zero-order nights)
    total_store_nights = len(store_night)
    zero_order_nights = int(store_night["is_zero_order_night"].sum())
    total_night_store_cost = float(store_night["store_night_fixed_cost"].sum())

    # 1. Night vs Day summary (exact full store-night cost included for Night)
    nd_rows = []
    for is_night_val, label in [(True, "Night"), (False, "Day")]:
        sub = sl.loc[sl["is_night"] == is_night_val]
        n = len(sub)
        fixed_cost = total_night_store_cost if is_night_val else 0.0
        cm_total = float(sub["cm_before_store"].sum()) - fixed_cost
        cm_ref_margin = float(sub["cm_before_store_post_refund_margin"].sum()) - fixed_cost
        cm_ref_full = float(sub["cm_before_store_post_full_refund"].sum()) - fixed_cost
        nd_rows.append({
            "segment": label,
            "orders": n,
            "gmv": round(float(sub["gmv"].sum()), 2),
            "discount": round(float(sub["discount"].sum()), 2),
            "delivery_fee": round(float(sub["delivery_fee"].sum()), 2),
            "refund_amount": round(float(sub["refund_amount"].sum()), 2),
            "net_gmv": round(float(sub["net_gmv"].sum()), 2),
            "net_revenue": round(float(sub["net_revenue"].sum()), 2),
            "rider_cost": round(float(sub["rider_cost"].sum()), 2),
            "packaging_cost": round(float(sub["packaging_cost"].sum()), 2),
            "night_store_cost": round(fixed_cost, 2),
            "cm_before_store_total": round(float(sub["cm_before_store"].sum()), 2),
            "cm_before_store_per_order": round(float(sub["cm_before_store"].sum()) / n, 2),
            "cm_total": round(cm_total, 2),
            "cm_per_order": round(cm_total / n, 2),
            "cm_per_order_refund_margin_adj": round(cm_ref_margin / n, 2),
            "cm_per_order_full_refund_adj": round(cm_ref_full / n, 2),
            "aov": round(float(sub["gmv"].sum()) / n, 2),
            "on_time_pct": round(float(sub["is_on_time"].mean()) * 100, 2),
            "refund_rate_pct": round(float(sub["refund_amount"].sum() / sub["gmv"].sum()) * 100, 2),
        })
    nd_df = pd.DataFrame(nd_rows)
    nd_df.to_csv(OUT_DIR / "night_vs_day_economics.csv", index=False)

    # 2. City x Night/Day summary (including ALL zero-order store-nights per city!)
    city_store_cost = (
        store_night.groupby("city", as_index=False)
        .agg(
            store_nights=("store_id", "count"),
            zero_order_nights=("is_zero_order_night", "sum"),
            night_store_cost=("store_night_fixed_cost", "sum"),
        )
    )
    city_nd = (
        sl.groupby(["city", "is_night"], as_index=False)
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
            cm_before_store_ref_margin=("cm_before_store_post_refund_margin", "sum"),
            on_time_orders=("is_on_time", "sum"),
        )
    )
    city_nd["segment"] = np.where(city_nd["is_night"], "Night", "Day")
    city_nd = city_nd.merge(city_store_cost, on="city", how="left")
    city_nd["night_store_cost"] = np.where(city_nd["is_night"], city_nd["night_store_cost"], 0.0)
    city_nd["store_nights"] = np.where(city_nd["is_night"], city_nd["store_nights"], 0)
    city_nd["zero_order_nights"] = np.where(city_nd["is_night"], city_nd["zero_order_nights"], 0)
    city_nd["cm_total"] = city_nd["cm_before_store"] - city_nd["night_store_cost"]
    city_nd["cm_per_order"] = city_nd["cm_total"] / city_nd["orders"]
    city_nd["cm_before_store_per_order"] = city_nd["cm_before_store"] / city_nd["orders"]
    city_nd["cm_per_order_ref_margin_adj"] = (
        city_nd["cm_before_store_ref_margin"] - city_nd["night_store_cost"]
    ) / city_nd["orders"]
    city_nd["aov"] = city_nd["gmv"] / city_nd["orders"]
    city_nd["on_time_pct"] = city_nd["on_time_orders"] / city_nd["orders"] * 100
    city_nd["refund_rate_pct"] = city_nd["refund_amount"] / city_nd["gmv"] * 100
    city_nd["night_store_cost_per_order"] = city_nd["night_store_cost"] / city_nd["orders"]
    city_nd = city_nd.sort_values(["segment", "cm_per_order"]).drop(columns=["is_night"])
    city_nd.to_csv(OUT_DIR / "city_unit_economics.csv", index=False)

    # 3. Hourly (0-23 IST) unit economics since launch
    # Spread each night store's 2300/night evenly across the 4 night hours (575/store/hr)
    hourly_fixed_night_cost = total_night_store_cost / 4.0
    hourly = (
        sl.groupby(["hour_ist", "hour_band", "is_night"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
            refund_amount=("refund_amount", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            cm_before_store=("cm_before_store", "sum"),
            alloc_store_cost=("night_store_cost_alloc", "sum"),
            on_time_orders=("is_on_time", "sum"),
        )
        .sort_values("hour_ist")
    )
    hourly["even_night_store_cost"] = np.where(hourly["is_night"], hourly_fixed_night_cost, 0.0)
    hourly["cm_even_split_total"] = hourly["cm_before_store"] - hourly["even_night_store_cost"]
    hourly["cm_even_split_per_order"] = hourly["cm_even_split_total"] / hourly["orders"]
    hourly["cm_before_store_per_order"] = hourly["cm_before_store"] / hourly["orders"]
    hourly["aov"] = hourly["gmv"] / hourly["orders"]
    hourly["on_time_pct"] = hourly["on_time_orders"] / hourly["orders"] * 100
    hourly["refund_rate_pct"] = hourly["refund_amount"] / hourly["gmv"] * 100
    hourly.to_csv(OUT_DIR / "hourly_unit_economics.csv", index=False)

    # 4. Hour-band unit economics since launch
    hb = (
        hourly.groupby(["hour_band", "is_night"], as_index=False)
        .agg(
            orders=("orders", "sum"),
            gmv=("gmv", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            even_night_store_cost=("even_night_store_cost", "sum"),
            cm_before_store=("cm_before_store", "sum"),
            cm_total=("cm_even_split_total", "sum"),
            refund_amount=("refund_amount", "sum"),
            on_time_orders=("on_time_orders", "sum"),
        )
        .sort_values("hour_band")
    )
    hb["cm_before_store_per_order"] = hb["cm_before_store"] / hb["orders"]
    hb["cm_per_order"] = hb["cm_total"] / hb["orders"]
    hb["aov"] = hb["gmv"] / hb["orders"]
    hb["on_time_pct"] = hb["on_time_orders"] / hb["orders"] * 100
    hb["refund_rate_pct"] = hb["refund_amount"] / hb["gmv"] * 100
    hb.to_csv(OUT_DIR / "hour_band_unit_economics.csv", index=False)

    # 5. Store-level night summary
    store_summary = (
        store_night.groupby(["store_id", "city"], as_index=False)
        .agg(
            store_nights=("order_date_ist", "count"),
            zero_order_nights=("is_zero_order_night", "sum"),
            night_orders=("night_orders", "sum"),
            night_gmv=("night_gmv", "sum"),
            night_net_revenue=("night_net_revenue", "sum"),
            night_cm_before_store=("night_cm_before_store", "sum"),
            night_store_cost=("store_night_fixed_cost", "sum"),
            night_cm_total=("store_night_cm", "sum"),
        )
    )
    store_summary["orders_per_store_night"] = store_summary["night_orders"] / store_summary["store_nights"]
    store_summary["cm_per_order"] = store_summary["night_cm_total"] / store_summary["night_orders"]
    store_summary = store_summary.sort_values("cm_per_order")
    store_summary.to_csv(OUT_DIR / "store_night_summary.csv", index=False)

    # Print key tables for review
    print("=== STORE-NIGHT COVERAGE ===")
    print(f"Post-launch dates: {len(sl_dates)} ({sl_dates[0]} to {sl_dates[-1]})")
    print(f"Night-enabled stores: {len(night_stores)}")
    print(f"Total store-nights: {total_store_nights}")
    print(f"Zero-order store-nights: {zero_order_nights}")
    print(f"Total night store cost (INR): {total_night_store_cost:,.2f}")
    print(f"Unallocated cost from zero-order nights (INR): {zero_order_nights * store_cost_per_night:,.2f}")
    print(f"Sum of order-level allocated store cost (INR): {sl['night_store_cost_alloc'].sum():,.2f}")

    print("\n=== NIGHT vs DAY UNIT ECONOMICS (SINCE LAUNCH) ===")
    print(nd_df.to_string(index=False))

    print("\n=== CITY x NIGHT ECONOMICS (SINCE LAUNCH) ===")
    print(city_nd.loc[city_nd["segment"] == "Night", [
        "city", "orders", "store_nights", "zero_order_nights", "aov",
        "cm_before_store_per_order", "night_store_cost_per_order",
        "cm_per_order", "cm_total", "cm_per_order_ref_margin_adj", "on_time_pct", "refund_rate_pct"
    ]].round(2).to_string(index=False))

    print("\n=== CITY x DAY ECONOMICS (SINCE LAUNCH) ===")
    print(city_nd.loc[city_nd["segment"] == "Day", [
        "city", "orders", "aov", "cm_before_store_per_order", "cm_per_order",
        "cm_total", "on_time_pct", "refund_rate_pct"
    ]].round(2).to_string(index=False))

    print("\n=== NIGHT HOUR-BY-HOUR (00-03 IST, even ₹575/store/hr fixed cost) ===")
    print(hourly.loc[hourly["is_night"], [
        "hour_ist", "orders", "aov", "net_revenue", "rider_cost",
        "cm_before_store_per_order", "cm_even_split_per_order", "cm_even_split_total", "on_time_pct", "refund_rate_pct"
    ]].round(2).to_string(index=False))

    print("\n=== HOUR BAND SUMMARY ===")
    print(hb[[
        "hour_band", "orders", "aov", "cm_before_store_per_order", "even_night_store_cost",
        "cm_per_order", "cm_total", "on_time_pct", "refund_rate_pct"
    ]].round(2).to_string(index=False))

    print("\n=== WORST / BEST NIGHT STORES ===")
    print(store_summary[[
        "store_id", "city", "night_orders", "zero_order_nights", "orders_per_store_night",
        "cm_per_order", "night_cm_total"
    ]].round(2).to_string(index=False))

    # Break-even orders per store-night check
    summary = {
        "post_launch_dates_count": len(sl_dates),
        "night_enabled_stores": len(night_stores),
        "total_store_nights": total_store_nights,
        "zero_order_store_nights": zero_order_nights,
        "total_night_store_cost_inr": total_night_store_cost,
        "night_vs_day": nd_rows,
    }
    with open(OUT_DIR / "unit_economics_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    return summary


if __name__ == "__main__":
    compute_unit_economics()
