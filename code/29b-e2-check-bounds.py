"""Independent check of E2's second-stage bounds and the 'Q1 gets almost
nothing' flag (flag_q1_low), written without the 29a LP class.

For every solved city x standard row of data/derived/e2_lp_city.csv (area
weights), data/derived/e2_lp_city_adultw.csv (adult weights, fixed S2
reference) and, if present, e2_lp_city_adultw_s2moving.csv (adult weights,
moving S2 reference), rebuild the
problem from the pilot tract table and re-solve with a different formulation:
variables x_i (canopy added in tract i, 0 <= x_i <= A1 headroom) and z_i
(class-22 use, z_i >= x_i - open bound, z_i >= 0), target sum w x = Q.
  stage 1: minimise sum w z / Q                 -> must equal min22_total
  stage 2, with sum w z <= (min22_total + 1e-9) Q:
    maximise Q1 gain                            -> q1_gain_max_at_min22_pp
    minimise / maximise signed gap after        -> gap_after_lo_pp / gap_after_hi_pp
Then recompute flag_q1_low (S3 rows: max Q1 gain / Q <= 0.25) and
abs_gap_after_min_pp, and report every difference.

Quartiles (E2_QUARTILES, as 29b): area (default) or adult = tracts with SVI
ordered by (SVI, GEOID), quartile from where the midpoint of each tract's
cumulative weight share falls among 0.25 / 0.5 / 0.75 (written here with
searchsorted, separately from 29b); count = within-city qcut. Excluded tracts
stay in membership but leave the means. S1 reference:
LowFirst at A1 recomputed here (rank by baseline canopy, ties by GEOID, fill
A1 headroom until Q). S2 (area and adult fixed): Q4 gain >= k Q; S2 (adult
moving): Q4 gain >= k x adult-weighted city mean. S3: gap after <= g x baseline gap.

Run from the project root (same environment variables as 29b):
    conda run -n invest python -I code/29b-e2-check-bounds.py
Writes data/derived/e2_bounds_check.csv; exits non-zero on any mismatch.
"""
from pathlib import Path
import os
import sys

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import linprog

PILOT = Path(os.getenv("E2_PILOT_DIR", "docs/tasks/coordination/TPpop/pilot5_final"))
QBASIS = os.getenv("E2_QUARTILES", "area")
QSUF = "" if QBASIS == "area" else f"_q{QBASIS}"
FILES = {"area": Path(f"data/derived/e2_lp_city{QSUF}.csv"),
         "adult": Path(f"data/derived/e2_lp_city_adultw{QSUF}.csv"),
         "adult_s2moving": Path(f"data/derived/e2_lp_city_adultw_s2moving{QSUF}.csv")}
OUT = Path(f"data/derived/e2_bounds_check{QSUF}.csv")
TOL_SHARE, TOL_PP = 1e-7, 1e-6
COLS = ["city", "GEOID", "current_tcc", "total_area_m2", "room_open_pp", "room_22_pp",
        "cap_value_used", "excluded_from_planting", "svi_rpl_themes", "adult_pop"]


def tract_table():
    t = pd.read_csv(PILOT / "A1_LowFirst_a.csv.gz", usecols=COLS,
                    dtype={"city": str, "GEOID": str}).sort_values(["city", "GEOID"])
    t["excl"] = t.excluded_from_planting.astype(bool)
    H = np.clip(np.minimum(t.cap_value_used - t.current_tcc, 15), 0, None)
    t["H"] = np.where(t.excl, 0.0, H)
    t["uO"] = np.minimum(t.room_open_pp, t.H)
    t["h1"] = np.minimum(t.room_open_pp + t.room_22_pp, t.H)
    if QBASIS == "count":
        t["qt"] = t.groupby("city").svi_rpl_themes.transform(
            lambda s: pd.qcut(s, 4, labels=False) + 1 if s.notna().any() else s)
    else:
        t["m"] = t.total_area_m2 if QBASIS == "area" else t.adult_pop.fillna(0)
        t["qt"] = np.nan
        for _, g in t[t.svi_rpl_themes.notna()].groupby("city"):
            o = np.lexsort((g.GEOID.to_numpy(), g.svi_rpl_themes.to_numpy()))
            m = g.m.to_numpy(float)[o]
            mid = (np.cumsum(m) - m / 2) / m.sum()
            t.loc[g.index[o], "qt"] = np.searchsorted([0.25, 0.5, 0.75], mid, side="right") + 1
    return t


