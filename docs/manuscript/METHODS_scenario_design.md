# Scenario design: definitions and rationale (for the manuscript)

Written 2026-12-12; **allocation design revised 2026-12-14 (§3: land access × siting rule × magnitude)**. This file records the scenario-design decisions and the reasoning the
manuscript will need, with draft Methods text. It follows the greening-scenario review
(`docs/reviews/greening-scenarios/SYNTHESIS_greening_scenarios.md`) and the decision log
(`docs/reviews/greening-scenarios/DECISIONS_greening_scenarios_zh.md`).

**Chinese summary:** [SCENARIOS_brief_zh.md](SCENARIOS_brief_zh.md) (2026-12-17), a short overview of the current design.

**Evidence labels.** ✓ = primary source checked by us. (R) = reported by a reviewer with a
source link, not re-checked. Numbers from model runs are provisional until the next re-run.

**Decision status**

| Item | Status |
|---|---|
| Headline magnitude: absolute +5 pp of city canopy | Agreed 2026-12-12; **2026-12-18: +5 pp is also the pilot run** (run and checked first; +10/15/20, the 95th-percentile ceiling and +50 pp follow) |
| Compare allocation arms at equal added canopy area per city | Agreed 2026-12-12 |
| **An allocation = land access × siting rule × magnitude (§3.1, §3.6)**. V1 and V2 are no longer separate scenarios; they are the two ends of the land-access dimension | **Decided 2026-12-14** (after the Codex M2/V2 review). Supersedes M8 (class 22 as fill-in only) |
| Land-access levels: A0 open land only, A-fill, A-α (α = 0.25, 0.5, 0.75 of class-22 room), A1 full access | Decided 2026-12-14 |
| Magnitudes +5 pp (main), +10, +15, +20 pp, reported together for land access | Decided 2026-12-14 (ladder no longer SI-only) |
| City canopy ceiling: 99th percentile of tract baseline canopy (95th as sensitivity) | Agreed 2026-12-12 (re-run request) |
| Per-tract gain cap: 15 pp | Agreed 2026-12-12 (re-run request) |
| Allocation arms (§3.3) | Agreed 2026-12-12; **revised 2026-12-14**: 1 uniform, 2 LowFirst, 3 floor-raising, 4 SVI-first (formerly variant 4b), 5 max gain (benchmark; **on hold 2026-12-18**, decide at the end whether to run it). **The prevalence-based need arm was deleted 2026-12-14** (not even in SI) |
| Within-tract placement rule (§3.2) | **Revised 2026-12-14: open land first, class 22 only for the remainder (option C).** Proportional (the 12-12 choice) and cheapest-first are sensitivities |
| Plantable open classes (§3.1c) | **Decided 2026-12-15**: barren land (31) kept, no drop-31 sensitivity (12-16); shrub and grassland (52, 71) not plantable in the arid cities (EPA Level I ecoregion 10, North American Deserts: 10 cities, verified 2026-12-15, the nine plus Boise), kept as sensitivity; PAD-US GAP 1–2 overlay as a check, promoted to a main-run rule for all cities if any city has ≥ 5% of its open room in GAP 1–2 (re-run 1-8) |
| Practical-land ceiling (30/50/70% of eligible land) | Deferred |
| Time: static "at maturity" main analysis plus delivery-horizon table (§4) | Provisionally agreed |
| Health endpoint and monetisation (§5) | Decided 2026-12-12: main text uses the model's lifetime-diagnosed prevalence endpoint, PV costs and cost per lifetime case averted (unmonetised). Past-year MDE, DALYs, BCR and NPV are SI sensitivity analyses (§5.1) |
| Setting-based planting costs | Open; delegated to Codex task E |

---

## 1. Spatial units and scope

| Term | Definition |
|---|---|
| City | One of the 73 study cities: a 2020 Census place (`city_geoid`) |
| Tract | A 2020 census tract (`tract_geoid`), the Census Bureau's small statistical area, usually 1,200–8,000 residents; 14,424 rows, of which 27 tracts sit in two cities. **The tract is the unit of allocation, exposure and health calculation.** Not a land parcel: earlier Chinese notes used "地块" loosely for tract |
| Pixel | A 30 m NLCD 2021 pixel. Pixels are used only to compute each tract's baseline canopy (mean TCC) and the area of each land-cover class. The model does not place trees on particular pixels |
| Baseline canopy c_i | Tract mean NLCD tree canopy cover, % of tract area. *To confirm with the modeller: whether the denominator is total or land area (excluding water, NLCD 11)* |
| Eligible land | Two parts, both net of existing canopy, in pp of tract area. **Open land o_i^O**: NLCD 21, 31, 52 and 71, except that in the arid cities only 21 and 31 count (decided 2026-12-15; §3.1c). **Class-22 room o_i^22**: NLCD 22 (low-intensity developed: residential yards and street verges). Never eligible: 23, 24, 41–43 (already canopy), 81, 82, 90, 95, 11, 12 (81/82/90/95 as an SI upper bound) |
| Land access α | Share of class-22 room that may be planted, 0 ≤ α ≤ 1. Eligible land o_i(α) = o_i^O + α·o_i^22. α is a share of land, **not** a tenure policy; it stands in for the unknown part of class 22 that is street right-of-way or a willing yard (§3.1) |
| Headroom h_i(α) | max(0, min(o_i(α), C99 − c_i, 15)), in pp. C99 = the city's 99th percentile of tract baseline canopy; 15 = the per-tract gain cap. A tract already at or above C99 gets h_i = 0 and keeps its baseline value in the GAM. A practical-land ceiling (deferred) would multiply o_i by 0.3/0.5/0.7 |
| Added canopy x_i | Pp of tract area added to tract i under a scenario, 0 ≤ x_i ≤ h_i(α); split into x_i^O (open land) and x_i^22 (class 22) by the within-tract rule (§3.2) |
| City target | City area-weighted canopy + m pp, m ∈ {5, 10, 15, 20}; +5 pp is the main case |
| Q | Added canopy area for the city: Q = min(m/100 × Σ A_i, Σ A_i h_i(α)). Every arm at the same land level adds exactly Q, so arms differ only in where Q goes. Cities with Σ A_i h_i(α) < m/100 × Σ A_i report a shortfall |
| Exposure and outcome | Tract ΔNDVI from the city TCC→NDVI GAM, applied to the tract's adult population (Census-calibrated) and its baseline prevalence p_i |

