"""Transcribe published planting and maintenance prices and standardize their purchasing power."""
from pathlib import Path
import runpy
import zipfile
import pandas as pd

common = runpy.run_path("code/24a-planting-crosswalk.py")
sources = {}
records = []

def source(key, title, url, page, place, state, year, kind):
    sources[key] = dict(source=title, url=url, page=page, city_or_region=place,
                        state=state, price_year=year, source_type=kind)

def add(key, sid, setting, value, unit, scope, prep="unspecified", care="unspecified",
        size="unspecified", notes="", mortality=False, amortized=False, **updates):
    records.append(dict(source_id=key, publication=sid, setting=setting, cost_value=value,
        cost_unit=unit, components_included=scope, components_excluded="Other components unpriced unless explicitly listed",
        tree_size_at_planting=size, survival_adjusted=mortality, includes_planting=amortized,
        land_acquisition="no purchase item identified", site_preparation=prep, establishment_care=care,
        date_accessed=common["DATE"], notes=notes, **(sources[sid] | updates)))

source("PHL","Philadelphia Tree Plan","https://www.phila.gov/documents/urban-forest-strategic-plan/","76–77","Philadelphia","PA",2023,"plan")
for key,setting,v in [("park","park",500),("campus","campus",800),("yard","yard",100),("street","street",900)]:
    add("phl_"+key,"PHL",setting,v,"tree","Planting and establishment; excludes city staff and regulatory review",care="included")
add("phl_manage","PHL","natural management",26000,"acre","Natural lands management; excluded from planting recipes")
source("NYC","NYC Realm of Possibility","https://www.nyc.gov/assets/publicrealm/downloads/pdf/Realm-of-Possibility-CPRO-Report.pdf","13","New York","NY",2024,"report")
add("ny24","NYC","street",3300,"tree","Municipal street installation")
add("ny21","NYC","street",3550,"tree","FY21 street tree",price_year=2021,url="https://forestforall.nyc/wp-content/uploads/2024/08/Crains-New-York-Business_It-costs-the-city-3300-to-plant-a-tree.-Heres-why.pdf",source="Crain’s NYC cost retrospective",source_type="secondary (coordinator verified)",page="FY21 comparison")
add("ny25","NYC","street",3110,"tree","Municipal street installation",price_year=2025,url="https://citymeetings.nyc/meetings/new-york-city-council/2025-03-20-0100-pm-committee-on-parks-and-recreation/chapter/discussion-on-street-tree-planting-costs-and-allocation/",source="NYC Council Parks hearing",page="March 20 testimony")
source("MONT","Tree Canopy Law FY24 report","https://assets.montgomerycountymd.gov/files/tree-canopy-law-annual-report.pdf","1, 3","Montgomery County","MD",2024,"report")
add("mont","MONT","mixed",459,"tree","Stock, planting, deer protection, stakes",care="2 yr for about one-third",notes="All-year average $450 has no single price year.")
source("MW","MWCOG Conserving Trees and Forests","https://www.mwcog.org/documents/2024/04/10/conserving-trees-and-forests-in-metropolitan-washington-climate--energy-tree-canopy/","PDF 64","Metropolitan Washington","DC/MD/VA",2024,"report")
for size,vals,unit in [("sapling",[35,140],"tree"),("sapling",[6000,14000],"acre"),("seedling",[.25,.45],"tree"),("seedling",[100,200,600],"acre"),("1.5 inch",[375],"tree"),("2 inch",[500],"tree"),("2 inch",[20000],"acre")]:
    for i,v in enumerate(vals):
        add(f"mw_{size}_{unit}{i}","MW","restoration",v,unit,"Stock or planting benchmark as priced",size=size,notes="Saplings 150–600/acre; caliper stock 40/acre. Seedling spacing unspecified.")
