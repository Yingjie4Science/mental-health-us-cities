"""E2 'least residential land' preview at +5 pp on the interim PopFix run.

For each study city and each pre-declared distributional standard, solve the
linear programme of docs/design/scenario_design.md section 3.6:
the smallest share of the city's added canopy that must go on NLCD class 22
(Developed, Low Intensity) to meet the target and the standard. Canopy and
land only; no health model and no costs.

min22_share is a lower bound on residential planting under the A1 land-access
assumption (class 22 is mostly private yards). It is not a tenure, ownership
or financing share and does not imply that a city can plant there.

Land rules (scenario design 3.1c, decided 2026-12-15):
- open-land room per tract = V1 net room split in proportion to gross class
  shares over {21,31,52,71,81,82,90,95}, keeping only 21, 31, 52, 71 (only 21
  and 31 in the 10 desert cities); this is a proportional proxy, not a pixel
  count;
- class-22 room = max(0, V2 net room - V1 net room), also a proxy;
- headroom H = max(0, min(C99_city - c, 15)), C99 = unweighted 99th
  percentile of tract baseline canopy in the city;
- tract exclusion proxy (re-run request 1-6): WorldPop population < 50, or
  tract code 9800-9899 with population < 500 -> H = 0.

V2 conventions (2026-12-27): excluded tracts leave quartile means in the
main result; _qkeep retains them with zero gain. SVI comes from the local
CDC-derived table, checked against a frozen pilot withDC regression fixture.
At minimum class-22 use (+ SHARE_TOL), prefer a nonnegative signed gap;
if impossible, choose the largest signed gap (least overshoot). Q1 maxima
and gap extrema describe the entire minimum-share feasible set, before
the allocation tie-break. S3 flag_q1_low uses max Q1 gain / city mean <= .25.

Run from project root:
    conda run -n invest python -I code/29a-e2-lp-preview.py
Writes data/derived/e2_lp_v2_city.csv and prints checks and summaries.
"""
from pathlib import Path
import hashlib
import json
import sys

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import linprog

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _study_cities import RUN, load_study_cities, shared_root  # noqa: E402

OUT = Path("data/derived/e2_lp_v2_city.csv")
ECO = Path("data/derived/study_cities_ecoregion.csv")
SVI = Path("data/derived/svi_2022_tract.csv")
PILOT_SVI = Path("docs/tasks/coordination/E2v2/pilot_withDC_study_ranks.csv")
PILOT_SVI_SHA256 = "51517b1bfc82a20821c7ebf9ac6f2a4564df21b6b81e8358a0f982f3b931b422"
SQMI_M2 = 2589988.110336
TARGET_PP = 5.0
GROSS = [21, 31, 52, 71, 81, 82, 90, 95]
OPEN = [21, 31, 52, 71]
OPEN_DESERT = [21, 31]
GAIN_CAP = 15.0
ZERO_TOL = 1e-8       # min22 share at or below this is reported as zero
SHARE_TOL = 1e-9      # class-22 share slack in the second-stage LPs
CHECK_TOL = 1e-6      # pp tolerance for feasibility checks of solutions
RULE_TOL = 1e-7       # pp slack when testing whether a named rule meets a standard
STANDARDS = (["none", "S1"] + [f"S2_{k:g}" for k in (1, 1.5, 2)]
             + [f"S3_{g:g}" for g in (1, 0.75, 0.5, 0.25, 0)])
RULES = ["uniform", "LowFirst", "floor", "SVI-first"]


# ---------------------------------------------------------------- loading
def read_run(version):
    folder = shared_root() / "City500" / RUN / version / "abs05pp" / "PD_Results"
    path, = folder.glob("*_abs05pp_a_*.csv")
    cols = (["city", "GEOID", "current_tcc", "theoretical_max_tcc_pct", "total_area_m2",
             "tract_pop_worldpop"] + [f"pct_nlcd{k}" for k in GROSS])
    x = pd.read_csv(path, usecols=cols, low_memory=False)
    x["city"] = x.city.astype(int).astype(str).str.zfill(7)
    x["GEOID"] = x.GEOID.astype(int).astype(str).str.zfill(11)
    return x.set_index(["city", "GEOID"]).sort_index(), path.name