Tracts partly inside a city enter with the area and the population inside the boundary. The
population shares come from 2020 Census block counts (P.L. 94-171; total population P1, adults P3;
blocks assigned to the city by their place code) and are applied to the ACS 2018–2022 tract totals;
in-city adults are capped at the in-city total. (Updated 2026-12-30; replaces the WorldPop and area
shares of the re-run request. Record: `docs/tasks/reports/T-TPpop_review.md`.)

---

## 2. Why the headline scenario is an absolute increase (+5 pp)

"+5 pp" means five percentage points of canopy cover (for example 20% → 25%). A relative
scenario scales baseline canopy, for example ×1.25. The two coincide only at the national mean
baseline (about 20%).

| | City A (10%) | City B (40%) |
|---|---|---|
| Absolute +5 pp | +5 pp (5% of land) | +5 pp (5% of land) |
| Relative +25% | +2.5 pp | +10 pp |

**Reasons for the absolute design**

1. **Equal intervention size across cities.** Every city converts the same share of its land,
   so differences in outcome reflect where canopy goes and how people respond, not how much
   canopy a city already had. A relative rule gives more to cities that are already green.
2. **No perverse within-city targeting.** Under a relative rule a tract with zero canopy gains
   nothing, and the leafiest tracts gain most. That runs against the equity question the paper
   asks, and makes the allocation comparisons in §3 meaningless at the tract level.
3. **Consistent with the exposure–response scale.** The effect size is expressed per absolute
   0.1 increase in NDVI (Liu 2023, OR 0.931 ✓ abstract). An absolute canopy increment passes
   through the city GAM as an absolute NDVI increment.
4. **Consistent with how cities set goals.** Municipal canopy targets are absolute cover
   shares: New York's PlaNYC goal of 30% (✓ NYC CPRO, *Realm of Possibility*, 2024, p. 13) and
   Philadelphia's 30% within 30 years (✓ Philadelphia Tree Plan 2023).
5. **Precedent in canopy health-impact studies.** Kondo 2020 used absolute cover targets
   (✓ Table 2); McDonald 2024 used +5 to +40 pp in 5-pp steps with local ceilings (R);
   Sinha 2021 used +10 pp (R).

**What the relative design does better, and how we handle it.** A relative rule gives
low-canopy, often arid, cities smaller targets, which may be more realistic. We handle
feasibility directly instead: each city's target is limited by practical land and the canopy
ceiling, and we publish target, achieved and shortfall by city. The relative design stays as an
SI sensitivity (the June runs, canopy × (1 + x%)); Wu 2025 likewise reported both a relative
(NDVI +10%) and an absolute (NDVI +0.08) scenario (Wu 2025, *J Glob Health* 15:04280).

**Draft Methods text**

> Scenarios were defined as absolute increases in city-wide tree canopy cover (percentage
> points of city area), rather than proportional increases. An absolute target converts the same
> share of land in every city, so between-city differences reflect where canopy is added and who
> lives there rather than baseline canopy; a proportional target would assign nothing to treeless
> tracts and most to the leafiest. Absolute targets also match the per-unit NDVI scale of the
> exposure–response function and the form of municipal canopy goals (e.g. 30% cover in New York
> and Philadelphia). Proportional scenarios are reported in Supplementary Table X.

---

## 3. Allocation design: land access × siting rule × magnitude

Decided 2026-12-14. An allocation is defined by three choices: **which land may be planted**
(land access, §3.1), **which tracts come first** (siting rule, §3.3) and **how much** (magnitude
m, §1). The earlier V1 and V2 masks are the two ends of the land-access dimension, not separate
scenarios. The reason is the Codex review of 2026-12-14 (`docs/tasks/reports/CODEX_M2_V2_review_report.md`,
checked in `REVIEW_M2_V2_claude.md`): on PopFix data, opening class 22 changes *where* canopy
goes even in cities that do not need it to reach the target (LowFirst relocates a median 34.8%
of added canopy; the within-city gap narrows in 41 of 50 cities), but a different siting rule on
open land alone reaches the same gap in 31 of 50 cities. Land access and siting therefore have to
be varied together; neither can be read on its own.

### 3.1 Land access (dimension A)

| Level | Rule | Reading |
|---|---|---|
| **A0 Open land only** | α = 0 (former V1) | Land the city can plant directly: parks, lawns, verges on open land, vacant land |
| **A-fill City fill-in** | α = 0 if open land can supply Q; otherwise all tracts first use h_i(0), and the remainder Q − Σ A_i h_i(0) is allocated over the extra room h_i(1) − h_i(0) with the same siting rule (floor-raising resumes from the updated canopy) | Residential land only where the city cannot reach the target without it |
| **A-α Partial access** | α ∈ {0.25, 0.5, 0.75} in every tract | Only part of class 22 is realistically plantable: street right-of-way, yards whose owners take part |
| **A1 Full access** | α = 1 (former V2) | Upper bound |

Why a curve in α rather than two masks: the split of class 22 between private yards and public
right-of-way cannot be identified from current data (42%–89% private across three test cities;
task I), and resident uptake is unknown. Reporting results along α shows how much each
conclusion depends on that unknown instead of assuming a value. The text never equates an α
level with a tenure policy.

### 3.1c Land-class history: every class that has ever been plantable

Compiled 2026-12-14 from the model run logs and result files on the shared drive
(`City500/…/log_*.txt`, `area_nlcd*_m2` columns) and the decision records
(`docs/methods/METHODS_scenarios.md` §1, §6; re-run request 0-3, 1-1; `REVIEW_AG_claude.md`).

