"""Tract valuation, aggregation and paired uncertainty draws."""
import runpy
import numpy as np
import pandas as pd

c=runpy.run_path("code/25c-cost-streams.py")
classes=c["classes"]
metrics=["pv_cost","cost_lifetime","cost_mhlth","pv_py","pv_dalys","cost_py","cost_daly",
         "bcr_societal","bcr_medical","npv_societal","npv_medical","pv_societal","pv_medical"]
up="upfront_usd2024_per_m2_"
annual="annual_maint_usd2024_per_m2_"

def divide(x,y):
    return np.divide(x,y,out=np.full_like(x,np.nan,dtype=float),where=y>0)

def ratios(v):
    for name,denom in [("lifetime","lifetime"),("matched","matched_lifetime"),("mhlth","mhlth"),
                       ("py","pv_py"),("daly","pv_dalys"),("daly20","pv_dalys20")]:
        v["cost_"+name]=divide(v["pv_cost"],v[denom])
    for perspective,value in c["values"].items():
        benefits=v["pv_py"]*value
        v["pv_"+perspective]=benefits
        v["bcr_"+perspective]=divide(benefits,v["pv_cost"])
        v["npv_"+perspective]=benefits-v["pv_cost"]
    return v

class Model:
    def __init__(self,f,water,curve):
        self.f=f
        self.curve=curve
        self.city=f.drop_duplicates("city_geoid")
        self.index=self.city.index.to_numpy()
        self.codes=pd.factorize(f.city_geoid)[0]
        self.r=c["rates"](self.city.region.tolist(),water)
        self.area=f[[f"m2_{n}" for n in classes]].to_numpy()
        self.raw=f[[f"raw{n}" for n in classes]].to_numpy()
        self.share=self.area/np.maximum((f.eligible_m2+f.other_m2).to_numpy()[:,None],1e-10)
        self.stand=self.r.central_stems_per_acre.notna().to_numpy().reshape(-1,5)
        self.arid=self.city.arid_52_71.to_numpy()
        self.national=self.r.crown_area_m2_used.dropna().median()
        self.d=f.delta_ndvi.to_numpy()/.1
        self.weight=f.weight.to_numpy()
        self.baselines=[(p.to_numpy(),(p*pop).to_numpy()) for p,pop in
            [(f.pop_weighted_prevalence,f.tract_pop_with_risk),(f.p_py,f.adults),(f.p_mhlth,f.adults)]]
        self.parts={"base_lifetime":self.baselines[0][1],"base_py":self.baselines[1][1],
                    "base_mhlth":self.baselines[2][1],"tract_pop_with_risk":f.tract_pop_with_risk.to_numpy()}
        self.fixed=self.factors()
        for n in classes:
            self.parts[f"m2_{n}"]=self.area[:,classes.index(n)]
        for k in ["eligible_m2","other_m2","adults","tract_pop_worldpop"]:
            self.parts[k]=f[k].to_numpy()
        self.parts["uncapped_legacy"]=f.total_cost_usd.to_numpy()
        self.parts["filtered_legacy"]=(f.total_cost_usd*f.cap_fraction).to_numpy()

    def factors(self,discount=.03,ramp=20,delivery=False):
        horizon=np.ones(len(self.city))
        if delivery:
            rate=self.city.slope_pp_per_yr.to_numpy()
            horizon=np.ceil(divide(self.city.tcc_increase_pp.to_numpy(),rate))
        result=np.empty((4,len(horizon),5))
        for arid in [True,False]:
            for h in np.unique(horizon[self.arid==arid]):
                if np.isnan(h):
                    result[:,np.isnan(horizon)]=np.nan
                    continue
                plant,care,replace,benefit=c["streams"](self.curve,discount,ramp,int(h),arid)
                result[:,(self.arid==arid)&(horizon==h)]=np.stack([np.full(5,plant),care,replace,benefit])[:,None,:]
        return result

    def column(self,key):
        return self.r[key].to_numpy(float).reshape(-1,5)

    def evaluate(self,odds=.931,level="central",crown=None,split=None,regional=False,
                 factors=None,random_price=None,tract=False):
        suffix="_regionalcrown" if regional else ""
        price=self.column(up+level+suffix).copy()
        care=self.column(annual+"central"+suffix)
        if random_price is not None:
            low,high=self.column(up+"low"),self.column(up+"high")
            u=random_price[None,:]
            price=np.where(u*(high-low)<price-low,low+np.sqrt(u*(high-low)*(price-low)),
                           high-np.sqrt((1-u)*(high-low)*(high-price)))
        if split:
            price[:,1]=self.column(up+split)[:,1]
        if crown is not None:
            scale=np.where(self.stand,1,self.national/crown)
            price=price*scale
            care=care*scale
        plant,maint,repl,benefit=self.fixed if factors is None else factors
        def amount(unit,area=self.area):
            return (area*unit[self.codes]).sum(axis=1)
        v=self.parts.copy()
        v["upfront"]=amount(price*plant)
        v["raw_upfront"]=amount(price,self.raw)
        v["pv_maintenance"]=amount(care*maint)
        v["pv_replacement"]=amount(price*repl)
        v["pv_cost"]=v["upfront"]+v["pv_maintenance"]+v["pv_replacement"]
        effect=odds**self.d
        for name,(p,base) in zip(["lifetime","py","mhlth"],self.baselines):
            v[name]=base*(1-effect/(1-p+p*effect))
        v["matched_lifetime"]=v["lifetime"]*self.share.sum(axis=1)
        for k in ["","20"]:
            v["dalys"+k]=v["py"]*self.f["factor"+(k or "18")].to_numpy()
        # Allocate established benefit to classes by their area, then ramp each class.
        effective=(self.share*benefit[self.codes]).sum(axis=1)
        for k in ["py","dalys","dalys20"]:
            v["pv_"+k]=v[k]*effective
        if tract:
            for j,n in enumerate(classes):
                v[f"pv_cost_{n}"]=self.area[:,j]*(price*(plant+repl)+care*maint)[self.codes,j]
            v["benefit_factor"]=effective
            return ratios(v)
        totals={}
        for k,x in v.items():
            if k.startswith("base_") or k in ["tract_pop_with_risk","lifetime","py","mhlth","matched_lifetime","dalys","dalys20","pv_py","pv_dalys","pv_dalys20","adults","tract_pop_worldpop"]:
                x=x*self.weight
            sums=np.add.reduceat(np.nan_to_num(x,nan=0.),self.index)
            sums[np.logical_and.reduceat(np.isnan(x),self.index)]=np.nan
            totals[k]=np.r_[sums,np.nansum(sums)]
        return ratios(totals)

    def uncertainty(self):
        rng=np.random.default_rng(20261212)
        samples=np.empty((1000,len(metrics),len(self.city)+1))
        sd=np.log(.977/.887)/3.92
        for i in range(len(samples)):
            odds=rng.lognormal(np.log(.931),sd)
            factors=self.factors(ramp=rng.uniform(15,20))
            u=rng.random(5)
            u[4]=u[3]
            v=self.evaluate(odds=odds,random_price=u,crown=rng.choice(c["crowns"]),factors=factors)
            samples[i]=[v[k] for k in metrics]
        out={}
        valid=np.isfinite(samples).any(axis=0)
        quantiles=np.full((3,*valid.shape),np.nan)
        quantiles[:,valid]=np.nanquantile(samples[:,valid],[.025,.5,.975],axis=0)
        for name,arr in zip(["p025","median","p975"],quantiles):
            for k,x in zip(metrics,arr):
                out[f"{k}_{name}"]=x
        return out

if __name__=="__main__":
    a,b=c["a"],c["b"]
    data=a["check"](a["folder"]())
    f=c["area"](b["prepare"](data["V1","abs10pp"],b["inputs"]()))
    model=Model(f,"irrigated","setting")
    print({k:v[-1] for k,v in model.evaluate().items()})
    print(model.uncertainty()["pv_cost_median"][-1])