def read_svi():
    svi = pd.read_csv(SVI, usecols=["FIPS", "RPL_THEMES", "E_TOTPOP", "AREA_SQMI"],
                      dtype={"FIPS": str})
    assert svi.FIPS.str.fullmatch(r"\d{11}").all() and svi.FIPS.is_unique
    assert svi.RPL_THEMES.dropna().between(0, 1).all()
    return svi.set_index("FIPS")


def quartile(s):
    return pd.qcut(s, 4, labels=False) + 1 if s.notna().any() else s


def load():
    cities = load_study_cities()
    eco = pd.read_csv(ECO, dtype={"city_geoid": str}).set_index("city_geoid")
    desert = set(eco.index[eco.main_L1 == "NORTH AMERICAN DESERTS"])
    assert len(desert) == 10 and desert <= set(cities.index)
    v1, f1 = read_run("V1")
    v2, f2 = read_run("V2")
    v1 = v1[v1.index.get_level_values(0).isin(cities.index)]
    v2 = v2[v2.index.get_level_values(0).isin(cities.index)]
    assert len(v1) == 14424 and v1.index.equals(v2.index) and v1.index.is_unique
    assert np.allclose(v1.current_tcc, v2.current_tcc)
    assert np.allclose(v1.total_area_m2, v2.total_area_m2)

    svi = read_svi()
    rpl = svi.RPL_THEMES
    # Historical ranks are a regression fixture only: no processed shared-drive
    # SVI reads in the analysis. Missing ranks must agree as well as valid ranks.
    ids = v1.index.get_level_values(1).unique().sort_values()
    if PILOT_SVI.exists():
        if hashlib.sha256(PILOT_SVI.read_bytes()).hexdigest() != PILOT_SVI_SHA256:
            raise AssertionError("Pilot withDC regression fixture hash changed")
        pilot = pd.read_csv(PILOT_SVI, dtype={"FIPS": str}).set_index("FIPS")
        assert pilot.index.is_unique and set(pilot.index) == set(ids)
        assert ids.isin(svi.index).all(), "Study tract missing from local SVI table"
        eq = np.array_equal(rpl.loc[ids].to_numpy(),
                            pilot.loc[ids, "RPL_THEMES"].to_numpy(), equal_nan=True)
        assert eq, "Local RPL_THEMES differs from pilot withDC study-tract values"
    else:
        print("Pilot regression fixture was not found; check skipped.")
    dc = svi.index.str.startswith("11")

    d = pd.DataFrame(index=v1.index)
    d["a"] = v1.total_area_m2
    d["c"] = v1.current_tcc
    d["pop"] = v1.tract_pop_worldpop
    d["r1"] = (v1.theoretical_max_tcc_pct - v1.current_tcc).clip(lower=0)
    d["r2"] = (v2.theoretical_max_tcc_pct - v2.current_tcc).clip(lower=0)
    gross = v1[[f"pct_nlcd{k}" for k in GROSS]].fillna(0)
    total = gross.sum(axis=1)
    city = d.index.get_level_values(0)
    tract = d.index.get_level_values(1)
    d["desert"] = city.isin(desert)
    keep_all = gross[[f"pct_nlcd{k}" for k in OPEN]].sum(axis=1)
    keep_desert = gross[[f"pct_nlcd{k}" for k in OPEN_DESERT]].sum(axis=1)
    keep = np.where(d.desert, keep_desert, keep_all)
    share = np.divide(keep, total, out=np.zeros(len(d)), where=total.to_numpy() > 0)
    d["oO"] = d.r1 * share
    d["o22"] = (d.r2 - d.r1).clip(lower=0)
    d["s"] = tract.map(rpl)
    d["qt"] = d.groupby(level=0).s.transform(quartile)   # unweighted, by tract count
    d["acs_pop"] = tract.map(svi.E_TOTPOP)                # whole tract (ACS 2018-2022)
    d["inside_frac"] = d.a / (tract.map(svi.AREA_SQMI) * SQMI_M2)
    tract_code = tract.str[5:9].astype(int)
    special = (tract_code >= 9800) & (tract_code <= 9899)
    d["excluded"] = (d["pop"].fillna(0) < 50) | (special & (d["pop"].fillna(0) < 500))
    meta = dict(file_v1=f1, file_v2=f2, svi=str(SVI), svi_regression_tracts=len(ids), svi_rank_mismatches=0,
                svi_dc_rows=int(dc.sum()), svi_dc_valid=int(rpl[dc].notna().sum()),
                svi_tracts_matched=int(d.s.notna().sum()),
                n_room_no_gross=int(((d.r1 > 0) & (total == 0)).sum()),
                n_pop_na=int(d["pop"].isna().sum()))
    return d, cities, desert, meta


