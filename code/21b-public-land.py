"""Acquire public polygons for pilot cities; extract only safe categorical fields."""

import argparse
import concurrent.futures
import datetime as dt
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

import geopandas as gpd
import pandas as pd
import requests
import shapely
from shapely.geometry import box

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data/derived/ownership_pilot"
PILOT = ["3651000", "4260000", "1150000", "2507000", "0820000", "4805000", "4159000", "0667000"]
PAD = "https://edits.nationalmap.gov/arcgis/rest/services/PAD-US/PAD_US_4_1/MapServer/0"
FOLDER = ROOT / "data/external/usgs_padus_4_1_fee_pilot"
TERMS = {
    "3651000": "NYC Open Data terms, https://opendata.cityofnewyork.us/overview/terms-of-use/",
    "4260000": "City of Philadelphia metadata and terms, https://opendataphilly.org/organizations/city-of-philadelphia/",
    "1150000": "District Data Policy, https://octo.dc.gov/sites/default/files/dc/sites/octo/publication/attachments/2017-115-District-of-Columbia-Data-Policy.pdf",
    "2507000": "City of Boston Data License Agreement, https://www.boston.gov/government/cabinets/innovation-and-technology/city-boston-data-license-agreement",
    "0820000": "City of Denver Open Data Catalog, CC BY 3.0, https://opendata-geospatialdenver.hub.arcgis.com/",
    "4805000": "City of Austin GIS; credit City of Austin Geospatial Services and the source department. Open government framework: https://services.austintexas.gov/edims/document.cfm?id=161336",
    "4159000": "City of Portland Corporate GIS open-data terms, https://www.portlandmaps.com/bps/arpa/tos.pdf",
    "0667000": "City and County of San Francisco open-data terms, https://data.sf.gov/terms-of-use; check department-specific metadata.",
}


def space_check(expected_bytes):
    subprocess.run(["df", "-h", "."], check=True)
    if shutil.disk_usage(ROOT).free - expected_bytes < 10_000_000_000:
        raise RuntimeError("Disk reserve would fall below 10 GB")


def envelopes():
    env = os.getenv("INVEST_SHARED_DRIVE")
    if not env:
        for line in (ROOT / ".Renviron").read_text().splitlines():
            if line.startswith("INVEST_SHARED_DRIVE="):
                env = line.partition("=")[2].strip().strip('"').strip("'")
    loc = Path(env).expanduser()
    if not (loc / "shp").exists():
        loc = loc / "invest-health"
    places = gpd.read_file(
        loc / "shp/cb_2020_us_place_500k/cb_2020_us_place_500k.shp",
        columns=["GEOID"],
        where="GEOID IN (" + ",".join(repr(c) for c in PILOT) + ")",
    ).to_crs(4326)
    keys = pd.read_csv(ROOT / "docs/tasks/study_cities_73.csv", dtype=str)
    assert set(PILOT) <= set(keys.city_geoid) and set(places.GEOID) == set(PILOT)
    return {r.GEOID: box(*r.geometry.bounds).buffer(0.025).bounds for r in places.itertuples()}


def api(url, params):
    for attempt in range(5):
        try:
            r = requests.get(url, params=params, timeout=(12, 120))
            r.raise_for_status()
            j = r.json()
            if "error" in j:
                raise ValueError(j["error"])
            return j
        except (requests.RequestException, ValueError):
            if attempt == 4:
                raise
            time.sleep(1 + attempt * 2)


def get_features(url, bbox, where, fields, path, chunk=100):
    """Save gzip GeoJSON-sequence, projecting and rounding to ~11 cm at the equator."""
    if path.exists():
        return
    space_check(80_000_000)
    path.parent.mkdir(parents=True, exist_ok=True)
    params = dict(
        where=where,
        geometry=",".join(str(x) for x in bbox),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        f="json",
        returnIdsOnly="true",
    )
    response = api(url + "/query", params)
    ids = sorted(set(response["objectIds"] or []))
    oid = response["objectIdFieldName"]
    cols = list(dict.fromkeys([oid, *fields]))
    pending = path.with_suffix(".tmp")
    with gzip.open(pending, "wt", compresslevel=3) as out:
        for start in range(0, len(ids), chunk):
            batch = ids[start : start + chunk]
            page = api(
                url + "/query",
                dict(
                    objectIds=",".join(map(str, batch)),
                    outFields=",".join(cols),
                    f="geojson",
                    returnGeometry="true",
                    outSR=4326,
                    geometryPrecision=6,
                ),
            )
            feats = page["features"]
            returned = {f["properties"][oid] for f in feats}
            if returned != set(batch):
                raise ValueError(f"{url}: truncated or changed selection at {start}")
            for f in feats:
                if f["geometry"]:
                    out.write(json.dumps(f, separators=(",", ":")) + "\n")
    pending.replace(path)


