"""Publish comparison, dictionaries and report tables. No model execution."""
from pathlib import Path
import pandas as pd
import numpy as np

out = Path("data/derived")
keys = ["city_geoid", "tract_geoid"]
def read(path):
    return pd.read_csv(path,dtype={k:str for k in keys})

def dictionary(name,df,defs):
    table = [f"# {name}", "", "Read GEOIDs as text. Accessed 2026-12-12. See CODEX_G_report.md for methods, sources and limitations.",
             "", "|Column|Type|Unit|Definition|Source|","|---|---|---|---|---|"]
    for k in df:
        unit, meaning, source = defs[k]
        kind = "string" if k in keys or not pd.api.types.is_numeric_dtype(df[k]) or k=="description" else (
            "integer" if pd.api.types.is_integer_dtype(df[k]) else "number")
        table.append(f"|{k}|{kind}|{unit}|{meaning}|{source}|")
    (out/(name+".md")).write_text("\n".join(table)+"\n")

defs = {"city_geoid":("GEOID","Seven-digit city membership","study_tracts.csv"),
        "tract_geoid":("GEOID","Eleven-digit tract","study_tracts.csv")}
inventory = read(out/"canopy_g_inventory.csv")
for k,meaning in dict(path="Relative to City500",sha256="SHA-256 digest",modified="Local file mtime, ISO 8601",
                      bytes="File length",crs="Projection WKT",transform="Affine matrix in row order",dtype="Band type",
                      nodata="Missing cell code",bands="Band count",description="Band label, NA when absent",
                      minimum="Minimum valid percent",maximum="Maximum valid percent",zeros="Zero cells",ones="One-percent cells",
                      invalid="Cells above 100",tags="Dataset metadata").items():
    unit = "cells" if k in ("zeros","ones","invalid") else "%" if k in ("minimum","maximum") else "bytes" if k=="bytes" else "—"
    defs[k]=(unit,meaning,"treecover GeoTIFF via 26a")
dictionary("canopy_g_inventory",inventory,defs)

df = read(out/"canopy_g_zones.csv")
assert len(df)==14424 and not df.duplicated(keys).any() and df.city_geoid.nunique()==73
m,n,s,t = "model_current_tcc","nlcd_tcc_2021","science_tcc_2021","nlcd_v6"
assert df[[m,n,s,t]].apply(lambda x:x.between(0,100)).all().all()
for k,meaning in [(m,"Reported current_tcc"),("n_valid_pixels","Model denominator"),("total_area_m2","Model pixel area"),
                  ("pct_nlcd11","Reported class 11, NA if absent in result")]:
    defs[k]=("cells" if k=="n_valid_pixels" else "m²" if k=="total_area_m2" else "%",meaning,"PopFix V1 abs10pp")
defs[s]=("%","Science v2025-6, full tract 2021","tract_canopy_change_tcc.tcc_2021")
defs["tract_geometry_m2"]=("m²","Full equal-area tract polygon including water","tract_canopy_change_tcc")
for k in ["aland_m2","awater_m2"]:
    defs[k]=("m²",k.split("_")[0].upper()+" Census attribute","CB 2020 tract 500k")
for k,meaning in dict(science_n="Valid Science",v6_different_n="Unequal delivered and valid NLCD v2025-6 on common cells",input_native="Valid delivered canopy",native_n="Valid delivered",
    nlcd_tcc_2021="NLCD v2023-5 on paired cells",paired_science="Science v2025-6 on paired cells",
    paired_n="Valid in both Science and NLCD v2023-5",nlcd_zero_science_positive="Paired NLCD v2023-5 zero with positive Science",
    common_n="Paired and valid in delivered input",different_n="Unequal delivered and NLCD v2023-5 on common cells",
    nlcd_v6="NLCD v2025-6 where valid on paired cells",v6_missing_n="Paired with invalid NLCD v2025-6",
    common_input="Delivered on common cells",common_nlcd="NLCD v2023-5 on common cells",
    common_science="Science on common cells").items():
    cells=k.endswith("_n") or k=="nlcd_zero_science_positive"
    defs[k]=("cells" if cells else "%",meaning+(" count" if cells else " mean"),"26c native 2021 grid, treecover and USFS windows")