# ---------------------------------------------------------------- siting rules
def fill_rank(order, a, h, q):
    """Rank-and-fill: give tracts in `order` their full headroom until q (pp*m2)."""
    w = (a * h)[order]
    x = np.zeros_like(h)
    x[order] = np.clip(q - (w.cumsum() - w), 0, w) / np.where(a[order] > 0, a[order], 1)
    return x


def level_fill(start, a, h, q):
    """Common level L with sum a*min(max(0, L-start), h) = q (bisection)."""
    if q >= a @ h - 1e-9 * max(1.0, q):
        return h.copy()
    lo, hi = start.min(), (start + h).max()
    for _ in range(200):
        mid = (lo + hi) / 2
        if a @ np.clip(mid - start, 0, h) < q:
            lo = mid
        else:
            hi = mid
    return np.clip(hi - start, 0, h)


def allocate(rule, a, c, s, h, q):
    if q > a @ h * (1 + 1e-12) + 1e-6:
        return None  # rule cannot deliver the target on this land
    if rule == "uniform":
        return level_fill(np.zeros_like(c), a, h, q)
    if rule == "floor":
        return level_fill(c, a, h, q)
    if rule == "LowFirst":
        return fill_rank(np.argsort(c, kind="stable"), a, h, q)
    if rule == "SVI-first":
        key = np.where(np.isnan(s), np.inf, -s)  # missing SVI ranks last
        return fill_rank(np.argsort(key, kind="stable"), a, h, q)
    raise ValueError(rule)


