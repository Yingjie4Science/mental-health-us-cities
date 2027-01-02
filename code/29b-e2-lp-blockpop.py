"""E2 'least residential land' at +5 pp on the verified block-population pilot.

Same linear programme, standards and conventions as code/29a-e2-lp-preview.py
(design section 3.6; conventions of 2026-12-27), with the interim PopFix
inputs replaced by the verified +5 pp pilot tract tables (decisions IM3, N1a,
R12):
- open-land room  = room_open_pp (pixel net area of NLCD 21 Developed Open
  Space, 31 Barren Land, 52 Shrub/Scrub, 71 Grassland/Herbaceous; only 21 and
  31 in the ten desert cities), per cent of tract grid area;
- class-22 room   = room_22_pp (pixel net area of NLCD 22 Developed, Low
  Intensity);
- headroom H      = max(0, min(C99 - c, 15)), 0 in tracts excluded on in-city
  2020 block population (<50, or 98xx and <500): excluded_from_planting;
- SVI             = svi_rpl_themes (national CDC/ATSDR 2022 ranks).
Canopy and land only; the LP uses no GAM. Rows are read from the GAM-A files
(land columns are identical in the GAM-B files; checked below).

Decision E2a (2027-01-01): the least NLCD 22 share is reported in two parts,
  min22_delivery = share needed just to reach the target (standard 'none'),
  min22_fairness = min22_total - min22_delivery (extra for the standard),
so that min22_total = min22_delivery + min22_fairness on every solved row.

SVI quartiles (decision M3, round 4): membership is area-weighted by default:
within each city, tracts with SVI are sorted by svi_rpl_themes (ties by GEOID)
and a tract goes to quartile floor(4 x midpoint of its cumulative area share) + 1,
so each quartile holds about a quarter of the city's land (area = total_area_m2,
the in-city area when the pilot ran with area_basis in_city). Excluded tracts
keep their membership. Sensitivities: E2_QUARTILES=count (tract-count qcut,
the rule used up to round 3) or adult (the same midpoint rule with adult_pop).

Inputs (read only; paths from the environment, defaults relative to the
project root). Every pilot input comes from E2_PILOT_DIR:
  E2_PILOT_DIR   pilot tract tables {A0,A1}_{rule}_{a,b}.csv.gz
                 (default docs/tasks/coordination/TPpop/pilot5_final)
  E2_GDP         city GDP table        (default data/derived/city_gdp_2024.csv)
  INVEST_STUDY_CITIES  73-city roster  (see code/_study_cities.py)
Options:
  E2_QUARTILES     area (default) | count | adult; outputs for count / adult carry
                   the suffix _qcount / _qadult
  E2_EXPECT_SHORT  e.g. "31,12": expected cities short of +5 pp at A0,A1. If unset
                   the counts are only cross-checked against the pilot's own
                   LowFirst result (use this for a new scenario run).
The land checks follow the pilot's own columns when present (new run,
2027-01-02): plantable_open_classes per tract (e.g. Mediterranean cities 21,31),
percentile_basis (all / non_excluded) for C99; otherwise the 2026-12-30 rules
(21+31 in arid cities; C99 over all tracts).

Run from the project root:
    conda run -n invest python -I code/29b-e2-lp-blockpop.py
Writes data/derived/e2_lp_city.csv, e2_lp_tract_alloc.csv.gz, e2_lp_summary.csv and
e2_lp_e3_class_counts.csv, prints every check and exits non-zero if any fails.
"""
from pathlib import Path
import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _study_cities import load_study_cities  # noqa: E402

_spec = importlib.util.spec_from_file_location("e2v2", HERE / "29a-e2-lp-preview.py")
e2v2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e2v2)
City, STANDARDS, RULES = e2v2.City, e2v2.STANDARDS, e2v2.RULES
TARGET_PP, CHECK_TOL, ZERO_TOL = e2v2.TARGET_PP, e2v2.CHECK_TOL, e2v2.ZERO_TOL

PILOT = Path(os.getenv("E2_PILOT_DIR", "docs/tasks/coordination/TPpop/pilot5_final"))
GDP = Path(os.getenv("E2_GDP", "data/derived/city_gdp_2024.csv"))
QBASIS = os.getenv("E2_QUARTILES", "area")
if QBASIS not in ("area", "count", "adult"):
    sys.exit(f"E2_QUARTILES must be area, count or adult, not {QBASIS!r}")
