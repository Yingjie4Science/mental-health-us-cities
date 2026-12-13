"""Partition gross NLCD area into mapped ownership classes and compare both model versions."""
import argparse
from importlib import import_module
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from rasterio.windows import Window, bounds, transform
from affine import Affine

base=import_module("21a-opportunity-land")
io=base.io
# Last eligible overlapping polygon wins. Explicit public areas have priority.
OWN=("unknown","private_nonresidential","private_residential","public_other_gov","public_city",
     "public_institutional","public_park","public_row")
CODES=base.CLASSES
FOLDER=Path("data/derived/ownership_pilot")
SUB=6
TILE=128
def city_overlay(city,keys):
    layers=[]
    for suffix in ("parcels","public","row"):
        path=FOLDER/f"{city}_{suffix}.gpkg"
        if not path.exists() and suffix in ("parcels","public"):
            raise FileNotFoundError(f"Run B2 and B3 before the overlay; missing {path}.")
        if path.exists():
            g=gpd.read_file(path,columns=["ownership_class"]).to_crs(5070)
            if not set(g.ownership_class.dropna()).issubset(OWN):
                raise ValueError(f"Unrecognized classification in {path}: {set(g.ownership_class)-set(OWN)}")
            g["id"]=g.ownership_class.map(dict(zip(OWN,range(len(OWN)))))
            layers.append(g.loc[g.id.gt(0),["id","geometry"]].sort_values("id",kind="stable"))
    cubes=np.zeros((len(keys)+1,len(CODES),len(OWN)),dtype="int64")
    with rasterio.open(base.GRID/f"{city}.tif") as ds:
        for row in range(0,ds.height,TILE):
            for col in range(0,ds.width,TILE):
                win=Window(col,row,min(TILE,ds.width-col),min(TILE,ds.height-row))
                lc,tract=ds.read(window=win)
                active=np.isin(lc,CODES)&(tract>0)
                if not active.any(): continue
                # Burn polygon categories once, in documented priority order.
                from shapely.geometry import box
                extent=box(*bounds(win,ds.transform))
                features=[]
                for layer in layers:
                    indices=np.sort(layer.sindex.query(extent))
                    features.extend((r.geometry,int(r.id)) for r in layer.iloc[indices].itertuples())
                dims=(lc.shape[0]*SUB,lc.shape[1]*SUB)
                fine=rasterize(features,out_shape=dims,transform=transform(win,ds.transform)*Affine.scale(1/SUB),
                               dtype="uint8") if features else np.zeros(dims,dtype="uint8")
                for dr in range(SUB):
                    for dc in range(SUB):
                        idx=(tract[active].astype("int64")*len(CODES)+np.searchsorted(CODES,lc[active]))*len(OWN)+fine[dr::SUB,dc::SUB][active]
                        cubes+=np.bincount(idx,minlength=cubes.size).reshape(cubes.shape)
    ix=pd.MultiIndex.from_product([keys.tract_geoid,CODES,OWN],names=["tract_geoid","nlcd_class","ownership_class"])
    out=pd.DataFrame({"area_m2":cubes[1:].ravel()*25},index=ix).reset_index()
    out.insert(1,"city_geoid",city)
    out.loc[out.tract_geoid.isin(keys.loc[keys.n_valid_pixels==0,"tract_geoid"]),"area_m2"]=np.nan
    summed=out.groupby(["tract_geoid","nlcd_class"]).area_m2.sum(min_count=1).unstack()
    np.testing.assert_allclose(summed.to_numpy(),keys[[f"area_nlcd{c}_m2" for c in CODES]].to_numpy(),rtol=0,atol=0,equal_nan=True)
    return out

