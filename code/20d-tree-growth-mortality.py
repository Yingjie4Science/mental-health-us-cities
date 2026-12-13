"""Build age-specific, regional crown-area scenarios from the USFS Urban Tree Database."""
import csv
from datetime import datetime
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import ZipFile
from importlib import import_module
from collections import defaultdict
import hashlib
import json
import math
import shutil
import statistics
import pandas as pd
import requests

h = import_module("22_funding_io")
raw = h.RAW / "usfs_tree_growth_and_survival"
raw.mkdir(exist_ok=True, parents=True)
base = "https://www.fs.usda.gov/rds/archive/products/RDS-2016-0005/"
archive_url = base + "RDS-2016-0005.zip"
lookup = ["10.2737/RDS-2016-0005", "10.2737/PSW-GTR-253",
          "10.1016/j.ufug.2011.05.008", "10.48044/jauf.2019.015", "10.15365/cate.3152010"]
files = ["TS1_Regional_information.csv", "TS2_Regional_species_and_counts.csv",
         "TS4_Growth_eqn_forms.csv", "TS6_Growth_coefficients.csv"]
timestamps_path = raw / "access_times.json"
timestamps = json.loads(timestamps_path.read_text()) if timestamps_path.exists() else {}
def stamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")

if not all((raw / name).exists() for name in files + ["observed_species_ranges.csv"]):
    # Estimate 1.14 MB compressed. Never persist the zip or individual street address records.
    if shutil.disk_usage(raw).free < 10_000_000_000 + 6_000_000:
        raise RuntimeError("Insufficient disk headroom")
    packed = h.bounded(archive_url, 3_000_000)
    observed = defaultdict(lambda: [[], []])
    fetched = stamp()
    with ZipFile(BytesIO(packed)) as source:
        for name in files:
            (raw / name).write_bytes(source.read("Data/" + name))
            timestamps[name] = fetched
        tree_text = source.read("Data/TS3_Raw_tree_data.csv").decode("cp1252")
        for tree in csv.DictReader(StringIO(tree_text)):
            sizes = observed[(tree["Region"].replace(" ",""), tree["SpCode"])]
            for group,field in zip(sizes, ["Age", "DBH (cm)"]):
                try:
                    value = float(tree[field])
                    if value > 0: group.append(value)
                except ValueError:
                    pass
    with (raw / "observed_species_ranges.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["region","species","age_min","age_max","dbh_min","dbh_max"])
        for key,(ages,dbh) in sorted(observed.items()):
            if ages and dbh: writer.writerow([*key,min(ages),max(ages),min(dbh),max(dbh)])
    timestamps["observed_species_ranges.csv"] = fetched

if not (raw / "crossref_titles.json").exists():
    citations = {}
    for doi in lookup:
        resp = requests.get("https://api.crossref.org/works/"+doi,timeout=30)
        resp.raise_for_status()
        metadata = resp.json()["message"]
        assert metadata["DOI"].lower() == doi.lower()
        citations[doi] = {"title":metadata["title"][0], "retrieved":stamp()}
    (raw / "crossref_titles.json").write_text(json.dumps(citations,indent=2)+"\n")
    timestamps["crossref_titles.json"] = stamp()
timestamps_path.write_text(json.dumps(timestamps,indent=2)+"\n")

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
    for age in (5,10,20,30):
        if not float(bounds["age_min"]) <= age <= float(bounds["age_max"]): continue
        dbh = estimate(size,age)
        if not float(bounds["dbh_min"]) <= dbh <= float(bounds["dbh_max"]): continue
        diameter = estimate(width,dbh)
        if diameter <= 0: continue
        crown[key[0],species_types[key],age].append(math.pi*(diameter/2)**2)
types = {"BD":"broadleaf deciduous","BE":"broadleaf evergreen","CE":"conifer evergreen","PE":"palm evergreen"}
sizes = {"S":"small","M":"medium","L":"large"}
rows=[]
for (region,group,age),areas in sorted(crown.items()):
    rows.append(dict(parameter="projected_crown_area",value=round(statistics.median(areas),3),
        unit="m2 per live tree",range=f"{min(areas):.3f}–{max(areas):.3f}",
        region_or_species=f"{regions[region]} / {types[group[:2]]}, {sizes[group[2]]}",
        source="McPherson, van Doorn & Peper (2016), "+lookup[0]+"; "+lookup[1],
        source_url="https://doi.org/"+lookup[0],table_or_page="TS1–TS4; TS6 age→dbh→crown dia, observed age/size ranges; GTR Appendix 5 growth example; Jan 2020 errata",
        age_years=age,n_species=len(areas),notes=("Range support from TS6 observed-response ranges. " if region in {"NoEast", "LoMidW"} else "Range support from TS3 individual observations. ") + "Equal-species median and full species range for living sampled species with observed age and DBH support. Circular projection. Heights: small <8 m, medium 8–15 m, large >15 m. No crown-overlap deduction."))

# Published summaries give ranges of estimates, not sampling confidence intervals.
# Leave the central value missing for published intervals instead of inventing a mean.
def add(p,value,unit,interval,scope,author,doi,loc,notes,age=None):
    rows.append(dict(parameter=p,value=value,unit=unit,range=interval,region_or_species=scope,source=author+", "+doi,
        source_url="https://doi.org/"+doi,table_or_page=loc,notes=notes,age_years=age,n_species=None))
add("annual_mortality",None,"% per year","3.5–5.1","Street planting cohorts, pooled studies",
    "Roman & Scatena (2011)",lookup[2],"Figure 2 and Table 2","Range of regression estimates from pooled street planting cohorts; annual conditional rates.")
for p,interval,scope,n in [("annual_mortality_first_5yr","6.6–7.0","Planting cohorts ≤5 years",16),
            ("annual_mortality_after_5yr","2.8–3.8","Planting cohorts >5 years",8)]:
    add(p,None,"% per year",interval,scope,"Hilbert et al. (2019)",lookup[3],"p. 174, comparison by establishment phase",
        f"Range of reported median annual mortality estimates across {n} articles. Includes multiple planting settings.")
add("establishment_survival",91.3,"% alive",None,"New York City street tree cohort",
    "Lu et al. (2010 journal issue; repository lists 2011)",lookup[4],"Table 4, 2 years after planting",
    "Core cohort of 45,094 planted trees; 41,169 alive at municipal guarantee inspection. Baseline for a cohort; do not apply two-year survival and annual mortality to the same two years.",2)
spec={"parameter":("string","—","Measured quantity or model output"),"value":("number","row unit","Median projected area or published scalar; NA for interval-only sources"),
      "unit":("string","—","Quantity units"),"range":("string","row unit","Minimum–maximum across modeled species, or literature range as indicated"),
      "region_or_species":("string","—","USFS climate region and life form/mature height, or mortality study setting"),
      "source":("string","—","Bibliographic citation and Crossref-checked DOI"),"source_url":("string","URL","Primary source or DOI"),
      "table_or_page":("string","—","Locator"),"age_years":("integer","years","Age for area model or cumulative survival observation"),
      "n_species":("integer","species","Count of region-specific species equations with observed predictor support at age"),
      "notes":("string","—","Scope, estimand and limitations")}
h.table("tree_growth_mortality_parameters",pd.DataFrame(rows),{k:(*v,"USFS tables or cited paper listed in row") for k,v in spec.items()})
man=["# USFS Urban Tree Database and urban tree mortality evidence","",
     "Publisher USDA Forest Service Research Data Archive. 2016 release, CSVs incorporating January 2020 corrections. USFS data are available without access restrictions; cite the authors and DOI. Crossref bibliographic metadata used for DOI verification. See dataset metadata for original use terms.","",
     "| File | Bytes | SHA-256 | Retrieved (ISO 8601) | Retrieved by | Source |","|---|---:|---|---|---|---|"]
for name in files+["observed_species_ranges.csv","crossref_titles.json","access_times.json"]:
    b=(raw/name).read_bytes()
    when=timestamps.get(name,max(timestamps.values()))
    u="https://api.crossref.org/works/" if name=="crossref_titles.json" else archive_url
    if name == "access_times.json": u="Accession timestamps of the above sources"
    man.append(f"| {name} | {len(b)} | {hashlib.sha256(b).hexdigest()} | {when} | Codex / unknown (exact ID not shown) | {u} |")
man.extend(["","USFS archive accessed in memory. Only TS1, TS2, TS4, TS6 and per-species observed predictor bounds from TS3 are retained. Tree identifiers and addresses are discarded. Literature values are transcribed from the articles identified by DOI and locator in the parameter table; reviewed 2026-12-12."])
(raw/"MANIFEST.md").write_text("\n".join(man)+"\n")
print(len(rows), "rows;",len(crown),"crown strata;",len({k[0] for k in crown}),"regions")
