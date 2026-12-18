# data/

This folder is a **local working copy** and is git-ignored, except for this README.
Large inputs and all model runs live on the `invest-health` shared drive. R code
finds the drive through the `INVEST_SHARED_DRIVE` environment variable (see
`../.Renviron.example`); `code/_dir_packages.R` builds every path from it.

## Layout

| Folder | What it holds | Written by |
|---|---|---|
| `derived/` | Tables computed from model outputs (city/ecoregion summaries, SVI-merged tract table, equity tables, `city_depression_*`). File names end in the run date (`_YYYYMMDD`). | `code/11-…Rmd`, `code/12-…R/.Rmd`, `code/13-…Rmd` (via `dir.desc`) |
| `derived/knit_from_code_dir_20260703/` | Old copies written when an Rmd was knitted from inside `code/` (before paths were fixed). They differ from the same-named files in `derived/`; kept for reference only. | — |
| `external/` | Material from collaborators (e.g. screenshots of city greening targets). | — |
| `external/bea_county_gdp/` | BEA CAGDP1 county GDP, 2001–2025 (https://apps.bea.gov/regional/zip/CAGDP1.zip, downloaded 2026-12-12). | — |
| `derived/city_gdp_2024.csv` | City GDP: county GDP per capita × tract population, summed to the city; used by `check_invariants()`. | `code/06-city-gdp.R` |

## Inputs on the shared drive (`$INVEST_SHARED_DRIVE/invest-health/`)

| Path | Contents |
|---|---|
| `City500/<run_name>/V1, V2/absNNpp/PD_Results/` | Tract-level model results per scenario. The current run is set once as `run_name` in `code/_dir_packages.R`; use `run_file(pp, version, gam)` to get a file path. |
| `shp/` | Study-area shapefiles: `places_in_or_touching_metros_487.shp`, `aoi487_polylabel.gpkg`, state boundaries, EPA level-3 ecoregions. |
| `data/0_input_data/risk/` | CDC PLACES depression prevalence (`prevalence_rate_usa_2021.shp`). |
| `data/SVI_2022_US_processed/` | CDC/ATSDR SVI 2022, tract level. |

## Study-city roster (Python)

Python scripts get the 73 study cities (GEOID, name, state) from
`code/_study_cities.py`. It uses, in order: a CSV named in `INVEST_STUDY_CITIES`;
the local, git-ignored `docs/tasks/study_cities_73.csv`; or, from a fresh checkout,
the cities in the current model run minus four excluded Florida places, with names
from `shp/places_in_or_touching_metros_487.shp`. All three give the same 73 cities.

Final, citable tables go to `../results/tables/` (tracked in git), not here.
