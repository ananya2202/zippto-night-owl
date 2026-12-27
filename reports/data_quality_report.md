# M1 – Data Quality Report (Zippto Night Owl)

**Pipeline script:** `src/cleaning.py`  
**Audit artifact:** `data/processed/cleaning_summary.json`  
**Cleaned outputs:** `data/processed/orders_delivered_clean.parquet` (and `.csv`), `orders_cancelled_clean.csv`, `refunds_clean.csv`, `orders_all_clean.csv`

---

## 1. Row Reconciliation Waterfall

| Stage | Rows | Delta | Notes |
|---|---:|---:|---|
| Raw `orders.csv` | **340,249** | — | 321,328 `DELIVERED`, 10,128 `REFUNDED`, 8,793 `CANCELLED` |
| Remove duplicate `order_id` rows (dedupe-first) | **336,547** | **-3,702** | 3,477 `DELIVERED`, 123 `REFUNDED`, 102 `CANCELLED` |
| Remove test orders (`is_test == True`) | **335,647** | **-900** | 917 raw test rows (17 were duplicate `order_id`s) |
| Split out `CANCELLED` | 326,986 | -8,661 | Preserved in `orders_cancelled_clean.csv` |
| Split out `REFUNDED` (joined onto delivered by `base_order_id`) | **316,981** | -10,005 | Preserved in `refunds_clean.csv` & joined onto delivered orders |
| **Cleaned `DELIVERED` orders (16 weeks)** | **316,981** | — | 143,255 pre-launch + **173,726 since launch** (29,343 Night / 144,383 Day) |

> **Order-of-operations note for Q10:** Deduplicating first removes **3,702** duplicate `order_id` rows (3,685 non-test + 17 test). Filtering test orders first would remove **3,685** duplicate rows and 917 test rows, yielding the **exact same 335,647** clean unique rows.

---

## 2. Planted Data-Quality Issues & Fixes

| Issue | Raw Impact | Root Cause & Exact Fix | Verification |
|---|---|---|---|
| **Logical duplicate `order_id`s** | **3,702** dup rows (only 1,133 exact row dups!) | 1,794 duplicate pairs differed in `city` spelling; 1,547 differed in `source_system` (`legacy_pos` UTC vs `app` IST). Normalized city & TZ **before** deduping; kept `app` row deterministically. | **0** duplicate groups had conflicting values on any business field after normalization. |
| **Mixed UTC / IST timestamps** | **102,224** UTC rows (`legacy_pos`), 238,025 IST (`app`) | `legacy_pos` rows end in `Z` (ISO UTC). Converted via `utc=True → tz_convert('Asia/Kolkata')`; localized `app` to `Asia/Kolkata`. | **0** mismatch between `source_system=='legacy_pos'` and trailing `Z`; **0** night orders (00–03 IST) before launch. |
| **Inconsistent city spellings** | **102,359** rows modified (13 raw values → 4 canonical) | Trailing whitespace (`'bengaluru '`, `'hyderabad '`), lowercase (`'mumbai'`, `'gurugram'`), aliases (`'Bangalore'`, `'BLR'`, `'Bombay'`, `'Gurgaon'`, `'Hyd'`). | **0** unmapped cities; **0** mismatches vs `stores.csv` after standardization. |
| **Test orders** | **917** raw rows (900 unique) | `is_test == True`, `order_id` prefix `T`, `customer_id = 'C_TEST_QA'`, `gmv = ₹1.00`. Excluded from all business metrics. | **100%** agreement across all 3 test flags; **0** orphan `customer_id`s remain. |
| **Refunds as separate negative rows** | **10,005** unique refunds (9,939 partial, 66 full) | `order_id` ends in `-R` (e.g., `O0306630-R`), negative `gmv`, `discount=0`, `delivery_fee=0`. Stripped `-R` suffix to link 100% to `DELIVERED` `base_order_id`. | **0** unlinked refunds; **0** multi-refund orders; **0** refunds exceeding original GMV. |

---

## 3. Additional Analytical Catch: Refund Timing Drift

Because refunds are logged when *processed* rather than when the *order was placed*:
- **4,303** refunds had a different Night/Day hour classification than their original order.
- **586** refunds fell in a different week than their original order.
- **36** refunds were timestamped on `2026-11-23` (after the 16-week delivery window ended `2026-11-22`).

Joining refunds to their parent `DELIVERED` order via `base_order_id` prevents all 4,303 Night/Day misattributions.

---

## 4. City Breakdown (Raw vs Cleaned Delivered)

| Raw City Value | Raw Rows (All Statuses) | Canonical City | Clean Delivered (16 wks) |
|---|---:|---|---:|
| `Bengaluru` / `bengaluru ` / `Bangalore` / `BLR` | 80,300 / 11,624 / 11,578 / 11,501 | **Bengaluru** | **107,135** |
| `Mumbai` / `Bombay` / `mumbai` | 72,839 / 15,687 / 15,577 | **Mumbai** | **97,030** |
| `Gurugram` / `Gurgaon` / `gurugram` | 42,640 / 9,228 / 9,088 | **Gurugram** | **56,772** |
| `Hyderabad` / `hyderabad ` / `Hyd` | 42,111 / 9,041 / 9,035 | **Hyderabad** | **56,044** |
| **Total** | **340,249** | **4 Cities** | **316,981** |

## 5. Other Sanity Checks Passed
- `neg_gmv_delivered`: **0**
- `discount_gt_gmv`: **0**
- `neg_delivery_fee`: **0**
- `pre_launch_night_orders`: **0**
- `post_launch_night_non_enabled_stores`: **0**
- `unique_dates_since_launch`: **56** (`2026-09-28` to `2026-11-22`, exact 8 weeks)
- Orphan `store_id` / `rider_id` / `customer_id` / `experiment_group`: **0**
