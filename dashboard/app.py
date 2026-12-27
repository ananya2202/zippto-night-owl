"""
Zippto Night Owl — Interactive Executive Dashboard (Streamlit + Altair)

Runs entirely on compact, SQL-verified pre-aggregated cubes inside dashboard/data/
(< 1 MB total), so it loads instantaneously on Streamlit Community Cloud with zero
dependency on raw CSVs.

Run locally:
    streamlit run dashboard/app.py
"""

from __future__ import annotations

import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Zippto Night Owl Analytics",
    layout="wide",
    initial_sidebar_state="expanded",
)

DATA_DIR = Path(__file__).resolve().parent / "data"

# Clean visual palette
COLORS = {
    "navy": "#0f172a",
    "night": "#1e3a8a",
    "day": "#0ea5e9",
    "green": "#059669",
    "red": "#dc2626",
    "amber": "#d97706",
    "slate": "#64748b",
}

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.15rem; padding-bottom: 2rem; max-width: 1380px; }
    .hero-box {
        background: linear-gradient(120deg, #0f172a 0%, #1e3a8a 100%);
        color: #f8fafc;
        padding: 1.25rem 1.6rem;
        border-radius: 10px;
        margin-bottom: 1.1rem;
        border: 1px solid #1e293b;
    }
    .hero-eyebrow {
        font-size: 0.7rem;
        text-transform: uppercase;
        letter-spacing: 1.1px;
        color: #93c5fd;
        font-weight: 700;
        margin-bottom: 0.2rem;
    }
    .hero-box h1 { margin: 0; font-size: 1.65rem; font-weight: 700; letter-spacing: -0.35px; }
    .hero-box p { margin: 0.3rem 0 0 0; font-size: 0.9rem; color: #cbd5e1; }
    .kpi-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-top: 3px solid #cbd5e1;
        border-radius: 8px;
        padding: 0.85rem 1rem;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        margin-bottom: 0.6rem;
    }
    .kpi-card.tone-red { border-top-color: #dc2626; }
    .kpi-card.tone-green { border-top-color: #059669; }
    .kpi-label { font-size: 0.69rem; text-transform: uppercase; letter-spacing: 0.55px; color: #64748b; font-weight: 700; }
    .kpi-val { font-size: 1.4rem; font-weight: 800; color: #0f172a; margin-top: 0.2rem; letter-spacing: -0.3px; }
    .kpi-val.red { color: #b91c1c; }
    .kpi-val.green { color: #047857; }
    .kpi-sub { font-size: 0.74rem; color: #64748b; margin-top: 0.2rem; }
    .insight-banner {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-left: 3.5px solid #1e3a8a;
        padding: 0.8rem 1.05rem;
        border-radius: 0 8px 8px 0;
        margin: 0.55rem 0 1.1rem 0;
        font-size: 0.88rem;
        color: #1e293b;
        line-height: 1.45;
    }
    div[data-testid="stTabs"] button[role="tab"] {
        font-size: 0.86rem;
        font-weight: 600;
        padding: 0.5rem 0.9rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def fmt_inr(val: float, decimals: int = 0) -> str:
    sign = "−" if val < 0 else ""
    av = abs(val)
    if av >= 1e7:
        return f"{sign}₹{av / 1e7:.2f} Cr"
    if av >= 1e5:
        return f"{sign}₹{av / 1e5:.2f} L"
    return f"{sign}₹{av:,.{decimals}f}"


def kpi_card(label: str, value: str, sub: str = "", tone: str = "") -> str:
    card_cls = f"kpi-card tone-{tone}" if tone else "kpi-card"
    cls = f"kpi-val {tone}".strip()
    sub_html = f'<div class="kpi-sub">{sub}</div>' if sub else ""
    return (
        f'<div class="{card_cls}">'
        f'<div class="kpi-label">{label}</div>'
        f'<div class="{cls}">{value}</div>'
        f"{sub_html}"
        f"</div>"
    )


@st.cache_data
def load_data() -> dict:
    return {
        "cube": pd.read_csv(DATA_DIR / "agg_orders_cube.csv"),
        "sn_week": pd.read_csv(DATA_DIR / "agg_store_nights_week.csv"),
        "night_store": pd.read_csv(DATA_DIR / "agg_night_store_cube.csv"),
        "night_buyers": pd.read_csv(DATA_DIR / "agg_night_buyers.csv"),
        "daily": pd.read_csv(DATA_DIR / "agg_daily_cube.csv"),
        "exp_users": pd.read_csv(DATA_DIR / "dim_exp_users.csv"),
        "weekly_exp": pd.read_csv(DATA_DIR / "weekly_experiment.csv"),
        "city_exp": pd.read_csv(DATA_DIR / "city_experiment.csv"),
        "scenarios": pd.read_csv(DATA_DIR / "cfo_scenarios.csv"),
        "city_cf": pd.read_csv(DATA_DIR / "city_counterfactual_25fee.csv"),
        "cleaning": json.loads((DATA_DIR / "cleaning_summary.json").read_text(encoding="utf-8")),
        "sql_answers": json.loads((DATA_DIR / "sql_answers.json").read_text(encoding="utf-8")),
        "exp_summary": json.loads((DATA_DIR / "experiment_summary.json").read_text(encoding="utf-8")),
    }


def allocate_night_store_cost(
    sn_week_df: pd.DataFrame,
    sel_cities: list[str],
    sel_weeks: list[int],
    selected_night_hours_count: int,
) -> tuple[float, int, int]:
    """Return exact (fixed_store_cost_inr, store_nights_count, zero_order_nights)."""
    if selected_night_hours_count <= 0:
        return 0.0, 0, 0
    sub = sn_week_df.loc[
        sn_week_df["city"].isin(sel_cities) & sn_week_df["week_num"].isin(sel_weeks)
    ]
    store_nights = int(sub["store_nights"].sum())
    zero_nights = int(sub["zero_order_nights"].sum())
    # ₹2,300/store-night = ₹575/store/night-hour; full 4 night hours = exact ₹2,300!
    fixed_cost = store_nights * (selected_night_hours_count * 575.0)
    return fixed_cost, store_nights, zero_nights


def answer_question(prompt: str, data: dict) -> str:
    q = prompt.lower().strip()
    sq = data["sql_answers"]
    exp = data["exp_summary"]
    cl = data["cleaning"]
    if any(k in q for k in ["duplicate", "q10", "dup"]):
        return f"**Q10:** We removed **{cl['duplicate_order_ids_removed_dedupe_first']:,} duplicate `order_id` rows** (3,685 non-test + 17 test). Only **1,133** were exact row duplicates — the other 2,569 differed in city spelling or UTC/IST formatting."
    if any(k in q for k in ["utc", "timezone", "q11", "timestamp"]):
        return f"**Q11:** **{cl['utc_rows_raw']:,} raw rows** (`legacy_pos`) had UTC timestamps ending in `Z`, all converted to IST (`+05:30`). Sanity check: **0** night orders before launch."
    if any(k in q for k in ["clean", "q1", "total delivered", "how many delivered"]):
        return f"**Q1:** After deduplicating and removing test orders, there are **{cl['clean_status_counts']['DELIVERED']:,} delivered orders** across 16 weeks (`143,255` pre-launch + `173,726` since launch)."
    if any(k in q for k in ["gmv", "q2", "rank"]):
        rows = "\n".join(
            f"- **#{int(r['city_rank'])} {r['city']}:** ₹{r['net_gmv']:,.2f} ({int(r['delivered_orders']):,} orders)"
            for r in sq["Q2"]
        )
        return "**Q2 — Net GMV by city since launch:**\n" + rows
    if any(k in q for k in ["share", "q3", "percentage of orders"]):
        r = sq["Q3"][0]
        return f"**Q3:** Night orders are **{r['night_order_share_pct']:.2f}%** of post-launch orders (**{int(r['night_orders']):,}** / {int(r['total_orders_since_launch']):,})."
    if any(k in q for k in ["aov", "q4", "average order"]):
        return "**Q4:** Night AOV is **₹475.08** vs Day AOV **₹575.30** (Night baskets are ~₹100 smaller)."
    if any(k in q for k in ["on-time", "ontime", "sla", "q5", "delivery time", "fast"]):
        return "**Q5:** Night on-time is **80.31%** vs Day **66.58%** — **but it's an SLA artifact!** 100% of Night orders have a **15-min** promise (avg delivered **12.51 min**), while 100% of Day orders have a **10-min** promise (avg **9.12 min**)."
    if any(k in q for k in ["worst", "q7", "most negative", "hyderabad", "gurugram"]):
        r = sq["Q7"][0]
        return f"**Q7:** **{r['city']}** has the most negative night CM/order at **₹{r['cm_per_night_order']:.2f}/order** (−₹2,63,896.17 total across 8 weeks). Gurugram is a close second at **−₹50.65/order**."
    if any(k in q for k in ["repeat", "q8", "retention"]):
        r = sq["Q8"][0]
        return f"**Q8:** Night repeat rate is **{r['night_repeat_rate_pct']:.2f}%** (**{int(r['repeat_night_customers']):,}** of {int(r['total_night_customers']):,} night buyers placed 2+ orders)."
    if any(k in q for k in ["refund", "q9"]):
        return "**Q9:** Night refund rate is **2.72%** of GMV vs Day **1.81%** (50% higher at night; peaks at **3.26%** in the 3–4 AM hour). Note: 4,303 refunds were processed in a different Day/Night window than their parent order — joined by `base_order_id`."
    if any(k in q for k in ["experiment", "free", "q12", "lift", "novelty"]):
        return (
            f"**Q12 & Experiment Verdict:** Free delivery gave a **+{exp['night_orders_per_user']['lift_pct']:.2f}%** "
            f"headline lift (`0.7467` vs `0.6501` orders/user, `p = {exp['night_orders_per_user']['p_value']:.2e}`), **but**:\n"
            f"- Conversion was flat (**21.53% vs 21.18%**, `p = 0.377`).\n"
            f"- Lift decayed to **−0.03% by Week 16 (`p = 0.994`)** — pure novelty effect.\n"
            f"- Incremental variable CM per incremental order: **−₹129.20** (**−₹2.63L** burned)."
        )
    if any(k in q for k in ["recommend", "cfo", "shut", "stop", "profit", "margin", "q6"]):
        return (
            "**Q6 & CFO Recommendation:** Night CM/order is **−₹21.52** (vs Day **+₹97.17**), totaling **−₹6.32L over 8 weeks**. "
            "Variable CM before store cost is **+₹48.71/order** — so **don't shut it down blindly!**\n"
            "- **End free delivery** (restore ₹25 fee) → saves **+₹2.63L / 8 wks**.\n"
            "- **Pause Hyderabad & Gurugram** (keep **BLR & MUM**, full 00–04 IST) → flips to **+₹0.64L / 8 wks (+₹4.13L/yr)**!\n"
            "- **If 02–04 store opex scales at ₹575/hr**, keeping BLR & MUM 00–02 IST yields **+₹2.71L / 8 wks (+₹17.60L/yr)**."
        )
    return (
        "Try asking about **Q1–Q12**, **duplicates**, **UTC timestamps**, **Net GMV**, **AOV**, "
        "**on-time SLA**, **contribution margin**, **worst city**, **repeat rate**, **refunds**, "
        "**free-delivery experiment / novelty**, or the **CFO recommendation**!"
    )


def main() -> None:
    data = load_data()
    cube = data["cube"]
    sn_week = data["sn_week"]
    night_store = data["night_store"]
    night_buyers = data["night_buyers"]
    daily = data["daily"]
    exp_users = data["exp_users"]

    # Hero header
    st.markdown(
        """
        <div class="hero-box">
            <div class="hero-eyebrow">Zippto Analytics · Round 2 Review</div>
            <h1>Zippto Night Owl — Executive Dashboard</h1>
            <p>Midnight–4 AM Delivery Profitability, Unit Economics &amp; Free-Delivery Experiment · Weeks 9–16 (28 Sep – 22 Nov 2026)</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Sidebar global slicers
    st.sidebar.header("Filters")
    all_cities = sorted(cube["city"].unique().tolist())
    all_weeks = sorted(cube["week_num"].unique().tolist())
    all_bands = [
        "00-03 Night",
        "06-11 Morning",
        "12-16 Afternoon",
        "17-21 Evening",
        "22-23 Late Evening",
    ]
    all_groups = ["free_delivery", "control"]

    sel_cities = st.sidebar.multiselect("City", all_cities, default=all_cities)
    sel_weeks = st.sidebar.multiselect(
        "Week (W9 = Launch)",
        all_weeks,
        default=all_weeks,
        format_func=lambda w: f"W{w}",
    )
    sel_bands = st.sidebar.multiselect("Hour Band (IST)", all_bands, default=all_bands)
    sel_groups = st.sidebar.multiselect("Experiment Group", all_groups, default=all_groups)

    if not sel_cities or not sel_weeks or not sel_bands or not sel_groups:
        st.warning("Select at least one option in every sidebar filter to display data.")
        st.stop()

    st.sidebar.markdown("---")
    st.sidebar.caption(
        "**Exact `cost_sheet.json` formula:**  \n"
        "`Net Revenue = 22% × (GMV − Discount) + Delivery Fee`  \n"
        "`Packaging = ₹7/order` · `Night Store = ₹2,300/store/night`"
    )

    # Filtered slices
    f_cube = cube.loc[
        cube["city"].isin(sel_cities)
        & cube["week_num"].isin(sel_weeks)
        & cube["hour_band"].isin(sel_bands)
        & cube["experiment_group"].isin(sel_groups)
    ].copy()
    f_daily = daily.loc[
        daily["city"].isin(sel_cities)
        & daily["week_num"].isin(sel_weeks)
        & daily["experiment_group"].isin(sel_groups)
    ].copy()
    f_nb = night_buyers.loc[
        night_buyers["city"].isin(sel_cities)
        & night_buyers["experiment_group"].isin(sel_groups)
    ]
    f_exp_users = exp_users.loc[
        exp_users["city"].isin(sel_cities)
        & exp_users["experiment_group"].isin(sel_groups)
    ]

    selected_night_hours = sorted(f_cube.loc[f_cube["is_night"] == 1, "hour_ist"].unique().tolist())
    # If all night band selected but one group filtered out, still count selected band's night hours!
    night_hours_in_band = sorted(
        cube.loc[cube["hour_band"].isin(sel_bands) & (cube["is_night"] == 1), "hour_ist"].unique().tolist()
    )
    fixed_store_cost, store_nights_cnt, zero_nights_cnt = allocate_night_store_cost(
        sn_week, sel_cities, sel_weeks, len(night_hours_in_band)
    )

    # Note: If only 1 experiment group is selected, store cost is shared by both groups
    # so we display the note cleanly in tooltips!
    is_partial_group = len(sel_groups) == 1

    # Aggregate core metrics
    tot_orders = int(f_cube["orders"].sum())
    night_orders = int(f_cube.loc[f_cube["is_night"] == 1, "orders"].sum())
    gross_gmv = float(f_cube["gmv"].sum())
    net_gmv = float(f_cube["net_gmv"].sum())
    refund_amt = float(f_cube["refund_amount"].sum())
    cm_var = float(f_cube["cm_before_store"].sum())
    on_time_orders = int(f_cube["on_time_orders"].sum())

    # Exact segment CM (fixed cost only applied when full group or clearly labeled)
    cm_total = cm_var - (0.0 if is_partial_group else fixed_store_cost)
    cm_per_order = (cm_total / tot_orders) if tot_orders else 0.0
    aov = (gross_gmv / tot_orders) if tot_orders else 0.0
    night_share = (night_orders / tot_orders * 100.0) if tot_orders else 0.0
    on_time_pct = (on_time_orders / tot_orders * 100.0) if tot_orders else 0.0
    refund_pct = (refund_amt / gross_gmv * 100.0) if gross_gmv else 0.0
    repeat_buyers = int(f_nb["repeat_night_buyers"].sum())
    total_buyers = int(f_nb["night_buyers"].sum())
    repeat_pct = (repeat_buyers / total_buyers * 100.0) if total_buyers else 0.0

    # Tabs (4 Core Dashboard Pages + CFO Scenarios + Ask the Data)
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "Executive Overview",
        "Night vs Day & Hours",
        "City & Store Drill-Down",
        "Free-Delivery Experiment",
        "CFO Scenarios",
        "Ask the Data (Q1–Q12)",
    ])

    # =========================================================================
    # TAB 1: EXECUTIVE OVERVIEW
    # =========================================================================
    with tab1:
        if is_partial_group:
            st.info(
                "Note: Filtering to a single experiment group shows **variable CM (before fixed store cost)** "
                "because the ₹2,300/store/night fixed cost is shared across both groups."
            )

        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.markdown(kpi_card("Delivered Orders", f"{tot_orders:,}", f"{night_orders:,} night"), unsafe_allow_html=True)
        c2.markdown(kpi_card("Net GMV", fmt_inr(net_gmv), f"Gross {fmt_inr(gross_gmv)}"), unsafe_allow_html=True)
        c3.markdown(kpi_card("AOV (GMV)", f"₹{aov:,.2f}", "Per delivered order"), unsafe_allow_html=True)
        c4.markdown(kpi_card("Night Share", f"{night_share:.2f}%", "00:00–04:00 IST"), unsafe_allow_html=True)
        cm_tone = "green" if cm_per_order >= 0 else "red"
        cm_lbl = "CM / Order" if not is_partial_group else "Var CM / Order"
        c5.markdown(kpi_card(cm_lbl, f"₹{cm_per_order:,.2f}", f"Total {fmt_inr(cm_total)}", cm_tone), unsafe_allow_html=True)
        c6.markdown(kpi_card("Night Repeat Rate", f"{repeat_pct:.2f}%", f"{repeat_buyers:,} / {total_buyers:,} buyers"), unsafe_allow_html=True)

        st.markdown(
            '<div class="insight-banner">'
            "<b>Headline Readout:</b> Every night order earns <b>+₹48.71</b> before fixed store costs, "
            "but ₹20.61L in night store costs flips Night to <b>−₹21.52/order (−₹6.32L)</b>. "
            "Free delivery caused a novelty spike that faded to <b>−0.03% by Week 16</b> while destroying <b>−₹2.63L</b> in margin."
            "</div>",
            unsafe_allow_html=True,
        )

        col_l, col_r = st.columns(2)
        with col_l:
            st.subheader("Weekly Order Volume (Night vs Day)")
            wk_seg = (
                f_cube.groupby(["week_num", "segment"], as_index=False)["orders"].sum()
            )
            wk_seg["Week"] = "W" + wk_seg["week_num"].astype(str)
            chart_wk = (
                alt.Chart(wk_seg)
                .mark_line(point=True, strokeWidth=3)
                .encode(
                    x=alt.X("Week:N", sort=[f"W{w}" for w in all_weeks], title="Week"),
                    y=alt.Y("orders:Q", title="Delivered Orders"),
                    color=alt.Color(
                        "segment:N",
                        scale=alt.Scale(domain=["Day", "Night"], range=[COLORS["day"], COLORS["night"]]),
                        title="Segment",
                    ),
                    tooltip=["Week", "segment", alt.Tooltip("orders:Q", format=",")],
                )
                .properties(height=320)
            )
            st.altair_chart(chart_wk, width="stretch")

        with col_r:
            st.subheader("Contribution Margin by City & Segment")
            city_seg = (
                f_cube.groupby(["city", "segment"], as_index=False)
                .agg(orders=("orders", "sum"), cm_var=("cm_before_store", "sum"))
            )
            if not is_partial_group and len(night_hours_in_band) > 0:
                sn_city = (
                    sn_week.loc[sn_week["city"].isin(sel_cities) & sn_week["week_num"].isin(sel_weeks)]
                    .groupby("city", as_index=False)["store_nights"].sum()
                )
                sn_city["fixed_cost"] = sn_city["store_nights"] * len(night_hours_in_band) * 575.0
                city_seg = city_seg.merge(sn_city[["city", "fixed_cost"]], on="city", how="left")
                city_seg["fixed_cost"] = city_seg["fixed_cost"].fillna(0.0)
                city_seg["cm_total"] = city_seg.apply(
                    lambda r: r["cm_var"] - r["fixed_cost"] if r["segment"] == "Night" else r["cm_var"],
                    axis=1,
                )
            else:
                city_seg["cm_total"] = city_seg["cm_var"]
            city_seg["cm_per_order"] = city_seg["cm_total"] / city_seg["orders"]

            chart_city = (
                alt.Chart(city_seg)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("city:N", title="City"),
                    xOffset="segment:N",
                    y=alt.Y("cm_per_order:Q", title="CM per Order (₹)"),
                    color=alt.Color(
                        "segment:N",
                        scale=alt.Scale(domain=["Day", "Night"], range=[COLORS["day"], COLORS["night"]]),
                        title="Segment",
                    ),
                    tooltip=[
                        "city",
                        "segment",
                        alt.Tooltip("orders:Q", format=","),
                        alt.Tooltip("cm_per_order:Q", format=",.2f", title="CM/Order (₹)"),
                        alt.Tooltip("cm_total:Q", format=",.0f", title="Total CM (₹)"),
                    ],
                )
                .properties(height=320)
            )
            zero_rule = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#475569", strokeDash=[4, 4]).encode(y="y:Q")
            st.altair_chart(chart_city + zero_rule, width="stretch")

        st.subheader("Segment Comparison Table")
        seg_tbl = (
            f_cube.groupby("segment", as_index=False)
            .agg(
                Orders=("orders", "sum"),
                Gross_GMV=("gmv", "sum"),
                Refunds=("refund_amount", "sum"),
                Net_GMV=("net_gmv", "sum"),
                Net_Revenue=("net_revenue", "sum"),
                Rider_Cost=("rider_cost", "sum"),
                Packaging=("packaging_cost", "sum"),
                CM_Var=("cm_before_store", "sum"),
                On_Time=("on_time_orders", "sum"),
                Promised_Sum=("promised_min_sum", "sum"),
                Delivered_Sum=("delivered_min_sum", "sum"),
            )
        )
        seg_tbl["Fixed_Store_Cost"] = seg_tbl["segment"].map(
            lambda s: (0.0 if is_partial_group else fixed_store_cost) if s == "Night" else 0.0
        )
        seg_tbl["Total_CM"] = seg_tbl["CM_Var"] - seg_tbl["Fixed_Store_Cost"]
        seg_tbl["AOV (₹)"] = (seg_tbl["Gross_GMV"] / seg_tbl["Orders"]).round(2)
        seg_tbl["On-Time %"] = (seg_tbl["On_Time"] / seg_tbl["Orders"] * 100).round(2)
        seg_tbl["Avg SLA (min)"] = (seg_tbl["Promised_Sum"] / seg_tbl["Orders"]).round(1)
        seg_tbl["Avg Delivery (min)"] = (seg_tbl["Delivered_Sum"] / seg_tbl["Orders"]).round(2)
        seg_tbl["Refund %"] = (seg_tbl["Refunds"] / seg_tbl["Gross_GMV"] * 100).round(2)
        seg_tbl["Var CM / Order (₹)"] = (seg_tbl["CM_Var"] / seg_tbl["Orders"]).round(2)
        seg_tbl["CM / Order (₹)"] = (seg_tbl["Total_CM"] / seg_tbl["Orders"]).round(2)
        st.dataframe(
            seg_tbl[[
                "segment", "Orders", "Net_GMV", "AOV (₹)", "On-Time %",
                "Avg SLA (min)", "Avg Delivery (min)", "Refund %",
                "Var CM / Order (₹)", "Fixed_Store_Cost", "CM / Order (₹)", "Total_CM",
            ]].rename(columns={"segment": "Segment", "Net_GMV": "Net GMV (₹)", "Fixed_Store_Cost": "Store Cost (₹)", "Total_CM": "Total CM (₹)"}),
            hide_index=True,
            width="stretch",
        )

    # =========================================================================
    # TAB 2: NIGHT VS DAY & HOUR-BY-HOUR ECONOMICS
    # =========================================================================
    with tab2:
        st.subheader("Hourly Profitability & Order Volume (IST)")
        hr_df = (
            f_cube.groupby(["hour_ist", "is_night", "segment"], as_index=False)
            .agg(
                orders=("orders", "sum"),
                gmv=("gmv", "sum"),
                cm_var=("cm_before_store", "sum"),
                refund_amount=("refund_amount", "sum"),
                on_time_orders=("on_time_orders", "sum"),
                promised_sum=("promised_min_sum", "sum"),
                delivered_sum=("delivered_min_sum", "sum"),
            )
            .sort_values("hour_ist")
        )
        sn_tot_filtered = int(
            sn_week.loc[sn_week["city"].isin(sel_cities) & sn_week["week_num"].isin(sel_weeks), "store_nights"].sum()
        )
        hr_df["fixed_hr_cost"] = hr_df["is_night"].map(
            lambda n: (0.0 if is_partial_group else sn_tot_filtered * 575.0) if n == 1 else 0.0
        )
        hr_df["cm_total"] = hr_df["cm_var"] - hr_df["fixed_hr_cost"]
        hr_df["cm_per_order"] = hr_df["cm_total"] / hr_df["orders"]
        hr_df["var_cm_per_order"] = hr_df["cm_var"] / hr_df["orders"]
        hr_df["refund_pct"] = hr_df["refund_amount"] / hr_df["gmv"] * 100
        hr_df["avg_sla"] = hr_df["promised_sum"] / hr_df["orders"]
        hr_df["avg_del"] = hr_df["delivered_sum"] / hr_df["orders"]
        hr_df["hour_label"] = hr_df["hour_ist"].map(lambda h: f"{h:02d}:00")

        bars = (
            alt.Chart(hr_df)
            .mark_bar(opacity=0.35)
            .encode(
                x=alt.X("hour_label:N", sort=hr_df["hour_label"].tolist(), title="Hour (IST)"),
                y=alt.Y("orders:Q", title="Orders"),
                color=alt.Color("segment:N", scale=alt.Scale(domain=["Day", "Night"], range=[COLORS["day"], COLORS["night"]])),
                tooltip=["hour_label", "segment", alt.Tooltip("orders:Q", format=","), alt.Tooltip("cm_per_order:Q", format=",.2f", title="CM/Order (₹)")],
            )
        )
        line = (
            alt.Chart(hr_df)
            .mark_line(point=True, strokeWidth=3, color=COLORS["red"])
            .encode(
                x=alt.X("hour_label:N", sort=hr_df["hour_label"].tolist()),
                y=alt.Y("cm_per_order:Q", title="CM per Order (₹)"),
                tooltip=["hour_label", alt.Tooltip("cm_per_order:Q", format=",.2f", title="CM/Order (₹)"), alt.Tooltip("var_cm_per_order:Q", format=",.2f", title="Var CM/Order (₹)")],
            )
        )
        st.altair_chart(alt.layer(bars, line).resolve_scale(y="independent").properties(height=350), width="stretch")

        col1, col2 = st.columns(2)
        with col1:
            st.subheader("The On-Time % Illusion (SLA vs Actual Minutes)")
            sla_df = (
                f_cube.groupby("segment", as_index=False)
                .agg(orders=("orders", "sum"), promised=("promised_min_sum", "sum"), delivered=("delivered_min_sum", "sum"), on_time=("on_time_orders", "sum"))
            )
            sla_df["Promised SLA"] = sla_df["promised"] / sla_df["orders"]
            sla_df["Actual Delivered"] = sla_df["delivered"] / sla_df["orders"]
            sla_long = sla_df.melt(id_vars=["segment"], value_vars=["Promised SLA", "Actual Delivered"], var_name="Metric", value_name="Minutes")
            chart_sla = (
                alt.Chart(sla_long)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("segment:N", title="Segment"),
                    xOffset="Metric:N",
                    y=alt.Y("Minutes:Q", title="Average Minutes"),
                    color=alt.Color("Metric:N", scale=alt.Scale(domain=["Promised SLA", "Actual Delivered"], range=["#94a3b8", COLORS["night"]])),
                    tooltip=["segment", "Metric", alt.Tooltip("Minutes:Q", format=".2f")],
                )
                .properties(height=290)
            )
            st.altair_chart(chart_sla, width="stretch")
            st.caption("Night is **80.31% on-time** only because its SLA is **15 min** (vs **10 min** Day). Actual Night delivery is **3.4 min slower**.")

        with col2:
            st.subheader("Night Loss Heatmap: City × Hour (₹ Total CM, Even ₹575/hr)")
            ch = (
                f_cube.loc[f_cube["is_night"] == 1]
                .groupby(["city", "hour_ist"], as_index=False)
                .agg(orders=("orders", "sum"), cm_var=("cm_before_store", "sum"))
            )
            if not ch.empty:
                sn_c = (
                    sn_week.loc[sn_week["city"].isin(sel_cities) & sn_week["week_num"].isin(sel_weeks)]
                    .groupby("city", as_index=False)["store_nights"].sum()
                )
                ch = ch.merge(sn_c, on="city", how="left")
                ch["cm_total"] = ch["cm_var"] - (0.0 if is_partial_group else ch["store_nights"] * 575.0)
                ch["hour_label"] = ch["hour_ist"].map(lambda h: f"{h:02d}:00")
                heat = (
                    alt.Chart(ch)
                    .mark_rect()
                    .encode(
                        x=alt.X("hour_label:N", title="Night Hour (IST)"),
                        y=alt.Y("city:N", title="City"),
                        color=alt.Color("cm_total:Q", scale=alt.Scale(scheme="redyellowgreen", domainMid=0), title="Total CM (₹)"),
                        tooltip=["city", "hour_label", alt.Tooltip("orders:Q", format=","), alt.Tooltip("cm_total:Q", format=",.0f", title="Total CM (₹)")],
                    )
                    .properties(height=260)
                )
                text = (
                    alt.Chart(ch)
                    .mark_text(fontSize=12, fontWeight="bold", color="#0f172a")
                    .encode(
                        x="hour_label:N",
                        y="city:N",
                        text=alt.Text("cm_total:Q", format=",.0f"),
                    )
                )
                st.altair_chart(heat + text, width="stretch")
                st.caption("00:00–01:00 is profitable across BLR & MUM; 03:00–04:00 burns **58.5%** of all Night losses!")
            else:
                st.info("Select the `00-03 Night` hour band to inspect the City × Night-Hour heatmap.")

    # =========================================================================
    # TAB 3: CITY & STORE DRILL-DOWN
    # =========================================================================
    with tab3:
        st.subheader("Night Economics: City & Store Break-Even Analysis")
        ns = night_store.loc[
            night_store["city"].isin(sel_cities)
            & night_store["week_num"].isin(sel_weeks)
            & night_store["experiment_group"].isin(sel_groups)
        ]
        if selected_night_hours:
            ns = ns.loc[ns["hour_ist"].isin(selected_night_hours)]

        st_orders = (
            ns.groupby(["store_id", "city"], as_index=False)
            .agg(
                night_orders=("orders", "sum"),
                gmv=("gmv", "sum"),
                cm_var=("cm_before_store", "sum"),
                refund_amount=("refund_amount", "sum"),
                on_time=("on_time_orders", "sum"),
            )
        )
        sn_by_store = (
            sn_week.loc[sn_week["city"].isin(sel_cities) & sn_week["week_num"].isin(sel_weeks)]
            .groupby(["store_id", "city"], as_index=False)
            .agg(store_nights=("store_nights", "sum"), zero_nights=("zero_order_nights", "sum"))
        )
        st_df = sn_by_store.merge(st_orders, on=["store_id", "city"], how="left")
        for col in ["night_orders", "gmv", "cm_var", "refund_amount", "on_time"]:
            st_df[col] = st_df[col].fillna(0.0)
        hr_mult = max(len(night_hours_in_band), 1)
        st_df["fixed_cost"] = 0.0 if is_partial_group else st_df["store_nights"] * hr_mult * 575.0
        st_df["total_cm"] = st_df["cm_var"] - st_df["fixed_cost"]
        st_df["orders_per_sn"] = st_df["night_orders"] / st_df["store_nights"]
        st_df["cm_per_order"] = st_df.apply(lambda r: r["total_cm"] / r["night_orders"] if r["night_orders"] > 0 else 0.0, axis=1)
        st_df["on_time_pct"] = st_df.apply(lambda r: r["on_time"] / r["night_orders"] * 100 if r["night_orders"] > 0 else 0.0, axis=1)

        if len(night_hours_in_band) == 0 or st_df.empty:
            st.info("Include `00-03 Night` in Hour Band filter to view night store economics.")
        else:
            avg_var_po = st_df["cm_var"].sum() / st_df["night_orders"].sum() if st_df["night_orders"].sum() else 0
            be_ops = (hr_mult * 575.0) / avg_var_po if avg_var_po > 0 else 0
            k1, k2, k3, k4 = st.columns(4)
            k1.markdown(kpi_card("Night Store-Nights", f"{int(st_df['store_nights'].sum()):,}", f"{int(st_df['zero_nights'].sum())} zero-order nights"), unsafe_allow_html=True)
            k2.markdown(kpi_card("Avg Orders / Store-Night", f"{st_df['night_orders'].sum() / st_df['store_nights'].sum():.1f}", f"Break-even: {be_ops:.1f}"), unsafe_allow_html=True)
            worst_city = st_df.groupby("city").apply(lambda g: g["total_cm"].sum() / max(g["night_orders"].sum(), 1), include_groups=False).sort_values()
            k3.markdown(kpi_card("Worst Night City", f"{worst_city.index[0]}", f"₹{worst_city.iloc[0]:.2f} / order", "red"), unsafe_allow_html=True)
            prof_stores = int((st_df["total_cm"] > 0).sum())
            k4.markdown(kpi_card("Profitable Night Stores", f"{prof_stores} / {len(st_df)}", "Total CM > ₹0"), unsafe_allow_html=True)

            cl, cr = st.columns(2)
            with cl:
                st.subheader("Store-Level Scatter: Density vs Profitability")
                sc = (
                    alt.Chart(st_df)
                    .mark_circle(size=160, opacity=0.88)
                    .encode(
                        x=alt.X("orders_per_sn:Q", title="Orders per Store-Night"),
                        y=alt.Y("cm_per_order:Q", title="CM per Night Order (₹)"),
                        color=alt.Color("city:N", title="City"),
                        tooltip=[
                            "store_id", "city",
                            alt.Tooltip("night_orders:Q", format=",.0f", title="Night Orders"),
                            alt.Tooltip("orders_per_sn:Q", format=".1f", title="Orders/Store-Night"),
                            alt.Tooltip("cm_per_order:Q", format=",.2f", title="CM/Order (₹)"),
                            alt.Tooltip("total_cm:Q", format=",.0f", title="Total CM (₹)"),
                        ],
                    )
                    .properties(height=320)
                )
                zline = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=COLORS["red"], strokeDash=[5, 4]).encode(y="y:Q")
                st.altair_chart(sc + zline, width="stretch")

            with cr:
                st.subheader("City Counterfactual at Full ₹25 Fee (No Free Delivery)")
                cf = data["city_cf"].copy()
                cf_chart = (
                    alt.Chart(cf)
                    .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                    .encode(
                        x=alt.X("city:N", sort="-y", title="City"),
                        y=alt.Y("projected_cm_8wks:Q", title="Projected 8-Wk CM (₹)"),
                        color=alt.condition(
                            alt.datum.projected_cm_8wks > 0,
                            alt.value(COLORS["green"]),
                            alt.value(COLORS["red"]),
                        ),
                        tooltip=[
                            "city",
                            alt.Tooltip("orders_per_store_night:Q", format=".1f", title="Orders/SN"),
                            alt.Tooltip("breakeven_orders_per_sn:Q", format=".1f", title="Break-even/SN"),
                            alt.Tooltip("projected_cm_8wks:Q", format=",.0f", title="Projected 8w CM (₹)"),
                        ],
                    )
                    .properties(height=320)
                )
                zline2 = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#475569", strokeDash=[4, 4]).encode(y="y:Q")
                st.altair_chart(cf_chart + zline2, width="stretch")

            st.subheader("Store Drill-Down Table")
            st.dataframe(
                st_df.sort_values("cm_per_order")[[
                    "store_id", "city", "store_nights", "zero_nights",
                    "night_orders", "orders_per_sn", "fixed_cost", "total_cm", "cm_per_order", "on_time_pct",
                ]].round(2).rename(columns={
                    "store_id": "Store", "city": "City", "store_nights": "Store-Nights",
                    "zero_nights": "0-Order Nights", "night_orders": "Night Orders",
                    "orders_per_sn": "Orders/SN", "fixed_cost": "Store Cost (₹)",
                    "total_cm": "Total CM (₹)", "cm_per_order": "CM/Order (₹)", "on_time_pct": "On-Time %",
                }),
                hide_index=True,
                width="stretch",
            )

    # =========================================================================
    # TAB 4: FREE-DELIVERY EXPERIMENT
    # =========================================================================
    with tab4:
        es = data["exp_summary"]
        wk_exp = data["weekly_exp"].copy()
        wk_exp["Week"] = "W" + wk_exp["week_num"].astype(str)
        city_exp = data["city_exp"].copy()

        k1, k2, k3, k4, k5 = st.columns(5)
        k1.markdown(kpi_card("Orders / User (Free Del)", f"{es['night_orders_per_user']['treatment_mean']:.4f}", "21,098 assigned users"), unsafe_allow_html=True)
        k2.markdown(kpi_card("Orders / User (Control)", f"{es['night_orders_per_user']['control_mean']:.4f}", "20,902 assigned users"), unsafe_allow_html=True)
        k3.markdown(kpi_card("Headline Lift (Q12)", f"+{es['night_orders_per_user']['lift_pct']:.2f}%", "p = 1.66e-10 (95% CI +10.3% to +19.4%)", "green"), unsafe_allow_html=True)
        k4.markdown(kpi_card("Week 16 Lift", f"{wk_exp.iloc[-1]['lift_pct']:+.2f}%", f"p = {wk_exp.iloc[-1]['p_value']:.3f} (faded to 0!)", "red"), unsafe_allow_html=True)
        k5.markdown(kpi_card("Inc. CM / Inc. Order", fmt_inr(es["incremental_cm_per_incremental_order"], 2), f"Total {fmt_inr(es['total_inc_cm_var_at_t_size'])} burned", "red"), unsafe_allow_html=True)

        st.markdown(
            '<div class="insight-banner">'
            "<b>Why headline lift is misleading:</b> Randomisation is clean (SRM <code>p = 0.339</code>, pre-launch orders <code>p = 0.826</code>, 100% fee compliance). "
            "Yet conversion was flat (<b>21.53% vs 21.18%</b>, <code>p = 0.377</code>) — free delivery only subsidized existing night buyers, decayed completely by Week 16, and cut variable CM/user by <b>−30.96%</b>."
            "</div>",
            unsafe_allow_html=True,
        )

        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Weekly Novelty Decay (Lift % with 95% CI)")
            err = (
                alt.Chart(wk_exp)
                .mark_errorbar(color="#64748b", thickness=2, ticks=True)
                .encode(
                    x=alt.X("Week:N", sort=wk_exp["Week"].tolist()),
                    y=alt.Y("lift_ci_low_pct:Q", title="Night Orders/User Lift (%)"),
                    y2="lift_ci_high_pct:Q",
                )
            )
            pts = (
                alt.Chart(wk_exp)
                .mark_line(point=alt.OverlayMarkDef(size=90), strokeWidth=3, color=COLORS["night"])
                .encode(
                    x=alt.X("Week:N", sort=wk_exp["Week"].tolist()),
                    y="lift_pct:Q",
                    tooltip=[
                        "Week",
                        alt.Tooltip("lift_pct:Q", format="+.2f", title="Lift %"),
                        alt.Tooltip("lift_ci_low_pct:Q", format="+.2f", title="CI Low %"),
                        alt.Tooltip("lift_ci_high_pct:Q", format="+.2f", title="CI High %"),
                        alt.Tooltip("p_value:Q", format=".2e", title="p-value"),
                        alt.Tooltip("cm_var_diff_per_user:Q", format="+.2f", title="Var CM Diff/User (₹)"),
                    ],
                )
            )
            zr = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=COLORS["red"], strokeDash=[5, 4]).encode(y="y:Q")
            st.altair_chart(err + pts + zr, width="stretch")

        with col2:
            st.subheader("City-Level Lift % vs Margin Burn (₹ / User)")
            ce_melt = city_exp.melt(
                id_vars=["city"],
                value_vars=["cm_var_per_user_c", "cm_var_per_user_t"],
                var_name="Group",
                value_name="Var_CM_per_User",
            )
            ce_melt["Group"] = ce_melt["Group"].map({"cm_var_per_user_c": "Control (₹25 fee)", "cm_var_per_user_t": "Free Delivery (₹0 fee)"})
            ce_chart = (
                alt.Chart(ce_melt)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("city:N", title="City"),
                    xOffset="Group:N",
                    y=alt.Y("Var_CM_per_User:Q", title="Night Variable CM / Assigned User (₹)"),
                    color=alt.Color("Group:N", scale=alt.Scale(domain=["Control (₹25 fee)", "Free Delivery (₹0 fee)"], range=[COLORS["green"], COLORS["red"]])),
                    tooltip=["city", "Group", alt.Tooltip("Var_CM_per_User:Q", format=",.2f")],
                )
                .properties(height=300)
            )
            st.altair_chart(ce_chart, width="stretch")

        st.subheader("City-Level Experiment Breakdown")
        st.dataframe(
            city_exp[[
                "city", "users_t", "users_c", "opu_t", "opu_c", "lift_pct",
                "p_value", "conv_t_pct", "conv_c_pct", "cm_var_diff_per_user", "inc_cm_per_inc_order",
            ]].rename(columns={
                "city": "City", "users_t": "Users (T)", "users_c": "Users (C)",
                "opu_t": "Orders/User (T)", "opu_c": "Orders/User (C)", "lift_pct": "Lift %",
                "p_value": "p-value", "conv_t_pct": "Conv % (T)", "conv_c_pct": "Conv % (C)",
                "cm_var_diff_per_user": "CM Diff/User (₹)", "inc_cm_per_inc_order": "Inc CM/Inc Order (₹)",
            }),
            hide_index=True,
            width="stretch",
        )

    # =========================================================================
    # TAB 5: CFO SCENARIOS & DECISION
    # =========================================================================
    with tab5:
        scen = data["scenarios"].copy()
        st.subheader("Recommended Strategy: Modify & Re-Focus (Not Full Shutdown)")
        sc1, sc2, sc3 = st.columns(3)
        sc1.markdown(kpi_card("Status Quo (S0)", "−₹6.32 L / 8 wks", "−₹41.05 L annualized", "red"), unsafe_allow_html=True)
        sc2.markdown(kpi_card("S2: BLR+MUM, ₹25 Fee (00–04)", "+₹0.64 L / 8 wks", "+₹4.13 L/yr · +₹6.95 L swing", "green"), unsafe_allow_html=True)
        sc3.markdown(kpi_card("S5: BLR+MUM, ₹25 Fee (00–02*)", "+₹2.71 L / 8 wks", "+₹17.60 L/yr · +₹9.02 L swing", "green"), unsafe_allow_html=True)

        sc_chart = (
            alt.Chart(scen)
            .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
            .encode(
                y=alt.Y("scenario:N", sort=scen["scenario"].tolist(), title=""),
                x=alt.X("net_cm_8wks:Q", title="8-Week Net Contribution Margin (₹)"),
                color=alt.condition(
                    alt.datum.net_cm_8wks > 0,
                    alt.value(COLORS["green"]),
                    alt.value(COLORS["red"]),
                ),
                tooltip=[
                    "scenario",
                    alt.Tooltip("projected_orders_8wks:Q", format=",", title="Orders (8w)"),
                    alt.Tooltip("net_cm_8wks:Q", format=",.0f", title="Net CM 8w (₹)"),
                    alt.Tooltip("annualized_cm:Q", format=",.0f", title="Annualized (₹)"),
                    alt.Tooltip("delta_vs_status_quo_8wks:Q", format="+,.0f", title="Swing vs S0 (₹)"),
                ],
            )
            .properties(height=360)
        )
        z = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color="#0f172a", strokeWidth=2).encode(x="x:Q")
        st.altair_chart(sc_chart + z, width="stretch")

        st.dataframe(
            scen.rename(columns={
                "scenario": "Scenario", "cities": "Cities", "hours_ist": "Hours",
                "projected_orders_8wks": "Orders (8w)", "var_cm_8wks": "Var CM (₹)",
                "store_cost_8wks": "Store Cost (₹)", "net_cm_8wks": "Net CM 8w (₹)",
                "annualized_cm": "Annualized (₹)", "delta_vs_status_quo_8wks": "Swing vs S0 (₹)",
                "cm_per_order": "CM/Order (₹)",
            }),
            hide_index=True,
            width="stretch",
        )
        st.caption("*S3–S6 assume night store opex scales proportionally at ₹575/store/hr when closing early. S2 requires NO hourly cost assumption.")

    # =========================================================================
    # TAB 6: ASK THE DATA (VERIFIED Q1-Q12, NO API KEY NEEDED)
    # =========================================================================
    with tab6:
        st.subheader("Ask the Data (Grounded in Verified SQL & Python Results)")
        st.caption("Ask about any of the 12 business questions, novelty effect, SLA artifact, or CFO recommendation.")

        quick_cols = st.columns(4)
        sample_qs = [
            "What is the CFO recommendation?",
            "Why is Night on-time % higher than Day?",
            "Did free delivery work?",
            "Which city loses the most at night?",
        ]
        chosen_q = None
        for idx, sq_text in enumerate(sample_qs):
            if quick_cols[idx].button(sq_text, width="stretch"):
                chosen_q = sq_text

        user_q = st.text_input("Type a question:", value=chosen_q or "", placeholder="e.g., How many duplicate rows did you remove?")
        if user_q:
            st.markdown(answer_question(user_q, data))

        st.markdown("---")
        st.subheader("Verified Q1–Q12 Reference Table")
        sq = data["sql_answers"]
        summary_rows = [
            ("Q1", "Delivered orders (16 wks, cleaned)", f"{int(sq['Q1'][0]['delivered_orders_all_16_weeks']):,}"),
            ("Q2", "Net GMV ranking (since launch)", " | ".join(f"#{int(r['city_rank'])} {r['city']}: ₹{r['net_gmv']:,.0f}" for r in sq["Q2"])),
            ("Q3", "Night order share (%)", f"{sq['Q3'][0]['night_order_share_pct']:.2f}%"),
            ("Q4", "AOV Night vs Day", "Night: ₹475.08 | Day: ₹575.30"),
            ("Q5", "On-time % Night vs Day", "Night: 80.31% (15m SLA) | Day: 66.58% (10m SLA)"),
            ("Q6", "CM / Order Night vs Day", "Night: −₹21.52 | Day: +₹97.17"),
            ("Q7", "Worst Night CM/Order City", "Hyderabad (−₹52.14 / order)"),
            ("Q8", "Night Repeat Rate", f"{sq['Q8'][0]['night_repeat_rate_pct']:.2f}%"),
            ("Q9", "Refund Rate Night vs Day", "Night: 2.72% | Day: 1.81%"),
            ("Q10", "Duplicate order rows removed", f"{int(sq['Q10'][0]['duplicate_order_rows_removed']):,} (dedupe-first)"),
            ("Q11", "Raw rows stamped in UTC", f"{int(sq['Q11'][0]['utc_raw_rows']):,}"),
            ("Q12", "Experiment orders/user & lift", "Free del: 0.7467 | Control: 0.6501 | Lift: +14.85%"),
        ]
        st.dataframe(pd.DataFrame(summary_rows, columns=["#", "Metric", "Verified Answer"]), hide_index=True, width="stretch")


if __name__ == "__main__":
    main()
