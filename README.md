# Zippto Night Owl — Round 2 Data Analyst Build

End-to-end profitability, unit-economics, and free-delivery experiment analysis for Zippto's midnight–4 AM grocery delivery launch (4 cities, 16 weeks of data, 340,249 raw order rows).

---

## Live Submission Links

- **GitHub Repository:** https://github.com/ananya2202/zippto-night-owl
- **Live Dashboard (Streamlit Community Cloud):** *(deploy `dashboard/app.py` via https://share.streamlit.io and paste public link here)*
- **Final Report / CFO Memo (PDF):** *(export `reports/cfo_memo.html` → `reports/cfo_memo.pdf` and paste link here)*

---

## Executive Headline

- **Status quo (Weeks 9–16):** Night Owl lost **−₹6,31,513** (**−₹21.52/order**) vs Day **+₹97.17/order**, despite **+₹48.71/order** positive variable margin before store costs.
- **City gap:** **Hyderabad (−₹52.14/order)** and **Gurugram (−₹50.65/order)** drive **83.8%** of Night losses; **Bengaluru (−₹1.77)** and **Mumbai (−₹9.41)** are near break-even.
- **Free-delivery experiment:** Headline lift of **+14.85%** (`p = 1.66e-10`) hides **zero conversion lift** (`p = 0.377`), **complete novelty decay to −0.03% by Week 16 (`p = 0.994`)**, and **−₹129.20 incremental variable CM per incremental order** (**−₹2.63L** burned).
- **CFO Recommendation:** End free delivery immediately and concentrate Night Owl in **Bengaluru & Mumbai** (**+₹0.64L / 8 wks, +₹4.13L/yr** at full 00–04 hrs; up to **+₹2.71L / 8 wks, +₹17.60L/yr** if 02–04 store costs scale down).

---

## Deliverable Checklist (M1–M7)

| Item | Deliverable | Status | Location |
|---|---|---|---|
| **M1** | Data Quality & Cleaning Pipeline | Done | [`src/cleaning.py`](src/cleaning.py) · [`reports/data_quality_report.md`](reports/data_quality_report.md) |
| **M2** | Unit Economics & CFO Scenarios | Done | [`src/metrics.py`](src/metrics.py) · [`src/scenarios.py`](src/scenarios.py) |
| **M3** | 12 Business Questions (SQL + Pandas verified) | Done | [`sql/business_questions.sql`](sql/business_questions.sql) · [`reports/answer_table.md`](reports/answer_table.md) |
| **M4** | Free-Delivery Experiment Analysis | Done | [`src/analysis.py`](src/analysis.py) · [`reports/experiment_report.md`](reports/experiment_report.md) |
| **M5** | Interactive Dashboard (Streamlit, 6 tabs) | Done | [`dashboard/app.py`](dashboard/app.py) · [`dashboard/data/`](dashboard/data/) (0.38 MB) |
| **M6** | 1-Page CFO Memo | Done | [`reports/cfo_memo.md`](reports/cfo_memo.md) · [`reports/cfo_memo.html`](reports/cfo_memo.html) |
| **M7** | AI Judgement Report | Done | [`reports/ai_judgement.md`](reports/ai_judgement.md) |

---

## Repository Structure

```text
zippto-night-owl/
├── data/
│   ├── README.md, questions.md, cost_sheet.json
│   └── processed/                    # Summary JSONs & CSVs (raw CSVs & .db gitignored)
│       ├── unit_economics/
│       └── experiment/
├── sql/
│   └── business_questions.sql        # All 12 reproducible SQL queries ([Q1]–[Q12])
├── src/
│   ├── cleaning.py                   # M1: cleaning pipeline + invariant assertions
│   ├── metrics.py                    # M2: unit economics & store-night allocation
│   ├── build_db_and_sql.py           # M3: SQLite builder + SQL-vs-Pandas cross-check
│   ├── analysis.py                   # M4: SRM, balance, Welch/z/MW tests, novelty, DiD
│   ├── export_powerbi.py             # M5: star-schema CSV exports for Power BI
│   └── scenarios.py                  # M6: CFO counterfactuals & SLA check
├── powerbi_data/                     # Clean star-schema CSVs ready for Power BI Desktop
├── dashboard/
│   ├── app.py                        # M5: Interactive 6-tab Streamlit dashboard
│   ├── data/                         # Exact pre-aggregated cubes (0.38 MB total)
│   └── POWER_BI_GUIDE.md             # Optional Power BI DAX & layout guide
├── reports/
│   ├── data_quality_report.md        # M1 report
│   ├── answer_table.md               # M3 table + full SQL queries
│   ├── experiment_report.md          # M4 statistical report
│   ├── cfo_memo.md / cfo_memo.html   # M6 1-page memo (print HTML to PDF)
│   └── ai_judgement.md               # M7 report
├── requirements.txt
└── .gitignore
```

---

## How to Reproduce Locally

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Add the raw dataset (`zippto_night_owl_v1.1.zip`)** — extract all CSVs into `data/` (raw CSVs are excluded from Git via `.gitignore`).
3. **Run the full pipeline:**
   ```bash
   python src/cleaning.py
   python src/metrics.py
   python src/build_db_and_sql.py
   python src/analysis.py
   python src/export_powerbi.py
   python src/export_streamlit_data.py
   python src/scenarios.py
   ```
4. **Run the interactive dashboard locally:**
   ```bash
   streamlit run dashboard/app.py
   ```
   *(Deploy live on https://share.streamlit.io → Repo: `ananya2202/zippto-night-owl`, Branch: `main`, Main file path: `dashboard/app.py`.)*
5. **Export CFO Memo PDF:** Open `reports/cfo_memo.html` in Chrome/Edge → `Ctrl+P` → **Save as PDF** (1 page A4).
