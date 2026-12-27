"""
M1 - Data Quality & Cleaning Pipeline for Zippto Night Owl.

Reads raw files from data/, records exact before/after audit counts,
fixes all planted data-quality issues, verifies invariants with assertions,
and writes cleaned datasets to data/processed/.

Usage:
    python src/cleaning.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

# Project paths
ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data"
OUT_DIR = RAW_DIR / "processed"

# Official definitions from data/questions.md
LAUNCH_DATE_IST = pd.Timestamp("2026-09-28 00:00:00", tz="Asia/Kolkata")
ANALYSIS_START_IST = pd.Timestamp("2026-08-03 00:00:00", tz="Asia/Kolkata")
NIGHT_HOURS = {0, 1, 2, 3}  # 00:00 to 03:59:59 IST

# Canonical city mapping (after .strip().lower())
CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


def assign_hour_band(hour: int) -> str:
    """Group IST hour (0-23) into business-friendly hour bands."""
    if 0 <= hour <= 3:
        return "00-03 Night"
    if 4 <= hour <= 5:
        return "04-05 Early Morning"
    if 6 <= hour <= 11:
        return "06-11 Morning"
    if 12 <= hour <= 16:
        return "12-16 Afternoon"
    if 17 <= hour <= 21:
        return "17-21 Evening"
    return "22-23 Late Evening"


def convert_timestamps_to_ist(df: pd.DataFrame) -> tuple[pd.Series, int]:
    """
    Convert mixed UTC (legacy_pos) and IST (app) created_at strings to IST.

    Returns:
        (tz-aware Series in Asia/Kolkata, count of raw UTC rows)
    """
    is_legacy = df["source_system"] == "legacy_pos"
    has_z = df["created_at"].str.endswith("Z")
    assert (is_legacy == has_z).all(), (
        "Mismatch between source_system=='legacy_pos' and trailing 'Z' timestamp."
    )
    utc_count = int(has_z.sum())

    ts_ist = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns, Asia/Kolkata]")
    ts_ist.loc[is_legacy] = pd.to_datetime(
        df.loc[is_legacy, "created_at"], utc=True
    ).dt.tz_convert("Asia/Kolkata")
    ts_ist.loc[~is_legacy] = pd.to_datetime(
        df.loc[~is_legacy, "created_at"]
    ).dt.tz_localize("Asia/Kolkata")

    assert ts_ist.notna().all(), "Null timestamps found after conversion."
    return ts_ist, utc_count


def standardize_city(series: pd.Series) -> tuple[pd.Series, int]:
    """Map raw city spellings (case/whitespace/aliases) to 4 canonical cities."""
    normalized = series.astype(str).str.strip().str.lower()
    canonical = normalized.map(CITY_MAP)
    unmapped = series.loc[canonical.isna()].unique().tolist()
    assert not unmapped, f"Unmapped city values found: {unmapped}"
    affected_rows = int((series != canonical).sum())
    return canonical, affected_rows


def verify_duplicate_consistency(df: pd.DataFrame) -> int:
    """
    Confirm duplicate order_id rows agree on all business fields
    after city normalization and UTC->IST timestamp conversion.
    """
    dup_mask = df.duplicated(subset=["order_id"], keep=False)
    dups = df.loc[dup_mask]
    check_cols = [
        "customer_id",
        "store_id",
        "rider_id",
        "city_clean",
        "created_at_ist",
        "status",
        "gmv",
        "discount",
        "delivery_fee",
        "promo_code",
        "promised_minutes",
        "delivered_minutes",
        "is_test",
    ]
    nunique_per_order = dups.groupby("order_id")[check_cols].nunique(dropna=False)
    conflicts = nunique_per_order[(nunique_per_order > 1).any(axis=1)]
    assert len(conflicts) == 0, (
        f"Found {len(conflicts)} duplicate order_id groups with conflicting values!"
    )
    return int(dups["order_id"].nunique())


def run_cleaning() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load raw tables
    orders_raw = pd.read_csv(RAW_DIR / "orders.csv")
    customers = pd.read_csv(RAW_DIR / "customers.csv")
    stores = pd.read_csv(RAW_DIR / "stores.csv")
    riders = pd.read_csv(RAW_DIR / "riders.csv")
    experiment = pd.read_csv(RAW_DIR / "experiment_assignment.csv")

    raw_rows = len(orders_raw)
    raw_status_counts = orders_raw["status"].value_counts().to_dict()
    raw_city_counts = orders_raw["city"].value_counts().to_dict()
    exact_dups = int(orders_raw.duplicated().sum())
    dup_order_ids_all = int(orders_raw.duplicated(subset=["order_id"]).sum())
    test_rows_raw = int(orders_raw["is_test"].sum())
    dup_order_ids_in_test = int(
        orders_raw.loc[orders_raw["is_test"]].duplicated(subset=["order_id"]).sum()
    )
    dup_order_ids_in_nontest = int(
        orders_raw.loc[~orders_raw["is_test"]].duplicated(subset=["order_id"]).sum()
    )

    # 2. Check test-order flags agree
    test_id_flag = orders_raw["order_id"].str.startswith("T")
    test_cust_flag = orders_raw["customer_id"] == "C_TEST_QA"
    assert (orders_raw["is_test"] == test_id_flag).all()
    assert (orders_raw["is_test"] == test_cust_flag).all()

    # 3. Standardize city spellings and timestamps BEFORE deduplicating
    df = orders_raw.copy()
    df["city_raw"] = df["city"]
    df["city_clean"], city_rows_changed = standardize_city(df["city"])
    df["created_at_ist"], utc_rows_raw = convert_timestamps_to_ist(df)

    # 4. Verify logical duplicates agree on every business column, then deduplicate
    dup_groups_count = verify_duplicate_consistency(df)
    dup_breakdown_by_status = (
        df.groupby("status")["order_id"]
        .apply(lambda s: int(s.duplicated().sum()))
        .to_dict()
    )
    # Track how many duplicates differed in city / source_system / exact equality
    dup_all_rows = df.loc[df.duplicated(subset=["order_id"], keep=False)]
    diff_city_groups = int(
        (dup_all_rows.groupby("order_id")["city_raw"].nunique() > 1).sum()
    )
    diff_source_groups = int(
        (dup_all_rows.groupby("order_id")["source_system"].nunique() > 1).sum()
    )

    # Deterministic dedupe: keep 'app' (IST) over 'legacy_pos' (UTC) when both exist
    df["_source_rank"] = df["source_system"].map({"app": 0, "legacy_pos": 1})
    df = (
        df.sort_values(["order_id", "_source_rank"])
        .drop_duplicates(subset=["order_id"], keep="first")
        .drop(columns=["_source_rank"])
        .copy()
    )
    rows_after_dedupe = len(df)
    duplicates_removed = raw_rows - rows_after_dedupe

    # 5. Remove test orders
    test_orders_removed_unique = int(df["is_test"].sum())
    df = df.loc[~df["is_test"]].copy()
    rows_after_test_removal = len(df)

    # 6. Verify dimension joins and city consistency vs stores table
    df = df.merge(
        stores[["store_id", "city", "night_enabled"]].rename(
            columns={"city": "store_city"}
        ),
        on="store_id",
        how="left",
        validate="many_to_one",
    )
    assert df["store_city"].notna().all(), "Orphan store_id found."
    city_vs_store_mismatch = int((df["city_clean"] != df["store_city"]).sum())
    assert city_vs_store_mismatch == 0, (
        f"Found {city_vs_store_mismatch} rows where cleaned city != store city!"
    )
    assert df["customer_id"].isin(customers["customer_id"]).all(), (
        "Orphan customer_id found."
    )
    assert df["rider_id"].isin(riders["rider_id"]).all(), "Orphan rider_id found."

    # 7. Enrich with clean IST calendar features
    df["city"] = df["city_clean"]
    df = df.drop(columns=["city_clean", "store_city"])
    df["order_date_ist"] = df["created_at_ist"].dt.strftime("%Y-%m-%d")
    df["hour_ist"] = df["created_at_ist"].dt.hour.astype(int)
    df["hour_band"] = df["hour_ist"].map(assign_hour_band)
    df["is_night"] = df["hour_ist"].isin(NIGHT_HOURS)
    df["is_since_launch"] = df["created_at_ist"] >= LAUNCH_DATE_IST
    df["week_num"] = (
        ((df["created_at_ist"] - ANALYSIS_START_IST).dt.days // 7) + 1
    ).astype(int)
    df["created_at_ist_str"] = df["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")

    # 8. Separate DELIVERED, CANCELLED, REFUNDED
    delivered = df.loc[df["status"] == "DELIVERED"].copy()
    cancelled = df.loc[df["status"] == "CANCELLED"].copy()
    refunds = df.loc[df["status"] == "REFUNDED"].copy()

    # Refund linkage diagnostics
    assert refunds["order_id"].str.endswith("-R").all(), (
        "Refund row without '-R' suffix found."
    )
    refunds["base_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
    refunds["refund_amount"] = -refunds["gmv"]
    assert (refunds["refund_amount"] > 0).all(), "Non-positive refund_amount found."
    assert refunds["base_order_id"].isin(delivered["order_id"]).all(), (
        "Refund base_order_id not found in DELIVERED orders."
    )
    multi_refund_orders = int(refunds["base_order_id"].duplicated().sum())

    # Aggregate refunds per base_order_id (safe even if partial/multiple refunds existed)
    refund_agg = (
        refunds.groupby("base_order_id", as_index=False)
        .agg(
            refund_count=("order_id", "count"),
            refund_amount=("refund_amount", "sum"),
            refund_created_at_ist_str=("created_at_ist_str", "max"),
        )
        .rename(columns={"base_order_id": "order_id"})
    )

    # 9. Join refunds, customers, experiment onto DELIVERED orders
    delivered = delivered.merge(refund_agg, on="order_id", how="left", validate="one_to_one")
    delivered["refund_count"] = delivered["refund_count"].fillna(0).astype(int)
    delivered["refund_amount"] = delivered["refund_amount"].fillna(0.0)
    delivered["is_refunded"] = delivered["refund_count"] > 0
    delivered["net_gmv"] = delivered["gmv"] - delivered["refund_amount"]

    # Check if refund ever exceeds original GMV
    refund_exceeds_gmv = int((delivered["refund_amount"] > delivered["gmv"] + 1e-6).sum())
    partial_refunds = int(
        (delivered["is_refunded"] & (delivered["refund_amount"] < delivered["gmv"] - 0.01)).sum()
    )
    full_refunds = int(
        (delivered["is_refunded"] & ((delivered["gmv"] - delivered["refund_amount"]).abs() <= 0.01)).sum()
    )

    # Join customer & experiment dimensions
    delivered = delivered.merge(
        customers[["customer_id", "signup_date"]],
        on="customer_id",
        how="left",
        validate="many_to_one",
    )
    delivered = delivered.merge(
        experiment[["customer_id", "experiment_group"]],
        on="customer_id",
        how="left",
        validate="many_to_one",
    )
    assert delivered["experiment_group"].notna().all(), "Missing experiment_group."

    # Check delivery minutes and on-time flag
    assert delivered["delivered_minutes"].notna().all(), (
        "Null delivered_minutes in DELIVERED orders."
    )
    delivered["is_on_time"] = delivered["delivered_minutes"] <= delivered["promised_minutes"]

    # Sanity check: 0 night orders before launch
    pre_launch_night = int((~delivered["is_since_launch"] & delivered["is_night"]).sum())
    assert pre_launch_night == 0, f"Found {pre_launch_night} night orders before launch!"

    # Sanity check: all post-launch night orders on night-enabled stores
    post_night_disabled = int(
        (delivered["is_since_launch"] & delivered["is_night"] & ~delivered["night_enabled"]).sum()
    )
    assert post_night_disabled == 0, (
        f"Found {post_night_disabled} post-launch night orders on non-night-enabled stores!"
    )

    # Check negative/zero gmv or discount anomalies
    neg_gmv_delivered = int((delivered["gmv"] <= 0).sum())
    discount_gt_gmv = int((delivered["discount"] > delivered["gmv"]).sum())
    neg_delivery_fee = int((delivered["delivery_fee"] < 0).sum())

    # Check how many refunds occurred in a different day/night or week than original order
    ref_time_check = refunds[["base_order_id", "created_at_ist", "is_night", "week_num"]].merge(
        delivered[["order_id", "created_at_ist", "is_night", "week_num"]],
        left_on="base_order_id",
        right_on="order_id",
        suffixes=("_refund", "_order"),
    )
    refunds_diff_night_flag = int(
        (ref_time_check["is_night_refund"] != ref_time_check["is_night_order"]).sum()
    )
    refunds_diff_week = int(
        (ref_time_check["week_num_refund"] != ref_time_check["week_num_order"]).sum()
    )
    refunds_after_window = int(
        (ref_time_check["created_at_ist_refund"] >= pd.Timestamp("2026-11-23 00:00:00", tz="Asia/Kolkata")).sum()
    )

    # 10. Drop helper tz column before saving flat CSV (keep clean IST string + parquet)
    save_cols_delivered = [
        "order_id", "customer_id", "store_id", "rider_id", "city",
        "night_enabled", "experiment_group", "signup_date",
        "created_at_ist_str", "order_date_ist", "week_num", "hour_ist", "hour_band",
        "is_since_launch", "is_night", "source_system",
        "status", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "is_on_time",
        "is_refunded", "refund_count", "refund_amount", "net_gmv",
        "refund_created_at_ist_str",
    ]
    delivered_out = delivered[save_cols_delivered].rename(
        columns={"created_at_ist_str": "created_at_ist", "refund_created_at_ist_str": "refund_created_at_ist"}
    )
    cancelled_out = cancelled.drop(columns=["created_at_ist", "city_raw"]).rename(
        columns={"created_at_ist_str": "created_at_ist"}
    )
    refunds_out = refunds.drop(columns=["created_at_ist", "city_raw"]).rename(
        columns={"created_at_ist_str": "created_at_ist"}
    )
    all_clean_out = df.drop(columns=["created_at_ist", "city_raw"]).rename(
        columns={"created_at_ist_str": "created_at_ist"}
    )

    delivered_out.to_csv(OUT_DIR / "orders_delivered_clean.csv", index=False)
    delivered_out.to_parquet(OUT_DIR / "orders_delivered_clean.parquet", index=False)
    cancelled_out.to_csv(OUT_DIR / "orders_cancelled_clean.csv", index=False)
    refunds_out.to_csv(OUT_DIR / "refunds_clean.csv", index=False)
    all_clean_out.to_csv(OUT_DIR / "orders_all_clean.csv", index=False)

    # 11. Check week/date range summary
    summary = {
        "raw_rows": raw_rows,
        "raw_status_counts": raw_status_counts,
        "raw_city_counts": raw_city_counts,
        "utc_rows_raw": utc_rows_raw,
        "ist_rows_raw": raw_rows - utc_rows_raw,
        "exact_row_duplicates": exact_dups,
        "duplicate_order_ids_removed_dedupe_first": duplicates_removed,
        "duplicate_order_ids_in_test": dup_order_ids_in_test,
        "duplicate_order_ids_in_nontest": dup_order_ids_in_nontest,
        "duplicate_groups_count": dup_groups_count,
        "duplicate_groups_differing_city": diff_city_groups,
        "duplicate_groups_differing_source_system": diff_source_groups,
        "duplicate_breakdown_by_status": dup_breakdown_by_status,
        "city_rows_standardized": city_rows_changed,
        "city_vs_store_mismatch_after_fix": city_vs_store_mismatch,
        "rows_after_dedupe": rows_after_dedupe,
        "test_rows_raw": test_rows_raw,
        "test_orders_removed_after_dedupe": test_orders_removed_unique,
        "rows_after_test_removal": rows_after_test_removal,
        "clean_status_counts": {
            "DELIVERED": len(delivered_out),
            "CANCELLED": len(cancelled_out),
            "REFUNDED": len(refunds_out),
        },
        "delivered_pre_launch": int((~delivered_out["is_since_launch"]).sum()),
        "delivered_since_launch": int(delivered_out["is_since_launch"].sum()),
        "delivered_since_launch_night": int(
            (delivered_out["is_since_launch"] & delivered_out["is_night"]).sum()
        ),
        "delivered_since_launch_day": int(
            (delivered_out["is_since_launch"] & ~delivered_out["is_night"]).sum()
        ),
        "date_range_delivered_min": str(delivered_out["order_date_ist"].min()),
        "date_range_delivered_max": str(delivered_out["order_date_ist"].max()),
        "unique_dates_since_launch": int(
            delivered_out.loc[delivered_out["is_since_launch"], "order_date_ist"].nunique()
        ),
        "multi_refund_orders": multi_refund_orders,
        "full_refunds": full_refunds,
        "partial_refunds": partial_refunds,
        "refund_exceeds_gmv": refund_exceeds_gmv,
        "refunds_diff_night_flag_vs_order": refunds_diff_night_flag,
        "refunds_diff_week_vs_order": refunds_diff_week,
        "refunds_on_2026_11_23": refunds_after_window,
        "neg_gmv_delivered": neg_gmv_delivered,
        "discount_gt_gmv": discount_gt_gmv,
        "neg_delivery_fee": neg_delivery_fee,
        "pre_launch_night_orders": pre_launch_night,
        "post_launch_night_non_enabled_stores": post_night_disabled,
        "clean_city_counts_delivered": delivered_out["city"].value_counts().to_dict(),
    }

    with open(OUT_DIR / "cleaning_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run_cleaning()
