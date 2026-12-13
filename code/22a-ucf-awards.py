"""Download all award types, verify prime action counts, and separate direct and indirect flows."""
import io
import json
import re
import time
import zipfile
from importlib import import_module

import pandas as pd
import requests

h = import_module("22_funding_io")
api = "https://api.usaspending.gov/api/v2/"
folder = "usaspending_urban_forestry_actions"
root = h.RAW / folder
root.mkdir(parents=True, exist_ok=True)
period = [{"start_date": "2022-10-01", "end_date": "2025-09-30"}]
programs = ["10.675", "10.727"]
filters = {"time_period": period, "program_numbers": programs}
prime_fields = """assistance_transaction_unique_key assistance_award_unique_key award_id_fain action_date
 federal_action_obligation cfda_number recipient_name recipient_city_name recipient_state_code
 business_types_description primary_place_of_performance_city_name primary_place_of_performance_state_name
 primary_place_of_performance_code primary_place_of_performance_county_name primary_place_of_performance_zip_4
 primary_place_of_performance_scope transaction_description funding_opportunity_number usaspending_permalink""".split()
sub_fields = """subaward_sam_report_id prime_award_unique_key prime_award_fain subaward_number subaward_amount
 subaward_action_date subawardee_name subawardee_uei subawardee_city_name subawardee_state_code subawardee_business_types
 subaward_primary_place_of_performance_city_name subaward_primary_place_of_performance_state_code
 subaward_primary_place_of_performance_address_zip_code subaward_description prime_award_cfda_numbers_and_titles usaspending_permalink""".split()


def post(route, payload):
    r = requests.post(api + route, json=payload, timeout=60)
    r.raise_for_status()
    return r.json()


def load(name):
    return pd.read_csv(root / name, dtype=str, keep_default_na=False)


def acquire():
    counts = {}
    for program in programs:
        groups = post("search/spending_by_transaction_count/", {"filters": dict(filters, program_numbers=[program])})["results"]
        counts[program] = sum(groups.values())
    if sum(counts.values()) * 100_000 > 1_000_000_000:
        raise ValueError("Re-estimate size before continuing")
    job = post("download/search/", {"filters": filters, "spending_level": ["transactions", "subawards"]})
    for _ in range(120):
        status = requests.get(job["status_url"], timeout=30).json()
        if status["status"] == "finished":
            break
        if status["status"] == "failed":
            raise RuntimeError(status)
        time.sleep(3)
    else:
        raise TimeoutError(job["status_url"])
    data = h.bounded(job["file_url"], 100_000_000)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for kind, fields, name, org, business in [
            ("PrimeTransactions", prime_fields, "transactions.csv", "recipient_name", "business_types_description"),
            ("Subawards", sub_fields, "subawards.csv", "subawardee_name", "subawardee_business_types")]:
            matches = [n for n in archive.namelist() if n.startswith("Assistance_" + kind)]
            frame = pd.concat([pd.read_csv(archive.open(n), usecols=fields, dtype=str, keep_default_na=False) for n in matches])
            # Omit officer/address fields before persistence and withhold unclassified natural persons.
            private = frame[business].str.contains(r"(?:^|,)INDIVIDUAL(?:,|$)|SOLE PROP", case=False)
            unknown = frame[business].eq("") & ~frame[org].str.contains(r"CITY|COUNTY|TRIBE|COUNCIL|INC\b|FOUNDATION|ASSOCIATION|UNIVERSITY|DISTRICT|SOCIETY|CORPORATION|ALLIANCE|DEPARTMENT|SCHOOL|TOWN|INSTITUTE|NONPROFIT",case=False)
            frame.loc[private | unknown, org] = ""
            desc = "subaward_description" if kind == "Subawards" else "transaction_description"
            frame.loc[private | unknown, desc] = ""
            frame.to_csv(root / name, index=False)
    (root / "query.json").write_text(json.dumps({"query":job["download_request"],"url":job["file_url"],"count":counts,
            "download_sha256":h.hashlib.sha256(data).hexdigest(),"download_bytes":len(data)}, indent=2))


if not (root / "query.json").exists():
    acquire()
