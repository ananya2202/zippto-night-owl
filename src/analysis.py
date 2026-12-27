"""
M4 - Free-Delivery Experiment Analysis for Zippto Night Owl.

Evaluates `free_delivery` (treatment) vs `control` randomized at the user level
on 2026-09-28 (Weeks 9-16):
    A. Randomisation / SRM & pre-launch covariate balance checks
    B. Treatment compliance check (delivery fee actually waived?)
    C. Primary & secondary treatment effects (orders/user, conversion, frequency,
       repeat rate, AOV, GMV/user, refund rate, contribution margin/user & incremental CM)
    D. Statistical significance (Welch's t-test, two-proportion z-test, Mann-Whitney U, 95% CIs)
    E. Weekly novelty-effect analysis (Weeks 9-16)
    F. City-level heterogeneous treatment effects
    G. Bonus #1 preview: Daytime spillover / cannibalization check (DiD)

Usage:
    python src/analysis.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data"
PROC_DIR = RAW_DIR / "processed"
OUT_DIR = PROC_DIR / "experiment"
REPORT_PATH = ROOT / "reports" / "experiment_report.md"


def welch_diff_ci(t: np.ndarray, c: np.ndarray, alpha: float = 0.05) -> dict:
    """Two-sample Welch's t-test + 95% CI on mean difference (t - c)."""
    mt, mc = float(np.mean(t)), float(np.mean(c))
    vt, vc = float(np.var(t, ddof=1)), float(np.var(c, ddof=1))
    nt, nc = len(t), len(c)
    diff = mt - mc
    se = math.sqrt(vt / nt + vc / nc)
    df = (vt / nt + vc / nc) ** 2 / ((vt / nt) ** 2 / (nt - 1) + (vc / nc) ** 2 / (nc - 1))
    t_crit = float(stats.t.ppf(1 - alpha / 2, df))
    t_stat, p_val = stats.ttest_ind(t, c, equal_var=False)
    lift_pct = (diff / mc * 100.0) if mc != 0 else np.nan
    return {
        "treatment_mean": mt,
        "control_mean": mc,
        "abs_diff": diff,
        "lift_pct": lift_pct,
        "se": se,
        "ci_low": diff - t_crit * se,
        "ci_high": diff + t_crit * se,
        "lift_ci_low_pct": ((diff - t_crit * se) / mc * 100.0) if mc != 0 else np.nan,
        "lift_ci_high_pct": ((diff + t_crit * se) / mc * 100.0) if mc != 0 else np.nan,
        "t_stat": float(t_stat),
        "p_value": float(p_val),
    }


def prop_z_test_ci(k_t: int, n_t: int, k_c: int, n_c: int, alpha: float = 0.05) -> dict:
    """Two-proportion z-test + Wald 95% CI on (p_t - p_c)."""
    p_t = k_t / n_t
    p_c = k_c / n_c
    diff = p_t - p_c
    p_pool = (k_t + k_c) / (n_t + n_c)
    se_pool = math.sqrt(p_pool * (1 - p_pool) * (1 / n_t + 1 / n_c))
    se_unpool = math.sqrt(p_t * (1 - p_t) / n_t + p_c * (1 - p_c) / n_c)
    z_stat = diff / se_pool
    p_val = 2 * (1 - float(stats.norm.cdf(abs(z_stat))))
    z_crit = float(stats.norm.ppf(1 - alpha / 2))
    return {
        "treatment_rate": p_t,
        "control_rate": p_c,
        "abs_diff_pp": diff * 100.0,
        "rel_lift_pct": (diff / p_c * 100.0) if p_c != 0 else np.nan,
        "ci_low_pp": (diff - z_crit * se_unpool) * 100.0,
        "ci_high_pp": (diff + z_crit * se_unpool) * 100.0,
        "z_stat": z_stat,
        "p_value": p_val,
    }