QSUF = "" if QBASIS == "area" else f"_q{QBASIS}"
_es = os.getenv("E2_EXPECT_SHORT")
EXPECT_SHORT = dict(zip(("A0", "A1"), map(int, _es.split(",")))) if _es else None
OUT = Path(f"data/derived/e2_lp_city{QSUF}.csv")
OUT_ALLOC = Path(f"data/derived/e2_lp_tract_alloc{QSUF}.csv.gz")
OUT_SUMMARY = Path(f"data/derived/e2_lp_summary{QSUF}.csv")
OUT_CLASS = Path(f"data/derived/e2_lp_e3_class_counts{QSUF}.csv")
OPEN_CLASSES = [21, 31, 52, 71]
LAND = (["city", "GEOID", "current_tcc", "total_area_m2", "room_open_pp", "room_22_pp",
         "headroom_pp", "cap_value_used", "excluded_from_planting", "svi_rpl_themes",
         "arid_city", "delta_tcc", "add_open_pp", "add_22_pp", "adult_pop",
         "plantable_open_classes", "percentile_basis", "area_basis",   # new run only
         "total_area_m2_whole", "area_share_in_city"]
        + [f"room_{k}_pp" for k in OPEN_CLASSES])
HEALTH = ["pd_cases", "baseline_cases", "adult_pop", "census_pop", "cost_usd", "cost_usd_all"]
FAIL = []


def check(ok, msg):
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        FAIL.append(msg)


def read(level, arm="LowFirst", gam="a", cols=LAND):
    path = PILOT / f"{level}_{arm}_{gam}.csv.gz"
    want = set(cols)   # optional columns absent from older pilot tables are skipped
    x = pd.read_csv(path, usecols=lambda c: c in want, dtype={"city": str, "GEOID": str},
                    low_memory=False)
    if "excluded_from_planting" in x:
        x["excluded_from_planting"] = x.excluded_from_planting.astype(bool)
    return x.set_index(["city", "GEOID"]).sort_index()


# ---------------------------------------------------------------- invariants
def invariants(gdp):
    """Local Python version of check_invariants() for the pilot column names:
    tract and city: cases <= baseline cases <= adults <= in-city population;
    city: cost <= GDP. Run on every GAM-A A0 and A1 pilot table (4 rules)."""
    tol = 1e-6
    for level in ("A0", "A1"):
        for arm in RULES:
            t = read(level, arm, "a", ["city", "GEOID"] + HEALTH)
            bad_t = int(((t.pd_cases > t.baseline_cases + tol)
                         | (t.baseline_cases > t.adult_pop + tol)
                         | (t.adult_pop > t.census_pop + tol)
                         | (t.pd_cases < -tol)).sum())
            c = t.groupby(level=0).sum(min_count=1)
            bad_c = int(((c.pd_cases > c.baseline_cases + tol)
                         | (c.baseline_cases > c.adult_pop + tol)
                         | (c.adult_pop > c.census_pop + tol)).sum())
            c = c.join(gdp, how="left")
            bad_g = int(((c.cost_usd_all > c.gdp_usd) | c.gdp_usd.isna()).sum())
            # NA handling made visible: comparisons with NA pass silently above.
            na_cases, na_base = int(t.pd_cases.isna().sum()), int(t.baseline_cases.isna().sum())
            na_pop = int(t[["adult_pop", "census_pop", "cost_usd_all"]].isna().any(axis=1).sum())
            na_mismatch = int((t.pd_cases.isna() != t.baseline_cases.isna()).sum())
            check(bad_t == 0 and bad_c == 0 and bad_g == 0 and na_pop == 0 and na_mismatch == 0,
                  f"invariants {level} {arm} GAM-A: {bad_t} tracts and {bad_c} cities break "
                  f"cases<=baseline<=adults<=pop; NA rows not tested: cases {na_cases}, "
                  f"baseline {na_base} (same rows: {na_mismatch == 0}), population or cost {na_pop}; "
                  f"{bad_g} cities with cost>GDP or no GDP "
                  f"(max cost/GDP {float((c.cost_usd_all / c.gdp_usd).max()):.4f})")


# ---------------------------------------------------------------- quartiles
def weighted_quartile(s, m):
    """Within one city: sort tracts with SVI by (SVI, GEOID); quartile =
    floor(4 x midpoint of the tract's cumulative weight share) + 1, in 1..4."""
    q = pd.Series(np.nan, index=s.index)
    ok = s.notna()
    if not ok.any():
        return q
    t = pd.DataFrame({"s": s[ok], "m": m[ok].astype(float),
                      "g": s[ok].index.get_level_values(-1)}).sort_values(["s", "g"])
    tot = t.m.sum()
    mid = (t.m.cumsum() - t.m / 2) / tot
    q.loc[t.index] = np.clip(np.floor(4 * mid) + 1, 1, 4)
    return q