meta = json.loads((root / "query.json").read_text())
date = h.manifest(folder, "US Treasury, USAspending", "Urban forestry award actions and reported first-tier subawards",
                  "FY2023–25 action dates, all types", "public federal spending records",
                  [(n, meta["url"]) for n in ("transactions.csv","subawards.csv")] + [("query.json",api+"download/search/")],
                  "Original archive size and SHA-256, submitted filters and independent all-type prime counts are in query.json. Stored source extracts omit addresses, officers and unverified individual identities. Federal amounts are obligations, not cash outlays.")
p, s = load("transactions.csv"), load("subawards.csv")
assert p.cfda_number.value_counts().to_dict() == meta["count"]
assert p.assistance_transaction_unique_key.is_unique and s.subaward_sam_report_id.is_unique
assert p.action_date.between("2022-10-01","2025-09-30").all() and s.subaward_action_date.between("2022-10-01","2025-09-30").all()
cities = pd.read_csv(h.CITIES, dtype=str)


def norm(t):
    return re.sub(r"[^A-Z0-9 ]",""," ".join(str(t).split()).upper().replace("SAINT ","ST ").replace("ST.","ST").replace("&","AND")).strip()


lookup = {(r.state,norm(r.city_name)):r.city_geoid for r in cities.itertuples()}
lookup["ID","BOISE"] = "1608830"
for borough in ["BRONX","BROOKLYN","QUEENS","STATEN ISLAND","MANHATTAN"]:
    lookup["NY",borough] = "3651000"


def org_type(value):
    for pattern, label in [(r"UNIVERSITY|COLLEGE|HIGHER EDUCATION|EDUCATIONAL INSTITUTION|HISPANIC-SERVING","university"),
                           ("TRIBAL|INDIAN TRIBE","tribe"),("NONPROFIT|NON-PROFIT|NOT-FOR-PROFIT","non-profit"),
                           ("CITY|MUNICIPALITY","city"),("COUNTY","county"),("STATE GOVERNMENT","state"),
                           ("SPECIAL DISTRICT|SCHOOL DISTRICT","district")]:
        if re.search(pattern,value):
            return label
    return value.lower() or None


def match(city, state, name, home, home_state):
    geo = lookup.get((state,norm(city)))
    if geo:
        return geo,"performance city and state"
    if city and state:
        return None,"reported performance city outside study or unresolved"
    home = norm(home)
    ident = norm(name)
    # Postal city is insufficient, e.g. City of Bellefontaine Neighbors uses Saint Louis.
    accepted = {f"CITY OF {home}", f"{home} CITY OF", f"CITY AND COUNTY OF {home}",
                f"{home} CITY AND COUNTY OF",f"{home} CITY GOVERNMENT",f"CITY {home} TRANSSTREET"}
    aliases = {
        ("DC","WASHINGTON"):{"GOVERNMENT OF DISTRICT OF COLUMBIA"},
        ("NY","NEW YORK"):{"NEW YORK CITY DEPTPARKSREC"},
        ("NY","ROCHESTER"):{"CITY OF ROCHESTER CITY HALL"},
        ("CA","LOS ANGELES"):{"HOUSING AUTHORITY OF THE CITY OF LOS ANGELES"},
        ("TX","HOUSTON"):{"CITY OF HOUSTON TEXAS"},
        ("MD","BALTIMORE"):{"MAYOR AND CITY COUNCIL OF BALTIMORE"},
    }
    accepted.update(aliases.get((home_state,home),set()))
    if ident in accepted and (home_state,home) in lookup:
        return lookup[home_state,home],"named municipal recipient and state"
    return None,"no defensible study-city match"


def specs(fields, source):
    units = {"net_usd":"USD","obligated_usd":"USD","deobligated_usd":"USD","subaward_usd":"USD"}
    types = dict.fromkeys(units, "decimal")
    types.update(dict.fromkeys(["action_dates","action_date","accessed"], "date"))
    types.update(dict.fromkeys(["repeat_key","duplicate_sensitivity_exclude"], "boolean"))
    return {k:(types.get(k,"string"),units.get(k,"—"),v,source) for k,v in fields.items()}


subs = []
for r in s.itertuples():
    state = r.subaward_primary_place_of_performance_state_code
    city = r.subaward_primary_place_of_performance_city_name
    geo,basis = match(city,state,r.subawardee_name,r.subawardee_city_name,r.subawardee_state_code)
    subs.append(dict(report_id=r.subaward_sam_report_id,award_id=r.prime_award_fain,prime_key=r.prime_award_unique_key,
        listing=r.prime_award_cfda_numbers_and_titles.split(":")[0],subaward_number=r.subaward_number,subrecipient=r.subawardee_name or None,
        recipient_type=org_type(r.subawardee_business_types),recipient_city=r.subawardee_city_name,recipient_state=r.subawardee_state_code,
        performance_city=city,performance_state=state,city_geoid=geo,match_method=basis,action_date=r.subaward_action_date,
        subaward_usd=float(r.subaward_amount),description=r.subaward_description,source=r.usaspending_permalink,accessed=date))