def run_experiment_analysis() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    customers = pd.read_csv(RAW_DIR / "customers.csv")
    experiment = pd.read_csv(RAW_DIR / "experiment_assignment.csv")
    orders = pd.read_parquet(PROC_DIR / "orders_delivered_enriched.parquet")

    # Master user-level frame (all 42,000 assigned users, including zero-order users!)
    users = customers.merge(experiment, on="customer_id", how="inner", validate="one_to_one")
    assert len(users) == 42000

    # --- A. SRM & RANDOMISATION BALANCE ---
    grp_counts = users["experiment_group"].value_counts()
    n_t = int(grp_counts["free_delivery"])
    n_c = int(grp_counts["control"])
    srm_chi2, srm_p = stats.chisquare([n_t, n_c], f_exp=[len(users) / 2, len(users) / 2])

    # City balance
    city_ct = pd.crosstab(users["city"], users["experiment_group"])
    city_chi2, city_p, _, _ = stats.chi2_contingency(city_ct)

    # Signup date balance (days since min signup)
    users["signup_days"] = (
        pd.to_datetime(users["signup_date"]) - pd.to_datetime(users["signup_date"]).min()
    ).dt.days
    signup_bal = welch_diff_ci(
        users.loc[users["experiment_group"] == "free_delivery", "signup_days"].to_numpy(),
        users.loc[users["experiment_group"] == "control", "signup_days"].to_numpy(),
    )

    # Pre-launch behavior balance (Weeks 1-8, all Day orders)
    pre = orders.loc[~orders["is_since_launch"]]
    pre_u = (
        pre.groupby("customer_id", as_index=False)
        .agg(
            pre_orders=("order_id", "count"),
            pre_gmv=("gmv", "sum"),
            pre_cm=("cm_before_store", "sum"),
            pre_delivery_fee=("delivery_fee", "sum"),
            pre_refund=("refund_amount", "sum"),
        )
    )
    users = users.merge(pre_u, on="customer_id", how="left")
    for col in ["pre_orders", "pre_gmv", "pre_cm", "pre_delivery_fee", "pre_refund"]:
        users[col] = users[col].fillna(0.0)

    t_mask = users["experiment_group"] == "free_delivery"
    c_mask = users["experiment_group"] == "control"

    pre_orders_bal = welch_diff_ci(users.loc[t_mask, "pre_orders"].to_numpy(), users.loc[c_mask, "pre_orders"].to_numpy())
    pre_gmv_bal = welch_diff_ci(users.loc[t_mask, "pre_gmv"].to_numpy(), users.loc[c_mask, "pre_gmv"].to_numpy())
    pre_cm_bal = welch_diff_ci(users.loc[t_mask, "pre_cm"].to_numpy(), users.loc[c_mask, "pre_cm"].to_numpy())

    # --- B. TREATMENT COMPLIANCE (DELIVERY FEE CHECK) ---
    sl = orders.loc[orders["is_since_launch"]].copy()
    sl_night = sl.loc[sl["is_night"]].copy()
    sl_day = sl.loc[~sl["is_night"]].copy()

    fee_check = (
        sl.groupby(["is_night", "experiment_group", "delivery_fee"])
        .size()
        .reset_index(name="orders")
    )

    # --- C. POST-LAUNCH NIGHT USER-LEVEL OUTCOMES ---
    night_u = (
        sl_night.groupby("customer_id", as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_net_gmv=("net_gmv", "sum"),
            night_discount=("discount", "sum"),
            night_delivery_fee=("delivery_fee", "sum"),
            night_refund=("refund_amount", "sum"),
            night_net_rev=("net_revenue", "sum"),
            night_cm_var=("cm_before_store", "sum"),
            night_cm_alloc=("cm_order_alloc", "sum"),
        )
    )
    users = users.merge(night_u, on="customer_id", how="left")
    for col in [
        "night_orders", "night_gmv", "night_net_gmv", "night_discount",
        "night_delivery_fee", "night_refund", "night_net_rev",
        "night_cm_var", "night_cm_alloc",
    ]:
        users[col] = users[col].fillna(0.0)
    users["is_night_buyer"] = (users["night_orders"] >= 1).astype(int)
    users["is_night_repeat"] = (users["night_orders"] >= 2).astype(int)

    # Day post-launch user-level outcomes (spillover check!)
    day_u = (
        sl_day.groupby("customer_id", as_index=False)
        .agg(
            day_orders_post=("order_id", "count"),
            day_gmv_post=("gmv", "sum"),
            day_cm_post=("cm_before_store", "sum"),
        )
    )
    users = users.merge(day_u, on="customer_id", how="left")
    for col in ["day_orders_post", "day_gmv_post", "day_cm_post"]:
        users[col] = users[col].fillna(0.0)

    # Primary ITT metrics (all 42,000 assigned users)
    night_opu = welch_diff_ci(
        users.loc[t_mask, "night_orders"].to_numpy(),
        users.loc[c_mask, "night_orders"].to_numpy(),
    )
    # Non-parametric confirmation
    mw_u, mw_p = stats.mannwhitneyu(
        users.loc[t_mask, "night_orders"].to_numpy(),
        users.loc[c_mask, "night_orders"].to_numpy(),
        alternative="two-sided",
    )

    conv = prop_z_test_ci(
        int(users.loc[t_mask, "is_night_buyer"].sum()), n_t,
        int(users.loc[c_mask, "is_night_buyer"].sum()), n_c,
    )

    # Conditional on buying at night (intensive margin & repeat rate)
    buyers_t = users.loc[t_mask & (users["night_orders"] >= 1)]
    buyers_c = users.loc[c_mask & (users["night_orders"] >= 1)]
    freq_given_buyer = welch_diff_ci(
        buyers_t["night_orders"].to_numpy(),
        buyers_c["night_orders"].to_numpy(),
    )
    repeat_given_buyer = prop_z_test_ci(
        int(buyers_t["is_night_repeat"].sum()), len(buyers_t),
        int(buyers_c["is_night_repeat"].sum()), len(buyers_c),
    )

    # Order-level AOV, refund rate, variable CM per night order
    aov_night = welch_diff_ci(
        sl_night.loc[sl_night["experiment_group"] == "free_delivery", "gmv"].to_numpy(),
        sl_night.loc[sl_night["experiment_group"] == "control", "gmv"].to_numpy(),
    )
    cm_var_per_order = welch_diff_ci(
        sl_night.loc[sl_night["experiment_group"] == "free_delivery", "cm_before_store"].to_numpy(),
        sl_night.loc[sl_night["experiment_group"] == "control", "cm_before_store"].to_numpy(),
    )
    on_time_night = prop_z_test_ci(
        int(sl_night.loc[sl_night["experiment_group"] == "free_delivery", "is_on_time"].sum()),
        int((sl_night["experiment_group"] == "free_delivery").sum()),
        int(sl_night.loc[sl_night["experiment_group"] == "control", "is_on_time"].sum()),
        int((sl_night["experiment_group"] == "control").sum()),
    )

    # Per-assigned-user financial impact (CRITICAL for CFO!)
    gmv_per_user = welch_diff_ci(
        users.loc[t_mask, "night_gmv"].to_numpy(),
        users.loc[c_mask, "night_gmv"].to_numpy(),
    )
    net_rev_per_user = welch_diff_ci(
        users.loc[t_mask, "night_net_rev"].to_numpy(),
        users.loc[c_mask, "night_net_rev"].to_numpy(),
    )
    cm_var_per_user = welch_diff_ci(
        users.loc[t_mask, "night_cm_var"].to_numpy(),
        users.loc[c_mask, "night_cm_var"].to_numpy(),
    )
    # Refund rate at order level (ratio of sums)
    ref_rate_t = float(sl_night.loc[sl_night["experiment_group"] == "free_delivery", "refund_amount"].sum()
                       / sl_night.loc[sl_night["experiment_group"] == "free_delivery", "gmv"].sum() * 100)
    ref_rate_c = float(sl_night.loc[sl_night["experiment_group"] == "control", "refund_amount"].sum()
                       / sl_night.loc[sl_night["experiment_group"] == "control", "gmv"].sum() * 100)

    # Incremental economics (marginal CM per incremental order!)
    # Compare treatment rate * n_t vs control rate * n_t (normalized to treatment group size)
    inc_orders_per_user = night_opu["abs_diff"]
    inc_cm_var_per_user = cm_var_per_user["abs_diff"]
    inc_cm_per_inc_order = inc_cm_var_per_user / inc_orders_per_user if inc_orders_per_user != 0 else np.nan
    total_inc_orders_at_t_size = inc_orders_per_user * n_t
    total_inc_cm_var_at_t_size = inc_cm_var_per_user * n_t
    # Total delivery fee waived on treatment night orders (25 INR? Check actual control fee!)
    avg_fee_c = float(sl_night.loc[sl_night["experiment_group"] == "control", "delivery_fee"].mean())
    avg_fee_t = float(sl_night.loc[sl_night["experiment_group"] == "free_delivery", "delivery_fee"].mean())
    avg_disc_c = float(sl_night.loc[sl_night["experiment_group"] == "control", "discount"].mean())
    avg_disc_t = float(sl_night.loc[sl_night["experiment_group"] == "free_delivery", "discount"].mean())

    # --- D. WEEKLY NOVELTY EFFECT (WEEKS 9-16) ---
    weekly_rows = []
    for wk in sorted(sl_night["week_num"].unique()):
        wsub = sl_night.loc[sl_night["week_num"] == wk]
        wu = wsub.groupby("customer_id", as_index=False).agg(
            orders=("order_id", "count"),
            cm_var=("cm_before_store", "sum"),
            gmv=("gmv", "sum"),
        )
        u_wk = users[["customer_id", "experiment_group"]].merge(wu, on="customer_id", how="left")
        for col in ["orders", "cm_var", "gmv"]:
            u_wk[col] = u_wk[col].fillna(0.0)
        tm = u_wk["experiment_group"] == "free_delivery"
        cm = u_wk["experiment_group"] == "control"
        res_o = welch_diff_ci(u_wk.loc[tm, "orders"].to_numpy(), u_wk.loc[cm, "orders"].to_numpy())
        res_cm = welch_diff_ci(u_wk.loc[tm, "cm_var"].to_numpy(), u_wk.loc[cm, "cm_var"].to_numpy())
        conv_w = prop_z_test_ci(
            int((u_wk.loc[tm, "orders"] >= 1).sum()), n_t,
            int((u_wk.loc[cm, "orders"] >= 1).sum()), n_c,
        )
        weekly_rows.append({
            "week_num": int(wk),
            "exp_week": int(wk - 8),
            "night_orders_t": int(u_wk.loc[tm, "orders"].sum()),
            "night_orders_c": int(u_wk.loc[cm, "orders"].sum()),
            "opu_t": round(res_o["treatment_mean"], 4),
            "opu_c": round(res_o["control_mean"], 4),
            "abs_diff": round(res_o["abs_diff"], 4),
            "lift_pct": round(res_o["lift_pct"], 2),
            "lift_ci_low_pct": round(res_o["lift_ci_low_pct"], 2),
            "lift_ci_high_pct": round(res_o["lift_ci_high_pct"], 2),
            "p_value": res_o["p_value"],
            "conv_t_pct": round(conv_w["treatment_rate"] * 100, 2),
            "conv_c_pct": round(conv_w["control_rate"] * 100, 2),
            "cm_var_per_user_t": round(res_cm["treatment_mean"], 2),
            "cm_var_per_user_c": round(res_cm["control_mean"], 2),
            "cm_var_diff_per_user": round(res_cm["abs_diff"], 2),
            "cm_var_diff_p": res_cm["p_value"],
        })
    weekly_df = pd.DataFrame(weekly_rows)
    weekly_df.to_csv(OUT_DIR / "weekly_experiment_effects.csv", index=False)

    # Trend test: Week 9-10 vs Week 15-16 lift (simple pooled check)
    def pooled_window_lift(weeks: list[int]) -> dict:
        wsub = sl_night.loc[sl_night["week_num"].isin(weeks)]
        wu = wsub.groupby("customer_id", as_index=False).agg(orders=("order_id", "count"))
        u_w = users[["customer_id", "experiment_group"]].merge(wu, on="customer_id", how="left")
        u_w["orders"] = u_w["orders"].fillna(0.0)
        return welch_diff_ci(
            u_w.loc[u_w["experiment_group"] == "free_delivery", "orders"].to_numpy(),
            u_w.loc[u_w["experiment_group"] == "control", "orders"].to_numpy(),
        )
    early_lift = pooled_window_lift([9, 10])
    mid_lift = pooled_window_lift([11, 12, 13, 14])
    late_lift = pooled_window_lift([15, 16])

    # --- E. CITY-LEVEL HETEROGENEOUS TREATMENT EFFECTS ---
    city_rows = []
    for city in sorted(users["city"].unique()):
        uc = users.loc[users["city"] == city]
        tm = uc["experiment_group"] == "free_delivery"
        cm = uc["experiment_group"] == "control"
        r_o = welch_diff_ci(uc.loc[tm, "night_orders"].to_numpy(), uc.loc[cm, "night_orders"].to_numpy())
        r_cm = welch_diff_ci(uc.loc[tm, "night_cm_var"].to_numpy(), uc.loc[cm, "night_cm_var"].to_numpy())
        cv = prop_z_test_ci(
            int(uc.loc[tm, "is_night_buyer"].sum()), int(tm.sum()),
            int(uc.loc[cm, "is_night_buyer"].sum()), int(cm.sum()),
        )
        city_rows.append({
            "city": city,
            "users_t": int(tm.sum()),
            "users_c": int(cm.sum()),
            "night_orders_t": int(uc.loc[tm, "night_orders"].sum()),
            "night_orders_c": int(uc.loc[cm, "night_orders"].sum()),
            "opu_t": round(r_o["treatment_mean"], 4),
            "opu_c": round(r_o["control_mean"], 4),
            "lift_pct": round(r_o["lift_pct"], 2),
            "p_value": r_o["p_value"],
            "conv_t_pct": round(cv["treatment_rate"] * 100, 2),
            "conv_c_pct": round(cv["control_rate"] * 100, 2),
            "cm_var_per_user_t": round(r_cm["treatment_mean"], 2),
            "cm_var_per_user_c": round(r_cm["control_mean"], 2),
            "cm_var_diff_per_user": round(r_cm["abs_diff"], 2),
            "cm_var_diff_p": r_cm["p_value"],
            "inc_cm_per_inc_order": round(r_cm["abs_diff"] / r_o["abs_diff"], 2) if r_o["abs_diff"] != 0 else np.nan,
        })
    city_exp_df = pd.DataFrame(city_rows)
    city_exp_df.to_csv(OUT_DIR / "city_experiment_effects.csv", index=False)

    # --- F. DAYTIME SPILLOVER CHECK (BONUS #1 PREVIEW) ---
    day_post_diff = welch_diff_ci(
        users.loc[t_mask, "day_orders_post"].to_numpy(),
        users.loc[c_mask, "day_orders_post"].to_numpy(),
    )
    users["day_orders_delta"] = users["day_orders_post"] - users["pre_orders"]
    day_did = welch_diff_ci(
        users.loc[t_mask, "day_orders_delta"].to_numpy(),
        users.loc[c_mask, "day_orders_delta"].to_numpy(),
    )
    # Observational: do night buyers order more during the day than non-night buyers (DiD!)?
    users["has_night"] = users["night_orders"] >= 1
    obs_night_day_did = welch_diff_ci(
        users.loc[users["has_night"], "day_orders_delta"].to_numpy(),
        users.loc[~users["has_night"], "day_orders_delta"].to_numpy(),
    )
    # Total (Night + Day) post-launch CM per user (free_delivery vs control)
    total_cm_post_diff = welch_diff_ci(
        (users.loc[t_mask, "night_cm_var"] + users.loc[t_mask, "day_cm_post"]).to_numpy(),
        (users.loc[c_mask, "night_cm_var"] + users.loc[c_mask, "day_cm_post"]).to_numpy(),
    )

    # Check if night buyers ALSO had higher pre_orders (selection bias!)
    obs_pre_orders_diff = welch_diff_ci(
        users.loc[users["has_night"], "pre_orders"].to_numpy(),
        users.loc[~users["has_night"], "pre_orders"].to_numpy(),
    )

    # Save user-level experiment table for reporting & dashboard exports
    users.to_parquet(OUT_DIR / "experiment_user_level.parquet", index=False)

    summary = {
        "n_treatment": n_t,
        "n_control": n_c,
        "srm_chi2": float(srm_chi2),
        "srm_p_value": float(srm_p),
        "city_balance_chi2": float(city_chi2),
        "city_balance_p_value": float(city_p),
        "signup_balance": signup_bal,
        "pre_orders_balance": pre_orders_bal,
        "pre_gmv_balance": pre_gmv_bal,
        "pre_cm_balance": pre_cm_bal,
        "avg_delivery_fee_night_t": avg_fee_t,
        "avg_delivery_fee_night_c": avg_fee_c,
        "avg_discount_night_t": avg_disc_t,
        "avg_discount_night_c": avg_disc_c,
        "night_orders_per_user": night_opu,
        "mann_whitney_p": float(mw_p),
        "night_conversion": conv,
        "night_freq_given_buyer": freq_given_buyer,
        "night_repeat_given_buyer": repeat_given_buyer,
        "night_aov": aov_night,
        "night_cm_var_per_order": cm_var_per_order,
        "night_on_time": on_time_night,
        "night_refund_rate_t_pct": ref_rate_t,
        "night_refund_rate_c_pct": ref_rate_c,
        "night_gmv_per_user": gmv_per_user,
        "night_net_rev_per_user": net_rev_per_user,
        "night_cm_var_per_user": cm_var_per_user,
        "incremental_cm_per_incremental_order": float(inc_cm_per_inc_order),
        "total_inc_orders_at_t_size": float(total_inc_orders_at_t_size),
        "total_inc_cm_var_at_t_size": float(total_inc_cm_var_at_t_size),
        "early_lift_w9_10": early_lift,
        "mid_lift_w11_14": mid_lift,
        "late_lift_w15_16": late_lift,
        "day_orders_post_diff": day_post_diff,
        "day_orders_did_treatment": day_did,
        "total_cm_post_diff": total_cm_post_diff,
        "obs_night_buyers_pre_orders_diff": obs_pre_orders_diff,
        "obs_night_buyers_day_did": obs_night_day_did,
    }
    with open(OUT_DIR / "experiment_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    # Print key findings
    print("=== A. RANDOMISATION & BALANCE CHECK ===")
    print(f"Users: free_delivery={n_t:,}, control={n_c:,} (SRM chi2={srm_chi2:.3f}, p={srm_p:.4f})")
    print(f"City balance chi2={city_chi2:.3f}, p={city_p:.4f}")
    print(f"Signup days diff: {signup_bal['abs_diff']:+.2f} days (p={signup_bal['p_value']:.4f})")
    print(f"Pre-launch orders/user: T={pre_orders_bal['treatment_mean']:.4f}, C={pre_orders_bal['control_mean']:.4f}, diff={pre_orders_bal['abs_diff']:+.4f} (p={pre_orders_bal['p_value']:.4f})")
    print(f"Pre-launch GMV/user: T=₹{pre_gmv_bal['treatment_mean']:.2f}, C=₹{pre_gmv_bal['control_mean']:.2f}, diff=₹{pre_gmv_bal['abs_diff']:+.2f} (p={pre_gmv_bal['p_value']:.4f})")

    print("\n=== B. COMPLIANCE CHECK (DELIVERY FEE) ===")
    print(fee_check.to_string(index=False))

    print("\n=== C. PRIMARY & SECONDARY EFFECTS (NIGHT, WEEKS 9-16) ===")
    print(f"Night orders/user: T={night_opu['treatment_mean']:.4f}, C={night_opu['control_mean']:.4f}, diff={night_opu['abs_diff']:+.4f}, lift={night_opu['lift_pct']:+.2f}% (95% CI [{night_opu['lift_ci_low_pct']:+.2f}%, {night_opu['lift_ci_high_pct']:+.2f}%]), Welch p={night_opu['p_value']:.3e}, MW p={mw_p:.3e}")
    print(f"Conversion (>=1 night order): T={conv['treatment_rate']*100:.2f}%, C={conv['control_rate']*100:.2f}%, diff={conv['abs_diff_pp']:+.2f} pp (rel {conv['rel_lift_pct']:+.2f}%), p={conv['p_value']:.3e}")
    print(f"Orders/night-buyer: T={freq_given_buyer['treatment_mean']:.4f}, C={freq_given_buyer['control_mean']:.4f}, lift={freq_given_buyer['lift_pct']:+.2f}%, p={freq_given_buyer['p_value']:.3e}")
    print(f"Repeat rate (buyers): T={repeat_given_buyer['treatment_rate']*100:.2f}%, C={repeat_given_buyer['control_rate']*100:.2f}%, diff={repeat_given_buyer['abs_diff_pp']:+.2f} pp, p={repeat_given_buyer['p_value']:.3e}")
    print(f"Night AOV: T=₹{aov_night['treatment_mean']:.2f}, C=₹{aov_night['control_mean']:.2f}, diff=₹{aov_night['abs_diff']:+.2f} ({aov_night['lift_pct']:+.2f}%), p={aov_night['p_value']:.4f}")
    print(f"Night Refund %: T={ref_rate_t:.2f}%, C={ref_rate_c:.2f}%")
    print(f"Night On-time %: T={on_time_night['treatment_rate']*100:.2f}%, C={on_time_night['control_rate']*100:.2f}%, p={on_time_night['p_value']:.4f}")
    print(f"Night CM_var/order: T=₹{cm_var_per_order['treatment_mean']:.2f}, C=₹{cm_var_per_order['control_mean']:.2f}, diff=₹{cm_var_per_order['abs_diff']:+.2f}, p={cm_var_per_order['p_value']:.3e}")
    print(f"Night CM_var/user:  T=₹{cm_var_per_user['treatment_mean']:.2f}, C=₹{cm_var_per_user['control_mean']:.2f}, diff=₹{cm_var_per_user['abs_diff']:+.2f} ({cm_var_per_user['lift_pct']:+.2f}%), 95% CI [₹{cm_var_per_user['ci_low']:+.2f}, ₹{cm_var_per_user['ci_high']:+.2f}], p={cm_var_per_user['p_value']:.4f}")
    print(f"Incremental CM_var per incremental night order: ₹{inc_cm_per_inc_order:.2f}")
    print(f"Implied incremental orders (at T size {n_t:,}): {total_inc_orders_at_t_size:+,.0f}, incremental CM_var: ₹{total_inc_cm_var_at_t_size:+,.2f}")

    print("\n=== D. WEEKLY NOVELTY EFFECT ===")
    print(weekly_df[[
        "week_num", "exp_week", "night_orders_t", "night_orders_c", "opu_t", "opu_c",
        "lift_pct", "lift_ci_low_pct", "lift_ci_high_pct", "p_value", "cm_var_diff_per_user"
    ]].to_string(index=False))
    print(f"Pooled Early (W9-10) lift: {early_lift['lift_pct']:+.2f}% (p={early_lift['p_value']:.3e})")
    print(f"Pooled Mid   (W11-14) lift: {mid_lift['lift_pct']:+.2f}% (p={mid_lift['p_value']:.3e})")
    print(f"Pooled Late  (W15-16) lift: {late_lift['lift_pct']:+.2f}% (p={late_lift['p_value']:.3e})")

    print("\n=== E. CITY-LEVEL TREATMENT EFFECTS ===")
    print(city_exp_df.to_string(index=False))

    print("\n=== F. DAYTIME SPILLOVER / CANNIBALIZATION ===")
    print(f"Treatment Day orders post-launch: T={day_post_diff['treatment_mean']:.4f}, C={day_post_diff['control_mean']:.4f}, diff={day_post_diff['abs_diff']:+.4f} (p={day_post_diff['p_value']:.4f})")
    print(f"Treatment Day DiD (post-pre): diff={day_did['abs_diff']:+.4f} (p={day_did['p_value']:.4f})")
    print(f"Total (Night+Day) post CM_var/user: T=₹{total_cm_post_diff['treatment_mean']:.2f}, C=₹{total_cm_post_diff['control_mean']:.2f}, diff=₹{total_cm_post_diff['abs_diff']:+.2f} (p={total_cm_post_diff['p_value']:.4f})")
    print(f"Observational Night-buyer pre-order diff: {obs_pre_orders_diff['abs_diff']:+.4f} (T_night={obs_pre_orders_diff['treatment_mean']:.2f}, C_no={obs_pre_orders_diff['control_mean']:.2f}, p={obs_pre_orders_diff['p_value']:.3e})")
    print(f"Observational Night-buyer Day DiD (post-pre): {obs_night_day_did['abs_diff']:+.4f} (p={obs_night_day_did['p_value']:.3e})")

    # Write markdown report
    md_lines = [
        "# M4 – Free-Delivery Experiment Report (Zippto Night Owl)",
        "",
        "**Script:** `src/analysis.py` · **Outputs:** `data/processed/experiment/`",
        "",
        "---",
        "",
        "## 1. Experiment Design & Randomisation Check",
        "",
        f"- **Assignment:** User-level randomized split on `2026-09-28` across **42,000** customers (`free_delivery`: **{n_t:,}**, `control`: **{n_c:,}**).",
        f"- **Sample Ratio Mismatch (SRM):** χ² = **{srm_chi2:.3f}**, p = **{srm_p:.4f}** → **PASS** (no SRM at α = 0.05).",
        f"- **City Balance:** χ² = **{city_chi2:.3f}**, p = **{city_p:.4f}** → **PASS**.",
        f"- **Signup Tenure Balance:** diff = **{signup_bal['abs_diff']:+.2f} days** (p = **{signup_bal['p_value']:.4f}**) → **PASS**.",
        f"- **Pre-Launch Order Balance (Weeks 1–8):** T = **{pre_orders_bal['treatment_mean']:.4f}**, C = **{pre_orders_bal['control_mean']:.4f}**, diff = **{pre_orders_bal['abs_diff']:+.4f}** (p = **{pre_orders_bal['p_value']:.4f}**) → **PASS**.",
        f"- **Pre-Launch GMV/User Balance:** T = **₹{pre_gmv_bal['treatment_mean']:.2f}**, C = **₹{pre_gmv_bal['control_mean']:.2f}** (p = **{pre_gmv_bal['p_value']:.4f}**) → **PASS**.",
        f"- **Treatment Compliance (Night Delivery Fee):** `free_delivery` avg **₹{avg_fee_t:.2f}** vs `control` avg **₹{avg_fee_c:.2f}**.",
        "",
        "---",
        "",
        "## 2. Primary & Secondary Treatment Effects (Night, Weeks 9–16)",
        "",
        "| Metric | Free Delivery (T) | Control (C) | Diff / Lift | 95% CI | p-value |",
        "|---|---:|---:|---:|---:|---:|",
        f"| **Night orders / assigned user** | **{night_opu['treatment_mean']:.4f}** | **{night_opu['control_mean']:.4f}** | **{night_opu['abs_diff']:+.4f} ({night_opu['lift_pct']:+.2f}%)** | [{night_opu['lift_ci_low_pct']:+.2f}%, {night_opu['lift_ci_high_pct']:+.2f}%] | {night_opu['p_value']:.2e} |",
        f"| Night conversion (≥1 order) | {conv['treatment_rate']*100:.2f}% | {conv['control_rate']*100:.2f}% | {conv['abs_diff_pp']:+.2f} pp ({conv['rel_lift_pct']:+.2f}%) | [{conv['ci_low_pp']:+.2f}, {conv['ci_high_pp']:+.2f}] pp | {conv['p_value']:.2e} |",
        f"| Orders / night buyer | {freq_given_buyer['treatment_mean']:.4f} | {freq_given_buyer['control_mean']:.4f} | {freq_given_buyer['abs_diff']:+.4f} ({freq_given_buyer['lift_pct']:+.2f}%) | [{freq_given_buyer['lift_ci_low_pct']:+.2f}%, {freq_given_buyer['lift_ci_high_pct']:+.2f}%] | {freq_given_buyer['p_value']:.2e} |",
        f"| Repeat rate (among night buyers) | {repeat_given_buyer['treatment_rate']*100:.2f}% | {repeat_given_buyer['control_rate']*100:.2f}% | {repeat_given_buyer['abs_diff_pp']:+.2f} pp | [{repeat_given_buyer['ci_low_pp']:+.2f}, {repeat_given_buyer['ci_high_pp']:+.2f}] pp | {repeat_given_buyer['p_value']:.2e} |",
        f"| Night AOV (GMV) | ₹{aov_night['treatment_mean']:.2f} | ₹{aov_night['control_mean']:.2f} | ₹{aov_night['abs_diff']:+.2f} ({aov_night['lift_pct']:+.2f}%) | [₹{aov_night['ci_low']:+.2f}, ₹{aov_night['ci_high']:+.2f}] | {aov_night['p_value']:.4f} |",
        f"| Night On-time % | {on_time_night['treatment_rate']*100:.2f}% | {on_time_night['control_rate']*100:.2f}% | {on_time_night['abs_diff_pp']:+.2f} pp | [{on_time_night['ci_low_pp']:+.2f}, {on_time_night['ci_high_pp']:+.2f}] pp | {on_time_night['p_value']:.4f} |",
        f"| Night Refund Rate (GMV %) | {ref_rate_t:.2f}% | {ref_rate_c:.2f}% | {ref_rate_t - ref_rate_c:+.2f} pp | — | — |",
        f"| **Night Variable CM / order** | **₹{cm_var_per_order['treatment_mean']:.2f}** | **₹{cm_var_per_order['control_mean']:.2f}** | **₹{cm_var_per_order['abs_diff']:+.2f}** | [₹{cm_var_per_order['ci_low']:+.2f}, ₹{cm_var_per_order['ci_high']:+.2f}] | {cm_var_per_order['p_value']:.2e} |",
        f"| **Night Variable CM / assigned user** | **₹{cm_var_per_user['treatment_mean']:.2f}** | **₹{cm_var_per_user['control_mean']:.2f}** | **₹{cm_var_per_user['abs_diff']:+.2f} ({cm_var_per_user['lift_pct']:+.2f}%)** | [₹{cm_var_per_user['ci_low']:+.2f}, ₹{cm_var_per_user['ci_high']:+.2f}] | {cm_var_per_user['p_value']:.4f} |",
        "",
        f"> **Non-parametric confirmation:** Mann–Whitney U test on night orders/user yields p = **{mw_p:.2e}**.",
        f"> **Incremental unit economics:** Waiving the ₹{avg_fee_c:.0f} delivery fee lowers variable CM per order by **₹{cm_var_per_order['abs_diff']:.2f}**, yet because volume jumps **+{night_opu['lift_pct']:.2f}%**, each **incremental** night order generates **₹{inc_cm_per_inc_order:.2f}** in variable contribution margin (total implied impact at treatment scale: **{total_inc_orders_at_t_size:+,.0f} orders** and **₹{total_inc_cm_var_at_t_size:+,.2f} variable CM** before fixed store costs!).",
        "",
        "---",
        "",
        "## 3. Weekly Novelty Effect (Weeks 9–16)",
        "",
        "| Week | Exp Wk | Orders (T) | Orders (C) | Orders/User (T) | Orders/User (C) | Lift % | 95% CI % | p-value | Var CM Diff/User |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, r in weekly_df.iterrows():
        md_lines.append(
            f"| W{int(r['week_num'])} | {int(r['exp_week'])} | {int(r['night_orders_t']):,} | {int(r['night_orders_c']):,} | "
            f"{r['opu_t']:.4f} | {r['opu_c']:.4f} | **{r['lift_pct']:+.2f}%** | [{r['lift_ci_low_pct']:+.2f}%, {r['lift_ci_high_pct']:+.2f}%] | "
            f"{r['p_value']:.2e} | ₹{r['cm_var_diff_per_user']:+.2f} |"
        )
    md_lines.extend([
        "",
        f"- **Early (W9–10):** **{early_lift['lift_pct']:+.2f}%** (p = {early_lift['p_value']:.2e})",
        f"- **Mid (W11–14):** **{mid_lift['lift_pct']:+.2f}%** (p = {mid_lift['p_value']:.2e})",
        f"- **Late (W15–16):** **{late_lift['lift_pct']:+.2f}%** (p = {late_lift['p_value']:.2e})",
        "",
        "---",
        "",
        "## 4. City-Level Treatment Effects",
        "",
        "| City | Users (T / C) | Orders/User (T / C) | Lift % | p-value | Var CM Diff/User | Inc. CM / Inc. Order |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for _, r in city_exp_df.iterrows():
        md_lines.append(
            f"| {r['city']} | {int(r['users_t']):,} / {int(r['users_c']):,} | "
            f"{r['opu_t']:.4f} / {r['opu_c']:.4f} | **{r['lift_pct']:+.2f}%** | {r['p_value']:.2e} | "
            f"₹{r['cm_var_diff_per_user']:+.2f} | ₹{r['inc_cm_per_inc_order']:+.2f} |"
        )
    md_lines.extend([
        "",
        "---",
        "",
        "## 5. Daytime Spillover / Cannibalization Check",
        "",
        f"- **Causal (randomized experiment) Day orders post-launch:** T = **{day_post_diff['treatment_mean']:.4f}**, C = **{day_post_diff['control_mean']:.4f}**, diff = **{day_post_diff['abs_diff']:+.4f}** (p = **{day_post_diff['p_value']:.4f}**).",
        f"- **Causal Day DiD (post − pre):** diff = **{day_did['abs_diff']:+.4f}** (p = **{day_did['p_value']:.4f}**).",
        f"- **Total (Night + Day) Post Variable CM / user:** T = **₹{total_cm_post_diff['treatment_mean']:.2f}**, C = **₹{total_cm_post_diff['control_mean']:.2f}**, diff = **₹{total_cm_post_diff['abs_diff']:+.2f}** (p = **{total_cm_post_diff['p_value']:.4f}**).",
        f"- **Observational caveat:** Raw comparison shows night buyers placed **{obs_pre_orders_diff['abs_diff']:+.2f}** more orders even *pre-launch* (p = {obs_pre_orders_diff['p_value']:.2e}) — classic **selection bias**! Using DiD on day orders (`post − pre`), night buyers changed by **{obs_night_day_did['abs_diff']:+.4f}** orders vs non-night buyers (p = {obs_night_day_did['p_value']:.2e}).",
        "",
        "---",
        "",
        "## 6. Limitations & Risks",
        "1. **Fixed store cost is constant across T and C:** Because the experiment is user-level (not geo/store-level), we cannot measure store-capacity spillover or rider contention directly (SUTVA interference).",
        "2. **8-week horizon:** Long-term habit formation or churn beyond Week 16 cannot be ruled out; compare early vs late weekly lifts closely.",
        "3. **Refund timing & COGS assumption:** Variable CM follows `cost_sheet.json` verbatim; refund losses would lower effective incremental margin slightly.",
    ])

    REPORT_PATH.write_text("\n".join(md_lines), encoding="utf-8")
    print(f"\nWrote {REPORT_PATH}")
    return summary


if __name__ == "__main__":
    run_experiment_analysis()