**Run periods.** (a) 2026-05-27 to 06-04, first runs (`Cost_NDVI_Test_20pct`,
`Cost_NDVI_TCCAdjusted_20pct/30pct`): the log rule is "convertible pixels: all non-forest/water",
and the result files carry converted area for 21, 22, 23, 24, 31, 52, 71, 81, 82, 90 and 95.
(b) 2026-06-23 to 11-10, cost scenarios V1/V2 (`Monotonic`, `TargetBased`, `LowFirst` … `PopFix`):
V1 log "22/23/24 not convertible"; V2 log "23/24 not convertible; 22 convertible ($41.1/m²)".
(c) Next run (designed 2026-12-10 to 12-14).

| NLCD | Class | (a) May–Jun | (b) V1 / V2, Jun–Nov (incl. PopFix) | Next run | When and why it changed |
|---|---|---|---|---|---|
| 11 | Open water | No | No / No | No | Never plantable |
| 12 | Perennial ice/snow | No | No / No | No | Never plantable (absent from every result file) |
| 21 | Developed, open space | Yes (66% of converted area, 06-02 run) | Yes / Yes | **Yes, open land** | Never excluded: parks, lawns, verges; the easiest land to plant |
| 22 | Developed, low intensity | Yes (6.8%) | **No / Yes** | **By land level** (α = 0 → 1) | 06-23: excluded from V1 "reflecting practical and regulatory barriers" (manuscript draft), kept in V2 at $41.1/m² (3× class 21, unsourced). 12-13: class 22 as fill-in only (M8). 12-14: a land-access dimension of every allocation (M9). Mostly private yards plus street right-of-way; split unidentifiable (42%–89% private, task I) |
| 23 | Developed, medium intensity | Yes (0.74%) | No / No | No | 06-23: excluded from both cost scenarios (log). 50–79% impervious; 12-10 cost review kept it non-convertible and dropped its price |
| 24 | Developed, high intensity | Yes (0.10%) | No / No | No | 06-23: as 23. Its $500/m² price had been derived from an erroneous class-22 price ($168.4 instead of $41.1) |
| 31 | Barren land | Yes | Yes / Yes | **Yes, open land** | Never excluded. 12-12: the greening-scenario review proposed screening it (keep urban vacant lots and brownfields, drop the rest). 12-15: **kept**; 12-16: no drop-31 sensitivity. Small (median 1.7% of a city's open room) but 14–28% in Chicago, Boston, New York and Cleveland, where it looks like urban vacant land; dropping it loses 4 cities at A0 +5 pp, 3 of them only just above 5 pp. Unit cost (vacant lot, $25–30/m²) is above class 22 |
| 41–43 | Deciduous, evergreen, mixed forest | No | No / No | No | Never plantable: already canopy |
| 52 | Shrub/scrub | Yes | Yes / Yes | **Yes, open land, except arid cities** | Never excluded. 12-12: excluding or screening it in the 9 arid cities was considered (52 + 71 = 80% of their planted area) and **deferred**: not excluded this round, made a parameter (re-run 1-1), to be decided after task G. Task G closed 12-12. 12-15: **not plantable in the arid cities**, kept as sensitivity. 52 + 71 are 63% of their open room, in tracts of ~75 residents/km², and gave 1.9% of averted cases in PopFix +5 pp; planting means irrigated afforestation of native desert scrub. Dropping them loses only Phoenix at A0 +5 pp |
| 71 | Grassland/herbaceous | Yes (22%) | Yes / Yes | **Yes, open land, except arid cities** | As 52 |
| 81 | Pasture/hay | Yes | Yes / Yes | **No** (SI upper bound) | 12-12: excluded from the main run. Peri-urban farmland, so planting is afforestation rather than urban greening; mostly private and under development pressure; planted 81/82 area sits in tracts with about 522 residents/km² against 907 for other classes; rural EQIP prices. Satellite check (task AG, 72 NAIP chips): 36.1% farmland-like, 34.7% clearly not, 29.2% unclear; the exclusion held (only 13.9% looked like plantable urban open land), but the rationale is to be rewritten as "a mixed class inside cities" |
| 82 | Cultivated crops | Yes | Yes / Yes | **No** (SI upper bound) | As 81, plus tillage and site preparation |
| 90 | Woody wetlands | Yes | Yes / Yes | **No** (SI upper bound) | 12-10: excluded from the main run. Already mostly woody (NLCD assigns 90 where woody cover > 20%), so "planting" re-counts existing cover; unsourced cost (grassland rate borrowed); benefit likely overstated |
| 95 | Emergent herbaceous wetlands | Yes | Yes / Yes | **No** (SI upper bound) | 12-10: excluded from the main run. Marshes: converting them loses flood storage and habitat, usually needs a permit, and trees survive poorly in saturated soil; unsourced cost (pasture rate borrowed) |

**Interim data.** `PopFix_20261110`, used for every preview in this file, is period (b): it
still counts 81, 82, 90 and 95 as plantable. The next run removes them (re-run request 1-1).

**Land-class decisions of 2026-12-15** (analysis: `docs/tasks/reports/ANALYSIS_land_31_arid5271_2026-12-15.md`).
(1) Barren land (31) stays plantable, with no drop-31 sensitivity analysis (decided 2026-12-16). (2) Shrub and
grassland (52, 71) are not plantable in the arid cities, defined as study cities in EPA Level I
ecoregion 10 (North American Deserts). By area of each city's tracts (verified 2026-12-15,
`data/derived/study_cities_ecoregion.csv`) these are 10 cities: Chandler, Gilbert, Glendale,
Mesa, Phoenix (Sonoran), Henderson, Las Vegas (Mojave), El Paso (Chihuahuan), Albuquerque
(94% Arizona/New Mexico Plateau) and Boise (Snake River Plain); no other city exceeds 48%
(Spokane). Keeping 52/71 there is a sensitivity analysis. Boise was not in the nine analysed
first: 52/71 are 56% of its open room, in tracts of ~240 residents/km²; dropping them lowers
its open-land capacity from 10.7 to 9.4 pp, so it still meets +5 pp without class 22. (3) A PAD-US overlay counts open room inside GAP 1–2 land (managed for
biodiversity); GAP 3 is reported for reference only, because city parks, where class-21 planting
is most plausible, are mostly GAP 3–4. If every city has < 5% of its open room in GAP 1–2 the
overlay is an SI robustness check; otherwise excluding GAP 1–2 becomes a main-run rule for all
cities. The re-run reports net room per class (21, 31, 52, 71, 22), so the sensitivity versions
are scored downstream without new model runs (re-run 1-1, 1-5, 1-8).