sub=pd.DataFrame(subs)
# Repeated parent/number/payee combinations can be revisions, installments, or duplicates.
sub["repeat_key"] = s.duplicated(["prime_award_unique_key","subaward_number","subawardee_uei"],keep=False).to_numpy()
# Sensitivity suppresses repetitions only when even the action, amount, site and prose match.
fingerprint = ["prime_award_unique_key","subaward_number","subawardee_uei","subaward_action_date","subaward_amount",
               "subaward_primary_place_of_performance_city_name","subaward_primary_place_of_performance_state_code","subaward_description"]
sub["duplicate_sensitivity_exclude"] = s.duplicated(fingerprint,keep="first").to_numpy()
sub["notes"] = "Missing fields unreported or identity withheld. Repeat keys require verification."
parents=set(sub.prime_key)
frame=[]
for r in p.itertuples():
    addr=r.primary_place_of_performance_code[:2]
    geo,basis=match(r.primary_place_of_performance_city_name,addr,r.recipient_name,r.recipient_city_name,r.recipient_state_code)
    value=float(r.federal_action_obligation)
    frame.append(dict(award_id=r.award_id_fain,transaction_id=r.assistance_transaction_unique_key,prime_key=r.assistance_award_unique_key,
        listing=r.cfda_number,recipient_name=r.recipient_name,recipient_type=org_type(r.business_types_description),
        recipient_city=r.recipient_city_name,recipient_state=r.recipient_state_code,place_of_performance_city=r.primary_place_of_performance_city_name,
        place_of_performance_county=r.primary_place_of_performance_county_name,place_of_performance_zip=r.primary_place_of_performance_zip_4,
        performance_scope=r.primary_place_of_performance_scope,city_geoid=geo,match_method=basis,
        ira_funded="yes" if r.cfda_number=="10.727" else "unknown",obligated_usd=max(value,0),deobligated_usd=max(-value,0),net_usd=value,
        action_dates=r.action_date,deobligated_2025="yes" if r.action_date[:4]=="2025" and value<0 else "no",
        is_pass_through="yes" if r.assistance_award_unique_key in parents else "unknown",description=r.transaction_description,
        source=r.usaspending_permalink,accessed=date))
prime=pd.DataFrame(frame)
term=prime[prime.action_dates.str.startswith("2025") & prime.description.str.contains(r"STEMMING FROM A TERMINATION|RESULTING FROM A TERMINATION|AWARD WAS TERMINATED|STEPS FOR TERMINATION ARE NOW COMPLETE",case=False)]
prime["terminated_2025"]=prime.prime_key.isin(term.prime_key).map({True:"yes",False:"unknown"})
prime["termination_source"]=prime.prime_key.map(term.drop_duplicates("prime_key").set_index("prime_key").transaction_id)
prime["notes"]="Missing geography unreported or no study-city match. Unknown status means insufficient affirmative evidence."
fields=dict(award_id="FAIN",transaction_id="Unique assistance transaction key",prime_key="Unique prime award key",listing="Transaction assistance listing",
 recipient_name="Organisation name",recipient_type="Classified business_types_description",recipient_city="Recipient mailing city",
 recipient_state="Recipient mailing state",place_of_performance_city="Reported performance city",place_of_performance_county="Reported performance county",
 place_of_performance_zip="Reported performance ZIP as supplied",performance_scope="Reported geographic scope",city_geoid="Seven-digit study place ID",
 match_method="Basis of geographic attribution",ira_funded="10.727 is explicitly IRA. Other listing alone is inconclusive.",
 obligated_usd="Positive component of federal_action_obligation",deobligated_usd="Absolute value of negative component",net_usd="Signed federal_action_obligation",
 action_dates="Action date ISO 8601",deobligated_2025="Negative action in calendar 2025 through September",is_pass_through="Parent has a reported in-window first-tier subaward",
 description="Transaction description",source="USAspending award permalink",accessed="Snapshot access date",terminated_2025="Award-level explicit termination through September",
 termination_source="Unique transaction key explicitly documenting termination",notes="Missingness and interpretation")
