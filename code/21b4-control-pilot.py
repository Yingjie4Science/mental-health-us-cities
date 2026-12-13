"""Offline B-public recut. One mutually exclusive ownership assignment per 5 m sample."""
from importlib import import_module
from pathlib import Path
import gzip
import hashlib
import json

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from affine import Affine
from rasterio.features import rasterize
from rasterio.windows import Window, bounds, transform
from shapely.geometry import box

base = import_module("21a-opportunity-land")
pub = import_module("21b-public-land")
parcels = import_module("21c-parcel-ownership")
io = base.io
categories = [
    "unknown", "exempt_unresolved", "private_nonresidential", "private_residential",
    "public_other_gov", "public_city", "school", "public_row", "public_local_unresolved"
]
metrics = ["local_city", "pad_city", "both_city", "row_mask"]
codes = np.array(base.CLASSES)
main = [21, 31, 52, 71]
folder = pub.DERIVED
idx = {name:i for i,name in enumerate(categories)}


def projected(frame):
    frame = frame[["ownership_class","geometry"]].copy()
    frame["label"] = frame.ownership_class.map(idx)
    assert frame.label.notna().all()
    return frame.sort_values("label",kind="stable").to_crs(5070)


def exemptions(city):
    if city not in ("3651000","2507000"):
        return []
    features = []
    for path in sorted(parcels.folder(city).glob("*.geojson.gz")):
        with gzip.open(path) as src:
            for feature in json.load(src)["features"]:
                p = feature["properties"]
                if city == "3651000":
                    flag = (float(p.get("AssessTot") or 0)>0 and
                            float(p.get("ExemptTot") or 0)>=float(p["AssessTot"]))
                else:
                    flag = p.get("lu")=="E"
                if flag and feature["geometry"] and parcels.labels(city,p)[0]=="unknown":
                    features.append(dict(feature,properties={"ownership_class":"exempt_unresolved"}))
    assert features
    return [pub.polygon_frame(gpd.GeoDataFrame.from_features(features,crs=4326))]


def layers(city):
    path = pub.FOLDER/f"{city}.geojsonl.gz"
    assert hashlib.sha256(path.read_bytes()).hexdigest() in (pub.FOLDER/"MANIFEST.md").read_text()
    with gzip.open(path) as src:
        pad = gpd.GeoDataFrame.from_features([json.loads(x) for x in src],crs=4326)
    pad["ownership_class"] = np.select(
        [pad.Own_Type.eq("LOC") & pad.Own_Name.eq("CITY"),
         pad.Own_Type.eq("LOC") & ~pad.Own_Name.eq("CNTY")],
        ["public_city","public_local_unresolved"],default="public_other_gov")
    pad = pub.polygon_frame(pad)
    tax = gpd.read_file(folder/f"{city}_parcels.gpkg",columns=["ownership_class"])
    items = [tax[tax.ownership_class!="unknown"].to_crs(4326), *exemptions(city)]
    if city == "0667000":
        raw = Path("data/external/san_francisco_fsr_city_lands/public_polygons.geojson.gz")
        with gzip.open(raw) as src:
            local = gpd.GeoDataFrame.from_features(json.load(src)["features"],crs=4326)
        local = local[~local.department_name.fillna("").isin(["","Non-City"])].copy()
        local["ownership_class"] = np.select(
            [local.department_name.isin(["School District (SFUSD)","City College"]),
             local.department_name.isin(["San Francisco Housing Authority",
                                         "Community Investment and Infrastructure",
                                         "Treasure Island Development Authority"])],
            ["school","public_other_gov"],default="public_city")
        local = pub.polygon_frame(local)
    else:
        local = gpd.read_file(folder/f"{city}_public.gpkg")
        local = local[local.source!="PAD-US 4.1 fee"].copy()
        local["ownership_class"] = local.ownership_class.replace(
            {"public_park":"public_city","public_institutional":"school"})
    items.append(local[["geometry","ownership_class"]].to_crs(4326))
    row = folder/f"{city}_row.gpkg"
    if row.exists():
        items.append(gpd.read_file(row,columns=["ownership_class"]).to_crs(4326))
    return projected(pd.concat(items,ignore_index=True)), projected(pad)