def quartiles(svi, weight=None):
    """City SVI quartiles: tract count (weight None, 29a's qcut) or weighted."""
    if weight is None:
        return svi.groupby(level=0).transform(e2v2.quartile)
    return pd.concat([weighted_quartile(svi.loc[[c]], weight.loc[[c]])
                      for c in svi.index.get_level_values(0).unique()]).reindex(svi.index)


# ---------------------------------------------------------------- load
def load():
    cities = load_study_cities()
    a1, a0 = read("A1"), read("A0")
    b1 = read("A1", gam="b")
    print(f"pilot folder: {PILOT}; quartiles: {QBASIS}; area basis: "
          f"{sorted(a1.area_basis.unique()) if 'area_basis' in a1 else 'not recorded (whole tract)'}")
    check(a1.index.is_unique and a1.index.equals(a0.index) and a1.index.equals(b1.index)
          and set(a1.index.get_level_values(0)) == set(cities.index),
          f"pilot tables: {len(a1)} city-tract rows (pilot5_final: 14,424), 73 cities, "
          "A0/A1 and GAM-A/B keys identical")
    land = ["room_open_pp", "room_22_pp", "current_tcc", "total_area_m2", "cap_value_used"]
    check(all(np.allclose(a1[k], a0[k]) and np.allclose(a1[k], b1[k]) for k in land)
          and (a1.excluded_from_planting == b1.excluded_from_planting).all(),
          "land, canopy, C99 and exclusion columns identical across A0/A1 and GAM-A/B")
    if "area_basis" in a1 and (a1.area_basis == "in_city").any():
        inc = a1.area_basis == "in_city"
        want = a1.total_area_m2_whole * np.minimum(a1.area_share_in_city, 1.0)
        check(bool(inc.all()) and np.allclose(a1.total_area_m2, want, rtol=1e-9, atol=1e-6),
              "in-city area basis: total_area_m2 = total_area_m2_whole x min(area_share_in_city, 1) "
              "on every tract")
    d = pd.DataFrame(index=a1.index)
    d["a"] = a1.total_area_m2
    d["c"] = a1.current_tcc
    d["s"] = a1.svi_rpl_themes
    d["qt"] = quartiles(d.s, a1.total_area_m2 if QBASIS == "area" else
                        a1.adult_pop.fillna(0) if QBASIS == "adult" else None)
    d["excluded"] = a1.excluded_from_planting
    d["oO"] = a1.room_open_pp
    d["o22"] = a1.room_22_pp
    d["arid"] = a1.arid_city.astype(bool)
    for k in OPEN_CLASSES:
        d[f"r{k}"] = a1[f"room_{k}_pp"]
    # Input consistency with the pilot's own rules.
    if "plantable_open_classes" in a1:
        cls = a1.plantable_open_classes.astype(str)
        src = "pilot column plantable_open_classes"
    else:
        cls = pd.Series(np.where(d.arid, "21,31", "21,31,52,71"), index=d.index)
        src = "2026-12-30 rule: 21+31 in arid cities"
    for k in OPEN_CLASSES:
        d[f"allow{k}"] = cls.str.split(",").apply(lambda v, k=k: str(k) in v)
    d["open_classes"] = cls
    allowed = sum(d[f"r{k}"] * d[f"allow{k}"] for k in OPEN_CLASSES)
    check(np.abs(allowed - d.oO).max() < 1e-9 and cls.groupby(level=0).nunique().max() == 1,
          f"room_open_pp = allowed open classes ({src}); one class set per city: "
          + json.dumps(cls.groupby(level=0).first().value_counts().to_dict()))
    basis = (a1.percentile_basis.groupby(level=0).first() if "percentile_basis" in a1
             else pd.Series("all", index=cities.index))
    c99 = pd.Series(np.nan, index=d.index)
    for city, g in d.groupby(level=0):
        ref = g.c[~g.excluded] if basis[city] == "non_excluded" and (~g.excluded).any() else g.c
        c99.loc[city] = np.quantile(ref, 0.99)
    check(np.abs(c99 - a1.cap_value_used).max() < 1e-9,
          "C99 = unweighted city 99th percentile over "
          + json.dumps(basis.value_counts().to_dict()) + " tracts (pilot cap_value_used)")
    d["cap"] = c99
    H = np.where(d.excluded, 0, np.clip(np.minimum(c99 - d.c, 15), 0, None))
    check(np.abs(np.minimum(H, d.oO) - a0.headroom_pp).max() < 1e-9
          and np.abs(np.minimum(H, d.oO + d.o22) - a1.headroom_pp).max() < 1e-9,
          "pilot headroom_pp = min(H, room at A0 / A1); H = 0 in excluded tracts")
    d["H"] = H
    return d, cities, a0, a1


