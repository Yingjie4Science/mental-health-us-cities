"""Align the study universe and calculate established-state outcomes."""
import runpy
from pathlib import Path
import pandas as pd
import numpy as np


a=runpy.run_path("code/25a-health-check.py")
KEY,OUT,risk=a["KEY"],a["OUT"],a["risk"]
CLASSES=[21,22,31,52,71]

def inputs():
    keys=pd.read_csv("docs/tasks/study_tracts.csv",dtype=str)
    d=keys.merge(pd.read_csv(OUT/"tract_pastyear_mde.csv",dtype=dict.fromkeys(KEY+["state_fips"],str)),on=KEY,validate="1:1")
    d=d.rename(columns={"adult_population":"adults","mde_py_flat":"p_py"})
    d["p_mhlth"]=d.mhlth_pct/100
    for file in ["city_tree_guide_region","city_canopy_change_tcc"]:
        d=d.merge(pd.read_csv(OUT/(file+".csv"),dtype={"city_geoid":str}),on="city_geoid",validate="m:1",suffixes=("",file))
    gbd=pd.read_csv("data/processed/gbd_depression_state_adults_2023.csv",dtype={"state_fips":str})
    gbd=gbd.query("cause_name=='Depressive disorders' and sex_name=='Both'")
    for age in ["18","20"]:
        ratios=gbd[gbd.age_name.str.startswith(age)].set_index("state_fips").daly_per_prevalent_case_val
        d["factor"+age]=d.state_fips.map(ratios)
    assert len(d)==len(keys) and d[["factor18","factor20","p_py","adults"]].notna().all().all()
    return d

def prepare(t,d):
    f=d.merge(t,on=KEY,validate="1:1").sort_values(KEY).reset_index(drop=True).copy()
    assert len(f)==len(d)
    f["weight"]=f.total_area_m2/f.groupby("tract_geoid").total_area_m2.transform("sum")
    assert f.weight.notna().all()
    for name,p in [("py",f.p_py),("mhlth",f.p_mhlth)]:
        f["rr_"+name]=risk(f.delta_ndvi,p)
        f[name]=f.adults*p*(1-f["rr_"+name])
    f["dalys"]=f.py*f.factor18
    f["dalys20"]=f.py*f.factor20
    return f

if __name__=="__main__":
    d=inputs()
    for k,t in a["check"](a["folder"]()).items():
        f=prepare(t,d)
        print(k,f[["lifetime","py","mhlth","dalys"]].sum().to_dict(),f.lifetime.isna().sum())
