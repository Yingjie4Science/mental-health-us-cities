"""Fig 2 data: least NLCD 22 share by city for three standards.

One row per city x standard for S1, S2 (k = 1) and S3 (g = 0.5), taken from
data/derived/e2_lp_city.csv (area weights, area-weighted SVI quartiles: main
result) with beside it
- the adult-weighted class, shares and levelling-down flag (fixed S2 bar k x Q;
  data/derived/e2_lp_city_adultw.csv; the headline weighting is still open), and
- the class under tract-count quartiles (data/derived/e2_lp_city_qcount.csv,
  the rule used up to round 3), as a sensitivity.
standard_role follows decision E2b (S1 lead, S2 k = 1 beside it, S3 parallel);
flag_q1_low marks rows that meet S3 only by levelling down (decision E2c).
No new computation beyond renaming, selecting and short labels.

Run from the project root after 29b-e2-lp-blockpop.py (area and count quartiles)
and 29b-e2-adult-weighted.py (or all at once with code/29b-e2-run-all.py):
    conda run -n invest python -I code/29b-e2-fig2-data.py
Writes data/derived/e2_fig2_data.csv.
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd

AREA = Path("data/derived/e2_lp_city.csv")
ADULT = Path("data/derived/e2_lp_city_adultw.csv")
COUNT = Path("data/derived/e2_lp_city_qcount.csv")
ROLE = {"S1": "lead", "S2_1": "beside_lead", "S3_0.5": "parallel"}   # decision E2b
OUT = Path("data/derived/e2_fig2_data.csv")
STANDARDS = {"S1": "S1 match full access", "S2_1": "S2 fair share (k = 1)",
             "S3_0.5": "S3 halve the gap (g = 0.5)"}
SHORT = {"a_open_siting": "a", "b1_delivery_only": "b1", "b2_fairness": "b2",
         "c_land_limited": "c", "infeasible_fairness": "infeasible_fairness",
         "not_applicable": "not_applicable"}
KEEP = ["city_geoid", "city_name", "state", "desert_city", "open_classes", "quartile_basis",
        "city_group", "standard",
        "status", "e3_class", "min22_delivery", "min22_fairness", "min22_total",
        "land_limited_A0", "land_limited_A1", "allocation_forced", "cap_A0_pp", "cap_A1_pp",
        "mean_gain_pp", "q4_required_pp", "q4_gain_pp", "q1_gain_max_at_min22_pp",
        "gap_before_pp", "gap_after_pp", "abs_gap_before_pp", "abs_gap_after_pp",
        "flag_q1_low", "overshoot_at_min22_unavoidable", "q4_lead_widened_unavoidable",
        "abs_gap_above_baseline_unavoidable", "rules_meeting_A0"]


def main():
    a = pd.read_csv(AREA, dtype={"city_geoid": str})
    w = pd.read_csv(ADULT, dtype={"city_geoid": str})
    a = a[a.standard.isin(STANDARDS)][KEEP].copy()
    w = w[w.standard.isin(STANDARDS)][["city_geoid", "standard", "status", "e3_class",
                                       "min22_fairness", "min22_total", "flag_q1_low"]]
    w.columns = ["city_geoid", "standard"] + [f"{c}_adultw" for c in w.columns[2:]]
    q = pd.read_csv(COUNT, dtype={"city_geoid": str})
    q = q[q.standard.isin(STANDARDS)][["city_geoid", "standard", "status", "e3_class",
                                       "min22_fairness", "flag_q1_low"]]
    q.columns = ["city_geoid", "standard"] + [f"{c}_qcount" for c in q.columns[2:]]
    out = (a.merge(w, on=["city_geoid", "standard"], validate="one_to_one")
           .merge(q, on=["city_geoid", "standard"], validate="one_to_one"))
    out.insert(out.columns.get_loc("standard") + 1, "standard_label",
               out.standard.map(STANDARDS))
    out.insert(out.columns.get_loc("standard_label") + 1, "standard_role",
               out.standard.map(ROLE))
    out.insert(out.columns.get_loc("e3_class") + 1, "e3_class_short",
               out.e3_class.map(SHORT))
    out["class_changed_adultw"] = out.e3_class != out.e3_class_adultw
    out["class_changed_qcount"] = out.e3_class != out.e3_class_qcount
    # E2c: S3 met only by levelling down; True only on S3 rows that are met
    out["fig_mark_levelling_down"] = (out.flag_q1_low.astype("boolean").fillna(False)
                                      & out.status.isin(["zero", "positive"]))
    out = out.sort_values(["standard", "city_geoid"]).reset_index(drop=True)
    solved = out.status.isin(["zero", "positive"])
    ok = (len(out) == 73 * 3 and out.e3_class_short.notna().all()
          and (out.quartile_basis == "area").all()
          and not out.loc[out.standard != "S3_0.5", "fig_mark_levelling_down"].any()
          and np.allclose((out.min22_delivery + out.min22_fairness)[solved],
                          out.min22_total[solved])
          and out.loc[~solved, ["min22_fairness", "min22_total"]].isna().all().all())
    print(out.groupby("standard").e3_class_short.value_counts().unstack(fill_value=0)
          .to_string())
    print("class changed under adult weights:",
          out.groupby("standard").class_changed_adultw.sum().to_dict())
    print("class changed under count quartiles:",
          out.groupby("standard").class_changed_qcount.sum().to_dict())
    print("levelling-down rows marked:", int(out.fig_mark_levelling_down.sum()))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False, na_rep="NA")
    print("wrote", OUT, len(out), "rows;", "checks", "PASS" if ok else "FAIL")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