# ---------------------------------------------------------------- per city
def smallest_nonnegative_gap(city, std, r):
    """Round-3 tie-break (equity review): at the minimum class-22 share, report
    the allocation with the smallest non-negative signed gap (signed gap after
    = max(gap_lo, 0) when gap_hi >= 0), which keeps R10's 'prefer no overshoot'
    and also keeps the absolute gap as small as that allows. Where every
    allocation overshoots, 29a's choice (gap_hi, least overshoot) is kept.
    Shares and statuses are unchanged; only the reported allocation moves."""
    if r["status"] not in ("zero", "positive") or not city.valid \
            or not r.get("tiebreak_nonnegative_feasible", False):
        return r
    con = city.constraint(std)
    cap22 = (r["min22_share"] + e2v2.SHARE_TOL) * city.Q
    res = city._lp(city.q1row - city.q4row, np.zeros(city.n), con, cap22,
                   nonnegative_gap=True)
    if not res.success:
        raise RuntimeError(f"smallest-gap tie-break {std}: {res.message}")
    r = dict(r)
    r["chk"] = r["chk"] + [city._check(res, con, cap22)]
    yO, y22 = res.x[:city.n], res.x[city.n:]
    x = yO + y22
    r.update(yO=yO, y22=y22, x=x, q1=city.gain(x, 1), q4=city.gain(x, 4),
             gap_after=city.gap_after(x))
    target = max(r["gap_lo"], 0.0)
    assert -CHECK_TOL <= r["gap_after"] <= target + CHECK_TOL, (std, r["gap_after"], target)
    return r