### 3.1b Shared rules

- Every arm adds the same Q in a city (§1) and respects each tract's headroom h_i.
- Cost is charged only for canopy actually added (x_i), never beyond the headroom, and not in
  tracts whose ΔNDVI is zero.
- Where a rule needs ordering ties broken, use `tract_geoid` order, so runs are reproducible.

### 3.2 Within a tract: which land-cover classes receive the canopy

The arms decide **how many pp each tract gets**. They do not give each land-cover class its own
increment. Within a tract, x_i is placed on the tract's eligible classes by one rule that is the
same for every arm. Options:

| Option | Rule | For | Against |
|---|---|---|---|
| A. Proportional | Split x_i across eligible classes in proportion to their net eligible area | Arms differ only in the between-tract rule; results don't depend on the still-uncertain cost table | Not cost-minimising |
| B. Cheapest first (current model rule) | Fill the cheapest eligible class first | Mirrors least-cost implementation | Once setting-based costs replace EQIP, the cost table decides which settings are planted. Under LowFirst this rule mattered in only one tract per city; with small increments it applies in every planted tract |

| C. Open land first (decided 2026-12-14) | Fill the tract's open-land room o_i^O first (split across open classes in proportion to net area); only the remainder goes on class 22 | Uses as little class 22 as the tract vector allows, so the class-22 share reported is the least the allocation needs; matches how cities plant (own land first) | Class 22 enters only in tracts whose open land is exhausted |

The GAM does not distinguish among the replaced non-developed classes (31, 52, 71), so the choice among
those changes cost, not modelled health benefit. *Corrected 2026-12-28:* this does not hold for 21 and 22,
whose shares are GAM inputs. In the same tracts (n = 4,189, GAM a), +5 pp of canopy raises modelled NDVI by a
median 0.033 on 31/52/71, 0.022 on 22 and 0.013 on 21, so the within-tract split also changes modelled
benefit (`docs/tasks/reports/T-GAMcheck_review.md`). **Decided 2026-12-12:** A in the main analysis; B as a
sensitivity and in the fixed-budget experiment. **Revised 2026-12-14:** C in the main analysis,
because once class 22 is a land-access level, proportional placement would plant yards in tracts
that still have open land. A and B become sensitivities. With α = 0 (A0), A and C are identical.

### 3.3 Siting rules (dimension B): the arms

Notation as in §1. A_i = tract area; a_i = adults per km²; p_i = baseline prevalence;
s_i = a_i × p_i (expected diagnosed adults per km²).

**Arm 1: Uniform increment (reference).** Find the common increment d such that
Σ A_i min(d, h_i) = Q, and set x_i = min(d, h_i). Every tract gets the same pp unless it runs out
of headroom; the leftover goes to the others through a larger d.
*Question answered:* what happens with no targeting at all.
*Precedent:* Kondo 2020 (✓, capped uniform increments); McDonald 2024 (R); Sinha 2021 (R).

**Arm 2: Lowest baseline canopy first (LowFirst; benchmark).** Rank tracts by **baseline**
canopy c_i, lowest first. Give each tract its full headroom h_i in turn until Q is used; the
last tract receives the remainder. There is no re-ranking: a tract that has been filled may end
above tracts that started higher.
*Question answered:* how well does targeting the canopy deficit alone perform.
*Precedent:* rank-and-fill as in Bodnaruk 2017 §2.7 (✓); the "nature-deprived" arm of
Martin 2025 (✓), where North America was the only region in which this arm avoided fewer deaths
than uniform greening.
*Difference from the current runs:* the 15 pp gain cap and the C99 ceiling now stop the
filling. Before, a tract could gain up to +56 pp (99th percentile).

**Arm 3: Progressive floor-raising (true equalisation).** Find the level L such that
Σ A_i min(max(0, L − c_i), h_i) = Q, and set x_i = min(max(0, L − c_i), h_i). All tracts below L are
raised together to L (or to their headroom).
*Question answered:* how much does closing the within-city canopy gap deliver.
*Precedent:* gap-closing toward 30% in Kondo 2020 (✓); American Forests Tree Equity Score; the
90th-percentile gap in McDonald 2024 (R).
*Note:* re-ranking LowFirst by updated canopy after each step gives exactly this arm. That is why
arm 2 ranks by baseline.

**Arm 4: Social vulnerability first (SVI-first; formerly variant 4b).** Rank tracts by
CDC/ATSDR SVI percentile (RPL_THEMES), highest first, and fill each to its headroom as in arm 2.
Tracts without a valid SVI rank last.
*Question answered:* what if canopy goes to the most socially vulnerable neighbourhoods first,
the way equity-screened funding works (Justice40, Tree Equity Score priority).
*Precedent:* priority indicators in the Tree Equity Score; equity screens in the 2023 IRA Urban
and Community Forestry programme.
*Why rank-and-fill:* arms 2 and 4 then share one algorithm and differ only in the ranking
variable (canopy deficit vs social vulnerability), which isolates what is being targeted.
*Note:* SVI-first can overshoot (Q4 ends above Q1), so gaps are always reported signed and
absolute. In the PopFix preview, SVI-first on open land alone gave a smaller within-city gap than
LowFirst on full class-22 access in 34 of 50 cities.
*Deleted 2026-12-14: the prevalence-based need arm* (rank by adults per km² × baseline
prevalence). No city plans on modelled depression prevalence, PLACES tract values are model
estimates, and the arm overlapped with SVI-first and LowFirst. Its only remaining role, steering
canopy toward modelled health benefit, is covered by arm 5.