def polygon_frame(frame):
    """Drop degenerate remnants of intersections and geometry repair."""
    frame = frame[~frame.geometry.is_empty & ~frame.geometry.isna()].copy()
    frame.geometry = frame.geometry.make_valid()
    frame = frame.explode(index_parts=False, ignore_index=True)
    return frame[frame.geom_type.isin(["Polygon", "MultiPolygon"])].copy()


# These are predefined public agencies used only in server-side predicates, never returned fields.
# Portland's public-lots layer is already screened by the city; exact agency matches distinguish jurisdiction.
PORT_PUBLIC = "https://www.portlandmaps.com/od/rest/services/COP_OpenData_Property/MapServer/91"
SUPPLEMENTS = {
    "4805000": [
        (
            "austin_pard_owned_parks",
            "Austin Parks and Recreation Department",
            "https://services.arcgis.com/0L95CJ0VTaxqcmED/ArcGIS/rest/services/BOUNDARIES_city_of_austin_parks/FeatureServer/0",
            "1=1",
            "public_park",
        ),
        (
            "austin_city_owned_parcels",
            "City of Austin Geospatial Services",
            "https://services.arcgis.com/0L95CJ0VTaxqcmED/ArcGIS/rest/services/BOUNDARIES_city_of_austin_parcel/FeatureServer/0",
            "1=1",
            "public_city",
        ),
        (
            "austin_isd_owned_parcels",
            "City of Austin, AISD property parcels",
            "https://services.arcgis.com/0L95CJ0VTaxqcmED/arcgis/rest/services/aisd_property_parcels/FeatureServer/0",
            "Area_solely_owned__sf_ > 0 AND (Area_solely_owned_by_other__sf_ IS NULL OR Area_solely_owned_by_other__sf_ = 0) AND (Area_with_shared_interest__sf_ IS NULL OR Area_with_shared_interest__sf_ = 0)",
            "public_institutional",
        ),
    ],
    "3651000": [
        (
            "nyc_school_tax_lots",
            "NYC DOT MapPLUTO",
            "https://a841-dotweb01.nyc.gov/arcgis/rest/services/GAZETTEER/MapPLUTO/MapServer/0",
            "OwnerType='C' AND BldgClass='W1'",
            "public_institutional",
        )
    ],
    "2507000": [
        (
            "boston_city_school_parcels",
            "City of Boston Assessing FY25",
            "https://gisportal.boston.gov/arcgis/rest/services/Assessing/Property_Assessment_FY25/MapServer/0",
            "UPPER(owner) IN ('CITY OF BOSTON','BOSTON CITY OF','CITY OF BOSTON SCHOOL DEPT','BOSTON SCHOOL DEPARTMENT') AND lu_desc='SCHOOL'",
            "public_institutional",
        )
    ],
    "0820000": [
        (
            "denver_school_tax_lots",
            "City and County of Denver Assessor",
            "https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_PROP_PARCELS_A/FeatureServer/245",
            "UPPER(OWNER_NAME) IN ('SCHOOL DISTRICT NO 1','SCHOOL DISTRICT NO. 1','SCHOOL DISTRICT NUMBER ONE','SCHOOL DISTRICT NO 1 IN THE CITY AND COUNTY OF DENVER','SCHOOL DISTRICT #1')",
            "public_institutional",
        )
    ],
    "1150000": [
        (
            "dc_school_tax_lots",
            "DC GIS Common Ownership Lots",
            "https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Property_and_Land_WebMercator/MapServer/40",
            "OWNERNAME IN ('DISTRICT OF COLUMBIA','DISTRICT OF COLUMBIA GOVERNMENT') AND PROPTYPE='Educational'",
            "public_institutional",
        )
    ],
    "4159000": [
        (
            "portland_public_lots",
            "PortlandMaps Publicly Owned Parcels",
            PORT_PUBLIC,
            "UPPER(OWNER1) IN ('CITY OF PORTLAND','PORTLAND CITY OF')",
            "public_city",
        ),
        (
            "portland_school_lots",
            "PortlandMaps Publicly Owned Parcels",
            PORT_PUBLIC,
            "UPPER(OWNER1) IN ('PORTLAND SCHOOL DISTRICT NO 1J','PORTLAND PUBLIC SCHOOLS','PORTLAND SCHOOL DISTRICT #1J','PORTLAND SCHOOL DISTRICT 1J','SCHOOL DISTRICT NO 1J')",
            "public_institutional",
        ),
    ],
}


