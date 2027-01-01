# Study sample: the 73 cities

Last updated 2027-01-01. Rewritten from the data and code after the 2026-07 note
([archived](../archive/study_sample_n72_2026-07.md)) was found to describe the superseded
n = 72 sample. Decision row: S1 in [DECISIONS.md](../DECISIONS.md).

## Draft Methods text

> **Study sample.** The analysis covers 73 principal incorporated places of large US
> metropolitan areas, comprising 14,424 city–tract observations on 14,397 distinct 2020 Census
> tracts (27 tracts fall in two cities each and enter both with the area and population inside
> the respective boundary). The cities are those carried through the canopy–NDVI modelling run,
> less four Florida places — Fort Lauderdale, Hialeah, Miami and Orlando — in which no tract had
> a valid baseline depression prevalence in the source layer, a data-coverage gap rather than a
> modelled result.

## The funnel

| Step | n | Source, verified 2027-01-01 |
|---|---|---|
| Places in or touching the metropolitan areas | 487 | `shp/places_in_or_touching_metros_487.shp` on the shared drive; 487 rows read |
| Cities carried into the current modelling run | 77 | `City500/TreePlanting_ScenarioTool_Data_20261227/study77/tracts.csv`; 77 distinct `city`, 14,753 rows |
| Study cities after the prevalence exclusion | **73** | `docs/tasks/study_cities_73.csv`; 14,424 rows, 14,397 distinct tracts |

**How 487 became 77 is not documented on our side.** It is a step in the collaborator's upstream
pipeline. It is an open question for the collaborating modeller; do not state a rule for it in
the manuscript until it is answered. The shared-drive folder is named `City500`
and the archived scope memo wrote the funnel as "500 → 73"; the place layer actually holds 487,
so "500" there was approximate.

## The exclusion rule

A city is excluded if **no tract** within it has a valid baseline depression prevalence
(missing, `NA`, or coded 0 = missing) in the source prevalence layer.

Four places met this, all in Florida:

| GEOID | City | Tracts with valid prevalence |
|---|---|---|
| 1224000 | Fort Lauderdale | 0 of 54 |
| 1230000 | Hialeah | 0 of 61 |
| 1245000 | Miami | 0 of 130 |
| 1253000 | Orlando | 0 of 81 |

The cause was a tract-GEOID vintage mismatch between the model's tract set and the 2021
prevalence layer, diagnosed in 2026-07 (tract counts from the archived note). The current
pipeline uses PLACES 2024 and keeps unmatched prevalence as missing rather than zero
(decision G3), so the same four cities would today carry missing values, not false zeros. The
exclusion is nonetheless kept, because their baseline prevalence is still unverified for the
period the model covers.

The rule is applied in code through `EXCLUDED_CITIES` in
[`code/_study_cities.py`](../../code/_study_cities.py), which also rebuilds the city list from
the shared drive when the local CSV is absent.

## Washington DC

DC is in the sample (GEOID 1150000, 206 tracts). The 2026-07 note recorded 76 modelled and 72
retained cities, against 77 and 73 now; the current run is named
`Cost_NDVI_TCCAdjusted_LowFirst_withDC_PDfix_TCCcap_PopFix_20261110` and DC is present, so DC is
the likely source of the difference, but no record confirms that it is the only one. DC carries
a national SVI rank in `data/derived/svi_2022_tract.csv` (decision SV1a); earlier processed SVI
files dropped it, which is why older text says "72 for SVI".

## Files

- `docs/tasks/study_cities_73.csv` — city GEOID, name, state, tract count, WorldPop population,
  baseline canopy percentage. Read-only input for every script.
- `docs/tasks/study_tracts.csv` — the 14,424 city–tract keys.
- `code/_study_cities.py` — loads the list, or rebuilds it from the shared drive.
