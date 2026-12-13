"""Rebuild the 2026-12-12 pilot programme evidence table from reviewed public source records.

These are dated manual transcriptions. Rerunning reproduces the evidence as reviewed.
Review the linked documents before using the records for a new programme year.
"""
import csv
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import requests
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/external/task_b6_private_tree_programme_evidence'
OUT = ROOT / 'data/derived/private_planting_programmes.csv'
TOOL = 'Codex Desktop / unknown (not shown by tool)'
DATE = '2026-12-12'
# The original web session did not expose per-page times. Record the time of
# final source review for the retained evidence files explicitly, not an HTTP timestamp.
REVIEW_TIME = '2026-12-12T12:13:13+08:00'
# key: publisher, document, URL, locator, dated observation
SOURCES = {
 'nyrules':('New York Restoration Project','Tree Giveaways','https://www.nyrp.org/en/get-involved/tree-giveaways/','FAQ, cost and restrictions','Free distribution for private planting within the five boroughs.'),
 'nyyear':('New York Restoration Project','Annual Report 2024: Free Tree Giveaways','https://www.nyrp.org/en/blog/annual-report-2024-free-tree-giveaways/','2024 annual report extract, paragraph 2','In 2024, 3,500 trees were distributed at 22 events.'),
 'phlrules':('City of Philadelphia','Get a yard tree','https://www.phila.gov/services/trees-parks-the-environment/tree-related-services/get-a-yard-tree/','Who; How, steps 2–5','Private city yards only. Delivery and planting assistance available for people with limited mobility.'),
 'phlcost':('City of Boulder, Urban Forest Strategic Plan','2018 Philadelphia programme case study (secondary)','https://documents.bouldercolorado.gov/WebLink/edoc/192245/Urban%20Forest%20Strategic%20Plan%20%282018%29.pdf?dbid=0&repo=LF8PROD2#page=34','Printed p. 29, Tree Philly: Program improvements and procurement','Tree stock cost approximately $25 per unit to the City of Philadelphia; staffing and operations described separately.'),
 'phlyear':('Philadelphia Parks & Recreation / TreePhilly','TreePhilly Progress Report','https://treephilly.org/wp-content/uploads/2016/09/FINAL-TreePhilly-Progress-Report-Design-Spread.pdf','Printed pp. 7–8, Program statistics, Spring 2012 through Fall 2015','11,448 yard trees distributed in four full years. Excludes 2,000 additional park and other community trees.'),
 'dcrules':('District Department of Energy & Environment','RiverSmart Homes – Shade Tree Planting','https://doee.dc.gov/service/riversmart-homes-shade-tree-planting','Shade Trees and planting responsibilities','The programme supplies and plants shade trees in yards without a participant fee, outside street tree boxes.'),
 'dcaudit':('District Department of Energy & Environment','RiverSmart Homes Packet 2025','https://doee.dc.gov/sites/default/files/dc/sites/doee/service_content/attachments/RiverSmart%20Homes%20Packet%202025%20_1.pdf','PDF pp. 1, 5–6, Shade Trees and Next Steps','Property assessed for eligibility. Resident maintains the planted trees.'),
 'dcrebate':('District Government','Get a rebate for planting a tree on my property','https://www.frontdoor.dc.gov/riversmart-trees','Sections 1–3, rebate and eligibility','Species-dependent $50–100 nominal reimbursement, capped at tree price before tax/shipping; at most 25 trees. Renters need owner permission.'),
 'bosrules':('Tree Boston','NeighborWoods Tree Plantings','https://treeboston.org/get-involved/neighborwoods/','How NeighborWoods Works; Program Requirements','Home or business plantings focus on four neighborhoods. Owners sign two-year care agreement. Renters need permission.'),
 'bosyear':('Tree Boston','What a Year It’s Been!','https://treeboston.org/civicrm/mailing/view/?id=512&reset=1','2023 year in review, accomplishments list','More than 40 NeighborWoods trees planted in its launch year. A separate distribution programme gave 250 trees to residents.'),
 'bosgive':('Tree Boston','Tree Giveaways','https://treeboston.org/get-involved/tree-giveaway-program/','What to Expect; How to Get Involved','Residents collect trees for planting at home through seasonal events.'),
 'den':('The Park People','Apply for Trees','https://theparkpeople.org/our-work/denver-digs-trees/apply-for-trees/','What It Costs; Who Is Eligible; Where can I plant my trees; application tips','Provider average exceeds $200 across street and yard trees. Fees $50 standard or $15 focus area. Approved household assistance waives fee.'),
 'ausrules':('City of Austin','Free Trees','https://www.austintexas.gov/climate/programs/free-trees','NeighborWoods','Austin residents and Austin Energy customers may receive a free tree.'),
 'ausyear':('TreeFolks','2023–2024 Planting Season by the Numbers','https://www.treefolks.org/wp-content/uploads/2024/04/Picnic-packet-2024.pdf#page=3','PDF p. 3, season infographic','4,500 NeighborWoods trees distributed during 2023–24.'),
 'aushist':('TreeFolks / City of Austin','The Apache Tree Grant Program & TreeFolks','https://services.austintexas.gov/edims/document.cfm?id=205727','February 2014 PDF creation metadata; slides 3–4, NeighborWoods','Provider presents $46 per tree under city/utility contract and 75% survival. Monitoring interval, cohort and detailed costing unspecified.'),
 'pdxyear':('Portland Parks & Recreation','4,003 Trees Find Homes Through the Yard Tree Giveaway','https://www.portland.gov/trees/get-involved/news/2026/3/24/4003-trees-find-homes-through-yard-tree-giveaway','Headline, first paragraph, March 24 2026','4,003 yard trees reported for 2025. Programme focuses on private property.'),
 'pdxrules':('Portland Parks & Recreation','Yard Tree Giveaway','https://www.portland.gov/trees/find-your-free-trees/trees-your-yard','Eligibility and programme description','Free trees for planting on private property within Portland.'),
 'pdxsurv':('Portland Parks & Recreation','2020 Tree Planting Report','https://storymaps.arcgis.com/stories/50811a7012dc4c038ce977d88705e5e3','Tree health and survival, Yard Tree Giveaway','About 70% of distributed trees were confirmed planted and alive after one year. This denominator includes unconfirmed planting.'),
 'pdxlong':('Portland Parks & Recreation','2025 Tree Planting Report','https://storymaps.arcgis.com/stories/a94a6439bb6b4b3a9ac02d476d4e09b8','Tree Health and Survival, Yard Tree Giveaway','More than 80% of monitored planted yard trees survived to year five. The denominator is trees confirmed planted.'),
 'sfrules':('Friends of the Urban Forest','Adopt-A-Yard-Tree','https://www.friendsoftheurbanforest.org/adopt-a-yard-tree','Programme status; paragraph beginning Since the launch','Programme ended. 400 trees distributed since February 2023, no annual breakdown.'),
 'sfstart':('Friends of the Urban Forest','Our new Adopt-A-Yard-Tree program','https://www.friendsoftheurbanforest.org/post/our-new-adopt-a-yard-tree-program','Opening paragraph and grant description','Native and fruit trees given free to eligible San Francisco residents for yard planting.'),
 'nat':('Arbor Day Foundation','Community Tree Distributions','https://www.arborday.org/our-work/community-tree-distributions','Partner-Led Programs; We’re Growing Everywhere','Local partners select areas, tree types and distribution arrangements for homeowners. The 618,000 figure has no clearly stated annual period.'),
 'natenergy':('USDA Northeast Climate Hub','USDA Building Blocks for Climate Smart Agriculture and Forestry workshop','https://www.climatehubs.usda.gov/sites/default/files/final_document_usda_ghg_mitigation_workshop_5-17-17.pdf','PDF p. 56, Energy Saving Trees','U.S. Forest Service/Arbor Day utility partnerships encourage residential energy-saving planting. Counts and utility contributions are cumulative and lower-bounded.'),
}
# Field-level locators are indexed by the flat source-key list in every row.
ROWS=[]
def programme(name,city,keys,eligibility,price,*,cost=None,cost_lower=None,cost_scope=None,annual=None,annual_qualifier=None,period=None,rate=None,survival=None,status='offered',notes=''):
    rowsrc=keys.split()
    text=[]
    if cost is None and cost_lower is None:text.append('Provider unit cost not reported by reviewed sources.')
    if annual is None:text.append('No programme-specific annual count established.')
    if rate is None:text.append('Programme survival not reported by reviewed sources.')
    return dict(programme=name,city_geoid=city,status=status,cost_per_tree_usd=cost,cost_lower_bound_usd=cost_lower,cost_scope=cost_scope,participant_price=price,trees_per_year=annual,annual_qualifier=annual_qualifier,reporting_period=period,survival_rate=rate,survival_definition=survival,eligibility=eligibility,source_url=' | '.join(SOURCES[k][2] for k in rowsrc),page=' | '.join(SOURCES[k][3] for k in rowsrc),date_accessed=DATE,notes=' '.join(text+[notes]).strip())
