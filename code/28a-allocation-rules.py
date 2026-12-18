"""Independent matched land experiments. Run at project root in invest.

Inputs: the PopFix model run and SVI on the shared drive (INVEST_SHARED_DRIVE),
and the 73-city roster from code/_study_cities.py (no git-ignored file needed).
"""
import numpy as np
import pandas as pd

from _study_cities import RUN, load_study_cities, shared_root

root=shared_root()
run=root/"City500"/RUN
cities=load_study_cities().city_name
svi=pd.read_csv(root/"data/SVI_2022_US_processed/SVI_2022_US_tract.csv",encoding="latin1",usecols=["FIPS","RPL_THEMES"],dtype={"FIPS":str}).set_index("FIPS").RPL_THEMES
def read(v,t):
    tag=f"abs{t:02d}pp"
    path,=(run/v/tag/"PD_Results").glob(f"*_{tag}_a_*.csv")
    x=pd.read_csv(path,low_memory=False)
    x.city=x.city.astype(int).astype(str).str.zfill(7)
    x.GEOID=x.GEOID.astype(int).astype(str).str.zfill(11)
    return x[x.city.isin(cities.index)].set_index(["city","GEOID"]).sort_index()

def pair(t):
    d,e=[read(v,t) for v in ("V1","V2")]
    assert len(d)==14424 and d.index.equals(e.index)
    d["s"]=d.index.get_level_values(1).map(svi.where(svi>=0))
    d["a"]=d.total_area_m2
    d["c"]=d.current_tcc
    for j,x in enumerate([d,e],1):
        assert np.allclose(x.current_tcc,d.c) and np.allclose(x.total_area_m2,d.a)
        d[f"v{j}"]=x.new_tcc_pct
        d[f"o{j}"]=(x.theoretical_max_tcc_pct-x.current_tcc).clip(lower=0)
        d[f"ok{j}"]=x.city_tcc_achieved>=x.city_tcc_target-.01
        d[f"usd{j}"]=x.total_cost_usd
        d[f"cases{j}"]=x.pd_cases
    return d

def quart(s):
    return pd.qcut(s,4,labels=False)+1 if s.notna().any() else s

def mean(g,k):
    return np.average(g[k],weights=g.a,axis=0)

def gap(g,k,q="nat",median=False):
    def val(i):
        z=g[g[q]==i]
        if z.empty:return np.full(len(k),np.nan)
        return z[k].median().to_numpy() if median else mean(z,k)
    return val(1)-val(4)

def original(d,t):
    print("original",t, d.groupby(level=0)[["ok1","ok2"]].first().sum().values)
    for name,g in [("all",d),("both",d[d.ok1&d.ok2]),("new",d[~d.ok1&d.ok2]),("neither",d[~d.ok2])]:
        if not len(g): continue
        a,b,c,e=g[["cases1","cases2","usd1","usd2"]].sum()
        print(name,len(g),g.s.count(),*[round(z,4) for z in (a,b,b-a,c/1e9,e/1e9,(e-c)/1e9,(b-a)*1e6/(e-c))])
    g=d[d.ok1&d.ok2&d.s.notna()].copy()
    k=["c","v1","v2"]
    g["subset"]=quart(g.s)
    for q in ["nat","subset"]:
        print(q,gap(g,k,q,True),gap(g,k,q))
    r=np.array([gap(x,k,"local") for _,x in g.groupby(level=0)])
    print(len(r),np.median(r,axis=0),(r[:,1:]>r[:,0:1]).mean(axis=0))

def allocate(a,c,h,arm,need,s,amount=None):
    q=min(5*a.sum() if amount is None else amount,a@h)
    if q>=a@h:return h.copy()
    if arm in ("uniform","floor"):
        start=c if arm=="floor" else np.zeros_like(c)
        lo,hi=0.,110.
        for _ in range(54):
            mid=(lo+hi)/2
            if a@np.clip(mid-start,0,h)<q:lo=mid
            else:hi=mid
        x=np.clip(hi-start,0,h)
    else:
        ix=np.argsort({"low":c,"need":-need,"svi":-s}[arm],kind="stable")
        w=(a*h)[ix]
        x=np.zeros_like(h)
        x[ix]=np.clip(q-(w.cumsum()-w),0,w)/a[ix]
    assert np.isclose(a@x,q,atol=.001,rtol=1e-9)
    return x

def experiment(d,mask):
    parts=[]
    for city,g in d.groupby(level=0):
        g=g.copy()
        a,c=g.a.values,g.c.values
        # shares among net cover components
        # Gross subtraction, proportional loss, and maximum feasible retention
        sub={"original":0,"clean":np.minimum(g.removed.values,g.o1.values),
             "proportional":(g.o1*g.removed/(g.removed+g.keep).replace(0,np.nan)).fillna(0).values,
             "retain":(g.o1-g.keep).clip(lower=0).values}[mask]
        h,j=[np.clip(g[k].values-sub,0,np.maximum(0,np.minimum(15,np.quantile(c,.99)-c))) for k in ["o1","o2"]]
        assert (j>=h-1e-6).all()
        g["h1"],g["h2"]=h,j
        p,r=a@h/a.sum(),a@j/a.sum()
        g["group"]="both" if p>=5 else "new" if r>=5 else "short"
        g["cap1"],g["cap2"]=p,r
        for arm in arms:
            def assign(head,amount=None,start=c):
                return allocate(a,start,head,arm,(g.tract_pop_with_risk*g.pop_weighted_prevalence/g.a).fillna(0).values,g.s.fillna(-1).values,amount)
            x,y=assign(h),assign(j)
            f=x if p>=5 else h+assign(j-h,max(0,5*a.sum()-a@h),c+h if arm=="floor" else c)
            assert np.isclose(a@f,a@y) and np.all(f<=j+1e-7)
            if arm=="floor" and p<5:
                g["floor_restart"]=c+h+assign(j-h,max(0,5*a.sum()-a@h))
            elif arm=="floor":
                g["floor_restart"]=c+x
            for tag,z in zip("AFBE",[x,f,y,assign(j,a@x)]):
                g[arm+tag]=c+z
        parts.append(g)
    return pd.concat(parts)

