# MEMORANDUM — Zippto Night Owl: Stop or Re-Shape?

**TO:** Chief Financial Officer, Zippto  
**FROM:** Data Analytics Team  
**DATE:** 27 December 2026  
**SUBJECT:** **Recommendation: End Free Delivery Immediately; Concentrate Night Owl in Bengaluru & Mumbai (Cut 2–4 AM Where Ops Scale)**

---

## Executive Decision

**Modify — do NOT shut down Night Owl blindly, and do NOT keep running it as-is.**  
Finance is right that Night Owl currently loses money (**-₹6.32L over 8 weeks / -₹41.05L annualized**), *and* Growth is right that customers love it (**85.7% repeat rate**; **+₹48.71** variable CM/order before store costs). The real leak is **not** night demand itself — it is **two fixable choices**: (1) the ₹25 free-delivery subsidy, and (2) running 24×7-style fixed store costs across low-density cities and dead hours (2–4 AM).

**Immediate recommendation:**  
1. **End free night delivery today** (restore the ₹25 fee for all users) → saves **+₹2.63L / 8 wks (+₹17.1L / yr)** immediately.  
2. **Pause Night Owl in Hyderabad & Gurugram** until demand or store consolidation reaches **≥37 orders/store/night** (currently ~21–22) → turns the remaining network **profitable (+₹0.64L / 8 wks, +₹4.13L / yr)** even keeping full 00–04 IST hours.  
3. **Test closing 02:00–04:00 IST** (if hourly store opex scales at ₹575/hr) → unlocks **+₹2.71L / 8 wks (+₹17.6L / yr)** in Bengaluru & Mumbai alone (**+₹9.02L swing vs status quo**).

---

## Three Pieces of Hard Evidence

### 1. Fixed store costs + low density drive the loss — not variable order economics
Over Weeks 9–16 (29,343 night orders, 896 store-nights, 0 zero-order nights):
- **Every night order earns +₹48.71 before store cost** (AOV ₹475.08, rider ₹58, packaging ₹7). Adding ₹2,300/store/night (**₹20.61L total**) flips Night CM to **-₹21.52/order** (vs Day **+₹97.17/order**).
- **30× city gap:** **Hyderabad (-₹52.14/order)** and **Gurugram (-₹50.65/order)** account for **83.8%** of total Night losses (-₹5.29L of -₹6.32L), whereas **Bengaluru (-₹1.77)** and **Mumbai (-₹9.41)** are nearly break-even — *even with half their orders subsidized*. At full ₹25 fee, **Bengaluru is already profitable (+₹72,585 / 8 wks; 42.4 vs 37.2 break-even orders/store/night)**!
- **Hour-by-hour concentration:** With ₹575/store/hr even split, **00:00–00:59 is profitable (+₹6.90/order)**, while **03:00–03:59 loses -₹124.64/order (-₹3.69L — 58.5% of total loss in 1 hour!)**.

### 2. Free delivery burned margin for a novelty spike that faded to ZERO by Week 16
The randomized experiment (21,098 treatment vs 20,902 control; SRM `p=0.339`, pre-launch orders `p=0.826`, 100% fee compliance) looks positive on headline lift (**+14.85% night orders/user**, `p=1.66e-10`), **but fails on every business test**:
- **Zero new customer acquisition:** Night conversion was flat (**21.53% vs 21.18%**, `p=0.377`). Lift came purely from existing night buyers ordering more (+12.97%).
- **Pure novelty decay:** Lift plunged from **+36.57% (W9)** → **+27.19% (W10)** → **+12.28% (W11–14)** → **+7.47% (W15, NS)** → **-0.03% (W16, `p=0.994` — completely gone)**.
- **Value destruction:** Waiving ₹25 cut variable CM/order from **+₹61.99 → +₹37.26** and CM/user by **-30.96% (-₹12.48/user)**. Every **incremental** order cost **-₹129.20** in variable margin (-₹2.63L destroyed).

### 3. Night quality & daytime spillover do NOT rescue the economics
- **On-time illusion:** Night's **80.31%** on-time % vs Day's **66.58%** is an **SLA artifact** — Night promises **15 min** (avg 12.51 min) vs Day's **10 min** (avg 9.12 min). Meanwhile, Night **refund rate is 50% higher (2.72% vs 1.81%)**.
- **No daytime halo:** Causal DiD on daytime orders showed no significant spillover (**+0.039 orders/user, `p=0.125`**). Total Night+Day variable CM/user fell **-₹7.47 (`p=0.020`)** under free delivery.

---

## Decision Scenario Matrix (8-Week Actual vs Counterfactual at ₹25 Fee)

| Scenario | Cities | Hours (IST) | Proj. Orders | Net CM (8 wks) | Annualized CM | Swing vs S0 |
|---|---|---|---:|---:|---:|---:|
| **S0: Status Quo** (50% free delivery) | All 4 | 00:00–04:00 | 29,343 | **-₹6.32L** | -₹41.05L | — |
| **S1:** End free delivery | All 4 | 00:00–04:00 | 27,305 | -₹3.68L | -₹23.94L | +₹2.63L |
| **S2:** End free del + **BLR & MUM only** | BLR, MUM | 00:00–04:00 | 17,678 | **+₹0.64L** | **+₹4.13L** | **+₹6.95L** |
| **S5:** End free del + **BLR & MUM + 00–02*** | BLR, MUM | 00:00–02:00 | 12,729 | **+₹2.71L** | **+₹17.60L** | **+₹9.02L** |
| **S7:** Shut down Night Owl | None | — | 0 | ₹0.00 | ₹0.00 | +₹6.32L |

*\*Assumes ₹575/store/hr night store opex scales down if closing early; S2 requires NO hourly cost assumption.*

---

## Key Risks & 30-60-90 Day Plan

**Risks that could change this call:**
1. **Hourly cost rigidity:** If the ₹2,300/store/night cost is a fixed minimum shift/security fee, closing 02–04 saves only rider wait/variable wear, making **S2 (+₹4.13L/yr)** safer than S5.
2. **Refund COGS & retention:** Sensitivity analysis lowers Night CM/order by **-₹2.84** (22% margin loss) to **-₹12.92** (100% refund absorbed); restoring the ₹25 fee could cause slightly more churn than W16's cross-sectional steady state suggests.
3. **Competitor/brand & SLA risk:** Pausing Hyderabad/Gurugram could concede night mindshare; monitor Day retention among displaced night buyers.

**Next steps:**
- **Days 1–7:** End free night delivery globally (keep targeted promo only for **≥₹600 baskets** if testing later). Communicate transparently.
- **Days 8–30:** Pause Hyderabad & Gurugram (or consolidate 4 stores → **1–2 dark-hub stores per city** to double orders/store/night above 37!). Verify whether 02–04 store costs are actually variable before trimming hours.
- **Days 31–90:** Investigate Night's **2.72% refund rate** (3.26% at 3 AM!) — likely stockouts or cold/damaged items. Re-evaluate Hyderabad/Gurugram only after hub consolidation beats **37+ orders/store/night**.