def overlay(city,keys):
    local,pad = layers(city)
    dims = (len(keys)+1,len(codes))
    area = np.zeros((*dims,len(categories)),dtype=np.int64)
    comp = np.zeros((*dims,len(metrics)),dtype=np.int64)
    with rasterio.open(base.GRID/f"{city}.tif") as src:
        assert src.crs.to_epsg()==5070
        for r in range(0,src.height,128):
            for c in range(0,src.width,128):
                w = Window(c,r,min(128,src.width-c),min(128,src.height-r))
                lc,t = src.read(window=w)
                mask = (t>0)&np.isin(lc,codes)
                if not mask.any():
                    continue
                extent = box(*bounds(w,src.transform))
                affine = transform(w,src.transform)*Affine.scale(1/6)
                shape = (lc.shape[0]*6,lc.shape[1]*6)

                def burn(layer):
                    sub = layer.iloc[np.sort(layer.sindex.query(extent))]
                    if sub.empty:
                        return np.zeros(shape,dtype=np.uint8)
                    return rasterize(zip(sub.geometry,sub.label),out_shape=shape,
                                     transform=affine,dtype="uint8")

                a,b = burn(local), burn(pad)
                row = a==idx["public_row"]
                loc = a==idx["public_city"]
                national = (b==idx["public_city"]) & ~row
                # Local government and school determinations take precedence over PAD.
                final = np.where((a<idx["public_other_gov"]) & (b>0),b,a)
                group = t.astype("int64")*len(codes)+np.searchsorted(codes,lc)
                def sampled(arr):
                    return arr.reshape(lc.shape[0],6,lc.shape[1],6).transpose(0,2,1,3)[mask].reshape(-1)
                selected = np.repeat(group[mask],36)
                area += np.bincount(selected*len(categories)+sampled(final),
                                    minlength=area.size).reshape(area.shape)
                for i,flag in enumerate([loc,national,loc&national,row]):
                    comp[:,:,i] += np.bincount(selected[sampled(flag)],minlength=np.prod(dims)).reshape(dims)
    ix = pd.MultiIndex.from_product([keys.tract_geoid,codes],names=["tract_geoid","nlcd_class"])
    frame = pd.DataFrame(np.column_stack([area[1:].reshape(len(ix),-1),comp[1:].reshape(len(ix),-1)])*25,
                         columns=categories+metrics,index=ix).reset_index()
    frame["city_geoid"] = city
    frame.loc[frame.tract_geoid.isin(keys.loc[keys.n_valid_pixels==0,"tract_geoid"]),categories+metrics]=np.nan
    frame["gross"] = frame[categories].sum(axis=1,min_count=1)
    np.testing.assert_allclose(frame.gross.values,keys[[f"area_nlcd{x}_m2" for x in codes]].values.ravel(),
                               rtol=0,atol=0,equal_nan=True)
    print(city,len(frame),flush=True)
    return frame


def publish(df):
    ids = ["tract_geoid","city_geoid","nlcd_class"]
    long = df.melt(id_vars=ids,value_vars=categories,var_name="ownership_class",value_name="area_m2")
    specs = dict(base.KEYS,nlcd_class=("integer","code","Gross opportunity class","B1 NLCD 2021"),
                 ownership_class=("string","class","City including city parks, school, ROW, other government, unresolved local, private proxy, exempt unresolved or unknown. No mapped ROW is zero mapped evidence only.","B-public report, 21b4"),
                 area_m2=("number","m²","5 m centre allocation. Missing for no B1 cells.","B1 and revised B2–B4"))
    io.table("tract_opportunity_land_by_ownership_pilot",long,specs)
    data = df[ids+metrics+["gross"]].copy()
    data["special98"] = data.tract_geoid.str[5:7]=="98"
    defs = dict(base.KEYS,nlcd_class=specs["nlcd_class"])
    for k,v in zip(metrics+["gross"],["Municipal from local sources alone","PAD-US LOC/CITY outside mapped ROW",
            "Intersection of local and PAD city","Mapped ROW","All opportunity samples"]):
        defs[k]=("number","m²",v+". Zero means no evidence, NA for no cells.","B-public 5 m overlay")
    defs["special98"]=("boolean","flag","Tract number begins 98","GEOID digits 6–7")
    io.table("tract_ownership_pad_check_pilot",data,defs)
    city = {}
    specs = {"city_geoid":base.KEYS["city_geoid"]}
    for k in ["main",*codes]:
        sub = df[df.nlcd_class.isin(main if k=="main" else [k])]
        totals = sub.groupby("city_geoid")[categories+["gross"]].sum(min_count=1)
        suffix = "main" if k=="main" else f"nlcd{k}"
        city["opportunity_m2_"+suffix] = totals.gross
        specs["opportunity_m2_"+suffix]=("number","m²","Gross area "+suffix,"B1, main = 21/31/52/71")
        for label in categories:
            field = label+"_share_"+suffix
            city[field] = totals[label]/totals.gross.replace(0,np.nan)
            if label=="public_row":
                city[field] = city[field].mask(city[field].index.isin(["4260000","4159000"]))
            specs[field]=("number","fraction",label+" / gross "+suffix+". NA if zero denominator or no ROW file.","21b4 mapped evidence, main = 21/31/52/71")
    io.table("city_opportunity_land_by_ownership_pilot",pd.DataFrame(city).reset_index(),specs)


