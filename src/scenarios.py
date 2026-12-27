"""
M6 - CFO Counterfactual Decision Scenarios for Zippto Night Owl.

Evaluates concrete operational & pricing choices using actual unit economics
and control-group (no free delivery) margins from Weeks 9-16:
    * Scenario 0: Status quo (4 cities, 00-04 IST, 50% free delivery)
    * Scenario 1: End free delivery everywhere (all users pay ₹25 fee;
                  control-arm volume rate = steady-state W16 lift of 0%)
    * Scenario 2: End free delivery + Pause Hyderabad & Gurugram night ops
                  (keep Bengaluru & Mumbai 00-04 IST)
    * Scenario 3: End free delivery + Trim 03:00-04:00 IST (all 4 cities,
                  assuming proportional hourly store opex savings ₹575/store/hr)
    * Scenario 4: End free delivery + Trim 02:00-04:00 IST (all 4 cities)
    * Scenario 5: End free delivery + Bengaluru & Mumbai + 00:00-02:00 IST
    * Scenario 6: Shut down Night Owl completely

Also computes:
    - Control-arm (no free delivery) city-by-city Night CM & break-even volume
    - Weekday vs Weekend night volume check
    - Simple Day-vs-Night promised_minutes check (explains why Night on-time > Day!)

Usage:
    python src/scenarios.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROC_DIR = ROOT / "data" / "processed"
OUT_DIR = PROC_DIR / "unit_economics"


def run_scenarios() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    orders = pd.read_parquet(PROC_DIR / "orders_delivered_enriched.parquet")
    sl = orders.loc[orders["is_since_launch"]].copy()
    night = sl.loc[sl["is_night"]].copy()

    # Check promised_minutes distribution (explains Q5!)
    print("=== PROMISED MINUTES CHECK (WHY NIGHT ON-TIME > DAY) ===")
    print(pd.crosstab(sl["is_night"].map({True: "Night", False: "Day"}), sl["promised_minutes"], margins=True))
    print("Avg delivered_minutes Night vs Day:")
    print(sl.groupby("is_night")[["promised_minutes", "delivered_minutes"]].mean().round(2))

    # Store-night count: 4 stores/city x 56 nights = 224 store-nights/city (896 total)
    store_nights_per_city = 4 * 56
    cost_per_store_night = 2300.0
    cost_per_store_hour = cost_per_store_night / 4.0  # ₹575/store/hr

    # Control-arm ONLY (no free delivery, steady-state W16 = 0% lift!)
    ctrl = night.loc[night["experiment_group"] == "control"].copy()
    # Scale control volume to 100% of users (20,902 -> 42,000) to simulate "zero free delivery"
    scale_to_all = 42000.0 / 20902.0

    # Check exact control city-level unit economics scaled to 100% user base
    print("\n=== COUNTERFACTUAL: ALL USERS PAY ₹25 FEE (SCALED FROM CONTROL ARM) ===")
    city_cf = []
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        sub = ctrl.loc[ctrl["city"] == city]
        n_scaled = len(sub) * scale_to_all
        var_cm_po = float(sub["cm_before_store"].mean())
        fixed = store_nights_per_city * cost_per_store_night
        cm_total = n_scaled * var_cm_po - fixed
        orders_per_sn = n_scaled / store_nights_per_city
        be_orders_per_sn = cost_per_store_night / var_cm_po
        city_cf.append({
            "city": city,
            "ctrl_orders": len(sub),
            "projected_orders_100pct": round(n_scaled),
            "orders_per_store_night": round(orders_per_sn, 1),
            "breakeven_orders_per_sn": round(be_orders_per_sn, 1),
            "var_cm_per_order_25fee": round(var_cm_po, 2),
            "fixed_store_cost": fixed,
            "projected_cm_8wks": round(cm_total, 2),
            "projected_cm_per_order": round(cm_total / n_scaled, 2),
        })
    city_cf_df = pd.DataFrame(city_cf)
    print(city_cf_df.to_string(index=False))

    # Control-arm hour-by-hour scaled to 100% (assuming hourly store opex = ₹575/store/hr)
    print("\n=== COUNTERFACTUAL: HOUR-BY-HOUR (ALL USERS PAY ₹25 FEE) ===")
    hr_cf = []
    for hr in [0, 1, 2, 3]:
        sub = ctrl.loc[ctrl["hour_ist"] == hr]
        n_scaled = len(sub) * scale_to_all
        var_cm_po = float(sub["cm_before_store"].mean())
        fixed_hr = 16 * 56 * cost_per_store_hour
        cm_total = n_scaled * var_cm_po - fixed_hr
        hr_cf.append({
            "hour_ist": hr,
            "projected_orders": round(n_scaled),
            "var_cm_per_order": round(var_cm_po, 2),
            "fixed_cost_even_hr": fixed_hr,
            "projected_cm_8wks": round(cm_total, 2),
            "projected_cm_per_order": round(cm_total / n_scaled, 2),
        })
    print(pd.DataFrame(hr_cf).to_string(index=False))

    # City x Hour (₹25 fee, 100% users)
    print("\n=== COUNTERFACTUAL: CITY x HOUR (₹25 FEE, PRO-RATA ₹575/store/hr) ===")
    ch_rows = []
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        for hr in [0, 1, 2, 3]:
            sub = ctrl.loc[(ctrl["city"] == city) & (ctrl["hour_ist"] == hr)]
            n_scaled = len(sub) * scale_to_all
            var_cm = n_scaled * float(sub["cm_before_store"].mean())
            fixed_ch = store_nights_per_city * cost_per_store_hour
            ch_rows.append({"city": city, "hour_ist": hr, "orders": round(n_scaled), "cm_8wks": round(var_cm - fixed_ch, 0)})
    print(pd.DataFrame(ch_rows).pivot(index="city", columns="hour_ist", values="cm_8wks"))

    # Weekday vs Weekend check
    night["dow"] = pd.to_datetime(night["order_date_ist"]).dt.dayofweek
    night["is_weekend"] = night["dow"] >= 5
    print("\n=== WEEKDAY vs WEEKEND NIGHT ORDERS PER DAY ===")
    wd = night.groupby("is_weekend").agg(
        orders=("order_id", "count"),
        days=("order_date_ist", "nunique"),
        cm_before_store=("cm_before_store", "sum"),
    )
    wd["orders_per_day"] = wd["orders"] / wd["days"]
    print(wd.round(2))

    # Summary Scenario Table (8-week INR impact!)
    actual_cm = float(night["cm_before_store"].sum()) - 16 * 56 * cost_per_store_night

    def eval_scenario(name: str, cities: list[str], hours: list[int], store_cost_mode: str = "even_hr") -> dict:
        sub = ctrl.loc[ctrl["city"].isin(cities) & ctrl["hour_ist"].isin(hours)]
        n_scaled = len(sub) * scale_to_all
        var_cm = float(sub["cm_before_store"].sum()) * scale_to_all
        if store_cost_mode == "full_night":
            fixed = len(cities) * store_nights_per_city * cost_per_store_night
        else:
            fixed = len(cities) * store_nights_per_city * cost_per_store_hour * len(hours)
        cm = var_cm - fixed
        return {
            "scenario": name,
            "cities": ", ".join(cities),
            "hours_ist": f"{min(hours):02d}:00-{max(hours)+1:02d}:00",
            "projected_orders_8wks": round(n_scaled),
            "var_cm_8wks": round(var_cm, 2),
            "store_cost_8wks": round(fixed, 2),
            "net_cm_8wks": round(cm, 2),
            "annualized_cm": round(cm * (52 / 8), 2),
            "delta_vs_status_quo_8wks": round(cm - actual_cm, 2),
            "cm_per_order": round(cm / n_scaled, 2) if n_scaled else 0.0,
        }

    all_cities = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
    top_cities = ["Bengaluru", "Mumbai"]
    scenarios = [
        {
            "scenario": "S0: Status Quo (50% free delivery, 4 cities, 00-04)",
            "cities": "All 4",
            "hours_ist": "00:00-04:00",
            "projected_orders_8wks": len(night),
            "var_cm_8wks": round(float(night["cm_before_store"].sum()), 2),
            "store_cost_8wks": 16 * 56 * cost_per_store_night,
            "net_cm_8wks": round(actual_cm, 2),
            "annualized_cm": round(actual_cm * (52 / 8), 2),
            "delta_vs_status_quo_8wks": 0.0,
            "cm_per_order": round(actual_cm / len(night), 2),
        },
        eval_scenario("S1: End free delivery (4 cities, 00-04)", all_cities, [0, 1, 2, 3], "full_night"),
        eval_scenario("S2: End free delivery + BLR & MUM only (00-04)", top_cities, [0, 1, 2, 3], "full_night"),
        eval_scenario("S3: End free delivery + 00-03 only (4 cities)*", all_cities, [0, 1, 2], "even_hr"),
        eval_scenario("S4: End free delivery + 00-02 only (4 cities)*", all_cities, [0, 1], "even_hr"),
        eval_scenario("S5: End free delivery + BLR & MUM + 00-02*", top_cities, [0, 1], "even_hr"),
        eval_scenario("S6: End free delivery + BLR & MUM + 00-03*", top_cities, [0, 1, 2], "even_hr"),
        {
            "scenario": "S7: Shut down Night Owl completely",
            "cities": "None",
            "hours_ist": "—",
            "projected_orders_8wks": 0,
            "var_cm_8wks": 0.0,
            "store_cost_8wks": 0.0,
            "net_cm_8wks": 0.0,
            "annualized_cm": 0.0,
            "delta_vs_status_quo_8wks": round(-actual_cm, 2),
            "cm_per_order": 0.0,
        },
    ]
    scen_df = pd.DataFrame(scenarios)
    scen_df.to_csv(OUT_DIR / "cfo_scenarios.csv", index=False)
    city_cf_df.to_csv(OUT_DIR / "city_counterfactual_25fee.csv", index=False)

    print("\n=== CFO SCENARIO COMPARISON (*assumes hourly store opex scales at ₹575/store/hr) ===")
    print(scen_df[[
        "scenario", "projected_orders_8wks", "net_cm_8wks", "annualized_cm",
        "delta_vs_status_quo_8wks", "cm_per_order"
    ]].to_string(index=False))

    # Bonus #2 quick preview: weekly night order trend (W9-W16)
    wk_trend = (
        night.groupby(["week_num", "experiment_group"], as_index=False)
        .size()
        .pivot(index="week_num", columns="experiment_group", values="size")
    )
    wk_trend["total"] = wk_trend["control"] + wk_trend["free_delivery"]
    print("\n=== WEEKLY NIGHT ORDERS TREND (W9-W16) ===")
    print(wk_trend)

    out = {"scenarios": scenarios, "city_counterfactual_25fee": city_cf, "hourly_counterfactual_25fee": hr_cf}
    with open(OUT_DIR / "cfo_scenarios.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return out


if __name__ == "__main__":
    run_scenarios()