**Arm 5: Maximum modelled health gain per m².** Allocate in steps of δ = 1 pp of tract area.
At each step, for every tract with headroom left, compute the marginal gain
g_i = [cases_i(c_i + x_i + δ) − cases_i(c_i + x_i)] / (δ × A_i), using the city GAM and the
exposure–response function. Give the step to the tract with the largest g_i and recompute.
Where the GAM is concave, a tract's g_i falls as it gains canopy, so allocation spreads. *Corrected
2026-12-28:* only 11 of 77 city curves (GAM a; 34 in GAM b) are concave throughout, so this stepwise rule
is not guaranteed to find the optimum; revisit if arm 5 is taken off hold.
*Question answered:* the in-model efficiency upper bound, and the size of the trade-off with
arms 3 and 4.
*Precedent:* single-objective ranking in Bodnaruk 2017 (✓); multi-objective optimisation in
Nyelele & Kroll 2021 (R).
*Caveat:* this arm optimises the same model used to score it, so it is an upper bound by
construction. In the fixed-budget experiment, divide by the step's cost instead of its area.

**Every arm runs at every land level.** Replace h_i by h_i(α) in the formulas above; the
within-tract split then follows §3.2 C.

**Not one of the five: policy-target arm.** Raise every tract toward T = 30% (or the city's
adopted target): x_i = min(max(0, T − c_i), h_i). Q is not matched across cities here, so it is
reported separately, with the share of tracts and adults left below T.

### 3.4 Worked example (illustrative numbers)

A hypothetical city with four census tracts, called tract A, B, C and D, each 1 km². Target
+5 pp, so Q = 5% × 4 km² = 0.2 km², i.e. the tract increments must sum to 20 pp. C99 = 45%.

| Tract | Baseline c | Headroom h | SVI percentile | Adults/km² | p | s = a × p |
|---|---|---|---|---|---|---|
| A | 2% | 15 | 0.60 | 6,000 | 0.20 | 1,200 |
| B | 5% | 8 (little eligible land) | 0.90 | 2,000 | 0.25 | 500 |
| C | 25% | 15 | 0.95 | 9,000 | 0.15 | 1,350 |
| D | 40% | 5 (C99 binds) | 0.10 | 1,000 | 0.18 | 180 |

(s is used only to score health in the example, through arm 5 and the health-gain index.)

**Saturation (used by arm 5).** The worked example assumes a concave TCC→NDVI curve (fitted curves are
monotone but mostly not concave throughout; see the correction under arm 5): adding 1 pp of canopy
raises NDVI a lot where canopy is sparse and little where it is already dense. Health effects
are computed from ΔNDVI, so the same pp of canopy buys less health gain in a leafy tract. The
example assumes an NDVI gain per pp of 0.006 below 10% cover, 0.0045 at 10–20%, 0.003 at
20–40% and 0.002 above 40%. Tract C (25%) therefore gains half as much NDVI per pp as tract A
(2%). Real slopes come from each city's GAM.

**How arm 3 raises the floor step by step** (think of canopy as a water level):

| Step | Action | pp used | Cumulative |
|---|---|---|---|
| 1 | Only tract A (2%) is lowest: raise it to the next tract's level (B, 5%) | A +3 | 3 |
| 2 | A and B are both at 5%: raise them together; each point of level costs 2 pp | A +8, B +8 | 19 |
| 3 | At 13% tract B runs out of headroom (8 pp); the last 1 pp goes to A | A +1 | 20 |
| Result | A 14%, B 13%; the level never reaches C (25%) or D (40%) | | |

With a larger Q the level keeps rising, and C joins at 25%. LowFirst, by contrast, fills the
first-ranked tract completely before looking at the next.

Canopy after allocation (%):

| Tract | Baseline | 1 Uniform | 2 LowFirst | 3 Floor | 4 SVI-first | 5 Max gain |
|---|---|---|---|---|---|---|
| A | 2 | 7 | 17 | 14 | 2 | 17 |
| B | 5 | 10 | 10 | 13 | 10 | 5 |
| C | 25 | 30 | 25 | 25 | 40 | 30 |
| D | 40 | 45 | 40 | 40 | 40 | 40 |
| **Lowest tract after** | 2 | 7 | 10 | **13** | 2 | 5 |
| **Health-gain index** | — | 73 | 110 | 101 | 76 | **116** |

How each was computed:
- Arm 1: d = 5 meets Q (5 × 4 = 20).
- Arm 2: A first (+15, its cap), then B (+5).
- Arm 3: see the steps above (final level L = 14; B stops at 13 because of its headroom).
- Arm 4: C first (SVI 0.95; +15, its cap), then B (0.90; +5). Index: C 15 × 0.003 × 1,350 = 60.75, B 5 × 0.006 × 500 = 15; total ≈ 76.
- Arm 5: A's marginal gain is highest (7.2 per pp, then 5.4 above 10%), so A takes +15. The last
  5 pp go to C (4.05) rather than B (3.0).
- Health-gain index = Σ s_i × (NDVI gain over the added pp), in arbitrary units.

What the example shows:
- **LowFirst leapfrogs.** Tract A started lowest (2%) and tract B second lowest (5%). LowFirst
  lifts A to 17% in one go and B only to 10%, so A ends above B. Floor-raising leaves them
  level (14% and 13%).
- **Floor-raising** gives the highest minimum (13%).
- **SVI-first** sends canopy to the most vulnerable tracts C and B and leaves the barest tract A
  untouched, because A ranks third on vulnerability. C already has 25% canopy, on the flat part of
  the curve, so each pp there yields half the NDVI it would in A. Vulnerability and canopy deficit
  are different targets.
- **Max-gain** combines where people at risk live and the steep part of the GAM.
- **Uniform** gives the leafy tract D as much as the bare tract A.

### 3.5 Draft Methods text

