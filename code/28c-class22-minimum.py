"""Minimize class 22 use at +5 pp. Run from the project root after 28a.

Each minimum is a percentage of total added canopy. Signed gaps are
area-weighted Q1 minus Q4 canopy in percentage points. abs_N permits up to
N percent of the baseline absolute gap. protected_N also preserves at least
the V2 LowFirst Q4 mean gain. For evaluated rows, NA denotes infeasibility."""
from pathlib import Path
import runpy

import numpy as np
import pandas as pd
from scipy.optimize import linprog

DATA = Path("data/derived")
rules = runpy.run_path("code/28a-allocation-rules.py")
TOL = 1e-7


def optimize(city, reference):
    # Shares of the city's target canopy area in Q1, Q4 and all remaining
    # tracts (including missing SVI). Within each group, fill V1 first.
    # This aggregation is exact because all constraints use group sums.
    groups = np.array([city.local == 1, city.local == 4,
                       ~city.local.isin([1, 4])], dtype=float)
    weights = city.a.to_numpy() / city.a.sum()
    totals = groups * weights / 5
    v1 = totals @ city.h1
    v2 = totals @ city.h2
    added = city.lowB - city.c
    target = totals @ added
    map_share = weights @ np.maximum(added - city.h1, 0) / 5
    base = reference.base
    assert np.isclose(100 * map_share, reference.min22, atol=TOL)
    assert np.isclose(target.sum(), 1)
    limits = np.r_[v1, np.maximum(0, v2 - v1)]
    cost = np.repeat([0., 1.], 3)
    # Variables are V1 shares for Q1, Q4, other, then incremental shares
    # in the same order. Convert city target shares to group gains in pp.
    first, fourth = 5 / (groups[:2] @ weights)
    q1 = np.array([first, 0, 0, first, 0, 0])
    q4 = np.array([0, fourth, 0, 0, fourth, 0])
    gap = q1 - q4
    change = reference.v2 - base
    assert abs(first * target[0] - fourth * target[1] - change) < TOL
    delivery = max(0., 1 - v1.sum())

    def minimum(equalities=(), inequalities=()):
        rows, values = zip((np.ones(6), 1.), *equalities)
        upper, bounds = zip(*inequalities) if inequalities else (None, None)
        result = linprog(cost, A_eq=rows, b_eq=values, A_ub=upper, b_ub=bounds,
                         bounds=list(zip(np.zeros(6), limits)), method="highs")
        if result.status == 2:
            return np.nan
        if not result.success:
            raise RuntimeError(result.message)
        x = result.x
        assert np.all(x >= -TOL) and np.all(x <= limits + TOL)
        assert np.max(np.abs(rows @ x - values)) < TOL
        if inequalities:
            assert np.max(upper @ x - bounds) < TOL
        assert result.fun >= delivery - TOL
        return max(0., result.fun)

    protect = (-q4, -fourth * target[1])
    result = dict(delivery=minimum(), exact_map=map_share,
                  signed_gap=minimum([(gap, change)]),
                  q4_floor=minimum(inequalities=[protect]),
                  gap_and_q4=minimum([(gap, change)], [protect]),
                  both_gains=minimum([(q1, first * target[0]), (q4, fourth * target[1])]))
    assert abs(result["delivery"] - delivery) < TOL
    assert abs(result["both_gains"] - np.maximum(target - v1, 0).sum()) < TOL
    assert abs(result["q4_floor"] - max(delivery, target[1] - v1[1])) < TOL
    for key in ("signed_gap", "q4_floor"):
        assert result[key] <= result["gap_and_q4"] + TOL
    assert result["gap_and_q4"] <= result["both_gains"] + TOL
    assert result["both_gains"] <= map_share + TOL
    band = [(gap, abs(reference.v2) - base), (-gap, abs(reference.v2) + base)]
    result["abs_v2"] = minimum(inequalities=band)
    result["protected_v2"] = minimum(inequalities=band + [protect])
    assert result["abs_v2"] <= result["signed_gap"] + TOL
    assert result["protected_v2"] <= result["gap_and_q4"] + TOL
    for pct in (100, 75, 50, 25, 0):
        limit = abs(base) * pct / 100
        band = [(gap, limit - base), (-gap, limit + base)]
        result[f"abs_{pct}"] = minimum(inequalities=band)
        result[f"protected_{pct}"] = minimum(inequalities=band + [protect])
    return {key: 100 * value for key, value in result.items()}


def main():
    reference = pd.read_csv(DATA / "review_v2_city.csv", dtype={"city_geoid": str})
    low = reference[reference.arm == "low"].set_index(["mask", "city_geoid"])
    data = rules["pair"](5)
    assert data.index.is_unique
    data["local"] = data.groupby(level=0).s.transform(rules["quart"])
    for label, codes in {"removed": [81, 82, 90, 95], "keep": [21, 31, 52, 71]}.items():
        data[label] = data[[f"pct_nlcd{i}" for i in codes]].sum(axis=1)
    rows = []
    for mask in ("original", "proportional", "clean", "retain"):
        for geoid, city in rules["experiment"](data, mask).groupby(level=0):
            ref = low.loc[mask, geoid]
            # A stale baseline can change absolute-gap targets even if
            # the V2 change relative to baseline still matches.
            gaps = rules["gap"](city, ["c", "lowB"], "local")
            if (city.group.iloc[0] != ref.group or city.s.count() != ref.valid
                    or not np.allclose(gaps, [ref.base, ref.v2], atol=TOL,
                                       rtol=0, equal_nan=True)):
                raise ValueError(f"Stale 28a results for {mask}/{geoid}. Rerun 28a.")
            row = dict(mask=mask, city_geoid=geoid, city_name=ref.city_name,
                       group=ref.group, valid=ref.valid, base_pp=ref.base, v2_pp=ref.v2)
            if ref.group == "short":
                row["status"] = "insufficient_capacity"
            elif not ref.valid:
                row["status"] = "missing_SVI"
            else:
                row["status"] = "evaluated"
                row.update(optimize(city, ref))
            rows.append(row)
    out = pd.DataFrame(rows)
    assert len(out) == 73 * 4
    out.to_csv(DATA / "review_v2_minimum.csv", index=False, na_rep="NA")


if __name__ == "__main__":
    main()