# ---------------------------------------------------------------- city problem
class City:
    def __init__(self, g, exclude=True, qdrop=False):
        """exclude: apply the exclusion proxy (H = 0).
        qdrop: drop excluded tracts from the quartile means (v2 main);
        quartile membership is unchanged."""
        self.n = len(g)
        self.a = g.a.to_numpy(float)
        self.w = self.a / self.a.sum()
        self.c = g.c.to_numpy(float)
        self.s = g.s.to_numpy(float)
        self.q = g.qt.to_numpy(float)
        excl = g.excluded.to_numpy()
        # Ceiling: the pilot's own value when the caller supplies it (column 'cap',
        # e.g. C99 over non-excluded tracts, decision L2a); else C99 over all tracts.
        c99 = float(g.cap.iloc[0]) if "cap" in g else np.quantile(self.c, 0.99)
        H = np.clip(np.minimum(c99 - self.c, GAIN_CAP), 0, None)
        if exclude:
            H = np.where(excl, 0.0, H)
        self.H = H
        self.oO = g.oO.to_numpy(float)
        self.o22 = g.o22.to_numpy(float)
        self.uO = np.minimum(self.oO, H)                 # open-land bound
        self.u22 = np.minimum(self.o22, H)               # class-22 bound
        self.h0 = self.uO                                # A0 headroom
        self.h1 = np.minimum(self.oO + self.o22, H)      # A1 headroom
        self.cap0 = self.w @ self.h0
        self.cap1 = self.w @ self.h1
        self.land_limited = self.cap1 < TARGET_PP
        self.Q = min(TARGET_PP, self.cap1)               # city-mean pp
        keep = ~excl if qdrop else np.ones(self.n, bool)
        self.m1, self.m4 = (self.q == 1) & keep, (self.q == 4) & keep
        self.W1, self.W4 = self.w[self.m1].sum(), self.w[self.m4].sum()
        self.valid = self.W1 > 0 and self.W4 > 0
        if self.valid:
            self.gap0 = (self.w[self.m1] @ self.c[self.m1] / self.W1
                         - self.w[self.m4] @ self.c[self.m4] / self.W4)
            self.q1row = np.where(self.m1, self.w / self.W1, 0.0)
            self.q4row = np.where(self.m4, self.w / self.W4, 0.0)
        else:
            self.gap0 = np.nan
        # LowFirst at A1 (no re-ranking, ties by GEOID order)
        lf = allocate("LowFirst", self.w, self.c, self.s, self.h1, self.Q)
        self.lf_q4 = self.gain(lf, 4) if self.valid else np.nan
        # named siting rules on open land only (A0); standard-independent
        self.rule_x = {r: allocate(r, self.w, self.c, self.s, self.h0, self.Q) for r in RULES}
        for x in self.rule_x.values():
            if x is not None:
                assert abs(self.w @ x - self.Q) < 1e-6 and np.all(x <= self.h0 + 1e-9)

    def gain(self, x, k):
        m, W = (self.m1, self.W1) if k == 1 else (self.m4, self.W4)
        return self.w[m] @ x[m] / W

    def gap_after(self, x):
        return self.gap0 + self.gain(x, 1) - self.gain(x, 4) if self.valid else np.nan

    def constraint(self, std):
        """Return (row over x = yO + y22 as length-n vector, rhs) for row @ x >= rhs,
        or 'na' when not applicable."""
        if std == "none":
            return None
        if not self.valid:
            return "na"
        if std == "S1":
            return self.q4row, self.lf_q4 - RULE_TOL
        if std.startswith("S2_"):
            k = float(std[3:])
            return self.q4row, k * self.Q
        if std.startswith("S3_"):
            if not self.gap0 > 0:
                return "na"
            gfac = float(std[3:])
            # gap0 + gain1 - gain4 <= gfac*gap0  <=>  gain4 - gain1 >= (1-gfac)*gap0
            return self.q4row - self.q1row, (1 - gfac) * self.gap0
        raise ValueError(std)

    def _lp(self, cost_x, cost_22, con, cap22=None, nonnegative_gap=False):
        """LP over (yO, y22). cost = cost_x @ (yO + y22) + cost_22 @ y22.
        cap22: optional upper bound on sum w*y22 (city-mean pp)."""
        n = self.n
        cost = np.r_[cost_x, cost_x + cost_22]
        A_eq = np.r_[self.w, self.w][None, :]
        rows = [sparse.hstack([sparse.identity(n), sparse.identity(n)])]
        rhs = [self.H]
        if con is not None:
            row, val = con
            rows.append(sparse.csr_matrix(-np.r_[row, row][None, :]))
            rhs.append([-val])
        if cap22 is not None:
            rows.append(sparse.csr_matrix(np.r_[np.zeros(n), self.w][None, :]))
            rhs.append([cap22])
        if nonnegative_gap:
            row = self.q1row - self.q4row
            rows.append(sparse.csr_matrix(-np.r_[row, row][None, :]))
            rhs.append([self.gap0])  # row @ x >= -gap0
        A_ub = sparse.vstack(rows).tocsr()
        b_ub = np.concatenate([np.asarray(r, float) for r in rhs])
        bounds = np.c_[np.zeros(2 * n), np.r_[self.uO, self.u22]]
        return linprog(cost, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=[self.Q],
                       bounds=bounds, method="highs")

    def _check(self, res, con, cap22=None):
        n = self.n
        yO, y22 = res.x[:n], res.x[n:]
        x = yO + y22
        return dict(
            over_H=int((x > self.H + CHECK_TOL).sum()),
            over_open=int((yO > self.uO + CHECK_TOL).sum()),
            over_22=int((y22 > self.o22 + CHECK_TOL).sum()),
            negative=int((res.x < -CHECK_TOL).sum()),
            sum_err=abs(self.w @ x - self.Q),
            std_viol=0.0 if con is None else max(0.0, con[1] - con[0] @ x),
            cap22_viol=0.0 if cap22 is None else max(0.0, self.w @ y22 - cap22))

    def solve(self, std, second_stage=True):
        con = self.constraint(std)
        if isinstance(con, str):
            return dict(status="not_applicable")
        n = self.n
        res = self._lp(np.zeros(n), self.w / self.Q, con)
        if res.status == 2:
            return dict(status="infeasible")
        if not res.success:
            raise RuntimeError(f"{std}: {res.message}")
        yO, y22 = res.x[:n], res.x[n:]
        x = yO + y22
        share = max(0.0, float(res.fun))
        out = dict(status="zero" if share <= ZERO_TOL else "positive",
                   min22_share=share, x=x, yO=yO, y22=y22, chk=[self._check(res, con)])
        if not self.valid:
            return out
        out["q1"], out["q4"] = self.gain(x, 1), self.gain(x, 4)
        out["gap_after"] = self.gap_after(x)
        out["gap_before_tiebreak"] = out["gap_after"]
        if not second_stage:
            return out
        # Second stage: hold class-22 use at its minimum, then bound Q1 gain and gap.
        cap22 = (share + SHARE_TOL) * self.Q
        zero22 = np.zeros(n)
        stage = {"q1max": -self.q1row, "gap_lo": self.q1row - self.q4row,
                 "gap_hi": self.q4row - self.q1row}
        solutions = {}
        for key, cost in stage.items():
            r2 = self._lp(cost, zero22, con, cap22)
            if not r2.success:
                raise RuntimeError(f"{std} {key}: {r2.message}")
            solutions[key] = r2
            out["chk"].append(self._check(r2, con, cap22))
            x2 = r2.x[:n] + r2.x[n:]
            out[key] = self.gain(x2, 1) if key == "q1max" else self.gap_after(x2)
        lo, hi = out["gap_lo"], out["gap_hi"]
        out["abs_gap_min"] = 0.0 if lo <= 0 <= hi else min(abs(lo), abs(hi))
        out["q1_open_left"] = self.w[self.m1] @ self.uO[self.m1]  # at a Q1 gain of 0
        out["legacy_zero_flag"] = bool(out["q1max"] <= CHECK_TOL
                                       and out["q1_open_left"] > CHECK_TOL)
        out["flag_q1_low"] = bool(out["q1max"] / self.Q <= 0.25)
        # Try the nonnegative-gap face at exactly the same share cap. If it is
        # infeasible, gap_hi is the least-overshoot allocation on the full set.
        chosen = self._lp(np.zeros(n), zero22, con, cap22, nonnegative_gap=True)
        if chosen.status == 2:
            chosen = solutions["gap_hi"]
            out["tiebreak_nonnegative_feasible"] = False
        elif not chosen.success:
            raise RuntimeError(f"{std} tie-break: {chosen.message}")
        else:
            out["tiebreak_nonnegative_feasible"] = True
            out["chk"].append(self._check(chosen, con, cap22))
        yO, y22 = chosen.x[:n], chosen.x[n:]
        x = yO + y22
        out.update(x=x, yO=yO, y22=y22, q1=self.gain(x, 1), q4=self.gain(x, 4),
                   gap_after=self.gap_after(x))
        out["tiebreak_violation"] = (max(0., -out["gap_after"])
                                    if out["tiebreak_nonnegative_feasible"]
                                    else abs(out["gap_after"] - out["gap_hi"]))
        return out

    def rules_meeting(self, std):
        con = self.constraint(std)
        if isinstance(con, str):
            return "NA"
        ok = [r for r in RULES if self.rule_x[r] is not None
              and (con is None or con[0] @ self.rule_x[r] >= con[1] - RULE_TOL)]
        return ";".join(ok) if ok else "no_rule"

    # -------------------------------------------------- second method
    def aggregate_min22(self, std):
        """Independent check: group-aggregate problem (Q1, Q4, other tracts).
        Within a group, any amount z up to its A1 capacity can be placed with
        class-22 use max(0, z - open capacity), so the city problem reduces
        to choosing group amounts. S1/S2 are solved by enumerating breakpoints;
        S3 and none by a 6-variable LP like 28c."""
        con = self.constraint(std)
        if isinstance(con, str):
            return np.nan
        groups = [self.m1, self.m4, ~(self.m1 | self.m4)]
        O = np.array([self.w[m] @ self.h0[m] for m in groups])
        F = np.array([self.w[m] @ self.h1[m] for m in groups])
        if std == "none":
            return max(0.0, self.Q - O.sum()) / self.Q
        if std == "S1" or std.startswith("S2_"):
            T4 = con[1] * self.W4               # minimum amount in Q4 (city-mean pp)
            Or, Fr = O[0] + O[2], F[0] + F[2]
            lo, hi = max(T4, self.Q - Fr, 0.0), min(F[1], self.Q)
            if lo > hi + 1e-9:
                return np.nan
            cand = [z for z in (lo, hi, O[1], self.Q - Or) if lo - 1e-12 <= z <= hi + 1e-12]
            return min(max(0, z - O[1]) + max(0, self.Q - z - Or) for z in cand) / self.Q
        # S3: variables open amount and class-22 amount per group
        cost = np.r_[np.zeros(3), np.ones(3)] / self.Q
        g1 = np.r_[1 / self.W1, 0, 0, 1 / self.W1, 0, 0]
        g4 = np.r_[0, 1 / self.W4, 0, 0, 1 / self.W4, 0]
        A_ub = [-(g4 - g1)] + [np.r_[np.eye(3)[j], np.eye(3)[j]] for j in range(3)]
        b_ub = [-con[1]] + list(F)
        res = linprog(cost, A_ub=np.array(A_ub), b_ub=b_ub, A_eq=np.ones((1, 6)),
                      b_eq=[self.Q], bounds=[(0, o) for o in O] + [(0, None)] * 3,
                      method="highs")
        return np.nan if res.status == 2 else max(0.0, res.fun)


