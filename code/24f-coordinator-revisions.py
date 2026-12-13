"""Coordinator revisions to the task E cost table (REVIEW_E_claude.md, 2026-12-12).

Task E's delivered files are left untouched. This script reads them and writes a revised
final cost table plus a setting-specific survival table for task F.

Five changes, all from the task E review:

1. National crown area. The regional crown areas fail an internal consistency test (in 4 of
   17 regions the "medium" size class has a smaller 20-year crown than the "small" class, and
   medium @ 20 yr is the only cell the cost table uses). Regional crown spread (3.25x) was
   dominating RPP spread (1.22x) in the regional cost gradient. The main analysis now uses one
   national crown area, the median of the regional medium @ 20 yr values. Because
   cost/m2 = price x RPP / A, a shared A cancels out of every ratio the paper reports and
   rescales only the absolute dollar level. The regional values are kept in
   *_regionalcrown columns as an SI sensitivity.

2. Explicit canopy closure for stand-planted classes (52, 71, 81, 82, 90, 95). Task E derived
   these by giving every seedling a medium urban shade-tree crown, which implied 2.8-4.6x
   overstocking. Output was insensitive to that input because the closure term saturates, but
   the input is indefensible. Stand costs are now acre budget / (acre x closure), with closure
   0.80 central and 0.60-0.95 as the range. The acre budget is recovered from task E's own
   value and its implied closure, so the source prices and the RPP scaling are preserved.
   Arid 52/71 rows have no stocking (they are boxed nursery trees) and are treated as
   individual-tree rows under change 1.

3. Setting-specific survival. Task E gave all eight settings one national curve (Hilbert).
   Lu et al. 2010 Table 5 reports NYC street-tree survival by surrounding land use, spanning
   60.3% (open/vacant) to 82.7% (1-2 family). Those are cumulative over Lu's observation
   period, which is not stated here, so they are converted to a period-independent hazard
   multiplier against Lu's own overall 74.3% and applied to the national annual curve.
   Settings with no street-tree analogue (parks, stands) keep the national curve.

4. Class 22 split bounds. The 68.78% yard / 31.22% street split is a single New York transfer
   (Treglia Fig. 4A) applied to all 73 cities, and it prices the V1-vs-V2 cost difference that
   is core result 1. Two extra columns bound it at 100% yard and 100% street. The existing
   low/high stay what they were: price endpoints at the fixed split.

5. Class 21 price base (added 2026-12-12, after the first four). Task E priced parks and open
   space as the median of two sources, Philadelphia ($500, 2023) and Austin ($650, 2014). The
   Austin figure was unverifiable at the time: the cited EDIMS id returned "The PDF document
   could not be found" and no local copy existed. Deflated and RPP-normalised, Austin was
   $890/tree against Philadelphia's $527, so one source was setting half the class that carries
   the largest share of planted area (43.9% nationally) and cost (39.4%). Montgomery County MD
   (Tree Canopy Law FY24 report, $459/tree, verified by the coordinator on 2026-12-11) is added
   as a third source of comparable scope. With three sources the median falls from $708.51 to
   $526.79/tree, Austin becomes the upper endpoint rather than half the weight, and class 21
   central cost drops 26%. Maintenance is unchanged.

   Austin resolved 2026-12-12 (task E follow-up, CODEX_E_report.md): the document is the City
   of Austin "Assessment of the Care, Maintenance, and Planting of Public Trees", July 2014,
   recovered under EDIMS id 248895 and retained with a checksum under
   data/external/task_e_austin_urban_forest_plan/. Printed p. 14 gives $650 for procurement,
   planting and three years of irrigation, reproduced independently by two table rows. The 2014
   price year and the $890.24/tree US-average figure both stand, so this change is unaffected;
   only the reason for keeping Austin as the upper endpoint rather than half the weight has
   changed, from "unverifiable" to "verified but high". Dropping Austin would give $484.10
   (-8% on the three-source central); the direction is robust either way.

Run:  conda activate invest && python code/24f-coordinator-revisions.py
In:   data/derived/{cost_per_m2_canopy_by_nlcd,crown_area_by_region,
                    tree_survival_maintenance,planting_cost_by_setting}.csv
Out:  data/derived/cost_per_m2_canopy_by_nlcd_rev1.csv
      data/derived/tree_survival_by_setting_rev1.csv
"""

