"""Match general-purpose municipal governments by FIPS and aggregate FY2022 finance items."""
from importlib import import_module
import zipfile
from collections import defaultdict
import pandas as pd

h=import_module("22_funding_io")
folder="census_governments_finance_2022"
name="2022_Individual_Unit_File.zip"
url="https://www2.census.gov/programs-surveys/gov-finances/tables/2022/"+name
path=h.snapshot(folder,name,url,120_000_000)
control_url = "https://www2.census.gov/programs-surveys/gov-finances/tables/2022/22slsstab1.xlsx"
control = h.snapshot(folder, "22slsstab1.xlsx", control_url, 3_000_000)
with zipfile.ZipFile(path) as zipf:
    finance=next(n for n in zipf.namelist() if "FinEstDAT" in n)
    pid=next(n for n in zipf.namelist() if "Fin_PID" in n)
    disclaimer=next(n for n in zipf.namelist() if "Disclaimer" in n)
    day=h.manifest(folder,"US Census Bureau","2022 Census of Governments Finance, individual units",
        f"{finance.split('/')[-1]}, disclaimer July 30 2026","public Census data; see included disclaimer",
        [(name,url),(control.name,control_url)],"PID and finance field positions are documented in the enclosed technical PDF. Unit series are not individually reviewed. Estimates may include imputation and non-sampling error. The Bureau is the data source and has not reviewed this analysis.")
    cities=pd.read_csv(h.CITIES,dtype=str)
    study=set(cities.city_geoid)
    units={}
    for row in zipf.read(pid).decode("latin1").splitlines():
        geoid=row[:2]+row[111:116]
        if row[2]=="2" and geoid in study:
            if geoid in units:
                raise ValueError("Ambiguous municipal unit "+geoid)
            units[geoid]=(row[:12],row[12:76].strip(),int(row[116:125]),2000+int(row[125:127]))
    ids={u[0] for u in units.values()}
    items=defaultdict(dict)
    with zipf.open(finance) as records:
        for raw in records:
            row=raw.decode("ascii")
            gov=row[:12]
            if gov in ids:
                key=row[12:15]
                if key in items[gov] or row[27:31]!="2022":
                    raise ValueError("Nonunique government/item/year")
                items[gov][key]=(int(row[15:27]), row[31])
# Item list matches object classes in the 2022 public-use file. Suffixes 90–94 are
# liquor and utilities. Include government transfers, interest and subsidies. Insurance
# trust flows use separate codes. Trusts, debt principal and financial assets are excluded.
def is_general(k):
    return (k[0] in "EFG" and k[1:].isdigit() and int(k[1:])<90) or k in {"I89","J19","L89","Q12","Q18","S89"} or (k[0]=="M" and int(k[1:])<90)


def total(data, keys):
    if not keys or any(data[k][1]=="M" for k in keys):
        return None
    return 1000*sum(data[k][0] for k in keys)


special={
    "0667000":"Combined city and county.",
    "0820000":"Combined city and county.",
    "4260000":"City-county government.",
    "2205000":"City-parish unit; finance and population refer to the scopes defined by Census.",
    "1150000":"District government with local and state functions.",
    "3651000":"City spans five boroughs/counties.",
    "2404000":"Independent city.",
    "2965000":"Independent city.",
    "5157000":"Independent city.",
    "5167000":"Independent city."}
rows=[]
for geo in cities.city_geoid:
    gov,unit,pop,year=units[geo]
    data=items[gov]
    general={k for k in data if is_general(k)}
    parks=general.intersection({"E61","F61","G61","M61"})
    note=special.get(geo,"Municipal unit.")
    if not parks:
        note+=" No parks expenditure item in unit file; no zero assumed."
    if any(data[k][1]=="M" for k in general):
        note+=" A contributing item is flagged unknown."
    rows.append(dict(city_geoid=geo,government_id=gov,government_name=unit,survey_year=2022,
        total_general_expenditure_usd=total(data,general),parks_recreation_expenditure_usd=total(data,parks),
        population=pop,population_year=year,general_item_flags=",".join(sorted({data[k][1] for k in general})),
        parks_item_flags=",".join(sorted({data[k][1] for k in parks})) or None,notes=note,source=url,accessed=day))
f=pd.DataFrame(rows)
for field in ["total_general_expenditure_usd","parks_recreation_expenditure_usd"]:
    f[field]=f[field].astype("Int64")
assert f.government_id.is_unique and len(f)==len(cities)
assert (f.parks_recreation_expenditure_usd.dropna()<=f.total_general_expenditure_usd.loc[f.parks_recreation_expenditure_usd.notna()]).all()
spec={
 "city_geoid":("string","GEOID","7-character state and place code","PID positions 1–2 and 112–116; study city file"),
 "government_id":("string","ID","12-character Census municipal unit ID, type 2","PID 1–12"),
 "government_name":("string","—","Official unit name","PID 13–76"),"survey_year":("integer","year","Finance survey year","finance 28–31"),
 "total_general_expenditure_usd":("integer","nominal USD","General operations and capital plus general interest, subsidies and intergovernmental expenditure, excluding utilities, liquor stores and insurance trusts","Unit finance items, 13–15; thousands in 16–27 multiplied by 1000; item predicate in 22d"),
 "parks_recreation_expenditure_usd":("integer","nominal USD","Reported function 61 expenditure, including transfers; missing if no item or unknown value","E61, F61, G61 if present, M61; thousands × 1000"),
 "population":("integer","persons","Government population in finance directory; as defined by source","PID 117–125"),
 "population_year":("integer","year","Reference year of PID population","PID 126–127"),
 "general_item_flags":("string","codes","Distinct source flags on general items; R reported, A analyst correction, I imputed, S alternative source, M unknown, N not applicable","Finance position 32"),
 "parks_item_flags":("string","codes","Same flags for reported parks items","Finance position 32"),
 "notes":("string","—","Jurisdiction scope and missingness","Census unit name and government geography; item presence"),
 "source":("string","URL","Source archive","US Census Bureau"),"accessed":("date","day","Download date","Source manifest")}
h.table("city_finances_cog",f,spec)
print(f.notna().sum().to_dict());print(f[f.parks_recreation_expenditure_usd.isna()].government_name.tolist())
print(f[f.city_geoid.eq("1150000")][["total_general_expenditure_usd","parks_recreation_expenditure_usd"]])

# Compare the one DC municipal government to same-release municipal item totals.
with zipfile.ZipFile(path) as zipf:
    reference = {}
    for raw in zipf.read(next(n for n in zipf.namelist() if "statetypepu" in n)).decode().splitlines():
        if raw[:3]=="116" and raw[8:20].strip():
            reference[raw[4:7]]=int(raw[8:20]) * 1000
dc = f[f.city_geoid.eq("1150000")].iloc[0]
assert sum(a for k,a in reference.items() if is_general(k)) == dc.total_general_expenditure_usd
assert sum(reference.get(k,0) for k in ["E61","F61","G61","M61"]) == dc.parks_recreation_expenditure_usd
# Preserve the distinct published-summary comparison for the report; do not splice series.
import xml.etree.ElementTree as ET
with zipfile.ZipFile(control) as book:
    sheet=ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    published_dc_parks = int(sheet.find(".//{*}c[@r='AY131']/{*}v").text)*1000
print("DC parks, individual-unit series vs separately published summary table:",dc.parks_recreation_expenditure_usd,published_dc_parks)