source("PHX","Shade Phoenix adopted plan","https://www.phoenix.gov/content/dam/phoenix/heatsite/documents/BP_ShadePhoenixPlan_Report_031025_EN.pdf","44","Phoenix","AZ",2024,"plan")
for k,v,u,s in [("box",750,"tree","Boxed stock and installation labor"),("kit",300,"tree","One-time irrigation equipment"),("water0",0,"tree-year","Water within allowance"),("water",57.16,"tree-year","One extra water unit annually"),("water2",114.32,"tree-year","Two extra water units annually"),("prune",100,"tree-year","Pruning: $300 per three years after first two years")]:
    add("phx_"+k,"PHX","arid restoration",v,u,s,size="24-inch box")
add("phx_yard","PHX","yard",1088,"tree","Installed programme tree, outreach and irrigation kit",care="kit",page="57")
add("phx_stock","PHX","yard",180,"tree","Stock only",page="57")
source("DES","Desert Southwest Community Tree Guide","https://www.itreetools.org/documents/439/CUFR_72_Desert_Southwest_CTG.pdf","Appendix B, 77–78","Southwest desert reference city","AZ",2004,"report")
for k,v,setting,unit,scope in [("public",190,"arid restoration","tree","Public installation with staking and mulch"),("private",330,"yard","tree","Private planting"),("prune",15.63,"public","tree-year","Medium public tree pruning"),("yardprune",5.25,"yard","tree-year","Medium yard tree pruning")]:
    add("des_"+k,"DES",setting,v,unit,scope,size="24-inch box" if unit=="tree" else "medium mature size")
source("LA","Kunsch & Parks, Tree Planting Cost-Benefit Analysis","https://www.treepeople.org/wp-content/uploads/2021/07/tree-planting-cost-benefit-analysis-a-case-study-for-urban-forest-equity-in-los-angeles.pdf","Tables 2–3, printed pp.15–16; cutout on p.14","Los Angeles County","CA",2021,"report")
for k,v,setting,u,scope in [("yard",22,"yard","tree-year","40-year annualized medium yard costs"),("public",34,"public","tree-year","40-year annualized medium public costs"),("plant",550,"street pit","tree","Install 24-inch boxed tree"),("care",1080,"street pit","tree","Three-year establishment"),("cutlo",28,"street pit","square foot","Concrete cutting, disposal and soil backfill"),("cuthi",34,"street pit","square foot","Concrete cutting, disposal and soil backfill"),("trim",165,"street","pruning event","LA County pruning cycle 3 or 6 years")]:
    add("la_"+k,"LA",setting,v,u,scope,prep="concrete and backfill" if "cut" in k else "unspecified",care="3 years" if k=="care" else "unspecified",amortized=k in ("yard","public"),mortality=k in ("yard","public"),price_year=2020 if k in ("yard","public") else 2021)
source("EC","El Cerrito FY24–25 Master Fee Schedule","https://www.elcerrito.gov/DocumentCenter/View/20608/El-Cerrito-Master-Fee-Schedule-FY-2024-25","PDF 27–28, street tree permits","El Cerrito","CA",2024,"budget")
for k,v,unit,scope in [("plant",354,"tree","Permit, stock, installation, stakes, mulch, water bag"),("cut",219,"16 square feet","Initial concrete removal"),("extra",14,"square foot","Concrete removal beyond first 16 square feet"),("care",917,"tree","Three years establishment care")]:
    add("ec_"+k,"EC","street pit",v,unit,scope,prep=scope if k in ("cut","extra") else "separate fee",care="3 years" if k=="care" else "separate fee",size="15 gallon")
source("ATX", "City of Austin, Assessment of the Care, Maintenance, and Planting of Public Trees",
       "https://services.austintexas.gov/edims/document.cfm?id=248895",
       "p. 14 (PDF 16), paragraph above Table 4 and Table 4", "Austin", "TX", 2014, "report")
add("atx_park", "ATX", "park", 650, "tree", "Parks and public right-of-way procurement, planting and irrigation",
    care="3 years", notes="July 2014 report year. Annual planting targets include replacements. The unit price is per newly planted tree.")