import numpy as np
import pandas as pd
from pathlib import Path

ACRE_M2 = 4046.8564
DERIVED = Path("data/derived")

# Change 2: canopy closure at age 20 for stand-planted classes.
# low cost comes from high closure, so the mapping is deliberately crossed.
CLOSURE = {"central": 0.80, "low": 0.95, "high": 0.60}

# Change 3: NLCD class -> Lu et al. 2010 Table 5 land-use category.
# Classes absent from this map keep the national (Hilbert) curve: parks and open space (21),
# and every stand-planted class, none of which are street trees.
LU_SETTING_BY_NLCD = {
    22: "1–2 family",        # single-family residential: yards and street verges
    23: "multifamily",       # developed, medium intensity
    24: "mixed/commercial",  # developed, high intensity
    31: "open/vacant",       # barren: vacant lots and brownfields
}

# Change 5: source rows pooled for class 21 (parks / developed open space).
# Austin stays in as the upper endpoint; it no longer carries half the weight.
CLASS21_SOURCES = ["phl_park", "atx_park", "mont"]

PRICED = ["low", "central", "high"]


def national_crown(crown: pd.DataFrame) -> float:
    med = crown[(crown["size"] == "medium") & (crown.age_years == 20)]
    return float(med.area_m2.median())


def revise_costs(cost: pd.DataFrame, a_nat: float) -> pd.DataFrame:
    out = cost.copy()
    priced = out.upfront_usd2024_per_m2_central.notna()
    is_stand = priced & out.central_stems_per_acre.notna()
    is_tree = priced & out.central_stems_per_acre.isna()

    # keep task E's values for the SI sensitivity before overwriting
    for fam in ("upfront_usd2024_per_m2", "annual_maint_usd2024_per_m2"):
        for b in PRICED:
            out[f"{fam}_{b}_regionalcrown"] = out[f"{fam}_{b}"]
    out["crown_area_m2_regional"] = out.crown_area_m2_used

    # --- change 1: individual-tree classes rescale by A_regional / A_national ---
    scale = out.loc[is_tree, "crown_area_m2_used"] / a_nat
    for fam in ("upfront_usd2024_per_m2", "annual_maint_usd2024_per_m2"):
        for b in PRICED:
            out.loc[is_tree, f"{fam}_{b}"] = out.loc[is_tree, f"{fam}_{b}"] * scale
    out.loc[is_tree, "crown_area_m2_used"] = a_nat

    # --- change 2: stand classes rebuilt from an explicit closure ---
    closure_old = 1.0 - np.exp(
        -out.loc[is_stand, "central_stems_per_acre"]
        * out.loc[is_stand, "crown_area_m2_regional"]
        / ACRE_M2
    )
    for fam in ("upfront_usd2024_per_m2", "annual_maint_usd2024_per_m2"):
        for b in PRICED:
            acre_budget = out.loc[is_stand, f"{fam}_{b}_regionalcrown"] * ACRE_M2 * closure_old
            out.loc[is_stand, f"{fam}_{b}"] = acre_budget / (ACRE_M2 * CLOSURE[b])
    out.loc[is_stand, "crown_area_m2_used"] = np.nan
    out["closure_assumed_central"] = np.nan
    out.loc[is_stand, "closure_assumed_central"] = CLOSURE["central"]
    out["closure_implied_taskE"] = np.nan
    out.loc[is_stand, "closure_implied_taskE"] = closure_old

    out["crown_basis"] = np.where(
        is_stand, "stand closure", np.where(is_tree, "national medium @20yr", "")
    )
    return out


