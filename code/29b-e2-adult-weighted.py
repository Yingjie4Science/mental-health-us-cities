"""E2 adult-weighted sensitivity (design scenario_design.md section 3.6:
"An adult-weighted version of each [standard] is a sensitivity").

Identical to code/29b-e2-lp-blockpop.py except that every quartile mean and
the S2 city reference are weighted by in-city adults (pilot column
adult_pop: 2020 block share of ACS adults, capped at in-city population;
decision N1a/N1b) instead of by tract area:
- Q1 / Q4 gain and baseline canopy = adult-weighted means over the quartile's
  non-excluded tracts (excluded tracts have < 50 residents or are 98xx < 500);
- S1 reference = adult-weighted Q4 gain of LowFirst at A1;
- S2_k, two references (environment variable E2_S2_REF):
  fixed (default): adult-weighted Q4 gain >= k x Q, Q = the city target (area
    mean gain). The bar does not depend on the allocation.
  moving: adult-weighted Q4 gain >= k x adult-weighted city mean gain of the
    allocation being solved. The solver can lower this bar by putting canopy
    outside Q4 into tracts with few adults (review round 3 found the S2 adult
    city mean at a median 0.79 x Q), so its S2 changes are reference-driven.
    Kept only as a labelled variant; outputs carry the suffix _s2moving.
- S3_g: adult-weighted signed Q1-Q4 gap after <= g x adult-weighted baseline gap.
Unchanged: quartile membership (29b's E2_QUARTILES: area-weighted by default), the target (area:
sum A x = Q), the class-22 share (area), land, headroom, exclusions, the
delivery share and the tie-break. flag_q1_low stays max Q1 gain / Q (the area
mean; the adult-weighted city mean depends on the allocation).

The group-aggregate check of 29a is not exact with adult weights, so
min22_check here is an independent re-solve with a different formulation
(x per tract, class-22 use z >= x - open bound).

Run from the project root with the same environment variables as 29b:
    conda run -n invest python -I code/29b-e2-adult-weighted.py
    E2_S2_REF=moving conda run -n invest python -I code/29b-e2-adult-weighted.py
Writes data/derived/e2_lp_city_adultw{,_s2moving}.csv, e2_lp_summary_adultw*.csv,
e2_lp_e3_class_counts_adultw*.csv, e2_lp_tract_alloc_adultw*.csv.gz and
e2_lp_adultw*_vs_area.csv (class counts and medians, both weightings).
"""
from pathlib import Path
import importlib.util
import os
import sys

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import linprog

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("e2b", HERE / "29b-e2-lp-blockpop.py")
b = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(b)
e2v2 = b.e2v2

S2_REF = os.getenv("E2_S2_REF", "fixed")
if S2_REF not in ("fixed", "moving"):
    sys.exit(f"E2_S2_REF must be 'fixed' or 'moving', not {S2_REF!r}")
SUF = "adultw" if S2_REF == "fixed" else "adultw_s2moving"
SUF = SUF + b.QSUF            # quartile basis suffix from 29b (empty for area quartiles)
AREA_CITY = Path(f"data/derived/e2_lp_city{b.QSUF}.csv")
OUT_CMP = Path(f"data/derived/e2_lp_{SUF}_vs_area.csv")


class AdultCity(e2v2.City):
    def __init__(self, g, exclude=True, qdrop=False):
        v = g.adult.fillna(0).clip(lower=0).to_numpy(float)
        self.v = v / v.sum()   # set first: the parent's __init__ calls gain();
        super().__init__(g, exclude=exclude, qdrop=qdrop)   # its area values are replaced below
        self.W1, self.W4 = self.v[self.m1].sum(), self.v[self.m4].sum()
        self.valid = self.W1 > 0 and self.W4 > 0
        if self.valid:
            self.gap0 = (self.v[self.m1] @ self.c[self.m1] / self.W1
                         - self.v[self.m4] @ self.c[self.m4] / self.W4)
            self.q1row = np.where(self.m1, self.v / self.W1, 0.0)
            self.q4row = np.where(self.m4, self.v / self.W4, 0.0)
        else:
            self.gap0 = np.nan
        lf = e2v2.allocate("LowFirst", self.w, self.c, self.s, self.h1, self.Q)
        self.lf_x = lf
        self.lf_q4 = self.gain(lf, 4) if self.valid else np.nan

    def gain(self, x, k):
        m, W = (self.m1, self.W1) if k == 1 else (self.m4, self.W4)
        return self.v[m] @ x[m] / W

    def city_mean(self, x):
        return self.v @ x           # v sums to 1

    def constraint(self, std):
        if std.startswith("S2_") and self.valid and S2_REF == "moving":
            k = float(std[3:])
            return self.q4row - k * self.v, 0.0
        return super().constraint(std)

    def aggregate_min22(self, std):
        """Independent re-solve: variables x (tract total, 0..A1 headroom) and
        z (class-22 use, z >= x - open bound, z >= 0); minimise sum w z / Q."""
        con = self.constraint(std)
        if isinstance(con, str):
            return np.nan
        n = self.n
        cost = np.r_[np.zeros(n), self.w / self.Q]
        rows = [sparse.hstack([sparse.identity(n), -sparse.identity(n)])]   # x - z <= uO
        rhs = [self.uO]
        if con is not None:
            rows.append(sparse.csr_matrix(np.r_[-con[0], np.zeros(n)][None, :]))
            rhs.append([-con[1]])
        res = linprog(cost, A_ub=sparse.vstack(rows).tocsr(), b_ub=np.concatenate(rhs),
                      A_eq=np.r_[self.w, np.zeros(n)][None, :], b_eq=[self.Q],
                      bounds=np.c_[np.zeros(2 * n), np.r_[self.h1, np.full(n, np.inf)]],
                      method="highs")
        return np.nan if res.status == 2 else max(0.0, res.fun)