for k,meaning in dict(lc_n="Valid land cover including water",forest_n="Classes 41–43",water_n="Class 11",
    adj_zero="Forest set to 100, remaining missing set to zero",adj_valid="Forest set to 100 on valid canopy only",
    adj_land="As adj_zero excluding water",nearest="Valid canopy only",nearest_n="Valid canopy",
    nearest_zero="Missing canopy counted as zero",nearest_land="Valid canopy excluding class 11",nearest_water_n="Valid canopy on water").items():
    defs[k]=("cells" if k.endswith("_n") else "%",meaning+(" count" if k.endswith("_n") else " mean"),"26c NLCD_full grid, nearest treecover")
dictionary("canopy_g_zones",df,defs)
final = df.drop(columns=["pct_nlcd11"]).copy()
for a,b,label in [(m,n,"model_nlcd"),(n,s,"nlcd_science"),(m,s,"model_science")]:
    final[label+"_pp"] = df[a]-df[b]
    final[label+"_ratio"] = df[a]/df[b].replace(0,np.nan)
    defs[label+"_pp"]=("pp",a+" minus "+b,"26d")
    defs[label+"_ratio"]=("×",a+" divided by "+b,"26d")
final["notes"]=final.apply(lambda row:", ".join(row.index[row.isna()])+" undefined (zero denominator or empty support)" if row.isna().any() else "Complete",axis=1)
defs["notes"]=("—","Missing-value explanation","26d")
name="tract_canopy_baseline_compare"
final.to_csv(out/(name+".csv"),index=False,na_rep="NA")
dictionary(name,final,defs)
df=df.merge(read(out/"city_tree_guide_region.csv")[["city_geoid","city_name","arid_52_71"]],validate="m:1",how="left")
assert df.arid_52_71.notna().all()
lines=["## Computed tables", "", "M = model, N = NLCD v2023-5, L = NLCD v2025-6, S = Science v2025-6. All layers refer to 2021. Within Science bands these are simple tract means (%) and ratios of means. Upper endpoints are inclusive. Interpret the singleton descriptively.","",
       "|S band (%)|Arid|n|M|N|L|S|M/N|N/S|M/S|L/S|M zeros|","|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
def row(labels,values):
    lines.append("|"+"|".join(map(str,labels))+"|"+"|".join(f"{x:.3f}" for x in values)+"|")
bands=pd.cut(df[s],[0,2.5,5,10,20,100],include_lowest=True,labels=["0–2.5",">2.5–5",">5–10",">10–20",">20–100"])
for (band,arid),g in df.groupby([bands,"arid_52_71"],observed=True):
    a,b,c,d=g[[m,n,t,s]].mean()
    row([band,arid,len(g)],[a,b,c,d,a/b,b/d,a/d,c/d])
    lines[-1]+=str((g[m]==0).sum())+"|"
lines+=["","### Full-tract area weighted means","", "Weights are tract_geometry_m2 for all columns including M. Each city membership counts once. These describe the study, not US land area. The last three columns are signed percentage point differences.","",
        "|Place|ID|n|M|N|L|S|M−N|N−S|M−S|","|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
for city,g in [("All",df),*df.groupby("city_geoid")]:
    a,b,c,d=np.average(g[[m,n,t,s]],axis=0,weights=g.tract_geometry_m2)
    row(["Study" if city=="All" else g.city_name.iloc[0],city,len(g)],[a,b,c,d,a-b,b-d,a-d])
report=Path("docs/tasks/reports/CODEX_G_report.md")
marker="<!-- Generated by 26d -->"
report.write_text(report.read_text().split(marker)[0].rstrip()+"\n\n"+marker+"\n"+"\n".join(lines)+"\n")