arms=["uniform","low","floor","need","svi"]
def summarize(d,mask):
    cities_out=[]
    for city,g in d.groupby(level=0):
        for arm in arms:
            k=["c"]+[arm+v for v in "AFBE"]
            cities_out.append([city,cities[city],mask,arm,g.group.iloc[0],g.cap1.iloc[0],g.cap2.iloc[0],g.s.count(),
                np.average(np.maximum(g[k[3]]-g.c-g.h1,0),weights=g.a)*20,
                np.average(np.abs(g[k[3]]-g[k[2]]),weights=g.a)*10,
                *[np.average(u[k[3]]-u[k[1]],weights=u.a) if len(u) else np.nan for u in (g[g.local==1],g[g.local==4])],
                *gap(g,k,"local"),*gap(g,k,"local",True)])
    out=pd.DataFrame(cities_out,columns="city_geoid city_name mask arm group capacity1 capacity2 valid min22 shifted change_q1 change_q4 base v1 fill v2 equal med_base med_v1 med_fill med_v2 med_equal".split())
    print(mask,out.groupby("group").city_geoid.nunique().to_dict())
    for name in ["both","new","short","all","reachable"]:
        g=d if name=="all" else d[d.group!="short"] if name=="reachable" else d[d.group==name]
        g=g.copy()
        g["pool"]=quart(g.s)
        print(name,len(g),g.s.count(), "floor initial vs updated",gap(g,["floor_restart","floorF"],"pool"))
        for arm in arms:
            k=["c"]+[arm+v for v in "AFBE"]
            z=out[(out.arm==arm)&(out.city_geoid.isin(g.index.get_level_values(0)))].dropna()
            delta=z.v2-z.v1
            print(arm,len(z),np.round(gap(g,k,"pool"),4),np.round(gap(g,k,"pool",True),2), (delta< -1e-8).sum(),np.round(delta.quantile([0,.25,.5,.75,1]).values,3),((z.med_v2-z.med_v1)<-1e-8).sum(),(z.v2.abs()<z.v1.abs()-1e-8).sum())
    return out

if __name__=="__main__":
    np.set_printoptions(precision=4)
    for t in (10,5):
        d=pair(t)
        assert d.index.is_unique
        d["nat"]=quart(d.s)
        d["local"]=d.groupby(level=0).s.transform(quart)
        original(d,t)
    def land(cols):
        return d[[f"pct_nlcd{i}" for i in cols]].sum(axis=1)
    d["open"]=land([71,52,31])
    d["removed"]=land([81,82,90,95])
    d["dev"]=land([22])
    print("SVI missing",d.s.isna().sum(), "null prevalence with adults", ((d.tract_pop_with_risk>0)&d.pop_weighted_prevalence.isna()).sum())
    print("checks", (d.o1-land([21])-d.open-d.removed).describe(),(d.o2-d.o1-d.dev).describe())
    d["keep"]=land([21,31,52,71])
    # At saturation, planted area by class reveals the net component.
    old=read("V1",10)
    assert d.index.equals(old.index)
    for label,frame in [("V1",old),("V2",read("V2",10))]:
        assert d.index.equals(frame.index)
        gross=d.removed
        total=frame.filter(regex="^area_nlcd").sum(axis=1)*100/d.a
        observed=frame.filter(regex="^area_nlcd(81|82|90|95)_").sum(axis=1)*100/d.a
        o=d.o1 if label=="V1" else d.o2
        matched=((total-o).abs()<.002)&(gross>.1)&(total>.1)
        pred=pd.DataFrame({"gross":np.minimum(gross,d.o1),
                           "proportional":d.o1*gross/(gross+d.keep),
                           "retain":(d.o1-d.keep).clip(lower=0)})
        print(label,"saturated",matched.sum(),"MAE",pred.sub(observed,axis=0)[matched].abs().mean().to_dict())
    outputs=[]
    for mask in ["original","clean","proportional","retain"]:
        z=experiment(d,mask)
        for i,g in z.groupby("local"):
            print(i,mean(g,["c","dev","open","o1","o2","h1","h2"]))
        if mask=="original":
            fixed=z[z.group=="both"].copy()
            fixed["pool"]=quart(fixed.s)
            for arm in arms:
                k=[arm+"A",arm+"B"]
                loo=[np.diff(gap(fixed.drop(index=i,level=0),k,"pool"))[0] for i in fixed.index.unique(0)]
                print("omit",arm,min(loo),max(loo))
        outputs.append(summarize(z,mask))
    common=outputs[0].query("group=='both' and valid>0")
    print(common.groupby("arm")[["min22","shifted","change_q1","change_q4"]].median())
    print(common.groupby("arm").change_q4.apply(lambda v:(v>1e-8).sum()))
    for m in outputs:
        t=m[m.arm=="low"]
        print(t["mask"].iloc[0],[(r.city_name,round(100-20*r.capacity1,3)) for _,r in t[t.group=="new"].iterrows()])
        print(t[t.group=="short"].city_name.tolist())
    pd.concat(outputs).to_csv("data/derived/review_v2_city.csv",index=False,na_rep="NA")
