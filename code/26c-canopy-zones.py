"""Reconstruct model-grid statistics and independent native-grid product comparisons."""
from pathlib import Path
import importlib
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio as rio
from rasterio.features import rasterize
from rasterio.warp import reproject, Resampling
from rasterio.windows import from_bounds

inv = importlib.import_module("26a-canopy-inventory")
base = importlib.import_module("20b-observed-canopy-change")
windows = importlib.import_module("26b-nlcd-windows").folder
ids = ["city_geoid","tract_geoid"]
def read(path):
    return pd.read_csv(path, dtype={k:str for k in ids})

def zones(g, ds):
    return rasterize(((geom,i+1) for i,geom in enumerate(g.to_crs(ds.crs).geometry.make_valid())),
                     out_shape=ds.shape, transform=ds.transform, dtype="int32")

def measure(g, city, native):
    result = pd.DataFrame({"tract_geoid":g.index, "city_geoid":city})
    result["aland_m2"] = g.ALAND.values
    result["awater_m2"] = g.AWATER.values
    def count(mask, values=None):
        return np.bincount(z[mask], None if values is None else values[mask], minlength=len(g)+1)[1:]
    def mean(mask, values):
        return count(mask,values)/np.where(count(mask)>0,count(mask),np.nan)
    with rio.open(inv.tree(city)) as src:
        x = src.read(1)
        z = zones(g,src)
        result["input_native"] = mean(x<=100,x)
        result["native_n"] = count(x<=100)
        if native:
            with rio.open(windows/f"{city}_2021.tif") as nl, rio.open(base.ROOT/f"{city}_2021.tif") as sc:
                z = zones(g,nl)
                a = nl.read(1)
                b = sc.read(1)
                valid = (a<=100)&(b<=100)
                result["science_n"] = count(b<=100)
                result["nlcd_tcc_2021"] = mean(valid,a)
                result["paired_science"] = mean(valid,b)
                result["paired_n"] = count(valid)
                result["nlcd_zero_science_positive"] = count(valid & (a==0) & (b>0))
                orig = src.read(1,window=from_bounds(*nl.bounds,transform=src.transform),boundless=True,fill_value=255)
                match = valid & (orig<=100)
                assert src.crs==nl.crs and src.window_transform(from_bounds(*nl.bounds,transform=src.transform).round_offsets()).almost_equals(nl.transform)
                assert np.allclose(mean(b<=100,b), g["expected"].values)
                result["common_n"] = count(match)
                result["different_n"] = count(match & (orig!=a))
                with rio.open(windows.parent/"nlcd_tcc_g_city_windows"/nl.name.split("/")[-1]) as other:
                    newer = other.read(1)
                    assert other.transform == nl.transform
                    result["v6_different_n"] = count(match & (newer<=100) & (newer!=orig))
                    result["nlcd_v6"] = mean(valid & (newer<=100),newer)
                    result["v6_missing_n"] = count(valid & (newer>100))
                result["common_input"] = mean(match,orig)
                result["common_nlcd"] = mean(match,a)
                result["common_science"] = mean(match,b)
        with rio.open(inv.root/f"NLCD_by_city_full/NLCD_full_{city}.tif") as lc:
            z = zones(g,lc)
            cover = lc.read(1)
            good = (cover>0)&(cover<100)
            result["lc_n"] = count(good)
            forest = np.isin(cover,[41,42,43])
            result["forest_n"] = count(forest)
            result["water_n"] = count(cover==11)
            for method in ("nearest",):
                v = np.full(lc.shape,-1,dtype="float32")
                reproject(x,v,src_transform=src.transform,src_crs=src.crs,src_nodata=255,
                          dst_transform=lc.transform,dst_crs=lc.crs,dst_nodata=-1,
                          resampling=Resampling[method])
                mask = good & (v>=0)
                adj = np.where(forest,100,np.maximum(v,0))
                result["adj_zero"] = mean(good,adj)
                result["adj_valid"] = mean(mask,adj)
                result["adj_land"] = mean(good & (cover!=11),adj)
                result[method] = mean(mask,v)
                result[method+"_n"] = count(mask)
                result[method+"_zero"] = mean(good,np.maximum(v,0))
                result[method+"_land"] = mean(mask & (cover!=11),v)
                result[method+"_water_n"] = count(mask & (cover==11))
    return result

def main():
    path = inv.root.parent/"shp/cb_2020_us_tract_500k/cb_2020_us_tract_500k.shp"
    g = gpd.read_file(path,columns=["GEOID","ALAND","AWATER"]).set_index("GEOID")
    source = next((inv.root/"Cost_NDVI_TCCAdjusted_LowFirst_withDC_PDfix_TCCcap_PopFix_20261110/V1/abs10pp/PD_Results").glob("results*_a_*csv"))
    m = pd.read_csv(source,dtype={"city":str,"GEOID":str}).rename(columns={"city":"city_geoid","GEOID":"tract_geoid","current_tcc":"model_current_tcc"})
    df = inv.keys.merge(m[ids+["model_current_tcc","n_valid_pixels","total_area_m2","pct_nlcd11"]],on=ids,validate="1:1")
    df = df.merge(read(inv.out/"tract_canopy_change_tcc.csv")[ids+["tcc_2021","tract_geometry_m2"]],on=ids,validate="1:1")
    df = df.rename(columns={"tcc_2021":"science_tcc_2021"})
    results=[]
    for city, group in df.groupby("city_geoid"):
        results.append(measure(g.loc[group.tract_geoid].assign(expected=group.science_tcc_2021.values),city,True))
    df = df.merge(pd.concat(results),on=ids,validate="1:1")
    assert len(df)==14424
    df.to_csv(inv.out/"canopy_g_zones.csv",index=False,na_rep="NA")

if __name__=="__main__":
    main()
