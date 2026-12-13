"""Compare the model's baseline tract canopy (`current_tcc`) with USFS Science TCC v2025-6.

Written 2026-12-12 to diagnose the arid-city baseline gap (Phoenix: model 0.82%,
USFS 30 m 3.02%, Tree Equity Score 1 m ~11%). The result is that the gap is a
function of canopy level, not of aridity: at the same USFS canopy level, arid and
non-arid tracts show the same model/USFS ratio. Arid cities only look special
because every one of their tracts sits in the lowest canopy bin.

Both layers are 30 m, so this is a product or processing difference, not a
resolution effect. The 30 m-vs-1 m question is separate and sits on top of it.

In:   shared drive PopFix_20261110 / V1 / abs10pp results (column `current_tcc`)
      data/derived/tract_canopy_change_tcc.csv  (from code/20b, USFS Science TCC)
      data/derived/city_tree_guide_region.csv   (arid flag)
Out:  console only
Run:  conda activate invest && python code/19-tcc-baseline-check.py
"""

import os
from pathlib import Path

import numpy as np
import pandas as pd

def _shared_drive() -> Path:
    """Locate the shared drive the same way code/20b and code/21a do.

    Set INVEST_SHARED_DRIVE in the environment or in .Renviron (untracked).
    No path is hard-coded here: this repository is public.
    """
    val = os.getenv("INVEST_SHARED_DRIVE")
    if not val and Path(".Renviron").exists():
        val = next(
            (
                l.split("=", 1)[1].strip().strip('"')
                for l in Path(".Renviron").read_text().splitlines()
                if l.startswith("INVEST_SHARED_DRIVE=")
            ),
            None,
        )
    if not val:
        raise RuntimeError(
            "Set INVEST_SHARED_DRIVE (environment or .Renviron) to the shared drive root."
        )
    p = Path(val)
    return p if (p / "City500").exists() else p / "invest-health"


SD = _shared_drive()
RUN = (
    SD / "City500/Cost_NDVI_TCCAdjusted_LowFirst_withDC_PDfix_TCCcap_PopFix_20261110"
    "/V1/abs10pp/PD_Results"
    "/results_with_pd_v1_abs10pp_a_20261110_165947_PDfix_TCCcap_PopFix.csv"
)
DERIVED = Path("data/derived")
REFERENCE_YEAR = "tcc_2021"


def load() -> pd.DataFrame:
    m = pd.read_csv(RUN, low_memory=False)
    m["tract_geoid"] = m.GEOID.astype(str).str.zfill(11)
    m["city_geoid"] = m.city.astype(int).astype(str).str.zfill(7)

    usfs = pd.read_csv(DERIVED / "tract_canopy_change_tcc.csv", dtype={"tract_geoid": str, "city_geoid": str})
    usfs["city_geoid"] = usfs.city_geoid.str.zfill(7)
    cities = pd.read_csv(DERIVED / "city_tree_guide_region.csv", dtype=str)
    cities["city_geoid"] = cities.city_geoid.str.zfill(7)

    # Restrict to the 73-city study memberships. Joining on tract_geoid alone duplicates the
    # 27 tracts that belong to two cities and pulls in rows outside the study (task G, 2026-12-12).
    study = pd.read_csv("docs/tasks/study_tracts.csv", dtype=str)
    study["city_geoid"] = study.city_geoid.str.zfill(7)
    study["tract_geoid"] = study.tract_geoid.str.zfill(11)

    j = (
        study.merge(m, on=["city_geoid", "tract_geoid"], how="inner", validate="one_to_one")
        .merge(
            usfs[["city_geoid", "tract_geoid", REFERENCE_YEAR, "tract_geometry_m2"]],
            on=["city_geoid", "tract_geoid"], how="left", validate="one_to_one",
        )
        .merge(cities[["city_geoid", "city_name", "arid_52_71"]], on="city_geoid", how="left")
    )
    j["arid"] = j.arid_52_71.eq("True")
    return j


def wmean(s: pd.Series, w: pd.Series) -> float:
    ok = s.notna() & w.notna()
    return float(np.average(s[ok], weights=w[ok])) if ok.any() else np.nan


def main() -> None:
    j = load()
    w = j.tract_geometry_m2
    print(f"tracts matched: {len(j)}\n")

    for label, sub in [("all", j), ("arid", j[j.arid]), ("non-arid", j[~j.arid])]:
        print(
            f"{label:9} n={len(sub):5}  model {wmean(sub.current_tcc, w[sub.index]):6.2f}%"
            f"   USFS {wmean(sub[REFERENCE_YEAR], w[sub.index]):6.2f}%"
        )

    print("\nper arid city (area-weighted):")
    for name, s in j[j.arid].groupby("city_name"):
        print(
            f"  {name:14} n={len(s):4} model {wmean(s.current_tcc, w[s.index]):5.2f}%"
            f"  USFS {wmean(s[REFERENCE_YEAR], w[s.index]):5.2f}%"
        )

    print("\nthe gap is a function of canopy level, not of aridity:")
    j["bin"] = pd.cut(j[REFERENCE_YEAR], [0, 2.5, 5, 10, 20, 100], include_lowest=True)
    g = (
        j.groupby(["bin", "arid"], observed=True)
        .agg(n=("current_tcc", "size"), usfs=(REFERENCE_YEAR, "mean"), model=("current_tcc", "mean"))
        .reset_index()
    )
    g["ratio"] = g.model / g.usfs
    print(g.pivot(index="bin", columns="arid", values=["n", "usfs", "model", "ratio"]).round(2).to_string())

    print("\nhow much of the study sits in the badly-biased range:")
    for thr in (2.5, 5.0, 10.0):
        s = j[j.current_tcc < thr]
        print(
            f"  model TCC < {thr:4}%: {len(s):5} tracts ({100*len(s)/len(j):4.1f}%), "
            f"${s.total_cost_usd.sum()/1e9:6.2f}B ({100*s.total_cost_usd.sum()/j.total_cost_usd.sum():4.1f}% of cost), "
            f"{s.pd_cases.sum():7.0f} cases ({100*s.pd_cases.sum()/j.pd_cases.sum():4.1f}%); "
            f"USFS mean for these tracts {s[REFERENCE_YEAR].mean():.2f}%"
        )

    hm = (j.actual_target_tcc - j.current_tcc).clip(lower=0).mean()
    hu = (j.actual_target_tcc - j[REFERENCE_YEAR]).clip(lower=0).mean()
    print(f"\nmean headroom to target: model {hm:.2f} pp, on a USFS baseline {hu:.2f} pp ({100*(1-hu/hm):.0f}% less)")


if __name__ == "__main__":
    main()
