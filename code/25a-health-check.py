"""Run F1 before any valuation. Pass a run folder to override the interim run."""
from pathlib import Path
import os
import sys
import pandas as pd
import numpy as np

DEFAULT = "Cost_NDVI_TCCAdjusted_LowFirst_withDC_PDfix_TCCcap_PopFix_20261110"
OUT = Path("data/derived")
KEY = ["city_geoid","tract_geoid"]

def folder():
    path = Path(sys.argv[1] if len(sys.argv)>1 else DEFAULT)
    if path.is_dir():
        return path
    shared = os.getenv("INVEST_SHARED_DRIVE") or next(line.split("=",1)[1].strip('"') for line in Path(".Renviron").read_text().splitlines() if line.startswith("INVEST_SHARED_DRIVE="))
    root = Path(shared)
    if not (root/"City500").exists():
        root /= "invest-health"
    return root/"City500"/path

def risk(delta,p,odds=.931):
    effect = odds**(delta/.1)
    return effect/(1-p+p*effect)

def check(run):
    results = {}
    for version in ("V1","V2"):
        for scenario in ("abs05pp","abs10pp"):
            directory = run/version/scenario/"PD_Results"
            path, = directory.glob(f"results_with_pd_{version.lower()}_{scenario}_a*.csv")
            t = pd.read_csv(path,dtype={"city":str,"GEOID":str}).rename(columns={"city":"city_geoid","GEOID":"tract_geoid"})
            assert not t.duplicated(KEY).any() and t.version.eq("a").all()
            t["rr_lifetime"] = risk(t.delta_ndvi,t.pop_weighted_prevalence)
            t["lifetime"] = t.tract_pop_with_risk*t.pop_weighted_prevalence*(1-t.rr_lifetime)
            total,model = t.lifetime.sum(),t.pd_cases.sum()
            gap = abs(total/model-1)
            print(version,scenario,len(t),round(total,3),round(model,3),f"{gap:.5%}",t.lifetime.isna().sum())
            if not gap <= .005:
                raise ValueError("F1 failed")
            results[version,scenario] = t
    return results

if __name__=="__main__":
    check(folder())
