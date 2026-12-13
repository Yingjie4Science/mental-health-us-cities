"""Run from project root with an optional City500 folder name or path."""
from pathlib import Path
import runpy
import tempfile
import subprocess
import itertools
import pandas as pd
import numpy as np

v=runpy.run_path("code/25d-valuation.py")
c=v["c"]
a,b,out=c["a"],c["b"],c["OUT"]
run=a["folder"]()
mde="sensitivity: OR transferred to past-year MDE"
distress="sensitivity: frequent mental distress baseline"
rcheck=r"""
args <- commandArgs(TRUE)
source("code/_dir_packages.R")
library(dplyr)
library(readr)
library(stringr)
# Evaluate the GDP recipe in a temporary output directory using the selected run.
dir.desc <- tempdir()
run_file <- function(pp) args[1]
recipe <- parse("code/06-city-gdp.R")
stopifnot(identical(recipe[[1]][[1]],as.name("source")))
for (expr in recipe[-1]) eval(expr)
gdp <- city_gdp[,c("city","gdp_usd")]
for (path in args[-1]) {
  gdp <- city_gdp[,c("city","gdp_usd")]
  d <- read_csv(path, col_types=cols(city_geoid="c",tract_geoid="c",.default=col_guess()),show_col_types=FALSE)
  if (startsWith(basename(path),"bcr_")) {
    if (all(d$city_geoid=="US")) gdp <- data.frame(city="US",gdp_usd=sum(gdp$gdp_usd[gdp$city %in% study]))
    else study <- unique(d$city_geoid)
    ceilings <- gdp$gdp_usd[match(d$city_geoid,gdp$city)]
    stopifnot(all(d$pv_cost<=ceilings),all(d$pv_societal<=ceilings))
    d$tract_geoid <- seq_len(nrow(d))
    d$pop_weighted_prevalence <- d$base_lifetime/d$tract_pop_with_risk
    d$p_py <- d$base_py/d$adults
    d$p_mhlth <- d$base_mhlth/d$adults
    # Treat each scenario row as a separate comparison to one annual GDP.
    gdp <- data.frame(city=as.character(seq_len(nrow(d))),gdp_usd=ceilings)
    d$city_geoid <- gdp$city
  }
  stopifnot(all(d$city_geoid %in% gdp$city))
  for (endpoint in c("lifetime","py","mhlth")) {
    pop <- if(endpoint=="lifetime") d$tract_pop_with_risk else d$adults
    base <- switch(endpoint,lifetime=d$pop_weighted_prevalence,py=d$p_py,mhlth=d$p_mhlth)
    x <- data.frame(city=d$city_geoid,GEOID=d$tract_geoid,tract_pop_worldpop=if(endpoint=="lifetime") d$tract_pop_worldpop else pop,
                    tract_pop_with_risk=pop,pop_weighted_prevalence=base,pd_cases=d[[endpoint]],
                    health_cost_savings_usd=d$pv_societal,total_cost_usd=d$pv_cost)
    message(basename(path)," ",endpoint)
    z <- check_invariants(x,gdp)
    stopifnot(!nrow(z$tracts),!nrow(z$cities),!nrow(z$gdp))
  }
}
"""

