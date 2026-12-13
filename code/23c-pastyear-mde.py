"""Calibrate substate estimates across entire regions, then subset to the study."""
import runpy
import json
import numpy as np
import pandas as pd
from pathlib import Path
b = runpy.run_path("code/23b-tract-geography.py")
raw,out = b["RAW"],b["OUT"]
d = b["membership"]()
keys = pd.read_csv(b["KEYS"],dtype=str)
proxy = pd.read_csv(raw/"cdc_places_2024_tract_depression_distress/proxies.csv",dtype={"tractfips":str})
assert proxy.tractfips.is_unique
d = d.merge(proxy.rename(columns={"tractfips":"tract_geoid","depression_crudeprev":"depression_pct","mhlth_crudeprev":"mhlth_pct"}),how="left",validate="one_to_one")
def population(table):
    field=table.upper()+"_E001"
    data=pd.read_csv(raw/f"census_acs_2018_2022_adult_weights/acsdt5y2022-{table}.dat",sep="|",usecols=["GEO_ID",field])
    data=data[data.GEO_ID.str.fullmatch("1400000US[0-9]{11}")].set_index("GEO_ID")[field]
    data.index=data.index.str[-11:]
    return data.where(data>=0)
d["adult_population"]=d.tract_geoid.map(population("b01003")-population("b09001"))
assert d.adult_population.dropna().ge(0).all()
d["survey_years"]="2021-2023"
d["mde_py_flat"]=d.nsduh_pct/100
assert d.nsduh_lo.le(d.nsduh_pct).all() and d.nsduh_hi.ge(d.nsduh_pct).all() and d.nsduh_hi.le(100).all()
def weighted_mean(frame,field,group):
    weight=frame.adult_population.where(frame[field].notna() & frame.adult_population.gt(0))
    return (frame[field]*weight).groupby(frame[group]).sum(min_count=1)/weight.groupby(frame[group]).sum(min_count=1)
residuals=[]
for suffix,field in [("dep","depression_pct"),("mhlth","mhlth_pct")]:
    ref=weighted_mean(d,field,"region_id")
    means=d.region_id.map(ref)
    state=d.region_id.str.startswith("state-")
    means.loc[state]=d.loc[state,"state_fips"].map(weighted_mean(d,field,"state_fips"))
    d["region_mean_"+suffix]=means
    d["scale_"+suffix]=d[field]/means
    d["mde_py_ratio_"+suffix]=d.mde_py_flat*d["scale_"+suffix]
    sub=d[~state]
    delta=(weighted_mean(sub,"mde_py_ratio_"+suffix,"region_id")-sub.groupby("region_id").mde_py_flat.first()).abs().max()
    assert delta<1e-10 and d["mde_py_ratio_"+suffix].dropna().between(0,1).all()
    residuals.append(delta)
d["notes"]=""
for field,reason in [("depression_pct","PLACES DEPRESSION missing"),("mhlth_pct","PLACES MHLTH missing"),("adult_population","ACS weight missing")]:
    d.loc[d[field].isna(),"notes"]+=reason+". "
result=keys.merge(d,how="left",validate="many_to_one")
assert len(result)==len(keys) and result.region_id.notna().all()
result.to_csv(out/"tract_pastyear_mde.csv",index=False,na_rep="NA",float_format="%.12g")
cities=pd.read_csv("docs/tasks/study_cities_73.csv",dtype=str).set_index("city_geoid")
cityrows=[]
for city,g in result.groupby("city_geoid"):
    a,beta=g.mde_py_ratio_dep,g.mde_py_ratio_mhlth
    row=[city,cities.at[city,"city_name"],str(len(g)),str(int((a.notna() & beta.notna()).sum())),f"{g.depression_pct.corr(g.mhlth_pct):.3f}"]
    for series in [a/g.mde_py_flat,beta/g.mde_py_flat,a/beta]:
        row.append(f"{series.median():.3f} ({series.min():.3f}–{series.max():.3f})")
    cityrows.append(" | ".join(row))
cms=pd.DataFrame(json.loads((raw/"cms_mmd_2023_county_depression/county.json").read_text())).set_index("fips")
assert cms.index.is_unique
county=d[d.county_fips.isin(result.county_fips)].copy()
metrics=["mde_py_flat","mde_py_ratio_dep","mde_py_ratio_mhlth"]
v=pd.DataFrame({m:weighted_mean(county,m,"county_fips") for m in metrics}).join(pd.to_numeric(cms.rate).rename("CMS")).dropna()
corr=v.corr().CMS
unique=result.drop_duplicates("tract_geoid")
city_means=pd.DataFrame({col:weighted_mean(result,col,"city_geoid") for col in ["depression_pct","mhlth_pct"]})
summary=f"""
### D3 validation
Across {len(unique):,} distinct study tracts, {unique.depression_pct.notna().sum():,} had paired PLACES estimates. Their unweighted Pearson r was {unique.depression_pct.corr(unique.mhlth_pct):.3f}. Across {len(city_means)} adult-weighted city means, r was {city_means.corr().iloc[0,1]:.3f}. Within-city results follow. Shared tracts appear once per city in those summaries.

Against 2023 CMS FFS depression prevalence in {len(v)} of {result.county_fips.nunique()} represented counties, Pearson r was {corr.iloc[0]:.3f} for flat MDE, {corr.iloc[1]:.3f} for depression scaling and {corr.iloc[2]:.3f} for distress scaling. Each county estimate uses all its available tracts, weighted by ACS adults. The CMS population is older and includes disability-eligible beneficiaries; claims depend on diagnosis and care use. These ecological correlations cannot validate tract-level annual MDE.

Both regional weighted-mean checks passed (largest absolute prevalence residual {max(residuals):.2g}). Among {len(result):,} study memberships, {result.mde_py_flat.notna().sum():,} have flat MDE and {result.mde_py_ratio_dep.notna().sum():,} have depression scaling. {result.assignment.str.startswith("state fallback").sum()} use the state fallback. Denominators include all available positive-weight tracts in the source geography. Tracts with missing proxies are excluded from their respective calibration, and the output records missing proxies.

City GEOID | City | Memberships | Paired tracts | Within-city r | Depression / flat median (min–max) | Distress / flat | Depression / distress
---|---|---:|---:|---:|---|---|---
"""+ "\n".join(cityrows)+"\n"
report=Path("docs/tasks/reports/CODEX_D_report.md")
start,end="<!-- D3 start -->","<!-- D3 end -->"
s=report.read_text()
if start in s:
    before,after=s.split(start,1)
    s=before+start+summary+end+after.split(end,1)[1]
else:
    s+="\n"+start+summary+end+"\n"
report.write_text(s)
