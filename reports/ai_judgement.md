# M7 – AI Judgement Report (Zippto Night Owl)

The competition permits any AI tool, provided I understand every line submitted, verify outputs independently, and identify a real mistake made by AI. Below is an honest log from this project.

---

## 1. Where AI Helped

- **Scaffolding & boilerplate speed:** Rapidly structuring modular Python scripts (`src/cleaning.py`, `src/metrics.py`, `src/build_db_and_sql.py`, `src/analysis.py`, `src/export_streamlit_data.py`, `src/scenarios.py`) and clean, readable SQL queries (`sql/business_questions.sql`).
- **Statistical testing & reporting:** Generating clean implementations for Welch's t-test with Satterthwaite degrees of freedom, two-proportion z-tests, chi-square SRM checks, Mann–Whitney U tests, and weekly confidence intervals.
- **Dashboard acceleration:** Building the 6-tab Streamlit + Altair dashboard (`dashboard/app.py`) backed by compact exact pre-aggregated cubes (`dashboard/data/`), with an assertion-free fix for Altair 6's `mark_errorbar(thickness=2)` API caught during automated testing (`AppTest`).

---

## 2. How I Verified Every Output

1. **Assertion-driven cleaning (`src/cleaning.py`):** Every invariant fails loudly if violated — `0` unmapped cities, `0` mismatches between `city` and `stores.csv`, `0` conflicting values inside duplicate `order_id` groups after TZ/city fix, `0` orphan IDs, `0` pre-launch night orders, `0` night orders at non-night-enabled stores, `0` unlinked refunds.
2. **Independent SQL vs Pandas cross-check (`src/build_db_and_sql.py`):** Every single one of the **12 SQL queries** in `sql/business_questions.sql` executes against `data/processed/zippto.db` and is asserted equal to an independent Pandas calculation within rounding tolerance (`< 0.02`).
3. **Domain sanity checks that caught hidden stories:**
   - Verified `orders.csv` max date (`2026-11-23`) belonged to **36 late-processed refunds**, leaving exactly **56 post-launch delivery days** (`2026-09-28` to `2026-11-22`).
   - Verified *why* Night on-time % (80.31%) beat Day (66.58%) by inspecting `promised_minutes` (Night = **15 min**, Day = **10 min**).
   - Verified **control-arm compliance** (`free_delivery` paid ₹0 at night, `control` paid ₹25 at night, both paid ₹15 during day).

---

## 3. Real Mistakes / Wrong Assumptions Caught During the Build

### Primary Mistake — Wrong Net Revenue Formula in the Initial AI Project Brief
- **What the AI-drafted brief said:**  
  `Net Revenue = GMV - Discounts`, then `Contribution Margin = Net Revenue - Rider Cost - Packaging Cost - Store Cost`.
- **What the actual dataset ([`data/cost_sheet.json`](../data/cost_sheet.json)) specifies:**  
  `Net Revenue = 22% of (GMV - Discount) + Delivery Fee`.
- **Why this mattered hugely:** Using the brief's formula would have overstated night revenue by **~4×** (treating full merchandise GMV of ₹475 as Zippto's revenue instead of Zippto's 22% gross margin + ₹0–₹25 delivery fee = ~₹114/order!). Every single profitability finding (Night CM/order `-₹21.52`, Hyderabad `-₹52.14`, Day `+₹97.17`, and the CFO recommendation) would have been completely wrong.
- **How it was caught & fixed:** Inspecting `data/cost_sheet.json` *before* writing any metric code, implementing the exact formula in both `src/metrics.py` and `sql/business_questions.sql`, and adding refund-adjusted sensitivities alongside it.

### Two Additional Real Traps Avoided Through Verification
1. **Exact vs Logical Duplicates (Q10):** A naive `df.drop_duplicates()` removes only **1,133** rows, leaving **2,569** duplicate `order_id` records that differ in city spelling or UTC-vs-IST formatting. Deduplicating by `order_id` *after* standardizing city and timezone catches all **3,702** duplicates.
2. **Refund Timestamp Drift:** Grouping `REFUNDED` rows by their own `created_at` timestamp (rather than joining via `base_order_id` with `-R` stripped) would misattribute **4,303** refunds between Night and Day and shift **586** refunds into the wrong week.
3. **Minor shell syntax slip:** Chaining `git init && python src/cleaning.py` failed in Windows PowerShell 5.1 (`&&` isn't supported there); caught immediately and re-run cleanly with `;`.

---

## Key Principle Going Forward
Treat every AI-generated number, formula, and brief as a **hypothesis** until verified directly against raw source files (`cost_sheet.json`, `questions.md`) and cross-checked across two independent engines (SQL + Python).