> Each allocation was defined by three choices: which land could be planted, which census tracts
> were served first, and how much canopy was added. Land access ranged from open land only
> (developed open space, grassland, shrub and barren land) to full use of low-intensity developed
> land (mostly residential yards and street verges), with intermediate levels in which a fixed
> share of that land, or only the share a city needed to reach its target, could be planted.
> Within each city we fixed the added canopy area at the amount needed to raise city-wide cover
> by 5 percentage points (10, 15 and 20 points as a ladder), limited by plantable land, and
> compared rules for distributing it across tracts: (1) a uniform increment in every tract;
> (2) lowest baseline canopy first, filling each tract to its limit before the next;
> (3) progressive floor-raising, lifting all tracts below a common level together; (4) highest
> social vulnerability first; and (5) maximum modelled health gain per square metre, allocated in
> 1-pp steps with re-ranking, as a benchmark. Within a tract, open land was planted before
> residential land. In all rules a tract could gain at most 15 percentage points, could not exceed
> the city's 99th-percentile tract canopy, and was costed only for canopy added. For each city we
> also solved a linear programme for the least residential land needed to meet the target and a
> pre-declared distributional standard.

### 3.6 The factorial and what it reports

**Runs.** 6 land levels (A0, A-fill, A0.25, A0.5, A0.75, A1) × 5 siting rules (1–5) × 4
magnitudes = 120 allocations per GAM version. Allocations for arms 1–4 use only canopy and
land and are computed downstream from the tract table; arm 5 needs per-step ΔNDVI from the city
GAM. Health and cost for any allocation come from one scoring pipeline (re-run request 1-5).

**Main text vs SI.** Main: +5 pp; land levels A0, A-fill, A1; arms 1–5; plus the magnitude
ladder for E1–E3. SI: the α curve, the within-tract sensitivities, GAM b, C95.

**What is reported.**

| | Question | Uses the health model |
|---|---|---|
| **E1 Delivery** | For each city and land level, the largest reachable increment m_max(α) = Σ A_i h_i(α) / Σ A_i; which targets each city cannot reach, and how much class 22 is needed just to reach them | No |
| **E2 Least residential land** | For each city and magnitude, the smallest share of the target that must go on class 22 to meet the target **and** a distributional standard (below). Reported as 0 (open land suffices), a positive share, or infeasible even at α = 1 | No |
| **E3 Siting vs land** | Classification from E2: cities where a siting rule on open land meets the standard (siting substitutes for land), where class 22 is required, and where neither suffices; plus, per arm, the change from switching land level at a fixed rule and from switching rule at a fixed land level. Also the smallest magnitude at which land becomes binding for each city | No |
| **E4 Health and cost by allocation** | Cases averted, PV cost and cost per lifetime case averted for each land × rule combination (R4) | Yes |
| **E5 Budget holder** | The fixed-budget experiment (R3) run at A0 and A1: class 22 costs more per m², so opening it may buy less canopy for the same money | Yes |

**E2 as a linear programme.** For city k and magnitude m, choose y_i^O and y_i^22 (pp of tract area) to

- minimise Σ A_i y_i^22 / Q
- subject to 0 ≤ y_i^O ≤ min(o_i^O, H_i); 0 ≤ y_i^22 ≤ ᾱ·o_i^22 (ᾱ = 1 for the main E2; ᾱ < 1 asks the same question with only part of class 22 available); y_i^O + y_i^22 ≤ H_i, with H_i = max(0, min(C99 − c_i, 15));
- Σ A_i (y_i^O + y_i^22) = Q (the target, or the A1 maximum where the target is unreachable, reported as a shortfall);
- the distributional standard, which is linear because quartile membership and areas are fixed.

**Distributional standards (pre-declared, 2026-12-14).** Quartiles are within-city SVI quartiles;
"gain" is the area-weighted mean added canopy in the quartile, in pp. The primary standards are
about the most vulnerable quartile's **absolute gain** (agreed 2026-12-14); the gap standard runs
beside them.

| Standard | Constraint | Role |
|---|---|---|
| S1 Match full access | Q4 gain ≥ Q4 gain under LowFirst at A1 (same city, same m) | **Primary.** Answers: can open land plus a different siting rule give the most vulnerable quartile as much as opening residential land does? |
| S2 Fixed multiple | Q4 gain ≥ k × city mean gain, k ∈ {1, 1.5, 2} | Primary, rule-free. Traces how the residential-land requirement rises with ambition |
| S3 Gap | Signed Q1 − Q4 gap after ≤ γ × baseline gap, γ ∈ {1, 0.75, 0.5, 0.25, 0}; absolute gap reported beside it | Parallel. Comparable with the canopy-gap literature |

An adult-weighted version of each is a sensitivity. A solution that meets S3 only by lowering the
least vulnerable quartile's gain is flagged.

**Conventions for the standards (decided 2026-12-27, after the E2 pilot; record in
`docs/tasks/reports/T-E2-pilot_review.md`).**
- *SVI file:* `data/derived/svi_2022_tract.csv`, built by `code/00d2-prepare-svi.py` from the
  CDC/ATSDR SVI 2022 United States tract CSV (national ranking; downloaded 2026-12-27, source and
  sha256 in `data/external/svi_2022/SOURCE.md`; byte-identical to the shared-drive raw
  `SVI_2022_US.csv`). Its DC and non-DC RPL_THEMES equal those of the `withDC` file used in the
  pilot, so pilot results are unchanged. The shared-drive processed files are no longer used.
- *Excluded tracts (re-run request 1-6) are left out of the quartile means.* Quartile membership
  is unchanged. The quartile means, the baseline gap, the gains and the S1 reference (LowFirst-A1
  Q4 gain) use non-excluded tracts only. The S2 reference stays k × the whole-city mean gain.
  Reason: the standards compare residents; zero-gain unpopulated tracts (mostly in Q1) would
  otherwise lower the Q1 mean and meet S3 mechanically. Keeping them in with zero gain is a
  sensitivity.
- *"Lowering Q1" flag:* an S3 row is flagged when the largest Q1 gain attainable at the minimum
  class-22 share is ≤ 0.25 × the city mean gain. The Q1 gain itself is reported beside the flag.
