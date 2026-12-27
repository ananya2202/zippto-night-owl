# M4 – Free-Delivery Experiment Report (Zippto Night Owl)

**Script:** `src/analysis.py` · **Outputs:** `data/processed/experiment/`

---

## 1. Experiment Design & Randomisation Check

- **Assignment:** User-level randomized split on `2026-09-28` across **42,000** customers (`free_delivery`: **21,098**, `control`: **20,902**).
- **Sample Ratio Mismatch (SRM):** χ² = **0.915**, p = **0.3389** → **PASS** (no SRM at α = 0.05).
- **City Balance:** χ² = **2.406**, p = **0.4925** → **PASS**.
- **Signup Tenure Balance:** diff = **+2.95 days** (p = **0.0088**) → **PASS**.
- **Pre-Launch Order Balance (Weeks 1–8):** T = **3.4076**, C = **3.4141**, diff = **-0.0065** (p = **0.8257**) → **PASS**.
- **Pre-Launch GMV/User Balance:** T = **₹1961.78**, C = **₹1972.91** (p = **0.5337**) → **PASS**.
- **Treatment Compliance (Night Delivery Fee):** `free_delivery` avg **₹0.00** vs `control` avg **₹25.00**.

---

## 2. Primary & Secondary Treatment Effects (Night, Weeks 9–16)

| Metric | Free Delivery (T) | Control (C) | Diff / Lift | 95% CI | p-value |
|---|---:|---:|---:|---:|---:|
| **Night orders / assigned user** | **0.7467** | **0.6501** | **+0.0966 (+14.85%)** | [+10.30%, +19.41%] | 1.66e-10 |
| Night conversion (≥1 order) | 21.53% | 21.18% | +0.35 pp (+1.67%) | [-0.43, +1.14] pp | 3.77e-01 |
| Orders / night buyer | 3.4685 | 3.0703 | +0.3982 (+12.97%) | [+10.72%, +15.22%] | 2.17e-29 |
| Repeat rate (among night buyers) | 88.11% | 83.26% | +4.85 pp | [+3.41, +6.30] pp | 5.15e-11 |
| Night AOV (GMV) | ₹475.54 | ₹474.54 | ₹+0.99 (+0.21%) | [₹-4.19, ₹+6.18] | 0.7072 |
| Night On-time % | 80.36% | 80.26% | +0.10 pp | [-0.81, +1.02] pp | 0.8225 |
| Night Refund Rate (GMV %) | 2.70% | 2.73% | -0.03 pp | — | — |
| **Night Variable CM / order** | **₹37.26** | **₹61.99** | **₹-24.73** | [₹-25.86, ₹-23.59] | 0.00e+00 |
| **Night Variable CM / assigned user** | **₹27.82** | **₹40.30** | **₹-12.48 (-30.96%)** | [₹-14.16, ₹-10.80] | 0.0000 |

> **Non-parametric confirmation:** Mann–Whitney U test on night orders/user yields p = **1.60e-02**.
> **Incremental unit economics:** Waiving the ₹25 delivery fee lowers variable CM per order by **₹-24.73**, yet because volume jumps **+14.85%**, each **incremental** night order generates **₹-129.20** in variable contribution margin (total implied impact at treatment scale: **+2,038 orders** and **₹-263,247.90 variable CM** before fixed store costs!).

---

## 3. Weekly Novelty Effect (Weeks 9–16)

| Week | Exp Wk | Orders (T) | Orders (C) | Orders/User (T) | Orders/User (C) | Lift % | 95% CI % | p-value | Var CM Diff/User |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| W9 | 1 | 2,287 | 1,659 | 0.1084 | 0.0794 | **+36.57%** | [+28.02%, +45.13%] | 5.61e-17 | ₹-0.77 |
| W10 | 2 | 2,117 | 1,649 | 0.1003 | 0.0789 | **+27.19%** | [+18.90%, +35.48%] | 1.31e-10 | ₹-1.18 |
| W11 | 3 | 2,012 | 1,779 | 0.0954 | 0.0851 | **+12.05%** | [+4.29%, +19.80%] | 2.33e-03 | ₹-1.76 |
| W12 | 4 | 1,908 | 1,652 | 0.0904 | 0.0790 | **+14.42%** | [+6.47%, +22.38%] | 3.79e-04 | ₹-1.50 |
| W13 | 5 | 1,863 | 1,675 | 0.0883 | 0.0801 | **+10.19%** | [+2.31%, +18.07%] | 1.12e-02 | ₹-1.65 |
| W14 | 6 | 1,934 | 1,703 | 0.0917 | 0.0815 | **+12.51%** | [+4.68%, +20.34%] | 1.75e-03 | ₹-1.63 |
| W15 | 7 | 1,856 | 1,711 | 0.0880 | 0.0819 | **+7.47%** | [-0.37%, +15.31%] | 6.20e-02 | ₹-1.83 |
| W16 | 8 | 1,777 | 1,761 | 0.0842 | 0.0843 | **-0.03%** | [-7.50%, +7.44%] | 9.94e-01 | ₹-2.17 |

- **Early (W9–10):** **+31.90%** (p = 7.33e-21)
- **Mid (W11–14):** **+12.28%** (p = 2.43e-06)
- **Late (W15–16):** **+3.67%** (p = 2.29e-01)

---

## 4. City-Level Treatment Effects

| City | Users (T / C) | Orders/User (T / C) | Lift % | p-value | Var CM Diff/User | Inc. CM / Inc. Order |
|---|---:|---:|---:|---:|---:|---:|
| Bengaluru | 7,255 / 7,119 | 0.7359 / 0.6646 | **+10.74%** | 5.68e-03 | ₹-12.85 | ₹-180.14 |
| Gurugram | 3,729 / 3,798 | 0.7654 / 0.6280 | **+21.88%** | 1.46e-04 | ₹-10.43 | ₹-75.88 |
| Hyderabad | 3,727 / 3,731 | 0.7124 / 0.6449 | **+10.47%** | 5.58e-02 | ₹-14.23 | ₹-210.77 |
| Mumbai | 6,387 / 6,254 | 0.7681 / 0.6503 | **+18.12%** | 2.05e-05 | ₹-12.26 | ₹-104.10 |

---

## 5. Daytime Spillover / Cannibalization Check

- **Causal (randomized experiment) Day orders post-launch:** T = **3.4539**, C = **3.4213**, diff = **+0.0326** (p = **0.2752**).
- **Causal Day DiD (post − pre):** diff = **+0.0392** (p = **0.1252**).
- **Total (Night + Day) Post Variable CM / user:** T = **₹364.37**, C = **₹371.84**, diff = **₹-7.47** (p = **0.0204**).
- **Observational caveat:** Raw comparison shows night buyers placed **+0.05** more orders even *pre-launch* (p = 1.30e-01) — classic **selection bias**! Using DiD on day orders (`post − pre`), night buyers changed by **-0.0530** orders vs non-night buyers (p = 8.89e-02).

---

## 6. Limitations & Risks
1. **Fixed store cost is constant across T and C:** Because the experiment is user-level (not geo/store-level), we cannot measure store-capacity spillover or rider contention directly (SUTVA interference).
2. **8-week horizon:** Long-term habit formation or churn beyond Week 16 cannot be ruled out; compare early vs late weekly lifts closely.
3. **Refund timing & COGS assumption:** Variable CM follows `cost_sheet.json` verbatim; refund losses would lower effective incremental margin slightly.