def dictionary(path,frame):
    lines=["# "+path.stem,"",f"Provisional, {run.name}, GAM a. All dollars are real 2024 USD. NA indicates missing evidence, no positive denominator or no finite delivery. Lifetime and distress ratios use undiscounted mature stocks. {mde} applies to py, DALY, benefits, NPV and BCR. {distress} applies to MHLTH. See CODEX_F_report.md for model scope and sources.","","Column | Type | Unit | Definition | Source","---|---|---|---|---"]
    lines[2]+=" Membership health is unweighted in tract files. Multiply health by weight for city sums and add class costs directly. PV covers years 0–40, 3% real. Scenarios marked phased use only positive-trend cities. Unsuffixed SI flow results allocate benefit by retained canopy share. See CODEX_F_report methods for exclusions."
    lines[2]+=" Suffixes: or922/or944 = structural OR 0.922/0.944, or_low/high = 0.887/0.977, discount0/7 = real percent, regional = E rev1 regional sensitivity, ramp15 = 15-year growth, price_low/high = class limits, crown_low/high = empirical crown extremes. Yard_only/street_only replace the 22 installation price. p025/median/p975 summarize 1,000 paired draws."
    meanings={
        "water":"Establishment irrigation choice on arid 52/71",
        "curve":"Setting-specific or national flat annual survival",
        "version":"V1 omits class 22, V2 includes it",
        "scenario":"Absolute canopy gain target, percentage points",
        "p_py":"Substate NSDUH 12-month adult MDE prevalence",
        "p_mhlth":"PLACES frequent mental distress among adults",
        "py":"Mature annual past-year MDE cases averted",
        "lifetime":"F1 mature lifetime-diagnosis stock averted",
        "mhlth":"Mature frequent distress cases averted",
        "dalys":"Annual maturity DALYs using 18+ point-prevalent factor",
        "dalys20":"Annual maturity DALYs using 20+ point-prevalent factor",
        "matched_lifetime":"F1 stock multiplied by priced share of retained canopy",
        "uncapped_legacy":"Original model spending across all classes, original dollars",
        "filtered_legacy":"Original spending multiplied by cap fraction, original dollars",
        "cap_fraction":"Fraction of planted area retained after cap and zero exposure filter",
        "raw_upfront":"Five-class planting price before filtering",
        "other_m2":"Filtered planting outside the five classes",
        "benefit_factor":"Discounted canopy-equivalent years including attribution, growth and survival",
        "delivery_years":"Ceiling of target pp divided by positive annual canopy slope",
    }
    for col in frame:
        unit="USD"
        desc=col.replace("_"," ")
        source="25d, discounted renewal calculation"
        if col in ["city_geoid","tract_geoid","scenario","version","water","curve","label_py","label_mhlth","region"]:
            unit="identifier or label"
            source="Study keys and F design"
        elif col.startswith(("m2_","raw2","raw3","raw5","raw7")) or col.endswith("_m2"):
            unit="m²"
            source="Model class area, 25c"
            desc="Raw planted area "+col[3:] if col.startswith("raw") else "Capped positive-NDVI area "+col
            if col=="all_m2": desc="Unfiltered sum of all model planting classes"
            if col=="other_m2": desc="Filtered area outside the five classes"
        elif col.startswith(("rr_","p_","pop_weighted","weight","cap_fraction","delta_ndvi","bcr_")):
            unit="ratio or fraction"
            source="25a–d, model and D3"
        elif col.startswith(("current_tcc","tcc_used","actual_delta")):
            unit="percentage points"
            source="Model GAM a"
        elif col.startswith(("lifetime","base_","matched_lifetime","mhlth","py","adults","tract_pop")):
            unit="people"
            source="F1, D3 and 25b"
        elif col.startswith(("pv_py","benefit_factor","delivery_years")):
            unit="years" if not col.startswith("pv_py") else "discounted case-years"
        elif col.startswith(("dalys","pv_dalys")):
            unit="DALYs"
            source="D5 GBD 2023 and 25d"
        elif col.startswith("cost_"):
            unit="USD per outcome"
        if col.startswith("cost_lifetime"): desc+=" (PV cost / F1 stock)"
        if col.startswith("cost_matched"): desc+=" (PV cost / area-attributed stock)"
        if col.startswith("cost_daly20"): desc+=" (20+ factor)"
        if col.startswith("pv_cost_") and col[-2:].isdigit() and len(col)==10: desc+=" (NLCD class)"
        if col.startswith("pv_cost") and "legacy" not in col: desc+=" (planting, care and replacement)"
        if col=="weight": desc="Membership share of modeled area for the tract, applied to health when aggregating"
        if col=="upfront": desc="Initial planting after cap and zero-exposure filter"
        if col.endswith(("_p025","_p975","_median")): desc+=" (Monte Carlo summary)"
        desc=meanings.get(col,desc)
        if col in ["uncapped_legacy","filtered_legacy"]:unit="original model USD"
        if col in ["rr_py","rr_lifetime","rr_mhlth"]:desc="Risk ratio relative to baseline, "+col[3:]
        lines.append(f"{col} | {frame[col].dtype} | {unit} | {desc} | {source}")
    path.with_suffix(".md").write_text("\n".join(lines)+"\n")