source="USAspending transactions.csv, corresponding field or stated calculation, see MANIFEST.md"
sf=dict(report_id="Unique subaward_sam_report_id",award_id="Prime FAIN",prime_key="Parent prime award key",listing="Parent assistance listing",
 subaward_number="Number assigned by prime",subrecipient="Subawardee organisation; unknown identities withheld",recipient_type="Classified subawardee_business_types",
 recipient_city="Subawardee city",recipient_state="Subawardee state",performance_city="Reported performance city",performance_state="Reported performance state",
 city_geoid="Study place ID",match_method="Basis for study-city match",action_date="Subaward action date",subaward_usd="Reported subaward_amount; not a new federal obligation",
 description="Reported subaward description",source="USAspending parent permalink",accessed="Snapshot access date",repeat_key="Multiple reports share parent, subaward number and subrecipient UEI",duplicate_sensitivity_exclude="Additional otherwise-identical report omitted from sensitivity total only",notes="Limitations")
h.table("ucf_reported_subawards",sub.replace("",None),specs(sf,"USAspending subawards.csv, corresponding field or stated calculation"))
city=cities[["city_geoid"]].copy()
cs={"city_geoid":("string","—","Seven-digit Census place","study_cities_73.csv")}
for code in programs:
    for label,df,value in [("direct",prime,"net_usd"),("via_subawards",sub,"subaward_usd")]:
        d=df[df.listing.eq(code)]
        field=label+"_"+code.replace(".","")+"_usd"
        city[field]=city.city_geoid.map(d.groupby("city_geoid")[value].sum()).fillna(0).round(2)
        cs[field]=("decimal","USD",("Net matched prime actions" if label=="direct" else "Sum of reported matched subaward records, including flagged repeat keys")+f" for {code}. Zero means no matched amount.","USAspending "+value)
        count_field=label+"_"+code.replace(".","")+"_records"
        city[count_field]=city.city_geoid.map(d.groupby("city_geoid").size()).fillna(0).astype(int)
        cs[count_field]=("integer","records","Number of source records matched to the study city","Same filter as paired amount")
        if label=="via_subawards":
            sensitivity=field.replace("_usd","_repeat_sensitivity_usd")
            distinct=d[~d.duplicate_sensitivity_exclude]
            city[sensitivity]=city.city_geoid.map(distinct.groupby("city_geoid")[value].sum()).fillna(0).round(2)
            cs[sensitivity]=("decimal","USD","Sensitivity omitting additional reports with identical parent, subaward number, UEI, date, amount, city/state and description.","Subaward reporting fingerprints")
city["notes"]="Separate funding layers; do not add. Missing destinations and unreported subawards remain unallocated."
cs["notes"]=("string","—","Interpretation of zeros and reporting layers","Aggregation method")
h.table("ucf_awards_by_city",city,cs)
print(prime.groupby("listing").agg(actions=("award_id","size"),awards=("prime_key","nunique"),matched=("city_geoid","count"),net=("net_usd","sum")))
print(sub.groupby("listing").agg(reports=("award_id","size"),matched=("city_geoid","count")))

# Cross-check the selected projects with actual prime actions. Smaller grantees may have no prime FAIN.
from bs4 import BeautifulSoup
archive="https://web.archive.org/web/20241030010638/https://www.fs.usda.gov/managing-land/urban-forests/ucf/2023-grant-funding"
sel_folder="usfs_urban_forestry_selections"
doc=h.snapshot(sel_folder,"2023-selections.html",archive,5_000_000)
sel_day=h.manifest(sel_folder,"USDA Forest Service (Internet Archive snapshot)","2023 grant selections",
    "October 30 2024 snapshot of September 2023 selections page","US federal agency content; archive wrapper subject to Internet Archive terms",
    [(doc.name,archive)],"In-page tables distinguish state selections from national partners. Announced amounts are not transactions.")
soup=BeautifulSoup(doc.read_bytes(),"html.parser")
def organization(name):
    val=norm(name)
    val=re.sub(r"^THE | INC$","",val)
    # Published national partner names, compared with USAspending legal names AND award amount.
    val={"NATIONAL ARBOR DAY FOUNDATION":"ARBOR DAY FOUNDATION","GREEN LATINOS":"GREENLATINOS"}.get(val,val)
    val=re.sub(r"^(?:THE )?CITY (?:AND COUNTY )?OF | CITY OF$","",val)
    return val.strip()
