"""Estimate circular live crown projections from the USFS Urban Tree Database."""
import csv
import math
import statistics
import runpy
from pathlib import Path
from collections import defaultdict
import pandas as pd

cost=runpy.run_path("code/24b-planting-costs.py")
write=cost["common"]["write"]
raw=Path("data/external/usfs_tree_growth_and_survival")
files=["TS1_Regional_information.csv","TS2_Regional_species_and_counts.csv","TS4_Growth_eqn_forms.csv","TS6_Growth_coefficients.csv"]
# Same fitted equations and support checks as task A, extended to age 40.
def read(name):
    with (raw / name).open(encoding="cp1252") as f: return list(csv.DictReader(f))
def number(src,k):
    return float(src[k]) if src[k].strip() else 0.0
def estimate(row,x):
    name = row["EqName"]
    a,b,c,d,e = [number(row,k) for k in "abcde"]
    if name in {"lin","quad","cub","quart"}:
        return a + b*x + c*x**2 + d*x**3 + e*x**4
    # TS4 / January 2020 errata: c is the MSE. TS4 places the w1 log correction
    # inside the outer logarithm. Weighted w2–w4 use a multiplier on MSE/2.
    weights = [1, math.sqrt(x), x, x*x]
    weight = weights[int(name[-1])-1]
    if name == "loglogw1":
        return math.exp(a + b*math.log(math.log1p(x) + c/2))
    if name.startswith("loglogw"):
        return math.exp(a + b*math.log(math.log1p(x)) + weight*c/2)
    if name.startswith("expow"):
        return math.exp(a + b*x + weight*c/2)
    raise ValueError(name)

regions = {r["Region Code"].replace(" ",""):r["Region Name"] for r in read(files[0])}
species_types = {(r["Region"].replace(" ",""),r["SpCode"]):r["Tree Type"] for r in read(files[1])}
ranges = {(r["region"],r["species"]):r for r in read("observed_species_ranges.csv")}
pairs = defaultdict(dict)
for row in read(files[3]):
    key = row["Region"].replace(" ",""), row["SpCode"]
    pairs[key][(row["Independent variable"],row["Predicts component "])] = row
crown = defaultdict(list)
for key, pair in pairs.items():
    size = pair.get(("age","dbh"))
    width = pair.get(("dbh","crown dia"))
    if not size or not width or key not in species_types: continue
    bounds = ranges.get(key)
    # TS3 lacks usable individual ages spanning the requested ages in these regions.
    # The source's separately fitted DBH→age model gives the observed AGE range,
    # and its age→DBH model gives the observed DBH range. Neither inverse equation is evaluated.
    if key[0] in {"NoEast", "LoMidW"}:
        inverse_age = pair.get(("dbh", "age"))
        if inverse_age:
            minimum, maximum = "Data min (from raw data)", "Data max (from raw data)"
            bounds = {"age_min":inverse_age[minimum], "age_max":inverse_age[maximum],
                      "dbh_min":size[minimum], "dbh_max":size[maximum]}
    if not bounds or any(not str(v).strip() for v in bounds.values()): continue
    for age in (20,40):
        if not float(bounds["age_min"]) <= age <= float(bounds["age_max"]): continue
        dbh = estimate(size,age)
        if not float(bounds["dbh_min"]) <= dbh <= float(bounds["dbh_max"]): continue
        diameter = estimate(width,dbh)
        if diameter <= 0: continue
        crown[key[0],species_types[key][-1],age].append(math.pi*(diameter/2)**2)
source="https://www.fs.usda.gov/rds/archive/products/RDS-2016-0005/"
guide="https://research.fs.usda.gov/download/treesearch/36468.pdf#page=2"
stock="https://www.publicgardens.org/wp-content/uploads/2018/03/nrs2018nowak003.pdf#page=9"
rows=[]
for code,region in regions.items():
    for size,label in {"S":"small","M":"medium","L":"large"}.items():
        for age in (20,40):
            vals=crown[code,size,age]
            rows.append(dict(region=region,size=label,age_years=age,n_species=len(vals),
                area_m2=statistics.median(vals) if vals else None,
                low_m2=min(vals,default=None),high_m2=max(vals,default=None),
                source=source,page="TS1, TS2, TS3 observed ranges, TS4, TS6; 2020 errata",
                notes="Equal species weights among supported age and DBH. Missing means no supported species."))