# ---------------------------------------------------------------- main
def tally(checks, r, agg, std, city, tag=""):
    if r["status"] in ("zero", "positive"):
        checks["lp" + tag] += 1
        for c in r["chk"]:
            for k in ("over_H", "over_open", "over_22", "negative"):
                checks[k] += c[k]
            checks["max_sum_err"] = max(checks["max_sum_err"], c["sum_err"])
            checks["max_std_viol"] = max(checks["max_std_viol"], c["std_viol"])
            checks["max_cap22_viol"] = max(checks["max_cap22_viol"], c["cap22_viol"])
        checks["second_stage_lps"] += len(r["chk"]) - 1
        diff = abs(agg - r["min22_share"]) if np.isfinite(agg) else np.inf
        checks["max_agg_diff"] = max(checks["max_agg_diff"], diff)
        checks["agg_mismatch"] += int(diff > 1e-6)
        if std == "none":
            greedy = max(0.0, city.Q - city.cap0) / city.Q
            checks["greedy_mismatch"] += int(abs(greedy - r["min22_share"]) > 1e-6)
    elif r["status"] == "infeasible":
        checks["agg_mismatch"] += int(np.isfinite(agg))


def build_convention(d, cities, desert, qdrop):
    rows = []
    checks = dict(lp=0, second_stage_lps=0, over_H=0, over_open=0, over_22=0,
                  negative=0, max_sum_err=0.0, max_std_viol=0.0, max_cap22_viol=0.0,
                  agg_mismatch=0, greedy_mismatch=0, max_agg_diff=0.0)
    for geoid, g in d.groupby(level=0, sort=True):
        city = City(g, exclude=True, qdrop=qdrop)
        free = City(g, exclude=False)
        free_none = free.solve("none", second_stage=False)
        ex = g.excluded.to_numpy()
        qt = g.qt.to_numpy()

        def excl_share(k):
            m = qt == k
            return float(city.w[m & ex].sum() / city.w[m].sum()) if m.any() else np.nan

        rule_gap = {r: (city.gap_after(x) if x is not None else np.nan)
                    for r, x in city.rule_x.items()}
        for std in STANDARDS:
            r = city.solve(std)
            s3 = std.startswith("S3_")
            g0 = city.gap0
            row = dict(
                city_geoid=geoid, city_name=cities.loc[geoid, "city_name"],
                state=cities.loc[geoid, "state"], desert_city=geoid in desert,
                standard=std, status=r["status"], land_limited=bool(city.land_limited),
                shortfall_pp=max(0.0, TARGET_PP - city.cap1),
                min22_share=r.get("min22_share", np.nan),
                Q_pp_m2=city.Q * city.a.sum(), mean_gain_pp=city.Q,
                cap_A0_pp=city.cap0, cap_A1_pp=city.cap1,
                q1_gain_pp=r.get("q1", np.nan), q4_gain_pp=r.get("q4", np.nan),
                q1_gain_max_at_min22_pp=r.get("q1max", np.nan),
                q1_gain_max_ratio=r.get("q1max", np.nan) / city.Q,
                flag_q1_low=r.get("flag_q1_low", pd.NA) if s3 else pd.NA,
                q4_required_pp=(city.lf_q4 if std == "S1" else
                                float(std[3:]) * city.Q if std.startswith("S2_") and city.valid
                                else np.nan),
                lowfirst_A1_q4_gain_pp=city.lf_q4,
                gap_before_pp=g0,
                gap_limit_pp=float(std[3:]) * g0 if s3 and g0 > 0 else np.nan,
                gap_after_pp=r.get("gap_after", np.nan),
                abs_gap_after_pp=abs(r["gap_after"]) if "gap_after" in r else np.nan,
                gap_after_lo_pp=r.get("gap_lo", np.nan),
                gap_after_hi_pp=r.get("gap_hi", np.nan),
                abs_gap_after_min_pp=r.get("abs_gap_min", np.nan),
                overshoot=(bool(r["gap_after"] < -CHECK_TOL) if "gap_after" in r else pd.NA),
                overshoot_unavoidable=(bool(r["gap_hi"] < -CHECK_TOL) if "gap_hi" in r
                                       else pd.NA),
                abs_gap_above_baseline=(bool(abs(r["gap_after"]) > g0 + CHECK_TOL)
                                        if s3 and "gap_after" in r else pd.NA),
                abs_gap_above_baseline_unavoidable=(
                    bool(r["abs_gap_min"] > g0 + CHECK_TOL) if s3 and "abs_gap_min" in r
                    else pd.NA),
                gap_after_before_tiebreak_pp=r.get("gap_before_tiebreak", np.nan),
                tiebreak_nonnegative_feasible=r.get("tiebreak_nonnegative_feasible", pd.NA),
                legacy_zero_flag=r.get("legacy_zero_flag", pd.NA) if s3 else pd.NA,
                rules_meeting_A0=city.rules_meeting(std),
                **{f"gap_after_A0_{k.replace('-', '_')}_pp": v for k, v in rule_gap.items()},
                n_tracts=city.n, n_tracts_svi=int(np.isfinite(city.s).sum()),
                n_tracts_excluded=int(ex.sum()),
                area_share_excluded=float(city.w[ex].sum()),
                area_share_excluded_q1=excl_share(1),
                area_share_excluded_q4=excl_share(4),
                min22_share_noexcl=free_none["min22_share"] if std == "none" else np.nan,
                cap_A0_pp_noexcl=free.cap0 if std == "none" else np.nan,
                cap_A1_pp_noexcl=free.cap1 if std == "none" else np.nan,
                land_limited_noexcl=bool(free.land_limited) if std == "none" else pd.NA,
            )
            if r["status"] == "not_applicable":
                row["note"] = ("no tracts with valid SVI in Q1 or Q4" if not city.valid
                               else "baseline Q1-Q4 gap <= 0")
            elif r["status"] == "infeasible":
                row["note"] = "no allocation within A1 headroom meets the target and the standard"
            else:
                row["note"] = "target capped at A1 capacity" if city.land_limited else ""
            agg = city.aggregate_min22(std)
            row["min22_share_check"] = agg
            tally(checks, r, agg, std, city)
            checks["max_tiebreak_violation"] = max(
                checks.get("max_tiebreak_violation", 0.), r.get("tiebreak_violation", 0.))
            rows.append(row)
    return pd.DataFrame(rows), checks