pp=prime[prime.listing.eq("10.727") & prime.obligated_usd.gt(0)].copy()
pp["org"]=pp.recipient_name.map(organization)
selection=[]
for t in soup.select("dd table"):
    section=t.find_parent("dd").find_previous_sibling("dt").get_text(" ",strip=True)
    for tr in t.select("tr")[1:]:
        cells=tr.find_all(["td","th"])
        partner=cells[0].get_text(" ",strip=True)
        title=cells[1].find("strong")
        dollars=[int(re.sub(r"[^0-9]","",c.get_text(strip=True))) for c in cells[3:]]
        candidates=pp[(pp.org==organization(partner)) & (pp.obligated_usd==sum(dollars))].award_id.unique()
        selection.append(dict(section=section,partner=partner,project=title.get_text(" ",strip=True) if title else None,
            award_to_partner_usd=dollars[0],pass_through_for_smaller_grantees_usd=dollars[1] if len(dollars)==2 else None,
            candidate_fain=candidates[0] if len(candidates)==1 else None,source=archive,accessed=sel_day,
            notes="Candidate requires unique normalised partner and exact positive action amount. Blank means no unique match, no separate downstream column, or unmarked title."))
se=pd.DataFrame(selection)
sd=dict(section="Table section",partner="Published organisation and original asterisk",project="Project title where marked in bold",award_to_partner_usd="FUNDING or AWARD TO PARTNER",
 pass_through_for_smaller_grantees_usd="Additional national partner column; may overlap earmarked local selections",candidate_fain="Candidate 10.727 FAIN from name and amount",source="Archived Forest Service selection page",accessed="Download date",notes="Matching limitations")
h.table("ucf_2023_selection_crosscheck",se,{k:("integer" if k.endswith("_usd") else "string","USD" if k.endswith("_usd") else "—",v,"Forest Service in-page table / USAspending prime actions") for k,v in sd.items()})
print("Selection rows / candidate matches:",len(se),se.candidate_fain.count())

# Official national partner awards can be designated even without any in-window FFATA report.
national=se[se.section.str.startswith("NATIONAL") & se.candidate_fain.notna()]
identified=prime.award_id.isin(national.candidate_fain) & prime.listing.eq("10.727")
prime["pass_through_source"]=prime.source.where(prime.is_pass_through.eq("yes"))
prime.loc[identified,"is_pass_through"]="yes"
prime.loc[identified,"pass_through_source"]=archive
fields["is_pass_through"]="Reported subaward parent or national pass-through partner linked by organisation and award amount"
fields["pass_through_source"]="Prime permalink for reported children, or archived Forest Service national partner table"
for code,name in zip(programs,["ucf_awards_fy2023_2025","ucf_ira_10727_transactions"]):
    h.table(name,prime[prime.listing.eq(code)].replace("",None),specs(fields,source))

# Later state-managed IRA round: compare independently published amounts to reported FFATA records.
cal_url=("https://34c031f8-c9fd-4018-8c5a-4159cdff6b0d-cdn-endpoint.azureedge.net/"
    "-/media/calfire-website/what-we-do/grants/urban-and-community-forestry/grant-awards/"
    "ira_award-summary_9-20--2024_final.pdf?hash=82BA6A98AC24F7EEC5E480BA16A9DC9C&rev=fa68cc4f1e694240ba4b193fd9893b32")
cal_folder="calfire_2024_ira_forestry_selections"
cal_file=h.snapshot(cal_folder,"2024-ira-selection-summary.pdf",cal_url,5_000_000)
h.manifest(cal_folder,"California Department of Forestry and Fire Protection","2024 IRA urban forestry award summary",
    "September 20 2024 final","public agency report; no separate reuse licence verified",[(cal_file.name,cal_url)],
    "Page 1 lists the award series and the three named awards used as FFATA cross-checks. Adjusted grant amounts may differ.")
for org,amount in [("CITY OF UKIAH",1399895),("HOLLYWOOD BEAUTIFICATION TEAM",827584.55),("NORTH EAST TREES, INC",1482584.25)]:
    same=sub[sub.award_id.eq("23DG11052021272") & sub.subrecipient.eq(org) & sub.subaward_usd.eq(amount)]
    print("CAL FIRE cross-check", org, len(same), "matching reports")
