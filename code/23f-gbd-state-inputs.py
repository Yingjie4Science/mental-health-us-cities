"""Build the Task D5 adult and five-year age tables from the supplied GBD 2023 export."""
from pathlib import Path
import hashlib

import numpy as np
import pandas as pd

RAW = Path("data/external/gbd_depression/raw/IHME-GBD_2023_DATA-0e8b69bb-1.csv")
OUTPUT = Path("data/processed")
STATS = ["val", "lower", "upper"]
MEASURES = {2: "dalys", 3: "ylds", 5: "prevalence", 6: "incidence"}
KEY = ["state_fips", "state", "location_name", "location_id", "cause_name", "cause_id",
       "sex_name", "sex_id", "year"]
BANDS = [f"{age}-{age+4} years" for age in range(20, 95, 5)] + ["95+ years"]


def load_estimates():
    if hashlib.sha256(RAW.read_bytes()).hexdigest() != "83de6f726164c0e8ee0d603ece37442466a24209d9e17e8c65d1d91294095444":
        raise ValueError("GBD export differs from the supplied manifest")
    study = pd.read_csv("docs/tasks/study_cities_73.csv", dtype=str)
    states = pd.read_csv("data/external/census_state_identifiers_task_d/state.txt", sep="|", dtype=str)
    states = states[states.STUSAB.isin(study.state)].rename(columns={
        "STATE": "state_fips", "STUSAB": "state", "STATE_NAME": "location_name"})
    raw = pd.read_csv(RAW)
    scope = raw.merge(states, on="location_name", validate="many_to_one")
    scope = scope[scope.age_name.isin(BANDS + ["20+ years", "15-19 years"])].copy()
    assert scope.state.nunique() == 27 and set(scope.state) == set(study.state)
    assert set(scope.year) == {2023} and set(scope.population_group_name) == {"All Population"}
    assert set(scope.sex_name) == {"Female","Male","Both"}
    assert set(scope.cause_name) == {"Depressive disorders","Major depressive disorder","Dysthymia"}
    assert set(scope.measure_id) == set(MEASURES) and set(scope.metric_name) == {"Number","Rate"}
    assert (scope.lower > 0).all() and (scope.lower <= scope.val).all() and (scope.val <= scope.upper).all()
    age_key = KEY + ["age_name"]
    assert len(scope) == 27 * 3 * 3 * 18 * 4 * 2
    scope["measure"] = scope.measure_id.map(MEASURES)
    wide = scope.pivot(index=age_key, columns=["measure","metric_name"], values=STATS)
    assert wide.notna().all().all()
    wide.columns = [f"{m}_{k.lower()}_{s}" for s,m,k in wide.columns]
    # Identical implied denominators across causes, measures, and interval endpoints.
    wide["population"] = 100000 * wide.prevalence_number_val / wide.prevalence_rate_val
    groups = wide.population.groupby(level=["state_fips","sex_id","age_name"])
    np.testing.assert_allclose(groups.max(), groups.min(), rtol=1e-10)
    for measure in MEASURES.values():
        for stat in STATS:
            np.testing.assert_allclose(
                wide[f"{measure}_number_{stat}"] * 100000 / wide.population,
                wide[f"{measure}_rate_{stat}"], rtol=1e-10)
    return wide.reset_index()


def approximate_adults(wide):
    older = wide[wide.age_name.eq("20+ years")].set_index(KEY).sort_index()
    teens = wide[wide.age_name.eq("15-19 years")].set_index(KEY).sort_index()
    assert older.index.equals(teens.index)
    adult = older.copy()
    adult["age_name"] = "18+ years (approximate)"
    adult["population"] = older.population + 0.4 * teens.population
    for measure in MEASURES.values():
        for stat in STATS:
            count = f"{measure}_number_{stat}"
            adult[count] = older[count] + 0.4 * teens[count]
            adult[f"{measure}_rate_{stat}"] = adult[count] * 100000 / adult.population
    return adult.reset_index()


def write_table(frame, filename):
    frame = frame.copy()
    frame["count_rate_interval_method"] = np.where(frame.age_name.str.startswith("18+"),
        "matched age quantiles (approximation)", "published marginal 95% UI")
    frame["ratio_interval_method"] = "opposite marginal endpoints (sensitivity bounds)"
    for denominator, label in [("prevalence","prevalent"), ("incidence","incident")]:
        prefix = f"daly_per_{label}_case"
        for stat, divisor in [("val","val"),("lower","upper"),("upper","lower")]:
            frame[f"{prefix}_{stat}"] = frame[f"dalys_number_{stat}"] / frame[f"{denominator}_number_{divisor}"]
    for stat in STATS:
        np.testing.assert_allclose(frame[f"dalys_number_{stat}"],frame[f"ylds_number_{stat}"],rtol=1e-10)
    assert not frame.duplicated(["state_fips","age_name","cause_id","sex_id"]).any()
    frame = frame.sort_values(["state_fips","age_name","cause_id","sex_id"])
    frame.to_csv(OUTPUT / (filename+".csv"), index=False)
    dictionary = ["# "+filename, "", "GBD 2023. Preserve leading zeros when reading state_fips.",
                  "See docs/tasks/reports/REPORT_D.md for methods, source links and interval interpretation.",
                  "", "Column | Type | Unit | Definition | Source", "---|---|---|---|---"]
    labels = {"state_fips":"Two-digit state FIPS", "state":"Postal abbreviation",
              "location_name":"GBD state name", "location_id":"GBD location identifier",
              "cause_name":"GBD cause", "cause_id":"GBD cause identifier",
              "sex_name":"GBD sex stratum", "sex_id":"GBD sex identifier",
              "year":"Estimate year", "age_name":"Age stratum; 18+ is approximated",
              "population":"Population implied by published counts and rates",
              "count_rate_interval_method":"Interpretation of count/rate limits",
              "ratio_interval_method":"Interpretation of per-case limits"}
    for column in frame:
        unit, source = "category", "GBD 2023 export or stated age derivation"
        if column in labels:
            definition = labels[column]
            if column=="population": unit="persons"
            if column=="year": unit="year"
            if column in ["state_fips","state"]: source="Census state reference and study cities"
            if column.endswith("_method"): source="23f calculation"
        elif column.startswith("daly_per"):
            kind, stat = column.split("_")[2],column.split("_")[-1]
            definition = f"DALYs divided by {kind} cases, {stat}. Lower/upper are sensitivity endpoints."
            unit,source="DALYs/case","Calculated from GBD counts"
        else:
            measure,metric,stat=column.split("_")
            description={"prevalence":"Point-prevalent cases","incidence":"Incident cases during 2023",
                         "ylds":"Years lived with disability","dalys":"Disability-adjusted life years"}[measure]
            unit = "cases" if measure in ["incidence","prevalence"] else "years"
            if metric=="rate": unit+=" per 100,000 population"
            definition=f"{description}, {stat}; limits follow count_rate_interval_method."
        typ="string" if column=="state_fips" or pd.api.types.is_string_dtype(frame[column]) else str(frame[column].dtype)
        dictionary.append(f"{column} | {typ} | {unit} | {definition} | {source}")
    (OUTPUT / (filename+".md")).write_text("\n".join(dictionary)+"\n")


if __name__ == "__main__":
    data = load_estimates()
    adults = pd.concat([data[data.age_name.eq("20+ years")], approximate_adults(data)],ignore_index=True)
    bands = data[data.age_name.isin(BANDS)]
    assert len(adults)==486 and len(bands)==3888
    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_table(adults,"gbd_depression_state_adults_2023")
    write_table(bands,"gbd_depression_state_age_groups_2023")