def city_rows(geoid, g, cities, lf_pilot_x, qdrop):
    city = City(g, exclude=True, qdrop=qdrop)
    assert np.allclose(city.H, g.H.to_numpy())
    out, allocs, chk = [], [], dict(max_lf_diff=0.0)
    if city.valid:   # S1 reference vs the pilot's own LowFirst-A1 allocation
        chk["max_lf_diff"] = abs(city.gain(lf_pilot_x, 4) - city.lf_q4)
    none = city.solve("none", second_stage=False)
    delivery = none["min22_share"]
    ex, qt = g.excluded.to_numpy(), g.qt.to_numpy()

    def excl_share(k):
        m = qt == k
        return float(city.w[m & ex].sum() / city.w[m].sum()) if m.any() else np.nan

    rule_gap ={r: (city.gap_after(x) if x is not None else np.nan)
                for r, x in city.rule_x.items()}
    for std in STANDARDS:
        r = smallest_nonnegative_gap(city, std, city.solve(std))
        solved = r["status"] in ("zero", "positive")
        total = r.get("min22_share", np.nan)
        fair = total - delivery if solved else np.nan
        fair = 0.0 if solved and fair <= ZERO_TOL else fair  # snap solver noise to 0
        s3 = std.startswith("S3_")
        row = dict(
            city_geoid=geoid, city_name=cities.loc[geoid, "city_name"],
            state=cities.loc[geoid, "state"], desert_city=bool(g.arid.iloc[0]),
            standard=std, status=r["status"],
            open_only=bool(solved and total <= ZERO_TOL),
            fairness_extra_zero=bool(solved and fair <= ZERO_TOL) if solved else pd.NA,
            min22_total=total, min22_delivery=delivery, min22_fairness=fair,
            land_limited_A0=bool(city.cap0 < TARGET_PP),
            land_limited_A1=bool(city.land_limited),
            shortfall_A1_pp=max(0.0, TARGET_PP - city.cap1),
            mean_gain_pp=city.Q, Q_m2=city.Q / 100 * city.a.sum(),
            min22_total_m2=total * city.Q / 100 * city.a.sum() if solved else np.nan,
            cap_A0_pp=city.cap0, cap_A1_pp=city.cap1,
            q1_gain_pp=r.get("q1", np.nan), q4_gain_pp=r.get("q4", np.nan),
            q4_required_pp=(city.lf_q4 if std == "S1" and city.valid else
                            float(std[3:]) * city.Q if std.startswith("S2_") and city.valid
                            else np.nan),
            lowfirst_A1_q4_gain_pp=city.lf_q4,
            gap_before_pp=city.gap0,
            gap_limit_pp=float(std[3:]) * city.gap0 if s3 and city.gap0 > 0 else np.nan,
            gap_after_pp=r.get("gap_after", np.nan),
            gap_after_lo_pp=r.get("gap_lo", np.nan), gap_after_hi_pp=r.get("gap_hi", np.nan),
            q1_gain_max_at_min22_pp=r.get("q1max", np.nan),
            flag_q1_low=r.get("flag_q1_low", pd.NA) if s3 else pd.NA,
            # Overshoot only where Q1 started greener than Q4 (round-2 fix):
            overshoot=(bool(city.gap0 > 0 and r["gap_after"] < -CHECK_TOL)
                       if "gap_after" in r else pd.NA),
            overshoot_at_min22_unavoidable=(bool(city.gap0 > 0 and r["gap_hi"] < -CHECK_TOL)
                                            if "gap_hi" in r else pd.NA),
            # Where Q4 already had more canopy, whether its lead grows further:
            q4_lead_widened=(bool(city.gap0 <= 0 and r["gap_after"] < city.gap0 - CHECK_TOL)
                             if "gap_after" in r else pd.NA),
            q4_lead_widened_unavoidable=(
                bool(city.gap0 <= 0 and r["gap_hi"] < city.gap0 - CHECK_TOL)
                if "gap_hi" in r else pd.NA),
            abs_gap_before_pp=abs(city.gap0) if city.valid else np.nan,
            abs_gap_after_pp=abs(r["gap_after"]) if "gap_after" in r else np.nan,
            abs_gap_after_min_pp=r.get("abs_gap_min", np.nan),
            abs_gap_above_baseline=(bool(abs(r["gap_after"]) > abs(city.gap0) + CHECK_TOL)
                                    if "gap_after" in r else pd.NA),
            abs_gap_above_baseline_unavoidable=(
                bool(r["abs_gap_min"] > abs(city.gap0) + CHECK_TOL)
                if "abs_gap_min" in r else pd.NA),
            rules_meeting_A0=city.rules_meeting(std),
            **{f"gap_after_A0_{k.replace('-', '_')}_pp": v for k, v in rule_gap.items()},
            n_tracts=city.n, n_tracts_svi=int(np.isfinite(city.s).sum()),
            n_tracts_excluded=int(g.excluded.sum()),
            area_share_excluded_q1=excl_share(1), area_share_excluded_q4=excl_share(4),
            n_tracts_plantable_no_svi=int((~g.excluded & g.s.isna()).sum()),
            min22_check=city.aggregate_min22(std),
        )
        row["note"] = ("" if solved else
                       "no tracts with valid SVI in Q1 or Q4" if not city.valid else
                       "baseline Q1-Q4 gap <= 0" if r["status"] == "not_applicable" else
                       "no allocation within A1 headroom meets the target and the standard")
        out.append(row)
        if solved:
            chk.setdefault("lp_checks", []).extend(r["chk"])
            # Open-first pass (D4d): move class-22 planting onto open room left in
            # the same tract. The tract total is unchanged, so every standard and
            # gain is unchanged; class-22 use can only fall (by <= the 1e-9 slack
            # of the second-stage share cap).
            yO, y22 = r["yO"].copy(), r["y22"].copy()
            move = np.clip(np.minimum(y22, np.minimum(city.uO, city.H) - yO), 0, None)
            yO, y22 = yO + move, y22 - move
            chk["max_open_first_move"] = max(chk.get("max_open_first_move", 0.0),
                                             float(city.w @ move / city.Q))
            chk.setdefault("share_after_move", []).append(
                (std, float(city.w @ y22 / city.Q), total))
            allocs.append(pd.DataFrame(dict(city=geoid, GEOID=g.index.get_level_values(1),
                                            standard=std, add_open_pp=yO, add_22_pp=y22)))
    return out, allocs, chk, city