def build(d, cities, desert):
    main, main_checks = build_convention(d, cities, desert, qdrop=True)
    keep, keep_checks = build_convention(d, cities, desert, qdrop=False)
    keys = ["city_geoid", "city_name", "state", "desert_city", "standard"]
    out = main.merge(keep, on=keys, suffixes=("", "_qkeep"), validate="one_to_one")
    # Exact-zero flags are reported as counts only, never released as columns.
    legacy = {"main": int(main.legacy_zero_flag.fillna(False).sum()),
              "qkeep": int(keep.legacy_zero_flag.fillna(False).sum())}
    out = out.drop(columns=["legacy_zero_flag", "legacy_zero_flag_qkeep"])
    return out, dict(main=main_checks, qkeep=keep_checks, legacy_zero_flag_counts=legacy)


# ---------------------------------------------------------------- summaries
def md(df, floatfmt="{:.3f}"):
    df = df.copy()
    for c in df.columns:
        if pd.api.types.is_float_dtype(df[c]):
            df[c] = df[c].map(lambda v: "NA" if pd.isna(v) else floatfmt.format(v))
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "---|" * len(df.columns)
    body = ["| " + " | ".join(map(str, r)) + " |" for r in df.itertuples(index=False)]
    return "\n".join([head, sep] + body)


def summarise(out, d, cities):
    st = ["zero", "positive", "infeasible", "not_applicable"]
    for suffix in ("", "_qkeep"):
        table = out.groupby("standard")["status" + suffix].value_counts().unstack(
            fill_value=0).reindex(index=STANDARDS, columns=st, fill_value=0)
        print("status", suffix or "main")
        print(md(table.reset_index()))
    flags = out.groupby("standard").flag_q1_low.apply(lambda x: int(x.fillna(False).sum()))
    print("flag_q1_low", flags.reindex(STANDARDS).to_dict())
    print("excluded city-tract rows", int(d.excluded.sum()))
    print("land-limited cities", int(out.loc[out.standard == "none", "land_limited"].sum()))


def main():
    d, cities, desert, meta = load()
    print("inputs", meta)
    out, checks = build(d, cities, desert)
    assert len(out) == len(cities) * len(STANDARDS)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False, na_rep="NA")
    print("checks", json.dumps(checks))
    summarise(out, d, cities)
    print("wrote", OUT, len(out))


if __name__ == "__main__":
    main()