def add_class22_bounds(out: pd.DataFrame, src: pd.DataFrame, a_nat: float) -> pd.DataFrame:
    """Change 4: bound the yard/street split at 100% yard and 100% street."""
    yard = src.loc[src.source_id.isin(["phl_yard", "phx_yard"]), "cost_usd2024_us_average"].median()
    street = src.loc[src.source_id.isin(["ny24", "phl_street"]), "cost_usd2024_us_average"].median()
    for col in ("upfront_usd2024_per_m2_yard_only", "upfront_usd2024_per_m2_street_only"):
        out[col] = np.nan
    m = out.nlcd.eq(22) & out.upfront_usd2024_per_m2_central.notna()
    rpp = out.loc[m, "region_rpp_2025"] / 100.0
    out.loc[m, "upfront_usd2024_per_m2_yard_only"] = yard * rpp / a_nat
    out.loc[m, "upfront_usd2024_per_m2_street_only"] = street * rpp / a_nat
    return out


def revise_class21(out: pd.DataFrame, src: pd.DataFrame, a_nat: float) -> pd.DataFrame:
    """Change 5: re-derive class 21 from three sources instead of two."""
    s = src.set_index("source_id").loc[CLASS21_SOURCES, "cost_usd2024_us_average"]
    env = {"low": float(s.min()), "central": float(s.median()), "high": float(s.max())}

    m = out.nlcd.eq(21) & out.upfront_usd2024_per_m2_central.notna()
    rpp = out.loc[m, "region_rpp_2025"] / 100.0
    for b in PRICED:
        out.loc[m, f"upfront_usd2024_per_m2_{b}"] = env[b] * rpp / a_nat
        out.loc[m, f"upfront_usd2024_per_m2_{b}_regionalcrown"] = (
            env[b] * rpp / out.loc[m, "crown_area_m2_regional"]
        )
    out.loc[m, "replacement_usd2024_per_dead_tree"] = env["central"] * rpp
    out.loc[m, "source_ids"] = "|".join(sorted(CLASS21_SOURCES))
    out.loc[m, "n_sources"] = len(CLASS21_SOURCES)
    out.loc[m, "notes"] = (
        "Park installation + early care. Median of Philadelphia, Montgomery County MD and "
        "Austin. Austin (City of Austin 2014, EDIMS 248895, verified 2026-12-12) is the upper "
        "endpoint rather than half the weight. Dropping it gives a central of $484.10/tree "
        "(-8% on this value)."
    )
    print(
        f"class 21 $/tree, US average: low {env['low']:.2f} "
        f"central {env['central']:.2f} high {env['high']:.2f}"
    )
    return out


def rerank(out: pd.DataFrame) -> pd.DataFrame:
    """Dense rank of eligible classes within each region, cheapest = 1."""
    for col, keep in (("rank_irrigated", "irrigated"), ("rank_unirrigated", "unirrigated")):
        out[col] = np.nan
        sel = out.upfront_usd2024_per_m2_central.notna() & out.irrigation_scenario.isin(
            ["standard", keep]
        )
        out.loc[sel, col] = (
            out.loc[sel]
            .groupby("region")["upfront_usd2024_per_m2_central"]
            .rank(method="dense")
        )
    out["cost_rank_in_region"] = out.rank_irrigated.where(
        out.rank_irrigated.notna(), out.rank_unirrigated
    )
    return out