def build(d, cities, a1):
    rows, allocs, keep_rows = [], [], []
    tot = dict(max_lf_diff=0.0, max_sum_err=0.0, max_std_viol=0.0, max_cap22_viol=0.0,
               over_H=0, over_open=0, over_22=0, negative=0, lps=0)
    for geoid, g in d.groupby(level=0, sort=True):
        lf = a1.loc[geoid, "delta_tcc"].to_numpy(float)
        r, al, chk, city = city_rows(geoid, g, cities, lf, qdrop=True)
        rows += r
        allocs += al
        tot["max_lf_diff"] = max(tot["max_lf_diff"], chk["max_lf_diff"])
        tot["max_open_first_move"] = max(tot.get("max_open_first_move", 0.0),
                                         chk.get("max_open_first_move", 0.0))
        for _, s_after, s_lp in chk.get("share_after_move", []):
            tot["max_share_gap_after_move"] = max(tot.get("max_share_gap_after_move", 0.0),
                                                  abs(s_after - s_lp))
        for c in chk.get("lp_checks", []):
            tot["lps"] += 1
            for k in ("over_H", "over_open", "over_22", "negative"):
                tot[k] += c[k]
            for k, v in (("max_sum_err", "sum_err"), ("max_std_viol", "std_viol"),
                         ("max_cap22_viol", "cap22_viol")):
                tot[k] = max(tot[k], c[v])
        # Sensitivity: excluded tracts kept in quartile means with zero gain.
        k, _, _, _ = city_rows(geoid, g, cities, lf, qdrop=False)
        keep_rows += [{"city_geoid": x["city_geoid"], "standard": x["standard"],
                       "status_qkeep": x["status"], "min22_total_qkeep": x["min22_total"],
                       "min22_fairness_qkeep": x["min22_fairness"]} for x in k]
    out = pd.DataFrame(rows).merge(pd.DataFrame(keep_rows), on=["city_geoid", "standard"],
                                   validate="one_to_one")
    out["quartile_basis"] = QBASIS
    out["open_classes"] = out.city_geoid.map(d.open_classes.groupby(level=0).first())
    out["city_group"] = np.select(
        [out.land_limited_A1, out.land_limited_A0],
        ["short_even_A1", "short_open_only"], "open_enough")
    out["allocation_forced"] = out.land_limited_A1   # Q = A1 capacity: one allocation
    out["e3_class"] = out.apply(e3_class, axis=1)
    return out, pd.concat(allocs, ignore_index=True), tot


def e3_class(r):
    """Three-way classification of the first-draft plan (design E3), with the
    two kinds of infeasibility kept apart and class b split by cause (E2a):
      c_land_limited     cannot reach +5 pp even with full class-22 access (A1);
                         checked first, whatever the standard's LP status
      a_open_siting      met on open land alone (total share 0)
      b1_delivery_only   needs NLCD 22 only to reach +5 pp; the standard adds nothing
      b2_fairness        needs NLCD 22 beyond delivery to meet the standard
      infeasible_fairness  reaches +5 pp at A1, but no allocation meets the standard
      not_applicable     standard undefined (S3 with baseline gap <= 0, or no SVI)
    """
    if r.land_limited_A1:
        return "c_land_limited"
    if r.status == "positive":
        return "b1_delivery_only" if r.min22_fairness <= ZERO_TOL else "b2_fairness"
    return {"zero": "a_open_siting", "infeasible": "infeasible_fairness",
            "not_applicable": "not_applicable"}[r.status]