def summarize(out):
    sums=out.groupby(["city_geoid","nlcd_class","ownership_class"]).area_m2.sum(min_count=1).unstack()
    num=sums[[x for x in OWN if x.startswith("public_")]].sum(axis=1)
    totals=sums.sum(axis=1)
    city=pd.DataFrame({"public_share":num/totals,"unknown_share":sums.unknown/totals,"opportunity_m2":totals}).unstack()
    city.columns=[f"{k}_nlcd{c}" for k,c in city]
    desc={"public_share":"Mapped public area divided by all gross area; lower bound with incomplete ownership coverage.",
          "unknown_share":"Unclassified ownership divided by gross area, including street gaps without surveyed ROW.","opportunity_m2":"Gross opportunity area; no canopy, roadbed or buildability exclusions."}
    specs={"city_geoid":base.KEYS["city_geoid"]}
    for k,d in desc.items():
        for c in CODES: specs[f"{k}_nlcd{c}"]=("number","m²" if k=="opportunity_m2" else "fraction",f"{d} NLCD {c}.","Sum B4 areas over tracts")
    io.table("city_opportunity_land_by_ownership_pilot",city.reset_index(),specs)
def crosscheck(keys):
    data=[]
    for v in ("V1","V2"):
        m=pd.read_csv(base.model_path(base.shared_root(),v),dtype={"city":str,"GEOID":str}).rename(columns={"city":"city_geoid","GEOID":"tract_geoid"})
        m=keys.merge(m,on=["city_geoid","tract_geoid"],suffixes=("_gross","_converted"),how="left",validate="one_to_one")
        pct_cols=[col for col in m if col.startswith("pct_nlcd")]
        closed=m[pct_cols].sum(axis=1,min_count=1).sub(100).abs().le(.01)
        for c in CODES:
            if v=="V1" and c==22: continue
            k=f"area_nlcd{c}_m2"
            f=m[["city_geoid","tract_geoid"]].copy()
            f["version"]=v
            f["nlcd_class"]=c
            f["pilot_gross_m2"]=m[k+"_gross"]
            f["model_converted_m2"]=m[k+"_converted"]
            pct=m[f"pct_nlcd{c}"]
            f["model_gross_m2"]=pct.mask(pct.isna() & closed,0)*m.total_area_m2/100
            f["gross_minus_converted_m2"]=f.pilot_gross_m2-f.model_converted_m2
            f["gross_minus_model_gross_m2"]=f.pilot_gross_m2-f.model_gross_m2
            data.append(f)
    out=pd.concat(data,ignore_index=True)
    defs={"pilot_gross_m2":"B1 footprint area","model_converted_m2":"Model scenario-converted area, area_nlcd*_m2",
          "model_gross_m2":"pct_nlcd* × total_area_m2 / 100; rounded source percentage; sparse absent classes zero only when row closes to 100% within 0.01 pp",
          "gross_minus_converted_m2":"B1 minus model scenario-converted area","gross_minus_model_gross_m2":"B1 minus reconstructed model gross area"}
    spec=dict(base.KEYS,version=("string","—","Model opportunity version","PopFix +10 pp"),
              nlcd_class=("integer","code","NLCD class eligible in version","project methods"))
    spec.update({c:("number","m²",d,"B1 and PopFix +10 pp V1/V2") for c,d in defs.items()})
    io.table("tract_opportunity_model_crosscheck_pilot",out,spec)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--crosscheck-only",action="store_true")
    args=parser.parse_args()
    keys=pd.read_csv(io.OUT/"tract_opportunity_land_pilot.csv",dtype={"tract_geoid":str,"city_geoid":str})
    crosscheck(keys)
    if not args.crosscheck_only:
        parts=[]
        for city in base.PILOTS:
            parts.append(city_overlay(city,keys.loc[keys.city_geoid==city].sort_values("tract_geoid")))
            print("Completed",city,flush=True)
        out=pd.concat(parts,ignore_index=True)
        spec=dict(base.KEYS,nlcd_class=("integer","code","Gross NLCD opportunity class","NLCD 2021 B1"),
                  ownership_class=("string","category","Mutually exclusive mapped public site or tenure class, private tenure/use or unknown","B2/B3 rules; see report"),
                  area_m2=("number","m²","5 m centre samples per 30 m NLCD cell. Zero if class absent, NA if no valid parent cells.","B1 with B2/B3 polygons"))
        io.table("tract_opportunity_land_by_ownership_pilot",out,spec)
        summarize(out)