- *S3 stays on the signed gap*, with the absolute gap reported beside it. Overshoot (Q4 ends
  above Q1) is reported separately. A second-stage tie-break is added: at the minimum class-22
  share, prefer an allocation whose signed gap after is ≥ 0 where one exists.

**Interpretation rules.**
- E2's zero means the standard *can* be met on open land with some siting, not that any named
  rule does it; the rule that does is reported beside it.
- A positive E2 share is a lower bound on residential planting, not a financing or tenure share.
- E1–E3 use no health model and hold under a null depression effect. E4–E5 do not.


---

## 4. Time dimension

**Decision (provisional).** The main analysis compares static states. A delivery-horizon table
accompanies it, and the SI has a dynamic analysis.

### 4.1 What "static" means here

- Two states of the same city are compared: baseline canopy, and baseline plus the added canopy
  **once that canopy is established**. Population and baseline prevalence are held at baseline.
- The result is the health effect per year in that established state. It says **how much**,
  not **when**.
- No planting schedule, growth, mortality or canopy loss enters the main estimate.

### 4.2 Why static is acceptable for the main analysis

1. **Convention and comparability.** Canopy and greenspace health-impact assessments compare
   static counterfactual states: Kondo 2020 (✓, annual deaths averted if canopy goals were
   met), Martin 2025 (✓), Wu 2025 (greenness scenarios applied to observed burden) and
   McDonald 2024 (R). A static estimate can be set directly beside theirs.
2. **The exposure–response function describes a steady state.** It comes from comparing people
   who live with different levels of established greenness, not from following people after
   trees are planted. Applying it to canopy in the year of planting would be wrong. Applying it
   to established canopy is what it supports.
3. **It keeps two questions apart.** "How much benefit does established canopy bring, and to
   whom?" depends on the health model. "How fast can a city get there?" depends on budgets,
   planting capacity and tree biology. Keeping them apart makes each set of assumptions visible,
   instead of folding a growth curve into every number.
4. **A dynamic model needs many uncertain inputs** (species mix, growth curves by region,
   mortality by setting, replacement policy, canopy loss). They mainly change the size and
   timing of the benefit. Whether they also change the ranking of allocation arms is tested in
   the SI, not assumed.

### 4.3 Where static misleads, and how we deal with it

| Limitation | Why it matters | How we address it |
|---|---|---|
| Overstates near-term benefit | New trees take 15–20 years to form substantial crowns; in New York 87–90% of the 2010–2021 gain came from existing trees growing (R) | Label all main results "once established"; SI cohort model with a growth ramp |
| Ignores ongoing canopy loss | Some cities are losing canopy (Seattle −0.10, Philadelphia about −0.1 pp/yr (R2)); planting may only offset loss | SI business-as-usual trajectory; city delivery-horizon table |
| Survival differs by setting | NYC young street trees: 82.7% survive at 1–2 family homes but 60.3% on open or vacant land (✓ Lu 2010, Table 5). Arms that favour harsh settings may lose more trees | SI: survival by setting, and check whether the arm ranking changes |
| Delivery takes years | At the fastest city-wide gains observed (+0.27 pp/yr New York, +0.52 Cincinnati (R2)), +5 pp takes about 10–19 years | Delivery-horizon table: years to target = 5 ÷ each city's observed rate (rates from Codex task A2) |
| Population changes over decades | Residents may move, including through green gentrification (Anguelovski 2022 ✓ DOI) | Discussion; distributional results flag at-risk tracts |
| Money needs time | A benefit–cost ratio compares flows over time | If a BCR is reported, growth lag and discounting enter the main analysis (§5); at 3%, a benefit starting in year 20 is worth 0.55 of the same benefit today (1.03^−20) |

### 4.4 Evidence

| Fact | Value | Status |
|---|---|---|
| New planting contributes slowly | New York: 87–90% of the 2010–2021 canopy gain came from growth of existing trees | (R) |
| Young street-tree survival, New York | 74.3% overall; 60.3% on open or vacant land, 82.7% at 1–2 family homes | ✓ Lu 2010, Table 5 |
| Fastest observed city-wide gains | +0.27 pp/yr (New York 2010–2021), +0.52 pp/yr (Cincinnati 2011–2020) | (R2) |
| Cities losing canopy | Seattle −0.10, Philadelphia about −0.1 pp/yr | (R2) |
| Implied time to +5 pp | about 10–19 years at the fastest observed rates; not reached without a programme where canopy is falling | Derived |
| Growth lag to substantial crown | about 15–20 years | Reviewer consensus; source to be pinned down (USFS community tree guides, Codex task E) |

### 4.5 Draft text

**Methods**

> Health effects were estimated for the steady state in which added canopy is established,
> following previous canopy health-impact assessments, because the exposure–response function
> was derived from long-term residential exposure to existing greenness. Estimates therefore
> describe the annual effect once canopy has grown, not its timing. For each city we report the
> years needed to reach the target at its observed rate of canopy change. In Supplementary
> Section X we model cohort planting with a 15–20-year growth lag, setting-specific tree
> survival and replacement, and a business-as-usual canopy trajectory, and test whether the
> ranking of allocation rules changes.

**Discussion**

> Our estimates describe benefits once canopy is established. At the fastest city-wide gains
> observed in the United States (about 0.3–0.5 percentage points per year), a 5-point increase
> takes one to two decades, and new plantings take 15–20 years to form substantial crowns.
> Cities currently losing canopy would need to reverse that trend first.

---

## 5. Health endpoint and valuation

### 5.1 Endpoint

The current output is a difference in adult lifetime diagnosed-depression prevalence
(CDC PLACES ✓). It is a stock, not an annual flow, so it cannot be multiplied by an annual cost
per case. Two conversions are feasible; inputs are delegated to Codex task D
(`docs/tasks/CODEX_D_health_endpoint.md`):

| Route | Baseline data | Spatial resolution | Status |
|---|---|---|---|
| Past-year major depressive episode | NSDUH, adults | State; substate regions for some years (to verify) | Codex D |
| DALYs | GBD, depressive disorders | State | Codex D |
| Downscaling to tracts | CDC PLACES tract variation (lifetime depression; frequent mental distress) | Tract | Codex D tests the assumption |