# ---------------------------------------------------------------- checks
def check_outputs(out, alloc, tot, d, a0, a1):
    check(len(out) == 73 * len(STANDARDS) and out.status.notna().all()
          and out.status.isin(["zero", "positive", "infeasible", "not_applicable"]).all(),
          f"{len(out)} rows = 73 cities x {len(STANDARDS)} standards, every row has a solver status")
    none = out[out.standard == "none"].set_index("city_geoid")
    n_short = {"A0": int(none.land_limited_A0.sum()), "A1": int(none.land_limited_A1.sum())}
    if EXPECT_SHORT is not None:
        check(n_short == EXPECT_SHORT,
              f"cities short of +5 pp: {n_short} (expected {EXPECT_SHORT} from E2_EXPECT_SHORT)")
    else:
        print(f"INFO cities short of +5 pp: {n_short} (no E2_EXPECT_SHORT given)")
    for lvl, t in (("A0", a0), ("A1", a1)):
        ach = (t.total_area_m2 * t.delta_tcc).groupby(level=0).sum() / \
            t.total_area_m2.groupby(level=0).sum()
        short = ach < TARGET_PP - 1e-6
        check((short.reindex(none.index) == none[f"land_limited_{lvl}"]).all(),
              f"pilot {lvl} LowFirst GAM-A achieved < 5 pp in {int(short.sum())} cities, "
              "the same cities the LP finds short")
    check(((none.min22_delivery > ZERO_TOL) == none.land_limited_A0).all(),
          "delivery share > 0 exactly in the cities short on open land")
    greedy = (none.mean_gain_pp - none.cap_A0_pp).clip(lower=0) / none.mean_gain_pp
    check(np.abs(greedy - none.min22_delivery).max() < 1e-6,
          "delivery share = max(0, Q - cap_A0) / Q (closed form)")
    s = out[out.status.isin(["zero", "positive"])]
    err = np.abs(s.min22_delivery + s.min22_fairness - s.min22_total).max()
    check(err < 1e-12, f"delivery + fairness = total on all {len(s)} solved rows (max err {err:.1e})")
    check((s.min22_total >= s.min22_delivery - 1e-9).all(),
          "total share >= delivery share on every solved row")
    cl = out.groupby("standard").e3_class.value_counts().unstack(fill_value=0)
    check(out.e3_class.notna().all()
          and (cl.get("c_land_limited", 0) == n_short["A1"]).all()
          and ((out.e3_class == "infeasible_fairness")
               == (out.status.eq("infeasible") & ~out.land_limited_A1)).all(),
          f"e3_class on every row; {n_short['A1']} land-limited cities in class c under every standard; "
          "infeasible_fairness = LP infeasible in cities that reach +5 pp at A1")
    uns = out[~out.status.isin(["zero", "positive"])]
    check(uns[["min22_total", "min22_fairness"]].isna().all().all(),
          "unsolved rows carry NA total and fairness shares")
    diff = np.abs(s.min22_check - s.min22_total)
    check(bool(diff.max() < 1e-6) and out.loc[out.status == "infeasible", "min22_check"].isna().all(),
          f"independent group-aggregate optimum agrees (max diff {diff.max():.1e}); "
          "infeasible rows infeasible there too")
    check(tot["max_lf_diff"] < 1e-6,
          f"S1 reference = Q4 gain of the pilot's own A1 LowFirst allocation (max diff {tot['max_lf_diff']:.1e})")
    check(tot["over_H"] + tot["over_open"] + tot["over_22"] + tot["negative"] == 0
          and tot["max_sum_err"] < 1e-6 and tot["max_std_viol"] < 1e-6
          and tot["max_cap22_viol"] < 1e-6,
          f"LP solution checks over {tot['lps']} LPs: " + json.dumps(
              {k: (round(v, 12) if isinstance(v, float) else v) for k, v in tot.items()}))
    # Tract allocation: area <= plantable area by class, and open-first.
    x = alloc.set_index(["city", "GEOID"]).join(d[["oO", "o22", "H", "a", "excluded"]
                                                  + [f"r{k}" for k in OPEN_CLASSES]
                                                  + [f"allow{k}" for k in OPEN_CLASSES]])
    share = np.divide(1.0, x.oO, out=np.zeros(len(x)), where=x.oO > 0)
    over_cls = 0
    for k in OPEN_CLASSES:
        rk = x[f"r{k}"] * x[f"allow{k}"]   # classes not allowed in the city carry no planting
        over_cls += int((x.add_open_pp * rk * share > rk + CHECK_TOL).sum())
    check(int((x.add_open_pp > x.oO + CHECK_TOL).sum()) == 0
          and int((x.add_22_pp > x.o22 + CHECK_TOL).sum()) == 0
          and int((x.add_open_pp + x.add_22_pp > x.H + CHECK_TOL).sum()) == 0
          and over_cls == 0
          and int(((x.add_open_pp + x.add_22_pp > CHECK_TOL) & x.excluded).sum()) == 0,
          "tract allocations: open <= open room, 22 <= class-22 room, total <= headroom, "
          "each open class (proportional split) <= its room, nothing in excluded tracts")
    movable = np.minimum(x.add_22_pp, np.minimum(x.oO, x.H) - x.add_open_pp).clip(lower=0)
    check(int((movable > 1e-9).sum()) == 0
          and tot.get("max_share_gap_after_move", 0.0) < 1e-8,
          "open-first: no tract plants class 22 while open room is left (after the pass); "
          f"class-22 share moved {tot.get('max_open_first_move', 0.0):.1e}, allocation share vs "
          f"LP share max diff {tot.get('max_share_gap_after_move', 0.0):.1e}")
    check(not (out.overshoot.fillna(False).astype(bool) & ~(out.gap_before_pp > 0)).any()
          and not (out.q4_lead_widened.fillna(False).astype(bool) & (out.gap_before_pp > 0)).any(),
          "overshoot only where baseline gap > 0; q4_lead_widened only where baseline gap <= 0")
    m2 = (x.a * (x.add_open_pp + x.add_22_pp) / 100).groupby(
        [x.index.get_level_values(0), x.standard]).sum()
    q = out.set_index(["city_geoid", "standard"]).Q_m2
    q.index.names = ["city", "standard"]
    check(np.abs(m2 - q.reindex(m2.index)).max() < 1e-3 * q.max(),
          "each allocation adds exactly Q m2 of canopy in its city")