ROWS=[
 programme('NYRP Free Tree Giveaways','3651000','nyrules nyyear','Private property in NYC’s five boroughs. Public parks and street pits excluded.','Free',annual=3500,annual_qualifier='observed distributions',period='2024'),
 programme('TreePhilly Yard Tree Giveaway','4260000','phlrules phlyear phlcost','Philadelphia residents planting in the ground in private yards.','Free',cost=25,cost_scope='Approximate historical city purchase price for nursery tree stock, reported by the City of Boulder in 2018 (secondary). Excludes programme staff, maintenance and other delivery costs.',annual=11448/4,annual_qualifier='mean distributions over four complete calendar years',period='2012–2015',notes='Historical scale, including multiple programme delivery channels.'),
 programme('RiverSmart Homes shade tree planting','1150000','dcrules dcaudit','DC residents with eligible private yards following a stormwater audit. Resident takes responsibility for watering.','Free tree and planting'),
 programme('RiverSmart Tree Rebate','1150000','dcrebate','DC residential or commercial property. Tenants need owner permission. Eligible shade tree purchase and planting.','Applicant purchases tree; $50–100 rebate up to eligible purchase cost',cost_scope='Rebate only, excludes programme overhead and applicant installation. No average actual payment reported.'),
 programme('NeighborWoods Tree Plantings','2507000','bosrules bosyear','Boston homes or businesses, with environmental-justice preference. Renters require permission; owner commits to two years of maintenance.','Free installation',annual=40,annual_qualifier='strict lower bound, plantings',period='2023 launch year'),
 programme('Boston Tree Giveaways','2507000','bosgive bosyear','Residents receiving trees for their yards at community-hosted events.','Free',annual=250,annual_qualifier='observed distributions',period='2023'),
 programme('Denver Digs Trees','0820000','den','Planting within Denver. Spring includes streets and yards; autumn is yard-only. Owners or applicants with permission/long-term care arrangements.','Standard $50, focus area $15, eligible households may receive a waiver',cost_lower=200,cost_scope='Strict lower bound on operator-reported average cost to provide a tree across yard and street settings. Inclusions not itemized. Application page for 2027 season.'),
 programme('NeighborWoods Free Trees','4805000','ausrules ausyear aushist','Austin resident or Austin Energy customer with suitable planting space; service territory exceeds city limits.','Free',cost=46,cost_scope='Historical nominal 2014 city/utility contract rate per tree, operator-reported. Detailed inclusions, volunteer time and full economic costs unknown.',annual=4500,annual_qualifier='observed distributions across programme service area',period='2023–24 planting season',rate=.75,survival='2014 provider presentation; denominator and observation horizon unspecified. Photo age does not establish a survival interval.'),
 programme('Yard Tree Giveaway','4159000','pdxrules pdxyear pdxsurv pdxlong','People planting trees on private property in Portland.','Free',annual=4003,annual_qualifier='reported trees placed through giveaway',period='2025',rate=.70,survival='Approximate share of distributed trees confirmed planted and alive after one year (2020 report).',notes='Separate 2025 report: over 80% of confirmed planted trees alive at five years. Age and denominator differ.'),
 programme('Adopt-A-Yard-Tree','0667000','sfrules sfstart','Eligible San Francisco neighborhoods, native or fruit trees planted in private yards or gardens.','Free',status='ended',notes='400 cumulative distributions since Feb 2023. The operator says the programme has ended.'),
 programme('Arbor Day Foundation Energy-Saving Trees','NA','natenergy nat','Utility or other local partner service territory and programme-specific residential siting rules.','Partner-specific; national uniform fee not established',status='partner-dependent',notes='National record has no Census place key. National scope spans participating providers and geographies.'),
]
def main():
    RAW.mkdir(exist_ok=True,parents=True)
    OUT.parent.mkdir(exist_ok=True,parents=True)
    manifest=['# B6 private-planting programme evidence', '', 'Dated manual transcriptions of operator or government documents. The historical Philadelphia procurement reference is a secondary municipal case study. Source pages and PDFs were read and limited to programme-level facts. Only programme-level facts retained. The 12:13 timestamp marks the original source-review checkpoint. Exact individual web page view times were not exposed by the research browser. Rebuilds preserve this provenance. Source site terms apply to originals.']
    def save_source(item):
        key,(publisher,title,url,page,fact)=item
        p=RAW/(key+'.json')
        prior=json.loads(p.read_text()) if p.exists() else {}
        if prior.get('source_url')==url and 'http_check_at' in prior:
            check_at=prior['http_check_at'];status=prior['http_check_status']
        else:
            # Do not store original bodies. Personal names or contact fields may be present.
            # The first HTTP check records its own time separately from manual source review.
            try:
                with requests.get(url,stream=True,timeout=(8,12)) as resp:
                    status=str(resp.status_code)
            except requests.RequestException as err:
                status=type(err).__name__
            check_at=datetime.now().astimezone().isoformat(timespec='seconds')
        rec=dict(publisher=publisher,title=title,source_url=url,locator=page,programme_level_observation=fact,date_accessed=DATE,source_review_checkpoint=REVIEW_TIME,http_check_at=check_at,http_check_status=status,retrieved_by=TOOL,terms='Original publisher terms; locally written factual transcription only.')
        p.write_text(json.dumps(rec,indent=2,ensure_ascii=False)+'\n')
        digest=hashlib.sha256(p.read_bytes()).hexdigest()
        return ['',f'## {publisher} — {title}',f'{url} | {page}',f'{p.name} | date read {DATE}; HTTP checked {check_at} (status {status}); factual transcription | {p.stat().st_size} bytes | SHA-256 {digest} | retrieved by: {TOOL}.']
    with ThreadPoolExecutor(max_workers=5) as pool:
        for entry in pool.map(save_source,SOURCES.items()):manifest.extend(entry)
    (RAW/'MANIFEST.md').write_text('\n'.join(manifest)+'\n')
    with OUT.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(ROWS[0]));w.writeheader()
        for row in ROWS:w.writerow({k:'NA' if v is None else v for k,v in row.items()})
if __name__=='__main__':main()