source("SOUTH","Costs and Trends of Southern Forestry Practices 2024","https://www.aces.edu/blog/topics/forestry/costs-trends-of-southern-forestry-practices-2024/","Tables 1, 2","US South","multi",2024,"survey")
for k,v,scope in [("hand",200.64,"Hand planted pine, 608/acre, stock, labor, oversight"),("machine",190.34,"Machine planted pine, 614/acre"),("prep",159.82,"Mechanical site preparation")]:
    add("south_"+k,"SOUTH","afforestation",v,"acre",scope,prep="mechanical" if k=="prep" else "separate practice",size="seedlings")
source("MD","Costs of Reducing Nutrients from Riparian Buffers in Western Maryland","https://www.cambridge.org/core/journals/journal-of-agricultural-and-applied-economics/article/costs-of-reducing-nutrients-from-riparian-buffers-in-western-maryland/3E10CB44C6513AA1357B84B9FDAA5F47","Establishment and maintenance costs","Western Maryland","MD",2019,"paper")
for k,v,u,scope in [("plant",1275,"acre","300 hardwood and shrub seedlings planted"),("guard",2016,"acre","Protective shelters"),("mow",40,"acre-year","Buffer mowing"),("infill",100,"acre","Second-year infill planting")]:
    add("md_"+k,"MD","riparian planting",v,u,scope,mortality=k=="infill")
source("PA","PA DEP Riparian Forest Buffer Guidance","https://www.dep.state.pa.us/dep/subject/advcoun/ag/2009/june2009/Riparian%20Forest%20Buffer%20Guidance.pdf","Cost examples, PDF 35","Pennsylvania","PA",2009,"guide")
for k,v,u,scope in [("plant",1523,"acre","435 stems/acre, initial planting"),("guard",2175,"acre","435 shelters"),("light",525,"acre","150 stems/acre initial planting"),("lightguard",750,"acre","150 shelters"),("mow",130,"acre-year","Mowing and herbicide years 1–5"),("prep",200,"acre","Invasive removal")]:
    add("pa_"+k,"PA","riparian planting",v,u,scope,prep="invasive removal" if k=="prep" else "separately priced")
source("OH","Youngstown Vacant Land Reuse Guide","https://www.yndc.org/sites/default/files/Vacant%20Land%20Reuse%20Guide_0.pdf","PDF 33","Youngstown","OH",2013,"guide")
add("oh_lot","OH","vacant lot",2600,"lot","Clearing, grading, soil, grass, two street trees and fence",prep="included",notes="June 2013 PDF creation year used as price vintage.")
source("LOT","South et al., greening vacant land randomized trial","https://jamanetwork.com/journals/jamanetworkopen/fullarticle/2688343/","Discussion, intervention costs","Philadelphia","PA",2018,"paper")
add("phl_lot","LOT","vacant lot",1597,"lot","Trash removal, grading, grass, trees and fencing",prep="included")
add("phl_lotmaint","LOT","vacant lot",180,"lot-year","Routine lot maintenance")
source("SC","Lake Greenwood watershed plan","https://www.des.sc.gov/sites/des/files/media/document/Lake_Greenwood_WBP_2022_0.pdf","Table 40","South Carolina","SC",2021,"plan")
add("sc612","SC","afforestation",280.23,"acre","NRCS practice 612 payment benchmark",notes="Payment is not a full resource cost; excluded from recipes.")
source("TN","NRCS Tennessee FY25 CST payment schedule","https://www.nrcs.usda.gov/sites/default/files/2024-11/fy25-tn-cstwp_0.pdf","Practice 391","Tennessee","TN",2025,"schedule")
add("tn391","TN","riparian planting",149.30,"acre","110 hardwoods with tubes, payment benchmark",notes="Excluded from recipes.")

