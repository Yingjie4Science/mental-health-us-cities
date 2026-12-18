"""The 73 study cities: Census place GEOID, name and state.

Order of lookup:
1. A CSV named in the environment variable INVEST_STUDY_CITIES
   (columns city_geoid, city_name, state).
2. docs/tasks/study_cities_73.csv, if present (local, git-ignored).
3. Rebuilt from the shared drive: every city in the current model run, minus
   EXCLUDED_CITIES, with names and states from the places shapefile.

Option 3 needs only INVEST_SHARED_DRIVE (see .Renviron.example), so a
collaborator with the shared drive can run the analysis from a fresh checkout.
"""
from pathlib import Path
import os

import pandas as pd

RUN = "Cost_NDVI_TCCAdjusted_LowFirst_withDC_PDfix_TCCcap_PopFix_20261110"
# In the model run but not in the study (4 Florida places).
EXCLUDED_CITIES = {"1224000", "1230000", "1245000", "1253000"}
N_CITIES = 73
LOCAL = Path("docs/tasks/study_cities_73.csv")
PLACES = "shp/places_in_or_touching_metros_487.shp"


def shared_root():
    """invest-health folder on the shared drive, from the env or .Renviron."""
    value = os.getenv("INVEST_SHARED_DRIVE")
    if not value and Path(".Renviron").exists():
        for line in Path(".Renviron").read_text().splitlines():
            if line.startswith("INVEST_SHARED_DRIVE="):
                value = line.split("=", 1)[1].strip().strip('"')
    if not value:
        raise RuntimeError("Set INVEST_SHARED_DRIVE (see .Renviron.example).")
    root = Path(value)
    return root if (root / "City500").is_dir() else root / "invest-health"


def _from_shared_drive():
    import geopandas as gpd

    root = shared_root()
    path = next((root / "City500" / RUN / "V1" / "abs10pp" / "PD_Results").glob("*_a_*.csv"))
    ids = pd.read_csv(path, usecols=["city"]).city.astype(int).astype(str).str.zfill(7)
    places = gpd.read_file(root / PLACES, ignore_geometry=True)
    places = places.rename(columns={"GEOID_PLAC": "city_geoid", "NAME_PLACE": "city_name", "STUSPS": "state"})
    keep = sorted(set(ids) - EXCLUDED_CITIES)
    return places.loc[places.city_geoid.isin(keep), ["city_geoid", "city_name", "state"]]


def load_study_cities():
    """Return a DataFrame indexed by city_geoid with city_name and state."""
    path = os.getenv("INVEST_STUDY_CITIES")
    if path:
        df = pd.read_csv(path, dtype=str)
    elif LOCAL.exists():
        df = pd.read_csv(LOCAL, dtype=str)
    else:
        df = _from_shared_drive()
    df = df[["city_geoid", "city_name", "state"]].sort_values("city_geoid").set_index("city_geoid")
    if len(df) != N_CITIES or not df.index.is_unique:
        raise ValueError(f"Expected {N_CITIES} unique study cities, got {len(df)}.")
    return df
