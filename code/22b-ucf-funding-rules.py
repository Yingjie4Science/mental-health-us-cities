"""Verified manual extraction of the original public competition notices, by printed page."""
from importlib import import_module
import pandas as pd

h = import_module("22_funding_io")
folder = "usfs_urban_forestry_funding_notices"
base = "https://www.fs.usda.gov/sites/default/files/"
urls = {2023:base+"UCF-IRA-NOFO-04122023.pdf",2024:base+"2024-national-ucf-grant-program-nofo.pdf",
        2025:"https://ecivis-partners.s3.amazonaws.com/bplih/grantfile/55/558777abb2492828f9f29c80e7d51c7c55a67856"}
for year,url in urls.items():
    h.snapshot(folder,str(year)+".pdf",url,6_000_000)
day=h.manifest(folder,"USDA Forest Service","Urban forestry notices of funding opportunity",
    "April 12 2023 IRA; challenge cost share version 3, November 15 2023 and November 26 2024",
    "US federal agency works; FY2025 agency-issued PDF preserved by eCivis",
    [(str(y)+".pdf",u) for y,u in urls.items()],"FY is the funding year. Confirm any subsequent amendments before applying a historical notice to later decisions.")
entries=[
(2023,"eligibility","State and local entities, DC, insular governments, eligible Tribal entities, nonprofits, public/state universities and community organisations may apply.","entity categories","3–4",""),
(2023,"eligibility","Nonfederal public, private and Tribal lands qualify, including Tribal trust land. Federal land is otherwise excluded.","nonfederal or Tribal trust","4",""),
(2023,"eligibility","Work on private land requires permission. Direct payments to private owners and land acquisition are ineligible.","site-specific","5",""),
(2023,"award size","Federal request per proposal.","100000–50000000 USD","3",""),
(2023,"award size","Indicative competitive round funding, subject to availability and agency discretion.","up to 1000000000 USD","3",""),
(2023,"eligibility","Complete activities and expenses in five years. Show progress within the first year.","5 years; 12 months","3",""),
(2023,"priority","Priority for proposals delivering benefits via established local partnerships serving disadvantaged, low-canopy communities.","40% of benefits; no specified dollar set-aside","2","40% of the benefits"),
(2023,"cost share","Nonfederal cash and allowable in-kind contributions can meet the standard match.","at least 1:1","6","dollar for dollar"),
(2023,"cost share","Secretary may waive match when all funding/program benefits reach disadvantaged communities. Approved waiver follows downstream work.","100% of benefits; discretionary","6, 9","at the discretion of the Secretary"),
(2023,"eligibility","For waiver, document affected communities, tools and geographic level; acceptable examples include CEJST, EJScreen, EnviroAtlas and Opportunity Zones. Other government-sponsored tools can qualify. No mandatory Tree Equity Score cutoff or CEJST version is specified.","multiple tools","6, 9",""),
(2023,"priority","A pass-through recipient must competitively distribute funding to community organisations or partners serving disadvantaged communities.","at least 80% of its award","7",""),
(2023,"scoring criterion","Policy alignment including equity, local engagement and resilience.","0–30 points","11",""),
(2023,"scoring criterion","Technical approach, likelihood of success and identification of disadvantaged areas where applicable.","0–20 points","11",""),
(2023,"scoring criterion","Delivery capacity, relevant expertise, partnerships and workforce.","0–20 points","11",""),
(2023,"scoring criterion","Measurable local outcomes, equity, engagement and resilience.","0–20 points","11–12",""),
(2023,"scoring criterion","Budget justification, administrative costs and relationship to outputs.","0–10 points","12",""),
(2024,"priority","National nursery stock, biodiversity, resilience and regionally adapted plant material.","Action Plan Goals 4 and 5","1–3",""),
(2024,"eligibility","Two or more partners. Local government applications must include other eligible entities around the country.","2 or more partners","4",""),
(2024,"award size","Approximate competition-wide amount under prior appropriations, cooperative agreement of up to three years. Individual bounds unspecified here.","approximately 1000000 USD total","4",""),
(2024,"cost share","At least equal nonfederal cash or allowable in-kind contributions.","at least 1:1","4",""),
(2025,"priority","Original FY2025 notice seeks green workforce development serving disadvantaged communities.","Action Plan Goals 3 and 5","1–2",""),
(2025,"eligibility","Original notice calls for two or more partners, including a designated disadvantaged community. Eligible applicants include local governments, states/territories, universities, federally recognised Tribal organisations and nonprofits.","2 or more partners","4",""),
(2025,"award size","Original FY2025 domestic-grant competition, up to three years. Individual bounds unspecified here.","approximately 1000000 USD total","4",""),
(2025,"cost share","Original FY2025 notice requires at least equal nonfederal match.","at least 1:1","4","")]
rows=[]
for year,kind,rule,value,page,quote in entries:
    rows.append(dict(nofo=f"FY{year} "+("IRA competition" if year==2023 else "Challenge Cost Share, original notice"),
        rule_type=kind,rule=rule,points_or_value=value,page=page,quote=quote or None,source=urls[year],accessed=day,
        notes="Paraphrase; see cited page." if not quote else "Short verbatim excerpt."))
defs={"nofo":"Competition and version","rule_type":"Analytical rule category","rule":"Paraphrase of documented provision",
      "points_or_value":"Numerical value or applicability","page":"Printed PDF page","quote":"Optional short verbatim excerpt",
      "source":"Published or archived agency document","accessed":"Snapshot date","notes":"Reason for empty quote or excerpt status"}
h.table("ucf_nofo_rules",pd.DataFrame(rows),{k:("string","—",v,"NOFO source and page in row") for k,v in defs.items()})
