"""Allocate the original binary CEJST designation by overlap of full Census tracts."""
import hashlib
from importlib import import_module
import pandas as pd

h=import_module("22_funding_io")
name="2.0-communities.csv"
archive="https://zenodo.org/api/records/21843288/files/2.0-communities.csv/content"
checksum="c2565a083d4417e8ee9ac99be6b14672"
listing="https://zenodo.org/records/21843288"
folder="cejst_v2_communities"
data=h.snapshot(folder,name,archive,65_000_000)
if hashlib.md5(data.read_bytes()).hexdigest()!=checksum:
    raise ValueError("CEJST archive checksum mismatch")
day=h.manifest(folder,"Council on Environmental Quality, preserved from PEDP by Zenodo depositors","CEJST national communities CSV",
    "v2.0 December 2024","archive record specifies CC0; original federal data",
    [(name,archive)],f"Verified MD5 {checksum} against {listing}. The December 2024 release postdates the 2023 selections.")
xname="tab20_tract20_tract10_natl.txt"
url="https://www2.census.gov/geo/docs/maps-data/data/rel2020/tract/"+xname
folder="census_tract_relationship_2010_2020"
xpath=h.snapshot(folder,xname,url,60_000_000)
h.manifest(folder,"US Census Bureau","National 2020 to 2010 tract relationship file","2020 comparability release",
    "public US federal data",[(xname,url)],"Land and water intersection areas in square metres. No population weights are supplied.")

study=pd.read_csv(h.TRACTS,dtype=str)
assert not study.duplicated().any()
x=pd.read_csv(xpath,sep="|",dtype={"GEOID_TRACT_10":str,"GEOID_TRACT_20":str})
x=x[x.GEOID_TRACT_20.isin(study.tract_geoid)].copy()
id10="Census tract 2010 ID"
flag="Identified as disadvantaged"
fraction="Percentage of tract that is disadvantaged by area"
d=pd.read_csv(data,usecols=[id10,flag,fraction],dtype={id10:str})
assert d[id10].is_unique and d[flag].dtype==bool
x=x.merge(d,left_on="GEOID_TRACT_10",right_on=id10,how="left",validate="many_to_one")
water=x.AREALAND_TRACT_20.eq(0)
x["area"]=x.AREALAND_PART.where(~water,x.AREAWATER_PART)
x["area20"]=x.AREALAND_TRACT_20.where(~water,x.AREAWATER_TRACT_20)
x=x[x.area.gt(0)].copy()
assert x[flag].notna().all() and not x.duplicated(["GEOID_TRACT_10","GEOID_TRACT_20"]).any()
x["designated"]=x.area*x[flag]
x["partially_designated"]=x.area*x[fraction]/100
g=x.groupby("GEOID_TRACT_20").agg(area=("area","sum"),expected=("area20","first"),positive=("designated","sum"),
 fractional=("partially_designated","sum"),n_tracts_2010=(id10,"nunique"),land=("AREALAND_TRACT_20","first"))
assert g.area.eq(g.expected).all()
g["cejst_disadvantaged_share"]=g.positive/g.area
g["cejst_disadvantaged"]=g.positive.mul(2).gt(g.area).map({True:"TRUE",False:"FALSE"})
g["partial_tract_sensitivity_share"]=g.fractional/g.area
g["weighting"]=g.land.eq(0).map({True:"water area (zero-land tract)",False:"land area"})
g["notes"]=g.land.eq(0).map({True:"Water-only correspondence; exclude from terrestrial planting supply.",False:"Full-tract overlap; not population weighted."})
f=study.merge(g,left_on="tract_geoid",right_index=True,how="left",validate="many_to_one")
assert len(f)==len(study) and f.cejst_disadvantaged_share.between(0,1).all()
spec={"tract_geoid":("string","GEOID","11-character 2020 tract","Study tract key"),
 "city_geoid":("string","GEOID","7-character study place; cross-city duplicates retained","Study city key"),
 "cejst_disadvantaged":("boolean","—","TRUE for strictly more than half of weighted area in designated 2010 tracts; exact half FALSE",flag),
 "cejst_disadvantaged_share":("decimal","fraction","Area-weighted mean of binary 2010 tract designation",flag+" and AREALAND_PART / AREAWATER_PART"),
 "n_tracts_2010":("integer","tracts","Distinct 2010 tracts with strictly positive weight","GEOID_TRACT_10"),
 "weighting":("string","—","Land area, with a water-area fallback only when entire tract has no land","AREALAND_TRACT_20; AREALAND_PART; AREAWATER_PART"),
 "partial_tract_sensitivity_share":("decimal","fraction","Alternative using 2010 disadvantaged percentage; assumes within-tract uniformity, including partial Tribal coverage",fraction),
 "source":("string","URL","CEJST snapshot","Zenodo"),"crosswalk_source":("string","URL","Relationship file","Census"),
 "accessed":("date","day","Snapshot acquisition date","Manifest"),"notes":("string","—","Geographic limitations","Crosswalk method")}
f["source"]=archive
f["crosswalk_source"]=url
f["accessed"]=day
h.table("cejst_v2_tract2020",f[list(spec)],spec)
print(len(f), "city–tract rows;",len(g),"tracts;",g.land.eq(0).sum(),"water-only;",f.cejst_disadvantaged.value_counts().to_dict())
