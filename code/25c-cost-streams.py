"""Price capped planting, and model renewal of fully replaced cohorts."""
import runpy
import numpy as np
import pandas as pd

b=runpy.run_path("code/25b-health-inputs.py")
a,OUT,classes=b["a"],b["OUT"],b["CLASSES"]
prices=pd.read_csv(OUT/"cost_per_m2_canopy_by_nlcd_rev1.csv")
survival=pd.read_csv(OUT/"tree_survival_by_setting_rev1.csv").set_index("nlcd").loc[classes]
care=pd.read_csv(OUT/"tree_survival_maintenance.csv").query("record_type=='maintenance'")
crowns=pd.read_csv(OUT/"crown_area_by_region.csv").query("size=='medium' and age_years==20").area_m2.to_numpy()
growth=pd.read_csv(OUT/"tree_growth_mortality_parameters.csv")
medium=growth[growth.region_or_species.str.endswith(", medium",na=False)]
knots=medium.groupby("age_years").value.median().loc[[5,10,20]].to_numpy()
knots=np.r_[0,knots/knots[-1]]
assert (np.diff(knots)>0).all()
cpi=pd.read_csv("data/external/task_e_bls_cpi/CPIAUCNS.csv")
annual=cpi.groupby(cpi.observation_date.str[:4]).CPIAUCNS.mean()
values={"societal":6900*annual["2024"]/annual["2020"],"medical":2100*annual["2024"]/annual["2020"]}

def area(f):
    raw=f.filter(regex=r"^area_nlcd\d+_m2$").fillna(0)
    total=raw.sum(axis=1)
    assert (raw>=0).all().all() and (total>0).any()
    cap=(f.tcc_used_in_gam-f.current_tcc).clip(lower=0)*f.total_area_m2/100
    fraction=(cap/total.replace(0,np.nan)).clip(upper=1).fillna(0)
    fraction=fraction.where(f.tcc_capped,1.).where(f.delta_ndvi.gt(0),0.)
    f["all_m2"]=total
    f["cap_fraction"]=fraction
    for n in classes:
        f[f"raw{n}"]=raw.get(f"area_nlcd{n}_m2",0.)
        f[f"m2_{n}"]=f[f"raw{n}"]*fraction
    f["eligible_m2"]=f[[f"m2_{n}" for n in classes]].sum(axis=1)
    f["other_m2"]=(total* fraction-f.eligible_m2).clip(lower=0)
    return f

def rates(regions,water):
    r=prices[prices.irrigation_scenario.isin(["standard",water])].set_index(["region","nlcd"])
    r=r.loc[pd.MultiIndex.from_product([regions,classes])]
    ids=set("|".join(r.maintenance_ids).split("|"))
    safe=care.query("includes_planting==False and survival_adjusted==False")
    assert ids<=set(safe.source_id) and r.survival_adjusted.eq(False).all()
    return r

def renewal(curve):
    # Each year-end death triggers one new age-zero cohort. Row t gives
    # surviving fractions by age after t years, before the next year's growth.
    prefix="national_" if curve=="flat" else ""
    early,late=[survival[prefix+"survival_"+k].to_numpy() for k in ["years1_5","years6_plus"]]
    alive=np.zeros((5,41,41))
    alive[:,0,0]=1
    conditional=np.where(np.arange(40)<5,early[:,None],late[:,None])
    for t in range(1,41):
        alive[:,t,1:]=alive[:,t-1,:40]*conditional
        alive[:,t,0]=1-alive[:,t,1:].sum(axis=1)
    return alive[:,1:]

def streams(curve,discount=.03,ramp=20,horizon=1,arid=False):
    alive=renewal(curve)
    years=np.arange(1,41)
    growth=np.interp(np.arange(41)*20/ramp,[0,5,10,20],knots)
    start=np.array([6,6,1,3 if arid else 1,3 if arid else 1])
    maintenance=(alive*(np.arange(41)>=start[:,None,None])).sum(axis=2)
    # Lot and buffer work is annual site care, independent of tree age.
    maintenance[start==1]=1
    lag=np.arange(min(40,horizon))
    discounting=(1+discount)**(-lag.astype(float))/horizon
    effective=(1+discount)**(-years.astype(float))*discounting.cumsum()[np.minimum(40-years,len(lag)-1)]
    return (discounting.sum(),maintenance@effective,alive[:,:,0]@effective,
            (alive@growth)@effective)

if __name__=="__main__":
    d=b["inputs"]()
    print(knots,values)
    for k,t in a["check"](a["folder"]()).items():
        f=area(b["prepare"](t,d))
        print(k,f.eligible_m2.sum(),f.other_m2.sum(),f.loc[f.eligible_m2.eq(0),"lifetime"].sum(),f.weight.sum())