def local_public(city, bounds):
    additions = []
    for key, publisher, url, where, cls in SUPPLEMENTS.get(city, []):
        folder = ROOT / "data/external" / ("pilot_" + key)
        path = folder / "public_polygons.geojsonl.gz"
        get_features(url, bounds, where, [], path, chunk=150)
        rows = [json.loads(s) for s in gzip.open(path, "rt")]
        manifest(
            folder,
            "Public polygon subset",
            publisher,
            url,
            "live service snapshot",
            TERMS[city],
            "Server-side selection: "
            + where
            + ". Only identifier and polygon returned. This is a positive-evidence subset; other holdings can exist.",
        )
        if rows:
            g = gpd.GeoDataFrame.from_features(rows, crs=4326)[["geometry"]]
            g["public_class"] = cls
            g["ownership_class"] = cls
            g["source"] = publisher
            additions.append(g)
    if city in ("4260000", "0667000"):
        if city == "4260000":
            key = "philly_public_school_parcels"
            publisher = "Philadelphia Water Department"
            url = "https://phl.carto.com/api/v2/sql"
            params = {
                "format": "geojson",
                "q": "SELECT cartodb_id,the_geom FROM pwd_parcels WHERE UPPER(TRIM(owner1)) IN ('SCHOOL DISTRICT OF PHILA','SCHOOL DISTRICT OF PHILADELPHIA') ORDER BY cartodb_id",
            }
            description = "Water Department parcels with an exact public school district owner match (predicate in script)."
        else:
            key = "san_francisco_fsr_city_lands"
            publisher = "City and County of San Francisco Facility System of Record"
            url = "https://data.sf.gov/resource/gtnh-hgvs.geojson"
            params = {
                "$select": "land_id,shape,department_name,category",
                "$limit": 50000,
                "$order": "land_id",
            }
            description = "City Lands inventory. Includes certain independently managed agency lands; Non-City excluded. B4 masks external holdings."
        folder = ROOT / "data/external" / key
        folder.mkdir(exist_ok=True)
        path = folder / "public_polygons.geojson.gz"
        if not path.exists():
            space_check(75_000_000)
            snapshot = api(url, params)
            if not snapshot.get("features") or len(snapshot["features"]) >= 50000:
                raise ValueError("Empty or truncated " + key)
            with gzip.open(path.with_suffix(".tmp"), "wt", compresslevel=3) as out:
                json.dump(snapshot, out, separators=(",", ":"))
            path.with_suffix(".tmp").replace(path)
        frame = gpd.GeoDataFrame.from_features(json.load(gzip.open(path))["features"], crs=4326)
        if city == "4260000":
            frame["ownership_class"] = "public_institutional"
        else:
            dept = frame.department_name.fillna("")
            frame["ownership_class"] = "public_city"
            frame.loc[
                dept.isin(
                    [
                        "San Francisco Housing Authority",
                        "Community Investment and Infrastructure",
                        "Treasure Island Development Authority",
                    ]
                ),
                "ownership_class",
            ] = "public_other_gov"
            frame.loc[
                dept.isin(
                    [
                        "Public Library",
                        "Public Health",
                        "City College",
                        "School District (SFUSD)",
                        "Police Department",
                        "Fire Department",
                        "Juvenile Probation",
                        "Sheriff",
                    ]
                ),
                "ownership_class",
            ] = "public_institutional"
            frame.loc[dept.eq("Recreation and Parks"), "ownership_class"] = "public_park"
            frame = frame.loc[~dept.isin(["Non-City", ""])].copy()
        frame["public_class"] = frame.ownership_class
        frame["source"] = publisher
        additions.append(frame[["geometry", "source", "ownership_class", "public_class"]])
        manifest(folder, key, publisher, url, "live portal snapshot", TERMS[city], description)
    return additions