GROUPS = ["open_enough", "short_open_only", "reach_A1", "short_even_A1", "all"]


def ordinal_quantiles(v):
    """Quartiles of the fairness share over applicable rows, infeasible = +inf.
    A quantile is reported as inf when it falls among infeasible rows."""
    v = np.sort(v.to_numpy(float))
    if len(v) == 0:
        return [np.nan] * 3
    return [v[int(np.ceil(p * len(v))) - 1] for p in (0.25, 0.5, 0.75)]


def summarise(out):
    """Counts per standard and city group (round-2 review): a / b1 / b2 /
    infeasible / n.a., fairness-share quartiles with infeasible = +inf, and the
    flags. In short_even_A1 cities the allocation is forced (Q = A1 capacity),
    so 'met' or 'infeasible' only says whether that single allocation meets
    the standard."""
    def n(v):
        return int(v.fillna(False).astype(bool).sum())

    rows = []
    for std in STANDARDS:
        for grp in GROUPS:
            s = out[out.standard == std]
            if grp == "reach_A1":      # the 61 cities that reach +5 pp at A1
                s = s[s.city_group != "short_even_A1"]
            elif grp != "all":
                s = s[s.city_group == grp]
            app = s[s.status != "not_applicable"]
            fair = app.min22_fairness.where(app.status != "infeasible", np.inf)
            # In "all", infeasible rows of short_even_A1 cities are land-caused,
            # not an infinite fairness share: quartiles are left blank there and
            # given over the 61 cities in "reach_A1" (round-3 stats review).
            q25, q50, q75 = ordinal_quantiles(fair) if grp != "all" else [np.nan] * 3
            rows.append(dict(
                standard=std, city_group=grp, cities=len(s),
                met_open_only=int(s.open_only.sum()),
                met_no_extra_22=int(s.fairness_extra_zero.fillna(False).astype(bool).sum()),
                needs_extra_22=int((s.status.isin(["zero", "positive"])
                                    & (s.min22_fairness > ZERO_TOL)).sum()),
                infeasible=int((s.status == "infeasible").sum()),
                not_applicable=int((s.status == "not_applicable").sum()),
                fairness_q25=q25, fairness_median=q50, fairness_q75=q75,
                fairness_median_if_positive=s.min22_fairness[s.min22_fairness > ZERO_TOL].median(),
                delivery_median=s.min22_delivery.median(),
                flag_q1_low=int(s.flag_q1_low.fillna(False).astype(bool).sum()),
                # Land-driven counts (every allocation at the minimum share):
                overshoot_unavoidable=n(s.overshoot_at_min22_unavoidable),
                q4_lead_widened_unavoidable=n(s.q4_lead_widened_unavoidable),
                abs_gap_widened_unavoidable=n(s.abs_gap_above_baseline_unavoidable),
                # The one reported allocation (smallest non-negative gap tie-break):
                overshoot_reported=n(s.overshoot),
                q4_lead_widened_reported=n(s.q4_lead_widened),
                abs_gap_widened_reported=n(s.abs_gap_above_baseline)))
    tab = pd.DataFrame(rows)
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(tab.round(4).to_string(index=False))
    cls = pd.crosstab(out.standard, out.e3_class).reindex(STANDARDS)
    print(cls.to_string())
    c = out[out.e3_class == "c_land_limited"]
    print("c_land_limited rows by LP status (Q capped at A1 capacity):",
          c.status.value_counts().to_dict())
    return tab, cls.reset_index()


def main():
    gdp = pd.read_csv(GDP, dtype={"city": str}, usecols=["city", "gdp_usd"]).set_index("city")
    invariants(gdp)
    d, cities, a0, a1 = load()
    out, alloc, tot = build(d, cities, a1)
    check_outputs(out, alloc, tot, d, a0, a1)
    tab, cls = summarise(out)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False, na_rep="NA")
    alloc.to_csv(OUT_ALLOC, index=False)
    tab.to_csv(OUT_SUMMARY, index=False, na_rep="NA")
    cls.to_csv(OUT_CLASS, index=False)
    print("wrote", OUT, len(out), OUT_ALLOC, len(alloc), OUT_SUMMARY, len(tab), OUT_CLASS)
    if FAIL:
        print(f"{len(FAIL)} check(s) failed")
        sys.exit(1)
    print("all checks passed")


if __name__ == "__main__":
    main()