class Problem:
    def __init__(self, g, weight):
        self.n = len(g)
        self.w = g.total_area_m2.to_numpy(float) / g.total_area_m2.sum()
        self.c = g.current_tcc.to_numpy(float)
        self.uO, self.h1 = g.uO.to_numpy(float), g.h1.to_numpy(float)
        self.Q = min(5.0, self.w @ self.h1)
        keep = ~g.excl.to_numpy()
        m = g.total_area_m2 if weight == "area" else g.adult_pop.fillna(0)
        m = m.to_numpy(float)
        self.v = m / m.sum()
        q = g.qt.to_numpy()
        self.r1 = np.where((q == 1) & keep, self.v, 0.0)
        self.r4 = np.where((q == 4) & keep, self.v, 0.0)
        self.r1, self.r4 = self.r1 / self.r1.sum(), self.r4 / self.r4.sum()
        self.gap0 = self.r1 @ self.c - self.r4 @ self.c
        order = np.lexsort((np.arange(self.n), self.c))   # canopy ascending, ties by GEOID
        x, left = np.zeros(self.n), self.Q
        for i in order:
            take = min(self.h1[i], left / self.w[i]) if self.w[i] > 0 else 0.0
            x[i], left = take, left - self.w[i] * take
            if left <= 1e-15:
                break
        self.lf_q4 = self.r4 @ x
        self.weight = weight

    def standard(self, std):
        """(row, rhs) for row @ x >= rhs, or None."""
        if std == "none":
            return None
        if std == "S1":
            return self.r4, self.lf_q4 - 1e-7
        if std.startswith("S2_"):
            k = float(std[3:])
            return ((self.r4 - k * self.v, 0.0) if self.weight == "adult_s2moving"
                    else (self.r4, k * self.Q))
        g = float(std[3:])
        return self.r4 - self.r1, (1 - g) * self.gap0

    def solve(self, obj_x, obj_z, con, zcap=None):
        n = self.n
        rows = [sparse.hstack([sparse.identity(n), -sparse.identity(n)])]
        rhs = [self.uO]
        if con is not None:
            rows.append(sparse.csr_matrix(np.r_[-con[0], np.zeros(n)][None, :]))
            rhs.append([-con[1]])
        if zcap is not None:
            rows.append(sparse.csr_matrix(np.r_[np.zeros(n), self.w][None, :]))
            rhs.append([zcap])
        res = linprog(np.r_[obj_x, obj_z], A_ub=sparse.vstack(rows).tocsr(),
                      b_ub=np.concatenate([np.asarray(r, float) for r in rhs]),
                      A_eq=np.r_[self.w, np.zeros(n)][None, :], b_eq=[self.Q],
                      bounds=np.c_[np.zeros(2 * n), np.r_[self.h1, np.full(n, np.inf)]],
                      method="highs")
        return res


