"""Safe tax-lot extracts; private classes include labelled land-use proxies, not verified deeds."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
from importlib import import_module
import json

import geopandas as gpd

b = import_module("21b-public-land")
SERVICES = {
    "4260000": (
        "Philadelphia Water Department parcels joined to OPA assessments",
        "https://phl.carto.com/api/v2/sql",
        "cartodb_id,ownership_class",
        "PWD parcel to OPA primary BRT ID",
        4000,
    ),
    "3651000": (
        "NYC DOT MapPLUTO",
        "https://a841-dotweb01.nyc.gov/arcgis/rest/services/GAZETTEER/MapPLUTO/MapServer/0",
        "OwnerType,LandUse,AssessTot,ExemptTot",
        "1=1",
        900,
    ),
    "1150000": (
        "DC GIS Common Ownership Lots",
        "https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Property_and_Land_WebMercator/MapServer/40",
        "PROPTYPE,ANNUALTAX,CLASSTYPE",
        "1=1",
        1400,
    ),
    "2507000": (
        "Boston Assessing FY25 parcel join",
        "https://gisportal.boston.gov/arcgis/rest/services/Assessing/Property_Assessment_FY25/MapServer/0",
        "lu,luc,lu_desc,gross_tax,poly_type",
        "1=1",
        1500,
    ),
    "0820000": (
        "Denver Assessor Property Parcels",
        "https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_PROP_PARCELS_A/FeatureServer/245",
        "D_CLASS_CN,TAXABLE_AMT_LOCAL",
        "1=1",
        1500,
    ),
    "4159000": (
        "PortlandMaps Regional Taxlots",
        "https://www.portlandmaps.com/arcgis/rest/services/Public/Taxlots/MapServer/0",
        "LANDUSE,PRPCD_DESC",
        "1=1",
        1600,
    ),
    "0667000": (
        "SFMTA parcel Land Use",
        "https://services.sfmta.com/arcgis/rest/services/LandUse/landuse/MapServer/0",
        "LANDUSE",
        "1=1",
        1600,
    ),
    "4805000": (
        "Austin appraisal-parcel Land Use Inventory",
        "https://services.arcgis.com/0L95CJ0VTaxqcmED/arcgis/rest/services/PLANNINGCADASTRE_land_use_inventory/FeatureServer/0",
        "LAND_USE,GENERAL_LAND_USE",
        "1=1",
        1500,
    ),
}
RAW = b.ROOT / "data/external"


def folder(city):
    return RAW / (
        "boston_fy2025_assessing_pilot" if city == "2507000" else "pilot_assessor_parcels_" + city
    )


def labels(city, p):
    """Return class + evidence basis. Undetermined/government-like uses remain unknown."""

    def val(k):
        return str(p.get(k) or "").strip().upper()

    def pos(k):
        return float(p.get(k) or 0) > 0

    def out(res, non, basis):
        if res:
            return "private_residential", basis
        if non:
            return "private_nonresidential", basis
        return "unknown", "unresolved"

    if city == "3651000":
        own = val("OwnerType")
        if own == "C":
            return "public_city", "owner_code"
        if own == "O":
            return "public_other_gov", "owner_code"
        lu = val("LandUse").lstrip("0")
        if own in ("M", "X") or (
            own != "P" and float(p.get("AssessTot") or 0) <= float(p.get("ExemptTot") or 0)
        ):
            return "unknown", "unresolved"
        return out(
            lu in ("1", "2", "3", "4"),
            lu in ("5", "6", "10"),
            "owner_code" if own == "P" else "taxable_land_use_proxy",
        )
    if city == "0820000":
        u = val("D_CLASS_CN")
        if u == "DENVER PARK":
            return "public_city", "assessor_designation"
        if not pos("TAXABLE_AMT_LOCAL"):
            return "unknown", "unresolved"
        return out(
            u.startswith(("RESIDENTIAL", "SFR GRADE")) or u == "MOBILE HOME LAND",
            u.startswith(("COMMERCIAL", "INDUSTRIAL")),
            "taxable_land_use_proxy",
        )
    if city == "1150000":
        u = val("PROPTYPE")
        if not pos("ANNUALTAX"):
            return "unknown", "unresolved"
        return out(
            u.startswith(("RESIDENTIAL", "COOPERATIVE", "VACANT-RESIDENTIAL", "GARAGE-MULTIFAMILY")),
            u.startswith(
                (
                    "COMMERCIAL",
                    "INDUSTRIAL",
                    "STORE-",
                    "HOTEL",
                    "MOTEL",
                    "OFFICE-",
                    "VEHICLE SERVICE",
                    "RESTAURANT",
                    "FAST FOOD",
                )
            ),
            "taxable_land_use_proxy",
        )
    if city == "2507000":
        u = val("luc")
        desc = val("lu_desc")
        lu = val("lu")
        # Boston's own use descriptions differ from Massachusetts statewide short codes.
        if desc == "CITY OF BOSTON":
            return "public_city", "assessor_designation"
        if desc in (
            "U.S. GOVERNMENT",
            "COMMONWEALTH OF MASS",
            "BOST REDEVELOP AUTH",
            "BOS HOUSING AUTHOR",
            "MA DEPT OF MENTAL HEALTH",
            "MASS HIGHWAY DEPT",
            "METROPOLITAN DIST COM(MDC",
            "MASS: OTHER PROPERTY",
        ):
            return "public_other_gov", "assessor_designation"
        if u.startswith("9") or lu in ("E", "CM"):
            return "unknown", "unresolved"
        return out(
            u.startswith("1") or lu in ("R1", "R2", "R3", "R4", "CD", "A", "RL", "RC"),
            u.startswith(("3", "4")) or lu in ("C", "I", "CL"),
            "land_use_proxy",
        )
    if city == "4159000":
        u = val("LANDUSE")
        # PUB alone includes undifferentiated public use; it does not identify title-holder.
        return out(u in ("MFR", "SFR", "MOBI"), u in ("COM", "COMM", "IND", "INDU"), "land_use_proxy")
    if city == "0667000":
        u = val("LANDUSE")
        return out(
            u in ("RESIDENT", "MIXRES"), u in ("RETAIL/ENT", "MIPS", "PDR", "VISITOR"), "land_use_proxy"
        )
    if city == "4805000":
        u = val("GENERAL_LAND_USE")
        return out(
            u in ("100", "113", "160", "200"), u in ("300", "400", "500", "560"), "land_use_proxy"
        )
    if city == "4260000":
        c = p.get("ownership_class", "unknown")
        return c, (
            "public_owner_match" if c.startswith("public") else "taxable_land_use_proxy"
        ) if c != "unknown" else "unresolved"
    raise KeyError(city)


def select_ids(city, bbox, url, where):
    cache = folder(city) / "selection.json"
    if cache.exists():
        return json.loads(cache.read_text())
    p = dict(
        where=where,
        geometry=",".join(map(str, bbox)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        f="json",
        returnIdsOnly="true",
    )
    j = b.api(url + "/query", p)
    ids = sorted(set(j["objectIds"] or []))
    if not ids:
        raise ValueError(f"empty parcel selection for {city}")
    data = {"ids": ids, "oid": j["objectIdFieldName"], "bbox": bbox, "where": where, "url": url}
    cache.write_text(json.dumps(data))
    return data


def read_pages(city, bbox, source, url, fields, where, limit):
    directory = folder(city)
    directory.mkdir(parents=True, exist_ok=True)
    sel = select_ids(city, bbox, url, where)
    oid = sel["oid"]
    ids = sel["ids"]
    attrs = ",".join([oid, fields])

    def fetch(i):
        batch = ids[i : i + limit]
        path = directory / f"{i:07d}.geojson.gz"
        if path.exists():
            return path

        # Query by sparse IDs if the bounding envelope has gaps; split requests to avoid URL length limits.
        def page(batch):
            lo, hi = batch[0], batch[-1]
            params = dict(
                where=f"({where}) AND {oid}>={lo} AND {oid}<={hi}",
                geometry=",".join(map(str, bbox)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                f="geojson",
                outFields=attrs,
                outSR=4326,
                returnGeometry="true",
                geometryPrecision=6,
            )
            j = b.api(url + "/query", params)
            vals = j["features"]
            have = {r["properties"][oid] for r in vals}
            if have != set(batch):
                if len(batch) < 2:
                    raise RuntimeError(f"Parcel snapshot changed at {city}/{lo}.")
                mid = len(batch) // 2
                return page(batch[:mid]) + page(batch[mid:])
            return vals

        vals = page(batch)
        with gzip.open(path.with_suffix(".tmp"), "wt", compresslevel=2) as out:
            json.dump({"type": "FeatureCollection", "features": vals}, out, separators=(",", ":"))
        path.with_suffix(".tmp").replace(path)
        return path

    with ThreadPoolExecutor(5) as pool:
        pages = list(pool.map(fetch, range(0, len(ids), limit)))
    return pages


def read_philadelphia(city, url, limit):
    directory = folder(city)
    directory.mkdir(parents=True, exist_ok=True)
    selection = directory / "selection.json"
    if selection.exists():
        stats = json.loads(selection.read_text())
    else:
        stats = b.api(
            url, {"q": "select min(cartodb_id) lo,max(cartodb_id) hi,count(*) n from pwd_parcels"}
        )["rows"][0]
        selection.write_text(json.dumps(dict(source=url, **stats)))
    template = """select p.cartodb_id, p.the_geom,
        case when upper(trim(p.owner1)) in ('CITY OF PHILADELPHIA','PHILADELPHIA CITY OF','CITY OF PHILA') then 'public_city'
        when upper(trim(p.owner1)) in ('SCHOOL DISTRICT OF PHILA','SCHOOL DISTRICT OF PHILADELPHIA','COMMONWEALTH OF PA','COMMONWEALTH OF PENNSYLVANIA','UNITED STATES OF AMERICA','PHILADELPHIA HOUSING AUTHORITY') then 'public_other_gov'
        when coalesce(o.taxable_land,0)+coalesce(o.taxable_building,0)>0 and o.category_code in ('1','2','8','13','14') then 'private_residential'
        when coalesce(o.taxable_land,0)+coalesce(o.taxable_building,0)>0 and o.category_code in ('4','5','7','9','10','12','15') then 'private_nonresidential'
        else 'unknown' end ownership_class
        from pwd_parcels p left join opa_properties_public o on o.parcel_number=p.brt_id
        where p.cartodb_id between {lo} and {hi} order by p.cartodb_id"""

    def download(lo):
        path = directory / f"{lo:07d}.geojson.gz"
        if not path.exists():
            q = template.format(lo=lo, hi=lo + limit - 1)
            features = b.api(url, {"q": q, "format": "geojson"})
            ids = [f["properties"]["cartodb_id"] for f in features["features"]]
            if len(ids) != len(set(ids)):
                raise RuntimeError("BRT join duplicated parcel polygons")
            with gzip.open(path.with_suffix(".tmp"), "wt", compresslevel=2) as out:
                json.dump(features, out, separators=(",", ":"))
            path.with_suffix(".tmp").replace(path)
        return path

    with ThreadPoolExecutor(5) as pool:
        pages = list(pool.map(download, range(stats["lo"], stats["hi"] + 1, limit)))
    return pages


def write_parcels(city, pages, expected):
    target = b.DERIVED / f"{city}_parcels.gpkg"
    pending = target.with_name(f"{city}_parcels.pending.gpkg")
    first = True
    counts = {}
    nraw = 0
    # Group pages to reduce GPKG transaction overhead. Class-only output omits parcel identifiers.
    for i in range(0, len(pages), 8):
        fs = []
        for path in pages[i : i + 8]:
            with gzip.open(path, "rt") as inp:
                fs.extend(json.load(inp)["features"])
        nraw += len(fs)
        clean = []
        for f in fs:
            if not f.get("geometry"):
                continue
            c, how = labels(city, f["properties"])
            clean.append(
                {
                    "type": "Feature",
                    "geometry": f["geometry"],
                    "properties": {"ownership_class": c, "basis": how},
                }
            )
        if not clean:
            continue
        g = b.polygon_frame(gpd.GeoDataFrame.from_features(clean, crs=4326))
        g = g[~g.geometry.is_empty]
        if g.empty:
            continue
        for c, n in g.ownership_class.value_counts().items():
            counts[c] = counts.get(c, 0) + int(n)
        g.to_file(
            pending,
            layer="parcels",
            driver="GPKG",
            index=False,
            geometry_type="MultiPolygon",
            promote_to_multi=True,
            mode="w" if first else "a",
        )
        first = False
    if first:
        raise RuntimeError(f"No mapped polygons for {city}")
    if nraw != expected:
        raise ValueError(f"{city}: expected {expected} source features, retrieved {nraw}")
    pending.replace(target)
    return {"snapshot_records": nraw, "polygon_parts": counts}


def run(city, bbox):
    b.space_check(500_000_000)
    source, url, fields, where, limit = SERVICES[city]
    pages = (
        read_philadelphia(city, url, limit)
        if city == "4260000"
        else read_pages(city, bbox, source, url, fields, where, limit)
    )
    directory = folder(city)
    selection = json.loads((directory / "selection.json").read_text())
    expected = selection["n"] if city == "4260000" else len(selection["ids"])
    stats = write_parcels(city, pages, expected)
    (directory / "coverage.json").write_text(json.dumps(stats, indent=2) + "\n")
    describe_selection = (
        "original citywide object-ID range and total"
        if city == "4260000"
        else "original feature IDs and bounding envelope"
    )
    b.manifest(
        directory,
        source,
        source,
        url,
        "live service snapshot; dates in file manifest",
        b.TERMS[city],
        "Attributes requested: "
        + fields
        + " (plus object ID and geometry). selection.json records "
        + describe_selection
        + ". Ownership basis is recorded per polygon; private land use is an inference. Unknown includes exempt, mixed and non-specific lots. See code/21c-parcel-ownership.py for rules.",
    )
    print("COMPLETE", city, stats, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cities", nargs="+", choices=SERVICES, default=list(SERVICES))
    args = ap.parse_args()
    bounds = b.envelopes()
    b.DERIVED.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        futures = {c: pool.submit(run, c, bounds[c]) for c in args.cities}
        failed = []
        for c, f in futures.items():
            try:
                f.result()
            except Exception as e:
                print("FAILED", c, repr(e), flush=True)
                failed.append(c)
    if failed:
        raise RuntimeError("Failed: " + ",".join(failed))