def public_layer(city, bounds):
    path = FOLDER / f"{city}.geojsonl.gz"
    where = "Own_Type IN ('FED','STAT','LOC','DIST','TERR')"
    get_features(PAD, bounds, where, ["Own_Type", "Own_Name", "Des_Tp"], path)
    rows = [json.loads(s) for s in gzip.open(path, "rt")]
    frame = gpd.GeoDataFrame.from_features(rows, crs=4326)

    def classify(r):
        if r.Des_Tp in ("LP", "LREC") and r.Own_Type == "LOC":
            return "public_park"
        if r.Own_Type == "LOC" and r.Own_Name == "CITY":
            return "public_city"
        return "public_other_gov"

    frame["ownership_class"] = [classify(r) for r in frame.itertuples()]
    frame["public_class"] = frame.ownership_class
    frame["source"] = "PAD-US 4.1 fee"
    frame = gpd.GeoDataFrame(
        pd.concat(
            [
                frame[["ownership_class", "public_class", "source", "geometry"]],
                *local_public(city, bounds),
            ],
            ignore_index=True,
        ),
        crs=4326,
    )
    frame = polygon_frame(frame)
    frame.geometry = frame.geometry.intersection(box(*bounds))
    frame = polygon_frame(frame)
    DERIVED.mkdir(exist_ok=True, parents=True)
    dst = DERIVED / f"{city}_public.gpkg"
    tmp = dst.with_name(f"{city}_public.pending.gpkg")
    frame.to_file(
        tmp,
        layer="public_land",
        driver="GPKG",
        index=False,
        geometry_type="MultiPolygon",
        promote_to_multi=True,
    )
    tmp.replace(dst)
    print(city, len(frame), frame.ownership_class.value_counts().to_dict(), flush=True)


def manifest(folder, title, publisher, url, version, terms, notes):
    lines = [
        f"# {title}",
        "",
        f"Publisher: {publisher}",
        f"Source: {url}",
        f"Version: {version}",
        f"Terms: {terms}",
        "",
        notes,
        "",
        "| File | Bytes | SHA-256 | Access time | Retrieved by |",
        "|---|---:|---|---|---|",
    ]
    for file in sorted(folder.iterdir()):
        if file.name == "MANIFEST.md" or not file.is_file() or file.suffix == ".tmp":
            continue
        digest = hashlib.sha256()
        with file.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1 << 20), b""):
                digest.update(chunk)
        accessed = (
            dt.datetime.fromtimestamp(file.stat().st_mtime).astimezone().isoformat(timespec="seconds")
        )
        lines.append(
            f"| {file.name} | {file.stat().st_size} | {digest.hexdigest()} | {accessed} | Codex Desktop / unknown (not shown by tool) |"
        )
    (folder / "MANIFEST.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cities", nargs="+", default=PILOT, choices=PILOT)
    args = parser.parse_args()
    bounds = envelopes()
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda c: public_layer(c, bounds[c]), args.cities))
    manifest(
        FOLDER,
        "Protected Areas Database of the United States, fee ownership polygons",
        "USGS GAP",
        PAD,
        "4.1 (2025)",
        "US federal public data; verify participating source terms before redistribution.",
        "City envelopes from the project Census 2020 cartographic place layer padded by 0.025 degrees, not municipal boundaries. Excludes easements, private, NGO, tribal, joint and unknown owner types. Own_Name is a standardized agency TYPE code, not the identity of an individual. B4 clips to the precise analysis mask. Overlaps must be resolved once per pixel.",
    )