def survival_by_setting(sv: pd.DataFrame) -> pd.DataFrame:
    """Change 3: Lu's land-use gradient as a hazard multiplier on the national curve."""
    nat = sv[(sv.record_type == "conditional survival curve") & (sv.setting == "park")].iloc[0]
    nat_15, nat_6 = float(nat.survival_years1_5_central), float(nat.survival_years6_plus_central)

    lu = sv[sv.record_type == "observed cumulative survival"].set_index("setting").observed_survival
    overall = float(lu.loc["all"])

    rows = []
    for nlcd in [11, 12, 21, 22, 23, 24, 31, 41, 42, 43, 52, 71, 81, 82, 90, 95]:
        lu_setting = LU_SETTING_BY_NLCD.get(nlcd)
        if lu_setting is None:
            rows.append(
                dict(
                    nlcd=nlcd, curve="national", lu_setting=pd.NA, lu_cumulative_survival=np.nan,
                    hazard_multiplier=1.0, survival_years1_5=nat_15, survival_years6_plus=nat_6,
                    source="Hilbert et al. 2019 (via task E)",
                )
            )
            continue
        s = float(lu.loc[lu_setting])
        mult = np.log(s) / np.log(overall)
        rows.append(
            dict(
                nlcd=nlcd, curve="setting-specific", lu_setting=lu_setting,
                lu_cumulative_survival=s, hazard_multiplier=mult,
                survival_years1_5=nat_15 ** mult, survival_years6_plus=nat_6 ** mult,
                source="Lu et al. 2010 Table 5 gradient on Hilbert et al. 2019 national curve",
            )
        )
    out = pd.DataFrame(rows)
    out["national_survival_years1_5"] = nat_15
    out["national_survival_years6_plus"] = nat_6
    out["lu_overall_cumulative"] = overall
    out["notes"] = (
        "Lu's values are cumulative over an observation period this project has not confirmed, "
        "so they are used as a period-independent hazard multiplier "
        "ln(S_setting)/ln(S_overall) applied to the national annual curve. The NLCD-to-land-use "
        "crosswalk is a coordinator assumption; Lu studied NYC street trees, so it transfers "
        "best to 22/23/24 and least well to 31. Task F should run both curves and report the "
        "spread."
    )
    return out


def main() -> None:
    cost = pd.read_csv(DERIVED / "cost_per_m2_canopy_by_nlcd.csv")
    crown = pd.read_csv(DERIVED / "crown_area_by_region.csv")
    sv = pd.read_csv(DERIVED / "tree_survival_maintenance.csv")
    src = pd.read_csv(DERIVED / "planting_cost_by_setting.csv")

    a_nat = national_crown(crown)
    out = revise_costs(cost, a_nat)
    out = add_class22_bounds(out, src, a_nat)
    out = revise_class21(out, src, a_nat)
    out = rerank(out)
    out["revision"] = "rev1 coordinator (REVIEW_E_claude.md, 2026-12-12; 5 changes)"
    out.to_csv(DERIVED / "cost_per_m2_canopy_by_nlcd_rev1.csv", index=False)

    surv = survival_by_setting(sv)
    surv.to_csv(DERIVED / "tree_survival_by_setting_rev1.csv", index=False)

    # ---- console check ----
    print(f"national crown area (median medium @20yr): {a_nat:.2f} m2")
    print(f"rows written: {len(out)}  survival rows: {len(surv)}")
    priced = out.upfront_usd2024_per_m2_central.notna()
    bad = (
        out.loc[priced, "upfront_usd2024_per_m2_low"]
        > out.loc[priced, "upfront_usd2024_per_m2_central"]
    ).sum() + (
        out.loc[priced, "upfront_usd2024_per_m2_central"]
        > out.loc[priced, "upfront_usd2024_per_m2_high"]
    ).sum()
    print(f"low<=central<=high violations: {bad}")

    std = out[(out.irrigation_scenario == "standard") & priced]
    comp = std.pivot_table(
        index="region", columns="nlcd", values="upfront_usd2024_per_m2_central"
    )[[21, 22, 31, 52, 81, 90]]
    print("\nrevised central $/m2 by region:")
    print(comp.round(3).to_string())
    print("\nratio of each class to class 21 (now varies only through the stand/tree split):")
    print(comp.div(comp[21], axis=0).round(4).to_string())


if __name__ == "__main__":
    main()