# Fill unsupported study-region cells using an age-specific published guide example.
for r in rows:
    if r["n_species"] or r["region"] not in ("Northeast","Midwest"): continue
    if r["region"]=="Northeast":
        diameter_ft=24 if r["age_years"]==20 else 37
        url="https://www.itreetools.org/documents/443/PSW_GTR202_Northeast_CTG.pdf"
        locator="Table 1, red maple at 20; crown diameter graph, PDF 39 at 40 (approximate)"
    else:
        diameter_ft=35
        url="https://research.fs.usda.gov/download/treesearch/25927.pdf"
        locator="Figure 13, p.22, crabapple at 40 (approximate graph reading)"
    area=math.pi*(diameter_ft*0.3048/2)**2
    r.update(source=url,page=locator,area_m2=area,low_m2=area,high_m2=area,n_species=1,
             notes="Single guide species example where TS6 support is insufficient.")
rows.append(dict(region="national",size="stocking sensitivity",n_species=None,age_years=None,
    area_m2=4046.8564224/207,low_m2=4046.8564224/250,high_m2=4046.8564224/164,source=stock,
    page="Table 4, 34 urban areas, trees per acre of urban tree cover",notes="Area of urban tree cover per stem and ±1 SE density sensitivity. No crown age or size; unused in baseline."))

mapping={
"SWDsrt":"Chandler|Gilbert|Glendale|Mesa|Phoenix|Henderson|Las Vegas",
"SoCalC":"Anaheim|Chula Vista|Irvine|Long Beach|Los Angeles|San Diego|Santa Ana",
"InlEmp":"Riverside|San Bernardino","InlVal":"Fresno|Stockton","SacVal":"Sacramento",
"NoCalC":"Oakland|San Francisco|San Jose","NMtnPr":"Denver","InterW":"Albuquerque|El Paso",
"TpIntW":"Boise City|Spokane","PacfNW":"Portland|Vancouver",
"NoEast":"Boston|Baltimore|Washington|Jersey City|Newark|Buffalo|New York|Rochester|Syracuse|Yonkers|Philadelphia|Pittsburgh",
"MidWst":"Chicago|Detroit|Grand Rapids|Minneapolis|St. Paul|Lincoln|Omaha|Madison|Milwaukee|Cleveland|Toledo",
"LoMidW":"St. Louis|Overland Park|Akron|Cincinnati|Columbus",
"Piedmt":"Atlanta|Charlotte|Raleigh|Arlington|Austin|Dallas|Fort Worth|Garland|Grand Prairie|Irving|Plano|San Antonio|Richmond",
"GulfCo":"Baton Rouge|Houston|Norfolk"}
city_region={city:regions[code] for code,names in mapping.items() for city in names.split("|")}
if __name__=="__main__":
    f=pd.DataFrame(rows)
    f["date_accessed"]=cost["common"]["DATE"]
    write("crown_area_by_region",f,cost["dictionary"](f,dict.fromkeys(["area_m2","low_m2","high_m2"],"m²"),dict(area_m2="Median live crown area, or stocking-based area per stem on the designated sensitivity row",low_m2="Minimum supported species area, or stocking sensitivity",high_m2="Maximum supported species area, or stocking sensitivity",age_years="USFS tree age used as proxy for years from planting"),source))
    cities=pd.read_csv("docs/tasks/study_cities_73.csv",dtype=str)[["city_geoid","city_name","state"]]
    assert len(cities)==73 and set(cities.city_name)==set(city_region)
    cities["region"]=cities.city_name.map(city_region)
    cities["reference_city"]=cities.region.map({r["Region Name"]:r["City"] for r in read(files[0])})
    cities["arid_52_71"]=cities.region.isin(["Southwest Desert","Interior West"])
    cities["source"]=guide
    cities["date_accessed"]=cost["common"]["DATE"]
    cities["notes"]="Analyst map interpretation and climate analogue at city scale; confirm boundary cities locally."
    write("city_tree_guide_region",cities,cost["dictionary"](cities,{},dict(city_geoid="Seven-character Census place identifier",arid_52_71="Desert Southwest and Albuquerque sensitivity group"),"Study city list, i-Tree Fig. 1 and USFS TS1"))