def main():
    t = tract_table()
    rows = []
    for weight, path in FILES.items():
        if not path.exists():
            print(f"skip {weight}: {path} not found")
            continue
        e = pd.read_csv(path, dtype={"city_geoid": str})
        e = e[e.status.isin(["zero", "positive"]) & (e.standard != "none")]
        for city, rs in e.groupby("city_geoid"):
            p = Problem(t[t.city == city], weight)
            zero = np.zeros(p.n)
            for _, r in rs.iterrows():
                con = p.standard(r.standard)
                s1 = p.solve(zero, p.w / p.Q, con)
                assert s1.success, (weight, city, r.standard, s1.message)
                share = max(0.0, s1.fun)
                cap = (r.min22_total + 1e-9) * p.Q
                q1 = p.solve(-p.r1, zero, con, cap)
                lo = p.solve(p.r1 - p.r4, zero, con, cap)
                hi = p.solve(p.r4 - p.r1, zero, con, cap)
                assert q1.success and lo.success and hi.success, (weight, city, r.standard)
                q1max = -q1.fun
                gap_lo, gap_hi = p.gap0 + lo.fun, p.gap0 - hi.fun
                absmin = 0.0 if gap_lo <= 0 <= gap_hi else min(abs(gap_lo), abs(gap_hi))
                flag = bool(q1max / p.Q <= 0.25) if r.standard.startswith("S3_") else None
                rows.append(dict(
                    weighting=weight, city_geoid=city, standard=r.standard,
                    d_share=share - r.min22_total,
                    d_q1max=q1max - r.q1_gain_max_at_min22_pp,
                    d_gap_lo=gap_lo - r.gap_after_lo_pp, d_gap_hi=gap_hi - r.gap_after_hi_pp,
                    d_abs_gap_min=absmin - r.abs_gap_after_min_pp,
                    d_gap_before=p.gap0 - r.gap_before_pp,
                    q1_gain_max_pp=q1max, q1_gain_max_ratio=q1max / p.Q,
                    flag_q1_low_check=flag,
                    flag_q1_low_file=(None if not r.standard.startswith("S3_")
                                      else str(r.flag_q1_low) == "True"),
                    gap_after_reported_pp=r.gap_after_pp, gap_after_lo_pp=gap_lo,
                    gap_after_hi_pp=gap_hi))
    out = pd.DataFrame(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False, na_rep="NA")
    fail = []
    for weight, s in out.groupby("weighting"):
        s3 = s[s.standard.str.startswith("S3_")]
        inside = ((s.gap_after_reported_pp >= s.gap_after_lo_pp - TOL_PP)
                  & (s.gap_after_reported_pp <= s.gap_after_hi_pp + TOL_PP))
        res = {
            "rows": len(s),
            "max |d_share|": s.d_share.abs().max(),
            "max |d_q1max| pp": s.d_q1max.abs().max(),
            "max |d_gap_lo| pp": s.d_gap_lo.abs().max(),
            "max |d_gap_hi| pp": s.d_gap_hi.abs().max(),
            "max |d_abs_gap_min| pp": s.d_abs_gap_min.abs().max(),
            "max |d_gap_before| pp": s.d_gap_before.abs().max(),
            "reported gap outside [lo, hi]": int((~inside).sum()),
            "S3 rows": len(s3),
            "flag_q1_low mismatches": int((s3.flag_q1_low_check != s3.flag_q1_low_file).sum()),
            "flag_q1_low true": int(s3.flag_q1_low_check.sum()),
            "flag rows within 0.01 of the 0.25 cut": int(((s3.q1_gain_max_ratio - 0.25).abs()
                                                          < 0.01).sum()),
        }
        print(weight, res)
        if (res["max |d_share|"] > TOL_SHARE or res["max |d_q1max| pp"] > TOL_PP
                or res["max |d_gap_lo| pp"] > TOL_PP or res["max |d_gap_hi| pp"] > TOL_PP
                or res["max |d_abs_gap_min| pp"] > TOL_PP
                or res["max |d_gap_before| pp"] > TOL_PP
                or res["reported gap outside [lo, hi]"] or res["flag_q1_low mismatches"]):
            fail.append(weight)
        fl = s3[s3.flag_q1_low_check.astype(bool)]
        print(fl[["city_geoid", "standard", "q1_gain_max_pp", "q1_gain_max_ratio"]]
              .round(4).to_string(index=False))
    print("wrote", OUT, len(out))
    if fail:
        print("FAIL", fail)
        sys.exit(1)
    print("all bound checks passed")


if __name__ == "__main__":
    main()
