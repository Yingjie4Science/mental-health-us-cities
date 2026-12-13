"""Translate SAMHSA county and 2010 tract definitions to study tracts."""
from pathlib import Path
import zipfile

import pandas as pd

RAW = Path("data/external")
OUT = Path("data/derived")
KEYS = "docs/tasks/study_tracts.csv"
TX_DEFS = "https://www.samhsa.gov/data/sites/default/files/reports/rpt56947/2023-nsduh-sae-sub-region-defs/2023-nsduh-sae-sub-region-defs.htm"

def table36():
    with zipfile.ZipFile(RAW/"samhsa_nsduh_substate_estimates_2021_2023/tables.zip") as z:
        with z.open("NSDUHsubstateExcelTab36-2023.csv") as f:
            tab = pd.read_csv(f,skiprows=7,encoding="cp1252")
    for col in ["Small Area Estimate","95% CI (Lower)","95% CI (Upper)"]:
        tab[col] = tab[col].str.rstrip("%").astype(float)
    return tab

def norm(value):
    import re,unicodedata
    return re.sub("[^a-z0-9]","",unicodedata.normalize("NFKD",value).encode("ascii","ignore").decode().lower())

def membership():
    import re,html
    keys=pd.read_csv(KEYS,dtype=str)
    states=set(keys.tract_geoid.str[:2])
    lookup=pd.read_csv(RAW/"census_state_identifiers_task_d/state.txt",sep="|",dtype=str)
    state_ids=lookup.set_index("STATE_NAME").STATE
    counties=pd.read_csv(RAW/"census_national_county_identifiers_task_d/counties.txt",sep="|",dtype=str,encoding="utf-8")
    codes={}
    for row in counties.itertuples():
        name=re.sub(" (County|Parish)$","",row.COUNTYNAME)
        codes[row.STATEFP,norm(name)]=row.STATEFP+row.COUNTYFP
    tab=table36()
    by_region={(state_ids[r.State],norm(r["Substate Region"])):r.Order for _,r in tab[tab["Map Group"].isin([4,5])].iterrows() if r.State in state_ids}
    src=(RAW/"samhsa_nsduh_substate_definitions_2021_2023/definitions.htm").read_text()
    paragraphs=re.findall(r"<p\b[^>]*>(.*?)</p>",src,re.S|re.I)
    county_region={}
    ranges=[]
    state=None
    for para in paragraphs:
        line=" ".join(html.unescape(re.sub("<[^>]+>","",para)).split())
        header=re.search(r"map of (?:the )?(.+?) showing substate",line)
        if header:
            state=state_ids.get(header[1])
        if state not in states:
            continue
        match=re.match(r"The substate region referred to as (.*?) is made up of (.*)",line)
        if not match:
            continue
        name,definition=match.groups()
        order=by_region.get((state,norm(name)))
        if order is None:
            raise ValueError((state,name))
        if definition.startswith("the following"):
            names=definition.split(": ",1)[1].rstrip(".").replace("King and Queen","King AND Queen").replace("Lewis and Clark","Lewis AND Clark")
            for county in re.split(", | and ",names):
                county=county.removeprefix("and ").strip()
                code=codes.get((state,norm(county)))
                if code is None:
                    # Bedford city was an independent county-equivalent in the 2010 frame.
                    if state=="51" and county=="Bedford City":
                        code="51515"
                    else:
                        raise ValueError((state,county))
                assert code not in county_region or county_region[code]==order,(code,name)
                county_region[code]=order
        else:
            if state=="11":
                definition=definition.rstrip(".")+" in District of Columbia County"
            pattern=r"(all of the tracts|tracts? ([0-9][0-9,\s\-‐‑–and]*)) in ([A-Za-z. ]+?) County"
            for m in re.finditer(pattern,definition):
                code="11001" if state=="11" else codes[state,norm(m[3])]
                if m[1]=="all of the tracts":
                    county_region[code]=order
                else:
                    for low,high in re.findall(r"(\d{6})(?:\s*[-‐‑–]\s*(\d{6}))?",m[2]):
                        ranges.append((code+low,code+(high or low),order))
    rel=pd.read_csv(RAW/"census_tract_relationship_2010_2020/tab20_tract20_tract10_natl.txt",sep="|",dtype={"GEOID_TRACT_20":str,"GEOID_TRACT_10":str},usecols=["GEOID_TRACT_20","GEOID_TRACT_10","AREALAND_PART","AREAWATER_PART"])
    rel=rel[rel.GEOID_TRACT_20.str[:2].isin(states)].copy()
    old=rel.GEOID_TRACT_10
    rel["order"]=old.str[:5].map(county_region)
    for lo,hi,order in ranges:
        rel.loc[old.between(lo,hi),"order"]=order
    new=rel.GEOID_TRACT_20
    # For zero-land tracts only, compare water area.
    rel["area"]=rel.AREALAND_PART.where(rel.groupby(new).AREALAND_PART.transform("sum")>0,rel.AREAWATER_PART)
    sums=rel.groupby([new,"order"]).area.sum()
    sums=sums[sums>0].reset_index().sort_values(["area","order"],ascending=[False,True])
    best=sums.drop_duplicates("GEOID_TRACT_20").set_index("GEOID_TRACT_20")
    best["region_area_share"]=best.area/rel.groupby(new).area.sum()
    gaz=pd.read_csv(RAW/"census_2022_tract_internal_points/tracts.zip",sep="\t",usecols=["GEOID"],dtype=str)
    union=pd.concat([gaz.GEOID,keys.tract_geoid,new]).drop_duplicates()
    d=union[union.str[:2].isin(states)].to_frame("tract_geoid")
    d["state_fips"]=d.tract_geoid.str[:2]
    d["county_fips"]=d.tract_geoid.str[:5]
    d["region_area_share"]=d.tract_geoid.map(best.region_area_share)
    d["order"]=d.tract_geoid.map(best.order).where(d.region_area_share.gt(.5))
    direct=d.county_fips.map(county_region)
    d["assignment"]="2010 tract overlap: majority of 2020 tract area"
    county=d.order.isna() & direct.notna()
    d.loc[county,"order"]=direct[county]
    d.loc[county,"assignment"]="published whole-county definition"
    # Some published finer subdivisions are tabulated separately from the mapped areas.
    tx=pd.read_csv(RAW/"census_county_identifiers_task_d/tx.txt",sep="|",dtype=str)
    names=d.county_fips.map(tx.set_index(tx.STATEFP+tx.COUNTYFP).COUNTYNAME.str.removesuffix(" County"))
    for parent,child,other,subset in [
        ("Region 3","Region 3a","Region 3bc","Collin Dallas Denton Ellis Hunt Kaufman Navarro Rockwall"),
        ("Region 6","Region 6bc","Region 6a","Brazoria Galveston Matagorda"),
        ("Region 7","Region 7a","Region 7bcd","Bastrop Blanco Burnet Caldwell Fayette Hays Lee Llano Travis Williamson"),
        ("Region 11","Region 11c (Hidalgo)","Region 11abd","Hidalgo")]:
        mask=d.order.eq(by_region["48",norm(parent)])
        assert mask.any() and names[mask].notna().all()
        subset_mask=names.isin(subset.split())
        for label,select in [(child,subset_mask),(other,~subset_mask)]:
            d.loc[mask & select,"order"]=by_region["48",norm(label)]
        d.loc[mask,"assignment"]="Texas county subdivision (Table 44)"
    missing=d.order.isna()
    state_tab=tab[tab["Map Group"]==3]
    d.loc[missing,"order"]=d.loc[missing,"state_fips"].map(dict(zip(state_tab.State.map(state_ids),state_tab.Order)))
    d.loc[missing,"assignment"]="state fallback: no majority substate assignment"
    d=d.join(tab.set_index("Order")[["Substate Region","Small Area Estimate","95% CI (Lower)","95% CI (Upper)"]],on="order")
    d["region_id"]="table36-"+d.order.astype(int).astype(str)
    # The DBF's text state names and interval fields have inconsistencies.
    # Match official IDs only, using the FIPS field and published region name.
    import geopandas as gpd
    attrs=gpd.read_file(RAW/"samhsa_nsduh_substate_boundaries_2021_2023/SubstateRegionData212223.dbf",
                        columns=["ST_FIPS","SR_NAME","REG_FIP"],ignore_geometry=True)
    identifiers={(r.ST_FIPS,norm(r.SR_NAME)):r.REG_FIP for r in attrs.itertuples()}
    for order, rows in d.groupby("order"):
        if int(tab.loc[tab.Order.eq(order),"Map Group"].iloc[0])==4:
            first=rows.iloc[0]
            d.loc[rows.index,"region_id"]=identifiers[first.state_fips,norm(first["Substate Region"])]
    d.loc[missing,"region_id"]="state-"+d.loc[missing,"state_fips"]
    return d.drop(columns="order").rename(columns={"Substate Region":"region_name","Small Area Estimate":"nsduh_pct","95% CI (Lower)":"nsduh_lo","95% CI (Upper)":"nsduh_hi"})

if __name__ == "__main__":
    keys=pd.read_csv(KEYS,dtype=str)
    x=keys.merge(membership(),how="left",validate="many_to_one")
    cols=["city_geoid","tract_geoid","county_fips","state_fips","region_id","region_name","assignment","region_area_share"]
    x[cols].to_csv(OUT/"tract_geography_crosswalk.csv",index=False)