def alternatives(model):
    scenarios={"yard_only":dict(split="yard_only"),"street_only":dict(split="street_only"),
        "or922":dict(odds=.922),"or944":dict(odds=.944),"regional":dict(regional=True),
        "discount0":dict(factors=model.factors(0)),"discount7":dict(factors=model.factors(.07)),
        "phased":dict(factors=model.factors(delivery=True)),"ramp15":dict(factors=model.factors(ramp=15)),
        "price_low":dict(level="low"),"price_high":dict(level="high"),
        "crown_low":dict(crown=min(c["crowns"])),"crown_high":dict(crown=max(c["crowns"])),
        "or_low":dict(odds=.887),"or_high":dict(odds=.977)}
    horizon=np.ceil(v["divide"](model.city.tcc_increase_pp.to_numpy(float),model.city.slope_pp_per_yr.to_numpy()))
    fields={"delivery_years":np.r_[horizon,np.nan]}
    for name,options in scenarios.items():
        result=model.evaluate(**options)
        if name=="phased":
            for key in ["lifetime","mhlth","matched_lifetime"]:
                result[key][~np.isfinite(fields["delivery_years"])]=np.nan
                result[key][-1]=np.nansum(result[key])
            v["ratios"](result)
        for key in v["metrics"]:
            fields[key+"_"+name]=result[key]
    return fields

def main(tmp):
    models=a["check"](run)
    d=b["inputs"]()
    aggregate=[]
    checks=[]
    keep=a["KEY"]+["region","weight","p_py","p_mhlth","pop_weighted_prevalence","delta_ndvi",
        "rr_lifetime","rr_py","rr_mhlth","current_tcc","actual_delta_tcc","tcc_used_in_gam","cap_fraction","all_m2"]+["raw"+str(n) for n in c["classes"]]
    for (version,scenario),t in models.items():
        f=c["area"](b["prepare"](t,d))
        for water,curve in itertools.product(["irrigated","unirrigated"],["setting","flat"]):
            model=v["Model"](f,water,curve)
            tags=dict(version=version,scenario=scenario,water=water,curve=curve,label_py=mde,label_mhlth=distress)
            tract=pd.concat([f[keep],pd.DataFrame(model.evaluate(tract=True))],axis=1).assign(**tags)
            for split in ["yard_only","street_only"]:
                tract["pv_cost_"+split]=model.evaluate(split=split,tract=True)["pv_cost"]
            assert (tract.py<=tract.base_py+1e-7).all()
            assert tract.loc[tract.delta_ndvi.eq(0),"pv_cost"].eq(0).all()
            assert np.allclose(tract.filter(regex=r"^pv_cost_\d+$").sum(axis=1),tract.pv_cost)
            path=tmp/f"bcr_tract_{run.name}_{scenario}.csv"
            first=not path.exists()
            tract.to_csv(path,index=False,na_rep="NA",float_format="%.12g",mode="a",header=first)
            if first: dictionary(path,tract)
            check=tmp/f"{version}_{scenario}_{water}_{curve}.csv"
            tract[["city_geoid","tract_geoid","tract_pop_with_risk","tract_pop_worldpop","adults","pop_weighted_prevalence","p_py","p_mhlth","lifetime","py","mhlth","pv_societal","pv_cost"]].to_csv(check,index=False)
            checks.append(check)
            result=model.evaluate()
            for j,n in enumerate(c["classes"]):
                sums=np.add.reduceat(tract[f"pv_cost_{n}"].to_numpy(),model.index)
                result[f"pv_cost_{n}"]=np.r_[sums,sums.sum()]
            result.update(alternatives(model))
            result.update(model.uncertainty())
            result["city_geoid"]=list(model.city.city_geoid)+["US"]
            aggregate.append(pd.DataFrame(result).assign(**tags))
            print(version,scenario,water,curve,round(result["pv_cost"][-1]),flush=True)
    combined=pd.concat(aggregate,ignore_index=True)
    for kind,frame in [("city",combined[combined.city_geoid!="US"]),("national",combined[combined.city_geoid=="US"])]:
        path=tmp/f"bcr_{kind}_{run.name}.csv"
        frame.to_csv(path,index=False,na_rep="NA",float_format="%.12g")
        dictionary(path,frame)
        checks.append(path)
    model_file,=(run/"V1/abs10pp/PD_Results").glob("results_with_pd_v1_abs10pp_a*.csv")
    script=tmp/"checks.R"
    script.write_text(rcheck)
    subprocess.run(["Rscript",str(script),str(model_file),*map(str,checks)],check=True)
    for path in tmp.glob("bcr_*"):
        path.replace(out/path.name)

if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir=out) as folder:
        main(Path(folder))