The effect size (Liu 2023) must be checked for which outcome its included studies measured, so
that it is applied to the closest baseline (Codex D, sub-task D4).

**D4 result and decision (2026-12-12).** Of the nine studies behind the NDVI OR (0.931 per 0.1
NDVI, Figure 4), six contributed recent-symptom screens (CES-D, PHQ, BDI). These carry 50.3% of
the weight, 45.9% of it from one- or two-week windows. Diagnosis history and lifetime probable
MDD carry 23.4%, and one-year windows 17.2% (a Medicare claims algorithm and an adolescent scale).
One Finnish line (9.1%) is unresolved. No Figure 4 estimate measured 12-month MDE (source:
`docs/tasks/reports/CODEX_D_report.md`, D4). **Decision:** the main analysis keeps the model's
lifetime-diagnosed prevalence endpoint and reports PV costs and cost per lifetime case averted
without monetisation. Applying the OR to NSDUH past-year MDE, and the DALYs, BCR and NPV built on
it, are SI sensitivity analyses labelled "OR transferred to past-year MDE". GBD 2023 state inputs
(point prevalence; about 0.17 DALYs per prevalent case per year in California, ages 20+) are in
`data/processed/gbd_depression_state_adults_2023.csv`.

**Endpoint mismatch in the main analysis, and a second baseline (decided 2026-12-12).** The
lifetime-diagnosis evidence in Figure 4 (diagnosis history 14.1% + lifetime probable MDD 9.3% =
23.4%) is only somewhat stronger than the past-year evidence (17.2%). So the main endpoint is
also a transfer. We keep lifetime diagnosed prevalence as the main endpoint and add PLACES
frequent mental distress (MHLTH: ≥ 14 poor-mental-health days in the past 30 days, PLACES 2024
release) as a sensitivity baseline. Its time window is closer to the recent-symptom screens,
but it is not depression-specific. Both caveats go in the Discussion. A structural OR
sensitivity uses Liu supplement Table S4 leave-one-out: 0.922 (without Tomita 2017, whose
estimate is 1.010, 1.005–1.015) to 0.944 (without Brown 2018).

Draft Methods sentence (baseline): "Because most of the pooled evidence comes from
recent-symptom screens, whereas our baseline measures lifetime diagnosis, we repeated the
analysis using tract prevalence of frequent mental distress (≥ 14 poor mental health days in the
past 30 days; CDC PLACES) as an alternative baseline."

Draft Methods sentence: "Because the pooled odds ratio derives mainly from recent-symptom
measures and none of its NDVI estimates measured 12-month major depressive episodes, we
report monetised benefits (past-year cases, DALYs and benefit–cost ratios) only as a
sensitivity analysis (Supplementary Section X)."

### 5.2 Benefit–cost ratio: definition

> BCR = PV over 40 years of [annual past-year MDD cases averted × cost per case-year, ramped by
> canopy growth and survival] ÷ PV of [planting + maintenance + replacement].

| Input | Source | Status |
|---|---|---|
| Cost per case-year | Greenberg 2021: about $6,900 attributable to MDD (societal); about $2,100 direct medical | ✓ |
| Cases averted per year | Past-year endpoint (§5.1) | Codex D |
| Planting, maintenance, survival | Setting-based costs | Codex E |
| Growth ramp, horizon, discount rate | 15–20-year ramp; 40 years; 3% (0%, 7%) | Codex E for growth |

### 5.3 Feasibility and a rough order of magnitude

Computing it is feasible: every input has a public source. The result is likely to be well
below 1 for depression alone. A rough check with the current provisional run, not for citation:

- +10 pp, 73 cities: 101,577 lifetime cases averted at a planting cost of $35.86B (EQIP-based;
  about $10.95B of that is canopy beyond the cap).
- Scale to past-year cases with 7.1% past-year MDE (Greenberg ✓) ÷ about 20% lifetime prevalence
  (our p0): about 36,000 cases per year at maturity.
- Value at $6,900, with a linear 15–20-year ramp over 40 years at 3% (PV factor 15.3–17.1):
  $3.8–4.3B.
- BCR ≈ 0.11–0.12 against $35.86B, or 0.15–0.17 against the cost without the beyond-cap part.
  With direct medical cost only ($2,100): 0.03–0.05.
- Not included: maintenance (raises cost) and mortality (lowers benefit). The re-run (adults
  only, Census population, no wetlands) will change the case count.

**Implication (superseded 2026-12-12: the BCR goes to SI, see §5.1).** A properly defined BCR is computable and could go in the main text, but it
will probably show that depression benefits alone cover a fraction of planting cost. That fits
a co-benefit framing: mental health is one of several returns on canopy, alongside heat,
stormwater and air quality. An alternative metric is cost per DALY averted, compared with US
cost-effectiveness thresholds (values to be sourced in Codex D).

---

## 6. Open items

1. Denominator of tract canopy % (total area or land area): confirm with the modeller.
2. Within-tract placement rule (§3.2): revised 2026-12-14 to open land first (C); proportional and cheapest-first as sensitivities. Code change requested from the modeller only for the scoring pipeline (it must accept a class split per tract).
3. Arm set (§3.3): revised 2026-12-14: arms 1–5 with arm 4 = SVI-first; the prevalence-based arm deleted. Allocations for 1–4 computed downstream.
8. Land classes decided 2026-12-15 (§3.1c); arid set verified (10 cities, incl. Boise). Still to do: PAD-US GAP 1–2 overlay (re-run 1-8) and the 5% rule.
7. Land-access design (§3.1, §3.6): decided 2026-12-14. Needs from the modeller: per-tract open-land and class-22 room after the 1-1 exclusions, and the scoring pipeline (re-run request 1-5).
4. Practical-land ceiling: deferred.
5. Health endpoint and monetisation: decided 2026-12-12 (main = lifetime prevalence plus cost per case averted; monetised results in SI). Codex F to implement.
6. Setting-based cost table, crown area and growth curve: after Codex E reports.