if __name__=="__main__":
    pub.space_check(150_000_000)
    keys = pd.read_csv(io.OUT/"tract_opportunity_land_pilot.csv",dtype={"city_geoid":str,"tract_geoid":str})
    assert set(keys.city_geoid)==set(base.PILOTS)
    parts = [overlay(c,g.sort_values("tract_geoid")) for c,g in keys.groupby("city_geoid")]
    publish(pd.concat(parts,ignore_index=True))


def report_tables():
    """Print tables for the dated report, from the published files alone."""
    dtype = {"city_geoid":str,"tract_geoid":str}
    lookup = pd.read_csv(io.CITIES,dtype=str).set_index("city_geoid").city_name
    ownership = pd.read_csv(io.OUT/"tract_opportunity_land_by_ownership_pilot.csv",dtype=dtype)
    check = pd.read_csv(io.OUT/"tract_ownership_pad_check_pilot.csv",dtype=dtype)
    assert len(ownership)==len(check)*len(categories)
    assert not ownership.duplicated(["city_geoid","tract_geoid","nlcd_class","ownership_class"]).any()
    own = ownership[ownership.nlcd_class.isin(main)].groupby(
        ["city_geoid","tract_geoid","ownership_class"]).area_m2.sum(min_count=1).unstack()
    comp = check[check.nlcd_class.isin(main)].groupby(["city_geoid","tract_geoid"])[metrics+["gross"]].sum(min_count=1)
    np.testing.assert_allclose(own.sum(axis=1,min_count=1),comp.gross)
    both = own.join(comp)
    print(f"\n### Control shares\n\n{len(both):,} memberships. {comp.gross.isna().sum()} without valid cells. "
          "Percent of gross NLCD 21, 31, 52 and 71 area. NA means no ROW file. "
          "Residual combines unknown, exempt and unresolved local government. Private includes use proxies.\n")
    print("|City|km²|City|School|Other gov|ROW|Private|Residual|Exempt subset|Largest unknown tract (km²)|")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for c,g in both.groupby(level=0):
        total = g.sum()
        p = total/total.gross*100
        row = "NA" if c in ["4159000","4260000"] else f"{p.public_row:.2f}"
        print(f"|{lookup[c]}|{total.gross/1e6:.2f}|{p.public_city:.2f}|{p.school:.2f}|{p.public_other_gov:.2f}|{row}"
              f"|{p.private_residential+p.private_nonresidential:.2f}|{p.unknown+p.exempt_unresolved+p.public_local_unresolved:.2f}"
              f"|{p.exempt_unresolved:.2f}|{g.unknown.idxmax()[1]} ({g.unknown.max()/1e6:.2f})|")
    print("\n### Reproduction check\n\nAll entries except the last two columns use the same gross denominator (%). "
          "Recall is intersection divided by independent local municipal evidence. The final column is PAD minus local in percentage points "
          "after excluding 98xxxx tracts and recomputing the denominator. DC lacks a local general city class.\n")
    print("|City|Local only|PAD only method|Joint area|Local missed|PAD unconfirmed|Recall %|Δ excluding 98xxxx|")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for c,g in both.groupby(level=0):
        p = g.sum()/g.gross.sum()*100
        q = g[g.index.get_level_values(1).str[5:7]!="98"].sum()
        if not p.local_city:
            print(f"|{lookup[c]}|NA|{p.pad_city:.2f}|NA|NA|NA|NA|NA|")
            continue
        print(f"|{lookup[c]}|{p.local_city:.2f}|{p.pad_city:.2f}|{p.both_city:.2f}|{p.local_city-p.both_city:.2f}"
              f"|{p.pad_city-p.both_city:.2f}|{100*p.both_city/p.local_city:.1f}|{100*(q.pad_city-q.local_city)/q.gross:+.2f}|")


    print("\n### Standalone PAD versus revised pilot\n\nShares in percent using mapped streets in both arms. "
          "PAD omits the local school correction because the national proxy lacks those labels. "
          "The combined reference includes PAD itself, so agreement here is an optimistic test.\n")
    print("|City|Pilot|PAD|Pilot excluding 98xxxx|PAD excluding 98xxxx|")
    print("|---|---:|---:|---:|---:|")
    for c,g in both.groupby(level=0):
        row = [lookup[c]]
        for sub in (g,g[g.index.get_level_values(1).str[5:7]!="98"]):
            row.extend(f"{100*sub[k].sum()/sub.gross.sum():.2f}" for k in ["public_city","pad_city"])
        print("|"+"|".join(row)+"|")


if __name__=="__main__":
    report_tables()