source("BRANAS","Branas et al., citywide cluster randomized trial","https://pmc.ncbi.nlm.nih.gov/articles/PMC5866574/","Intervention description","Philadelphia","PA",2018,"paper")
add("phl_landarea","BRANAS","vacant lot",5,"land m²","Initial lot greening",prep="included",notes="Per land surface area. Same programme as LOT; excluded from canopy recipes.")
add("phl_landmaint","BRANAS","vacant lot",0.5,"land m²","Subsequent maintenance",notes="Interval not explicit in quoted estimate; excluded.")
def price_data():
    fetch=common["fetch"]
    cpi_file=fetch("task_e_bls_cpi","CPIAUCNS.csv","https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCNS","BLS national CPI-U all items NSA (CUUR0000SA0), FRED monthly mirror","US public economic series",300000)
    zip_path=fetch("task_e_bea_rpp","SARPP.zip","https://apps.bea.gov/regional/zip/SARPP.zip","BEA state regional price parity, SARPP, release through 2025","US federal public data",2000000)
    series=pd.read_csv(cpi_file,index_col=0,parse_dates=True).iloc[:,0]
    cpi=series.groupby(series.index.year).mean()
    with zipfile.ZipFile(zip_path) as z:
        name=next(n for n in z.namelist() if "SARPP_STATE" in n)
        raw=pd.read_csv(z.open(name),encoding="latin1",dtype=str)
    rpp=raw.loc[raw.LineCode.eq("1")].set_index("GeoName")["2025"].astype(float)
    return cpi,rpp

states=dict(zip("AZ CA CO DC GA ID IL KS LA MA MD MI MN MO NC NE NJ NM NV NY OH OR PA SC TN TX VA WA WI".split(),
    "Arizona|California|Colorado|District of Columbia|Georgia|Idaho|Illinois|Kansas|Louisiana|Massachusetts|Maryland|Michigan|Minnesota|Missouri|North Carolina|Nebraska|New Jersey|New Mexico|Nevada|New York|Ohio|Oregon|Pennsylvania|South Carolina|Tennessee|Texas|Virginia|Washington|Wisconsin".split("|")))

def dictionary(frame,units,details,source):
    standard={"date_accessed":"ISO date","price_year":"calendar or fiscal year","age_years":"years","n_species":"species count",
        "n_sources":"source count","yard_share":"fraction","street_share":"fraction","nlcd":"NLCD code",
        "cycle_years":"years","start_year":"year after planting","end_year":"year after planting",
        "survival_adjusted":"boolean","includes_planting":"boolean","arid_52_71":"boolean","rpp_adjusted":"boolean",
        "rank_irrigated":"ordinal rank","rank_unirrigated":"ordinal rank","cost_rank_in_region":"ordinal rank"}
    return {c:(units.get(c,standard.get(c,"text")),details.get(c,c.replace("_"," ")),source) for c in frame}

if __name__=="__main__":
    import statistics
    cpi,rpp=price_data()
    f=pd.DataFrame(records)
    f["price_year_basis"]="Fiscal, survey or report year; publication year proxy when underlying price vintage unspecified."
    f["cpi_factor"]=f.price_year.map(lambda y:cpi[2024]/cpi[y])
    f["state_rpp_2025"]=f.state.map(lambda s:statistics.mean(rpp[states[x]] for x in s.split("/")) if s!="multi" else float("nan"))
    f["cost_usd2024"]=f.cost_value*f.cpi_factor
    f["cost_usd2024_us_average"]=f.cost_usd2024/(f.state_rpp_2025.fillna(100)/100)
    common["write"]("planting_cost_by_setting",f,dictionary(f,dict(cost_value="nominal USD / cost_unit",state_rpp_2025="US=100",cpi_factor="ratio",cost_usd2024="local 2024 USD / cost_unit",cost_usd2024_us_average="national 2024 USD / cost_unit"),
        dict(survival_adjusted="Price includes mortality or replacement",includes_planting="Annual price includes amortized planting",publication="Source family for independent counts",state_rpp_2025="BEA all items; equal state weights for MWCOG; unavailable for regional forestry survey (factor 1 assumed)"),"Published source, URL and locator on each row; BLS CPI-U and BEA SARPP"))
