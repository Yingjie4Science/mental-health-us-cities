"""Tabulate 2021 NLCD cells in the study tracts inside each pilot municipality."""
from datetime import datetime
import hashlib
from importlib import import_module
from pathlib import Path
import shutil
import subprocess

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from shapely import make_valid

io = import_module("22_funding_io")
PILOTS = ("3651000","4260000","1150000","2507000","0820000","4805000","4159000","0667000")
CLASSES = (21,22,31,52,71,81,82,90,95)
GRID = Path("data/derived/opportunity_land_grids_pilot")
RAW = Path("data/external/task_b_nlcd_2021_pilot")
URL = "https://www.mrlc.gov/data/nlcd-2021-land-cover-conus"
CENSUS = "https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.2020.html"
KEYS = {"city_geoid":("string","GEOID","2020 Census place","study_cities_73.csv"),
        "tract_geoid":("string","GEOID","2020 Census tract","study_tracts.csv")}
def shared_root():
    import os
    val = os.getenv("INVEST_SHARED_DRIVE")
    if not val:
        val = next(l.split("=",1)[1].strip().strip('"') for l in Path(".Renviron").read_text().splitlines() if l.startswith("INVEST_SHARED_DRIVE="))
    p = Path(val)
    return p if (p/"City500").exists() else p/"invest-health"

def model_path(root,v):
    stem="Cost_NDVI_TCCAdjusted_LowFirst_withDC_PDfix_TCCcap_PopFix_20261110"
    return root/"City500"/stem/v/"abs10pp/PD_Results"/f"results_with_pd_{v.lower()}_abs10pp_a_20261110_165947_PDfix_TCCcap_PopFix.csv"

def main():
    root=shared_root()
    subprocess.run(["df","-h","."],check=True)
    if shutil.disk_usage(".").free < 10_000_000_000 + 400_000_000:
        raise RuntimeError("Insufficient free disk for Census source access and 8 city grids.")
    RAW.mkdir(parents=True,exist_ok=True)
    GRID.mkdir(parents=True,exist_ok=True)
    pairs=pd.read_csv(io.TRACTS,dtype=str)
    study=pd.read_csv(io.CITIES,dtype=str)
    assert set(PILOTS)<=set(study.city_geoid)
    places_path=root/"shp/cb_2020_us_place_500k/cb_2020_us_place_500k.shp"
    tracts_path=root/"shp/cb_2020_us_tract_500k/cb_2020_us_tract_500k.shp"
    places=gpd.read_file(places_path,columns=["GEOID"],where="GEOID IN ("+",".join(repr(c) for c in PILOTS)+")").set_index("GEOID")
    tables=[]
    manifests=["# NLCD 2021 land cover, pilot city inputs","",
        "Publisher USGS/MRLC. US government data. Project city extracts from City500/NLCD_by_city_full. The project methods identify 2021. The tiles have no independent vintage tag. Native 30 m EPSG:5070. The zero outside the source mask is excluded.",
        "",f"Product {URL}. Census cartographic boundaries, 2020, 1:500,000, {CENSUS}.",
        "","| City input | Bytes | SHA-256 | Access time (local snapshot creation) | Retrieved by |","|---|---:|---|---|---|"]
    for city in PILOTS:
        filename=f"NLCD_full_{city}.tif"
        path=RAW/filename
        if not path.exists():
            shutil.copyfile(root/"City500/NLCD_by_city_full"/filename,path)
        ts=datetime.fromtimestamp(getattr(path.stat(),"st_birthtime",path.stat().st_mtime)).astimezone().isoformat(timespec="seconds")
        manifests.append(f"| {filename} | {path.stat().st_size} | {hashlib.sha256(path.read_bytes()).hexdigest()} | {ts} | Codex Desktop / unknown (not shown by tool) |")
        keys=pairs.loc[pairs.city_geoid==city].sort_values("tract_geoid").reset_index(drop=True)
        boundary=places.loc[[city]]
        tr=gpd.read_file(tracts_path,bbox=tuple(boundary.to_crs(4269).total_bounds),columns=["GEOID"]).set_index("GEOID")
        with rasterio.open(path) as ds:
            lc=ds.read(1)
            assert ds.res==(30,30) and ds.crs.to_epsg()==5070
            boundary=make_valid(boundary.to_crs(ds.crs).geometry.iloc[0])
            gs=tr.to_crs(ds.crs).reindex(keys.tract_geoid).geometry.make_valid()
            pieces=gs.intersection(boundary)
            shapes=[(g,i+1) for i,g in enumerate(pieces) if g is not None and not g.is_empty and g.area>0]
            ids=rasterize(shapes,out_shape=lc.shape,transform=ds.transform,dtype="uint16")
            meta=ds.profile.copy()
            meta.update(dtype="uint16",count=2,nodata=0,compress="deflate")
            with rasterio.open(GRID/f"{city}.tif","w",**meta) as out:
                out.write(np.where(ids>0,lc,0).astype("uint16"),1)
                out.write(ids,2)
                out.set_band_description(1,"NLCD 2021 (0 outside usable mask)")
                out.set_band_description(2,"1-based row index of city keys sorted by tract_geoid")
            counts=lambda mask: np.bincount(ids[mask],minlength=len(keys)+1)[1:]
            keys["n_valid_pixels"]=counts(lc!=0)
            for cls in CLASSES:
                values=(counts(lc==cls)*900).astype(float)
                values[keys.n_valid_pixels==0]=np.nan
                keys[f"area_nlcd{cls}_m2"]=values
            tables.append(keys)
    df=pd.concat(tables,ignore_index=True)
    specs=dict(KEYS,n_valid_pixels=("integer","cells","Cells with nonzero NLCD in city–tract intersection","city raster"))
    specs.update({f"area_nlcd{c}_m2":("number","m²",f"Gross area of NLCD {c}. Missing if no valid cells.","30 m cell centres × 900 m²") for c in CLASSES})
    io.table("tract_opportunity_land_pilot",df,specs)
    (RAW/"MANIFEST.md").write_text("\n".join(manifests)+"\n")
    print(df.groupby("city_geoid").n_valid_pixels.agg(["size",lambda x:(x>0).sum(),"sum"]))
if __name__=="__main__":
    main()