def load():
    d, cities, a0, a1 = b.load()
    d["adult"] = b.read("A1", cols=["city", "GEOID", "adult_pop"]).adult_pop
    exp = os.getenv("E2_EXPECT_ADULTS")   # 40340918 for pilot5_final
    b.check(d.adult.notna().all() and (d.adult >= 0).all()
            and (exp is None or abs(d.adult.sum() - float(exp)) < 1),
            f"adult weights: in-city adults sum {d.adult.sum():,.0f} "
            f"(expected {exp or 'not given'}), none missing")
    return d, cities, a0, a1


def fix_s2_reference(out, alloc, d):
    """Adds adult_city_mean_gain_pp (adult-weighted city mean gain of the reported
    allocation). With the fixed reference q4_required_pp stays k x Q (set by
    29b); with the moving reference it becomes k x adult_city_mean_gain_pp."""
    x = alloc.set_index(["city", "GEOID"]).join(d[["adult"]])
    x["gain"] = x.add_open_pp + x.add_22_pp
    mean = x.groupby([x.index.get_level_values(0), "standard"]).apply(
        lambda t: np.average(t.gain, weights=t.adult))
    out["adult_city_mean_gain_pp"] = [mean.get((c, s), np.nan)
                                      for c, s in zip(out.city_geoid, out.standard)]
    s2 = out.standard.str.startswith("S2_")
    if S2_REF == "moving":
        out.loc[s2, "q4_required_pp"] = (out.loc[s2, "standard"].str[3:].astype(float)
                                         * out.loc[s2, "adult_city_mean_gain_pp"])
    solved = out.status.isin(["zero", "positive"]) & s2
    short = (out.loc[solved, "q4_gain_pp"] < out.loc[solved, "q4_required_pp"] - 1e-6).sum()
    b.check(short == 0, f"S2 rows meet the {S2_REF} reference in the reported allocation "
                        f"({int(solved.sum())} rows, {int(short)} short)")
    return out


def compare(adult):
    area = pd.read_csv(AREA_CITY, dtype={"city_geoid": str})
    m = area.merge(adult, on=["city_geoid", "standard"], suffixes=("_area", "_adult"),
                   validate="one_to_one")
    b.check(np.allclose(m.min22_delivery_area, m.min22_delivery_adult),
            "delivery share identical under both weightings")
    rows = []
    for std in b.STANDARDS:
        s = m[m.standard == std]
        r = s[s.city_group_area != "short_even_A1"]
        row = dict(standard=std,
                   cities_class_changed=int((s.e3_class_area != s.e3_class_adult).sum()),
                   cities_status_changed=int((s.status_area != s.status_adult).sum()))
        for w in ("area", "adult"):
            for cl in ("a_open_siting", "b1_delivery_only", "b2_fairness", "c_land_limited",
                       "infeasible_fairness", "not_applicable"):
                row[f"{cl}_{w}"] = int((s[f"e3_class_{w}"] == cl).sum())
            app = r[r[f"status_{w}"] != "not_applicable"]
            fair = app[f"min22_fairness_{w}"].where(app[f"status_{w}"] != "infeasible", np.inf)
            row[f"fairness_median_reachA1_{w}"] = b.ordinal_quantiles(fair)[1]
            pos = r[f"min22_fairness_{w}"]
            row[f"fairness_median_if_positive_reachA1_{w}"] = pos[pos > b.ZERO_TOL].median()
            row[f"total_median_reachA1_{w}"] = r[f"min22_total_{w}"].median()
        rows.append(row)
    cmp = pd.DataFrame(rows)
    changed = m[m.e3_class_area != m.e3_class_adult]
    print("class changes (area -> adult):")
    print(pd.crosstab(changed.e3_class_area, changed.e3_class_adult).to_string())
    with pd.option_context("display.width", 250, "display.max_columns", 40):
        print(cmp.round(4).to_string(index=False))
    return cmp


def main():
    b.City = AdultCity
    print(f"S2 reference: {S2_REF}")
    b.OUT = Path(f"data/derived/e2_lp_city_{SUF}.csv")
    b.OUT_ALLOC = Path(f"data/derived/e2_lp_tract_alloc_{SUF}.csv.gz")
    b.OUT_SUMMARY = Path(f"data/derived/e2_lp_summary_{SUF}.csv")
    b.OUT_CLASS = Path(f"data/derived/e2_lp_e3_class_counts_{SUF}.csv")
    d, cities, a0, a1 = load()
    out, alloc, tot = b.build(d, cities, a1)
    out = fix_s2_reference(out, alloc, d)
    b.check_outputs(out, alloc, tot, d, a0, a1)
    tab, cls = b.summarise(out)
    out.to_csv(b.OUT, index=False, na_rep="NA")
    alloc.to_csv(b.OUT_ALLOC, index=False)
    tab.to_csv(b.OUT_SUMMARY, index=False, na_rep="NA")
    cls.to_csv(b.OUT_CLASS, index=False)
    cmp = compare(out)
    cmp.to_csv(OUT_CMP, index=False, na_rep="NA")
    print("wrote", b.OUT, b.OUT_ALLOC, b.OUT_SUMMARY, b.OUT_CLASS, OUT_CMP)
    if b.FAIL:
        print(f"{len(b.FAIL)} check(s) failed")
        sys.exit(1)
    print("all checks passed")


if __name__ == "__main__":
    main()
