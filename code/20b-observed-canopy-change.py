"""USFS Science TCC 2025-6. Read city windows inside uncompressed ZIP members by HTTP range."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from importlib import import_module
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import time

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import requests
from rasterio.features import rasterize, geometry_window

io=import_module("22_funding_io")
YEARS=(2011,2016,2021,2025)
ROOT=Path("data/external/usfs_science_tcc_v2025_6_city_windows")
SOURCE="https://data.fs.usda.gov/geodata/rastergateway/treecanopycover/"
ENV=dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_HTTP_TIMEOUT="60",
         GDAL_HTTP_MAX_RETRY="2",GDAL_HTTP_RETRY_DELAY="1",CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".zip")
def shared():
    value=os.getenv("INVEST_SHARED_DRIVE")
    if not value:
        value=next(l.split("=",1)[1].strip().strip('"') for l in Path(".Renviron").read_text().splitlines() if l.startswith("INVEST_SHARED_DRIVE="))
    p=Path(value)
    return p if (p/"City500").exists() else p/"invest-health"
def url(year):
    return SOURCE+f"docs/v2025-6/science_tcc_conus_{year}_v2025-6_wgs84.zip"
def member(year):
    # The publisher uses ZIP64 STORED members. Parsing their header gives GDAL
    # direct random access to the internally tiled BigTIFF, without inflating a ZIP.
    with requests.get(url(year),headers={"Range":"bytes=0-16383","Accept-Encoding":"identity"},
                      stream=True,timeout=(15,30)) as r:
        if r.status_code!=206 or not r.headers["Content-Range"].startswith("bytes 0-"):
            raise ValueError("Server did not promise a bounded byte range.")
        b=r.raw.read(16384)
    n,e=struct.unpack_from("<HH",b,26)
    assert b[:4]==b"PK\x03\x04" and struct.unpack_from("<H",b,8)[0]==0
    assert b[30:30+n].decode()==f"science_tcc_conus_wgs84_v2025-6_{year}0101_{year}1231.tif"
    extra=b[30+n:30+n+e]
    assert struct.unpack_from("<HH",extra)==(1,16)
    size,stored=struct.unpack_from("<QQ",extra,4)
    assert size==stored
    return f"/vsisubfile/{30+n+e}_{size},/vsicurl/{url(year)}"
def space(bytes_needed):
    subprocess.run(["df","-h","."],check=True,stdout=subprocess.DEVNULL)
    if shutil.disk_usage(".").free-bytes_needed<10_000_000_000:
        raise RuntimeError("10 GB disk reserve would be breached")
def snapshot(city,year,uri,geoms):
    path=ROOT/f"{city}_{year}.tif"
    if path.exists(): return
    for attempt in range(3):
        try:
            with rasterio.Env(**ENV),rasterio.open(uri) as ds:
                win=geometry_window(ds,geoms)
                shape=int(win.height),int(win.width)
                space(np.prod(shape)*2+1_000_000)
                tr=ds.window_transform(win)
                mask=rasterize(((g,1) for g in geoms),out_shape=shape,transform=tr,dtype="uint8")
                # Only fetch tiles overlapping the selected study tracts.
                data=np.full(shape,255,dtype="uint8")
                from rasterio.windows import Window
                tile=1024
                for i in range(0,shape[0],tile):
                    for j in range(0,shape[1],tile):
                        sel=np.s_[i:i+tile,j:j+tile]
                        m=mask[sel]
                        if not m.any(): continue
                        w=Window(win.col_off+j,win.row_off+i,m.shape[1],m.shape[0])
                        block=ds.read(1,window=w)
                        data[sel]=np.where(m & (block<=100),block,255)
                tmp=path.with_suffix(".pending.tif")
                with rasterio.open(tmp,"w",driver="GTiff",width=shape[1],height=shape[0],count=1,dtype="uint8",
                                   compress="deflate",tiled=True,nodata=255,crs=ds.crs,transform=tr) as out:
                    out.write(data,1)
                    out.update_tags(year=year,source_url=url(year),product="USFS Science TCC v2025-6")
                tmp.replace(path)
            return
        except (rasterio.errors.RasterioIOError,requests.RequestException):
            if attempt==2:raise
            time.sleep(attempt+1)
def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    keys=pd.read_csv(io.TRACTS,dtype=str)
    assert not keys.duplicated().any()
    loc=shared()
    shp=loc/"shp/cb_2020_us_tract_500k/cb_2020_us_tract_500k.shp"
    space(250_000_000)
    geoms=gpd.read_file(shp,columns=["GEOID"]).set_index("GEOID").loc[keys.tract_geoid.unique()]
    cached=next(ROOT.glob("[0-9]*_[0-9][0-9][0-9][0-9].tif"),None)
    probe=cached if cached is not None else member(YEARS[0])
    with rasterio.Env(**ENV),rasterio.open(probe) as ds:
        geoms=geoms.to_crs(ds.crs)
        geoms.geometry=geoms.geometry.make_valid()
        groups={c:geoms.loc[p.tract_geoid] for c,p in keys.groupby("city_geoid")}
        sizes=[geometry_window(ds,g.geometry,boundless=True) for g in groups.values()]
        estimate=sum(w.width*w.height for w in sizes)*len(YEARS)
        if estimate>3_500_000_000:raise ValueError("Window budget exceeded")
        print("Uncompressed city window estimate bytes",estimate,flush=True)
        space(estimate+400_000_000)
    jobs=[(c,y) for c in groups for y in YEARS if not (ROOT/f"{c}_{y}.tif").exists()]
    uris={y:member(y) for y in sorted({y for _,y in jobs})}
    failures=[]
    with ThreadPoolExecutor(max_workers=10) as pool:
        fs={pool.submit(snapshot,c,y,uris[y],groups[c].geometry):(c,y) for c,y in jobs}
        for i,f in enumerate(as_completed(fs),1):
            try: f.result()
            except Exception as exc:failures.append((fs[f],str(exc)))
            if i%16==0 or i==len(fs):print("window acquisitions",i,"/",len(fs),"errors",len(failures),flush=True)
    if failures:print("Missing snapshots",failures,flush=True)
    frames=[]
    entries=[]
    for city,g in groups.items():
        f=pd.DataFrame({"city_geoid":city,"tract_geoid":g.index,"tract_geometry_m2":g.geometry.area.to_numpy()})
        for year in YEARS:
            path=ROOT/f"{city}_{year}.tif"
            f[f"tcc_{year}"]=np.nan
            f[f"n_pixels_{year}"]=pd.array([pd.NA]*len(f),dtype="Int64")
            if not path.exists():continue
            with rasterio.open(path) as ds:
                z=rasterize(((geom,i+1) for i,geom in enumerate(g.geometry)),out_shape=ds.shape,transform=ds.transform,dtype="int32")
                v=ds.read(1);valid=(v<=100)&(z>0)
                count=np.bincount(z[valid],minlength=len(g)+1)[1:]
                total=np.bincount(z[valid],weights=v[valid],minlength=len(g)+1)[1:]
                f[f"n_pixels_{year}"]=count
                f[f"tcc_{year}"]=np.divide(total,count,out=np.full(len(g),np.nan),where=count>0)
            ts=datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")
            entries.append(f"| {path.name} | {path.stat().st_size} | {hashlib.sha256(path.read_bytes()).hexdigest()} | {url(year)} | {ts} | Codex Desktop / unknown (not shown by tool) |")
        frames.append(f)
    df=pd.concat(frames,ignore_index=True)
    yr=np.asarray(YEARS,dtype=float)
    df["slope_pp_per_yr"]=df[[f"tcc_{y}" for y in YEARS]].to_numpy()@(yr-yr.mean())/sum((yr-yr.mean())**2)
    df["n_pixels"]=df.n_pixels_2025
    df["notes"]=np.where(df.slope_pp_per_yr.isna(),"Incomplete four-year valid TCC coverage; missing estimates excluded.","Four valid years; full study tract.")
    defs={"tract_geoid":("string","GEOID","2020 Census tract","study_tracts.csv"),"city_geoid":("string","GEOID","Study place membership","study_tracts.csv")}
    for y in YEARS:
        defs[f"tcc_{y}"]=("number","% cover",f"Unweighted mean of valid 30 m cell centres in entire 2020 tract, {y}","USFS Science TCC v2025-6 band 1")
        defs[f"n_pixels_{y}"]=("integer","cells",f"Valid values 0–100 in tract in {y}; NA if city snapshot missing.","Native equal-area cells")
    defs.update(tract_geometry_m2=("number","m²","Full cartographic tract area including water","2020 Census CB 1:500,000 projected to USFS grid"),
                slope_pp_per_yr=("number","pp/year","OLS through all four specific years, missing if any mean missing","TCC year means"),
                n_pixels=("integer","cells","Latest-year valid count","n_pixels_2025"),notes=("string","—","Coverage note","derived"))
    io.table("tract_canopy_change_tcc",df,defs)
    out=[]
    for city,g in df.groupby("city_geoid"):
        row={"city_geoid":city,"n_study_tracts":len(g),"n_slope_tracts":g.slope_pp_per_yr.count()}
        for k in [f"tcc_{y}" for y in YEARS]+["slope_pp_per_yr"]:
            sub=g[g[k].notna()]
            row[k]=np.average(sub[k],weights=sub.tract_geometry_m2) if len(sub) else np.nan
        row["notes"]="Full-tract area weights. Shared tracts enter each listed place. A missing city mean indicates no eligible tracts."
        out.append(row)
    cf=pd.DataFrame(out);spec={"city_geoid":defs["city_geoid"],"n_study_tracts":("integer","tracts","All assigned tracts","study key"),"n_slope_tracts":("integer","tracts","Tracts with four-year slope","tract output")}
    for k in cf.columns[3:-1]:spec[k]=("number","pp/year" if k.startswith("slope") else "%","Full-tract-area weighted mean over estimable tracts","tract_geometry_m2")
    spec["notes"]=defs["notes"];io.table("city_canopy_change_tcc",cf,spec)
    man=["# USFS Science Tree Canopy Cover, CONUS v2025-6","",f"Publisher USDA Forest Service (2026). Annual Science TCC, 30 m; US government data, see use constraints at {SOURCE}.",
         "Read four official ZIP64 archives via byte ranges. Local rasters are masked extracts for the complete 2020 study tracts, grouped by place, and contain no national raster.",
         "","| File | Bytes | SHA-256 | Source | Access time (window completion) | Retrieved by |","|---|---:|---|---|---|---|"]
    (ROOT/"MANIFEST.md").write_text("\n".join(man+entries)+"\n")
    model=loc/"City500/Cost_NDVI_TCCAdjusted_LowFirst_withDC_PDfix_TCCcap_PopFix_20261110/V1/abs10pp/PD_Results/results_with_pd_v1_abs10pp_a_20261110_165947_PDfix_TCCcap_PopFix.csv"
    m=pd.read_csv(model,dtype={"city":str,"GEOID":str},usecols=["city","GEOID","current_tcc"]).rename(columns={"city":"city_geoid","GEOID":"tract_geoid"})
    cmp=df.merge(m,on=["city_geoid","tract_geoid"],validate="one_to_one",how="left")
    for y in YEARS:
        d=cmp[[f"tcc_{y}","current_tcc"]].dropna()
        print(y,len(d),"r",d.iloc[:,0].corr(d.current_tcc),"mean difference", (d.iloc[:,0]-d.current_tcc).mean(),flush=True)
if __name__=="__main__":
    main()
