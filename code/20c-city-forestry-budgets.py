"""Rebuild the 73-city fiscal evidence ledger from dated, manually checked local-government records."""
from datetime import datetime
from importlib import import_module
from pathlib import Path
import csv
import hashlib
import json
import pandas as pd

h = import_module("22_funding_io")
# The records below are original research transcriptions. URLs and locators are in each row.
REVIEWED_ROWS = r'''
[
  {
    "city": "Chandler,AZ",
    "source_url": "https://www.chandleraz.gov/sites/default/files/departments/management-services/City-of-Chandler-FY-26-27-Adopted-Budget-Book.pdf#page=73",
    "verification": "verified",
    "notes": "Addition for urban forestry management, including recurring and one-time components. FY2024/25 count is actual; later counts are estimates or targets.",
    "fiscal_year": 2027,
    "department": "Community Services",
    "budget_scope": "approved addition for urban forestry",
    "page": "FY2026/27 Adopted Budget, PDF pp. 73, 259, 261",
    "other_tree_budget_usd": 474861,
    "trees_planted_per_year": 47,
    "trees_planted_year": 2025
  },
  {
    "city": "Gilbert,AZ",
    "source_url": "https://www.gilbertaz.gov/home/showpublisheddocument/42932/638218354161100000#page=81",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Glendale,AZ",
    "source_url": "https://www.glendaleaz.com/UserFiles/Servers/Server_15209001/File/Departments/Community%20Services/Community%20Revitalization/Reports%20Plans%20and%20Documents/2016%20Strategic%20Housing%20Study.pdf#page=37",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Mesa,AZ",
    "source_url": "https://www.mesaaz.gov/files/assets/public/v/2/government/omb/budget/fy25-26/2025-26-executive-budget-plan.pdf#page=238",
    "verification": "unresolved",
    "notes": "FY2027 adopted executive plan combines landscape and tree maintenance. A tree-only appropriation could not be isolated."
  },
  {
    "city": "Phoenix,AZ",
    "source_url": "https://www.phoenix.gov/content/dam/phoenix/budgetsite/documents/2026-27-City-Council-Budget-Decision.pdf#page=25",
    "verification": "verified",
    "notes": "Approximate dedicated funding for planting and maintenance. Other funding is separately mentioned. No annual actual tree count identified.",
    "fiscal_year": 2027,
    "department": "Parks and Recreation and Street Transportation",
    "budget_scope": "combined planting and maintenance",
    "page": "PDF p. 25, dedicated departmental funds",
    "forestry_operating_usd": 6000000
  },
  {
    "city": "Anaheim,CA",
    "source_url": "https://www.anaheim.net/ArchiveCenter/ViewFile/Item/964#page=92",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Chula Vista,CA",
    "source_url": "https://pub-chulavista.escribemeetings.com/filestream.ashx?DocumentId=27705#page=2",
    "verification": "verified",
    "notes": "Approximately $500,000 budgeted for routine city-owned tree maintenance; separately reported $100,000 for removals. The contract ceiling spans multiple years. This historical program appropriation is a fallback.",
    "fiscal_year": 2023,
    "department": "Public Works / Community Services",
    "budget_scope": "tree maintenance operating component",
    "page": "Council report 26 July 2022, pp. 2–3, routine maintenance and current-year fiscal impact",
    "other_tree_budget_usd": 500000
  },
  {
    "city": "Fresno,CA",
    "source_url": "https://www.fresno.gov/wp-content/uploads/2026/11/FY-2027-Adopted-Budget-Web-Version.pdf#page=281",
    "verification": "verified",
    "notes": "Street tree maintenance funds $3,370,900 GeoBase trimming and $1,541,200 emergency tree work. Separate annual capital planting appropriation.",
    "fiscal_year": 2027,
    "department": "Public Works / Street Tree Maintenance Program",
    "budget_scope": "designated street-tree operating and planting capital budgets",
    "page": "FY2026/27 adopted budget, Street Tree Maintenance Program, PDF p. 281; CIP project 209900360, PDF p. 328",
    "forestry_operating_usd": 4912100,
    "tree_planting_usd": 550000
  },
  {
    "city": "Irvine,CA",
    "source_url": "https://cityofirvine.gov/public-works-sustainability-department/tree-planting-replacement",
    "verification": "verified_multiyear_only",
    "notes": "City Council approved the project in 2025, extending through FY2026/27. Do not enter the whole project as one year of planting.",
    "fiscal_year": 2027,
    "department": "Public Works and Sustainability",
    "budget_scope": "multi-year planting capital project",
    "page": "Tree Planting & Replacement, project budget",
    "multiyear_project_usd": 1000000
  },
  {
    "city": "Long Beach,CA",
    "source_url": "https://www.longbeach.gov/globalassets/finance/media-library/documents/city-budget-and-finances/budget/budget-documents/fy-26-adopted-budget/fy-26-adopted-book-12-05-25-final--fiscal-year-2026-adopted-budget_page-1-_toc-links#page=63",
    "verification": "verified",
    "notes": "One-time tree purchase, planting and watering appropriation for extreme-heat areas. The 1,000-tree figure is a plan.",
    "fiscal_year": 2026,
    "department": "Office of Climate and Sustainability",
    "budget_scope": "one-time planting appropriation",
    "page": "PDF p. 63, summary of FY26 adoption actions; printed p. 65 tree planting",
    "funding_sources": "California Assembly Bill 32 cap-and-trade",
    "tree_planting_usd": 100000
  },
  {
    "city": "Los Angeles,CA",
    "source_url": "https://cao.lacity.gov/content/budget/26-27/2026-27BlueBookVol2.pdf#page=180",
    "verification": "verified",
    "notes": "Equipment/vehicle lease, maintenance and repair for tree care. Other program lines include unrelated streetscape activities.",
    "fiscal_year": 2026,
    "department": "Bureau of Street Services",
    "budget_scope": "tree-care operating component",
    "page": "PDF p. 180, Street Tree and Parkway Maintenance BI8604, item 9, 2025–26 adopted",
    "other_tree_budget_usd": 1086755
  },
  {
    "city": "Oakland,CA",
    "source_url": "https://www.oaklandca.gov/files/assets/city/v/1/public-works/documents/sustainability/urban-forest-plan/oakland-urban-forest-plan-2024-v241124-pages.pdf#page=95",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Riverside,CA",
    "source_url": "https://riversideca.gov/finance/PDF/FY24-26%20Budget/FY%202024-2026%20Budget%20Book.pdf#page=506",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Sacramento,CA",
    "source_url": "https://www.cityofsacramento.gov/content/dam/portal/finance/Budget/fy26-27-budget-development/Approved_2026_2031_CIP.pdf#page=146",
    "verification": "verified",
    "notes": "FY2026/27 allocation for planting and replacement. Excludes accumulated fund balance.",
    "fiscal_year": 2027,
    "department": "Public Works",
    "budget_scope": "annual planting capital appropriation",
    "page": "CIP Schedule 4, fund 2035; project profile PDF p. 146",
    "funding_sources": "Tree planting and replacement in-lieu fees",
    "tree_planting_usd": 120000
  },
  {
    "city": "San Bernardino,CA",
    "source_url": "https://www.sanbernardino.gov/DocumentCenter/View/11772/City-Managers-Proposed-FY-2026-27-Operating-Budget-and-CIP-2027-2031---English#page=165",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "San Diego,CA",
    "source_url": "https://www.sandiego.gov/sites/default/files/2026-08/fy27ab_v1cbo.pdf#page=17",
    "verification": "verified",
    "notes": "One-time use covering planting and maintenance. A full operating total and the planting share were unavailable.",
    "fiscal_year": 2027,
    "department": "Citywide budget",
    "budget_scope": "one-time planting and maintenance appropriation",
    "page": "FY27 adopted, Table 12, PDF p. 17",
    "other_tree_budget_usd": 3328335
  },
  {
    "city": "San Francisco,CA",
    "source_url": "https://media.api.sf.gov/documents/2026_CGJ_Report_Red_Flag_Warning_-_Wildfire_Risk_in_San_Franciscos_Glen_Canyon.pdf#page=25",
    "verification": "verified_mixed_only",
    "notes": "Approximate FY2025/26 budget includes surrounding sidewalk maintenance. The city review explicitly states the split is unavailable.",
    "fiscal_year": 2026,
    "department": "Public Works / StreetTreeSF",
    "budget_scope": "mixed program; trees and sidewalks",
    "page": "Civil Grand Jury, PDF p. 25, StreetTreeSF",
    "funding_sources": "City Charter baseline appropriation",
    "mixed_program_usd": 24300000
  },
  {
    "city": "San Jose,CA",
    "source_url": "https://www.sanjoseca.gov/your-government/departments-offices/transportation/forestry",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Santa Ana,CA",
    "source_url": "https://santaana.granicus.com/MetaViewer.php?clip_id=3028&meta_id=128344&view_id=2#page=1",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Stockton,CA",
    "source_url": "https://www.stocktonca.gov/Documents/Government/City%20Manager/Sustainability/Climate_Action_Plan_August_2014.pdf#page=105",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Denver,CO",
    "source_url": "https://denvergov.org/files/assets/public/v/4/finance/documents/budget/2026/final-2026-budget-book.pdf#page=162",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Washington,DC",
    "source_url": "https://cfo.dc.gov/sites/default/files/dc/sites/ocfo/publication/attachments/ka0_ddot_tables_2027a.pdf#page=2",
    "verification": "verified",
    "notes": "FY2027 in this table is a request. FY2026 was the confirmed appropriation.",
    "fiscal_year": 2026,
    "department": "District Department of Transportation",
    "budget_scope": "designated forestry division operating budget",
    "page": "PDF p. 5, program G03704, FY2026 approved, thousands of USD",
    "forestry_operating_usd": 4112000
  },
  {
    "city": "Atlanta,GA",
    "source_url": "https://www.atlantaga.gov/home/showpublisheddocument/43014/637020794700070000#page=1",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Boise City,ID",
    "source_url": "https://www.cityofboise.org/media/21519/fy-2027-adopted-budget.pdf#page=187",
    "verification": "verified",
    "notes": "Capital project appropriation for removal and canopy pruning. Outside the annual operating total.",
    "fiscal_year": 2027,
    "department": "Parks and Recreation / Community Forestry",
    "budget_scope": "capital maintenance component",
    "page": "Printed p. 133 / PDF p. 135, Major Repairs and Maintenance",
    "other_tree_budget_usd": 800000
  },
  {
    "city": "Chicago,IL",
    "source_url": "https://data.cityofchicago.org/Administration-Finance/Budget-2026-Budget-Ordinance-Appropriations/6694-f78c",
    "verification": "verified",
    "notes": "Corporate Fund $23,088,138 (21 accounts) and Sewer Fund $3,102,246 (2 accounts).",
    "fiscal_year": 2026,
    "department": "Streets and Sanitation / Bureau of Forestry",
    "budget_scope": "designated forestry bureau appropriations",
    "page": "2026 ordinance dataset 6694-f78c; appropriation_authority_description = Bureau of Forestry, sum _ordinance_amount_ across 23 accounts",
    "funding_sources": "Corporate Fund and Sewer Fund",
    "forestry_operating_usd": 26190384
  },
  {
    "city": "Overland Park,KS",
    "source_url": "https://opkansas.civicweb.net/document/395031/Committee%20of%20the%20Whole%20-%20May%204%2C%202026.pdf?handle=2218267A88C240ED95CBF743B117D771#page=162",
    "verification": "unresolved",
    "notes": "2026 Parks and Forestry cost center also funds parks. Its full amount cannot serve as forestry spending."
  },
  {
    "city": "Baton Rouge,LA",
    "source_url": "https://www.brla.gov/DocumentCenter/View/23071/2026-Annual-Operating-Budget?bidId=#page=168",
    "verification": "unresolved",
    "notes": "City-parish budget includes an arbor crew and reports production under landscape maintenance. Separate crew appropriations were not established."
  },
  {
    "city": "Boston,MA",
    "source_url": "https://www.boston.gov/sites/default/files/file/2026/10/Energy%20Environment%20and%20Open%20Space_0.pdf#page=45",
    "verification": "verified",
    "notes": "The planting count is an observed FY2025 performance measure. FY2026 is projected and FY2027 is a target.",
    "fiscal_year": 2027,
    "department": "Parks and Recreation",
    "budget_scope": "designated forestry program operating budget",
    "page": "PDF pp. 30 and 45, FY27 operating budget and FY25 actual street trees planted",
    "forestry_operating_usd": 4101338,
    "trees_planted_per_year": 1852,
    "trees_planted_year": 2025
  },
  {
    "city": "Baltimore,MD",
    "source_url": "https://bbmr.baltimorecity.gov/sites/default/files/bbmr_baltimorecity_gov/attachments/FY2026%20Summary%20of%20the%20Adopted.pdf#page=42",
    "verification": "verified",
    "notes": "All funding in the service allocation. Special revenue alone is smaller.",
    "fiscal_year": 2026,
    "department": "Recreation and Parks",
    "budget_scope": "designated forestry program operating budget",
    "page": "Agency operating budget by service, A4, service 654, printed p. 36 (PDF p. 42)",
    "forestry_operating_usd": 10429554
  },
  {
    "city": "Detroit,MI",
    "source_url": "https://detroitmi.gov/sites/detroitmi.localhost/files/2026-03/Fiscal%20Year%202026%20-%202027%20Mayor%20Proposed%20Budget%20%26%20Four-Year%20Financial%20Plan_0.pdf#page=540",
    "verification": "verified",
    "notes": "Street-fund program excludes parks. FY2027 in the reviewed document is proposed.",
    "fiscal_year": 2026,
    "department": "General Services / Non Park Forestry",
    "budget_scope": "designated street forestry operating budget",
    "page": "PDF p. 540, Department 47, center 470200; FY2026 Adopted",
    "funding_sources": "Street Fund",
    "forestry_operating_usd": 5779666
  },
  {
    "city": "Grand Rapids,MI",
    "source_url": "https://www.grandrapidsmi.gov/media/j4zgi5iz/fy2027-final-fiscal-plan.pdf#page=183",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Minneapolis,MN",
    "source_url": "https://www.minneapolisparks.org/wp-content/uploads/2026/02/2026-Adopted-Budget-for-Website.pdf#page=81",
    "verification": "verified",
    "notes": "Independent municipal park board. Use the budgeted expense rather than the forestry revenue line.",
    "fiscal_year": 2026,
    "department": "Minneapolis Park and Recreation Board",
    "budget_scope": "designated forestry department operating budget",
    "page": "Adopted 2026 Annual Budget, PDF pp. 81, 115; Forestry Expense",
    "funding_sources": "General Fund",
    "forestry_operating_usd": 12515756
  },
  {
    "city": "St. Paul,MN",
    "source_url": "https://www.stpaul.gov/sites/default/files/financial-services/2026-city-saint-paul-adopted-budget.pdf#page=206",
    "verification": "verified",
    "notes": "ROW street tree maintenance only. Forestry Support in other funds has a different scope.",
    "fiscal_year": 2026,
    "department": "Parks and Recreation",
    "budget_scope": "street-tree maintenance operating budget",
    "page": "PDF p. 206, fund 100, unit 10041412",
    "funding_sources": "General Fund",
    "forestry_operating_usd": 5575617
  },
  {
    "city": "St. Louis,MO",
    "source_url": "https://www.stlouis-mo.gov/government/departments/budget/transparency/expenditure/cost-centers/index.cfm",
    "verification": "verified",
    "notes": "City budget portal shows appropriation and expenditure separately. The expenditure is not the budget.",
    "fiscal_year": 2026,
    "department": "Parks, Recreation and Forestry",
    "budget_scope": "designated forestry division budget",
    "page": "FY2026 By Cost Center, 214000, Budget",
    "forestry_operating_usd": 11373639
  },
  {
    "city": "Charlotte,NC",
    "source_url": "https://www.charlottenc.gov/files/sharedassets/city/v/3/city-government/departments/documents/budget/fy2026/adopted-fy2026-budget.pdf#page=150",
    "verification": "verified",
    "notes": "FY2026 approved allocation. Subsequent years in the plan are prospective.",
    "fiscal_year": 2026,
    "department": "Capital Investment Plan",
    "budget_scope": "annual tree maintenance capital appropriation",
    "page": "FY2026 budget, Trim and Remove Trees, project summary",
    "funding_sources": "PAYGO",
    "other_tree_budget_usd": 2675000
  },
  {
    "city": "Raleigh,NC",
    "source_url": "https://cityofraleigh0drupal.blob.core.usgovcloudapi.net/drupal-prod/COR11/fy26-adopted-budget.pdf#page=309",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Lincoln,NE",
    "source_url": "https://www.lincoln.ne.gov/files/sharedassets/public/v/2/finance/budget/2024-2026-budget/a-94746-adopted-2024-26-budget-resolution.pdf#page=59",
    "verification": "verified",
    "notes": "Separate project lines for replacement planting and pruning/removal/stump grinding/storm response, FY2025/26.",
    "fiscal_year": 2026,
    "department": "Parks and Recreation",
    "budget_scope": "annual planting and separate maintenance capital appropriations",
    "page": "Adopted appropriation ordinance A-94746, PDF p. 60",
    "funding_sources": "General revenues",
    "tree_planting_usd": 222900,
    "other_tree_budget_usd": 350000
  },
  {
    "city": "Omaha,NE",
    "source_url": "https://hr.cityofomaha.org/wp-content/uploads/8-22_Minutes_-_Digitally_signed.pdf#page=2",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Jersey City,NJ",
    "source_url": "https://cityofjerseycity.civicweb.net/document/459369/#page=54",
    "verification": "verified",
    "notes": "Sum of adopted salaries/wages ($697,543) and other expenses ($314,950). The later columns represent prior-year appropriations and expenditures.",
    "fiscal_year": 2026,
    "department": "Public Works / Forestry",
    "budget_scope": "designated forestry operating budget",
    "page": "CY2026 adopted budget, Res. 26-536, PDF p. 54, account 26-296 subcodes 1 and 2",
    "forestry_operating_usd": 1012493
  },
  {
    "city": "Newark,NJ",
    "source_url": "https://newark.legistar.com/LegislationDetail.aspx?FullText=1&GUID=22C833CC-A0AD-414A-A86C-A89E31DC6845&ID=7974674&Options=&Search=",
    "verification": "verified",
    "notes": "Forest-management benchmarking, certification and stewardship grant formally appropriated by Council. This is neither recurrent nor a planting-only line.",
    "fiscal_year": 2026,
    "department": "Administration / Office of Management and Budget",
    "budget_scope": "one-time emergency grant appropriation",
    "page": "Adopted 15 April 2026, resolution 26-0417",
    "funding_sources": "USDA Forest Service Urban and Community Forestry Program",
    "other_tree_budget_usd": 75000
  },
  {
    "city": "Albuquerque,NM",
    "source_url": "https://www.cabq.gov/council/documents/amendments-for-posting-on-council-page/r-17-amendments-cc-5-18-26.pdf/%40%40download/file/R-17%20Amendments%20CC%205-18-26.pdf#page=9",
    "verification": "verified",
    "notes": "For NeighborWoods and related urban planting initiatives. This is a transfer/reappropriation; do not add the $150,000 moved out of Urban Forestry.",
    "fiscal_year": 2027,
    "department": "Parks and Recreation / Urban Tree Canopy Grant Program",
    "budget_scope": "annual enacted tree program appropriation",
    "page": "Floor amendment 3 to C/S R-26-17, 18 May 2026, p. 9, activity 7221340; passed 6–3",
    "funding_sources": "Capital Acquisition Fund 305 plus Council Services nonrecurring appropriation",
    "other_tree_budget_usd": 200000
  },
  {
    "city": "Henderson,NV",
    "source_url": "https://www.cityofhenderson.com/government/departments/parks-and-recreation/parks-and-trails/urban-forest",
    "verification": "unresolved",
    "notes": "Tree City USA certification describes a minimum per-capita threshold. It does not report the city appropriation."
  },
  {
    "city": "Las Vegas,NV",
    "source_url": "https://files.lasvegasnevada.gov/planning/Sustainability-Action-Plan_Final.pdf#page=20",
    "verification": "unresolved",
    "notes": "Public material describes federal grant/multiyear programs. A current adopted annual municipal forestry amount remained unresolved."
  },
  {
    "city": "Buffalo,NY",
    "source_url": "https://www.buffalony.gov/DocumentCenter/View/16386/Mayor-Ryans-Proposed-City-of-Buffalo-2026-27-Budget#page=45",
    "verification": "verified",
    "notes": "FY2026/27 column is recommended; FY2025/26 was the verified adopted year.",
    "fiscal_year": 2026,
    "department": "Public Works / Bureau of Forestry",
    "budget_scope": "designated forestry bureau operating budget",
    "page": "PDF p. 45, bureau 45, FY2025–26 adopted column",
    "forestry_operating_usd": 923612
  },
  {
    "city": "New York,NY",
    "source_url": "https://www.nyc.gov/assets/omb/downloads/pdf/adopt25/ss6-25.pdf#page=3944",
    "verification": "verified",
    "notes": "Direct planting staff $413,408 and indirect planting staff $514,092. These two salary lines omit physical planting contracts and the broader forestry program.",
    "fiscal_year": 2026,
    "department": "Parks and Recreation / Design and Engineering",
    "budget_scope": "tree-planting staff operating component",
    "page": "FY2026 Adopted Budget Supporting Schedule, agency 846, unit 003, codes 3823 and 3824, PDF p. 3944",
    "other_tree_budget_usd": 927500
  },
  {
    "city": "Rochester,NY",
    "source_url": "https://www.cityofrochester.gov/sites/default/files/2025-05/F26%20Proposed%20Budget%20book%20with%20bookmarks%20and%20RCSD%20for%20web.pdf?check_logged_in=1#page=230",
    "verification": "verified_amended",
    "notes": "FY2024/25 amended appropriation. No final FY2025/26 amount established from this book.",
    "fiscal_year": 2025,
    "department": "Environmental Services / Forestry",
    "budget_scope": "amended forestry operating budget",
    "page": "PDF p. 230, appropriation by activity, FY2025 amended",
    "forestry_operating_usd": 1260800
  },
  {
    "city": "Syracuse,NY",
    "source_url": "https://www.syr.gov/files/sharedassets/public/v/2/departments/parks-recreation/documents/forestry/urban-forest-master-plan.pdf#page=12",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Yonkers,NY",
    "source_url": "https://www.yonkersny.gov/DocumentCenter/View/14867/FY26-Adopted-Budget#page=341",
    "verification": "verified",
    "notes": "Combination of planting and remediation. The planting-only share is unavailable.",
    "fiscal_year": 2026,
    "department": "Parks Department",
    "budget_scope": "annual tree remediation and planting capital appropriation",
    "page": "FY2026 adopted capital budget, PDF p. 341, Tree Remediation/Tree Planting",
    "other_tree_budget_usd": 150000
  },
  {
    "city": "Akron,OH",
    "source_url": "https://cms2.revize.com/revize/akronoh/Documents/Departments/Mayor%27s%20Office/CAPITAL%20BUDGET%202026%20passed%202-9-26.pdf?t=202602100838460#page=20",
    "verification": "verified",
    "notes": "Project 86 replaces trees on city-owned land and rights of way. Separate citywide trimming project 88 is reported as an additional component.",
    "fiscal_year": 2026,
    "department": "Capital Investment and Community Development Program",
    "budget_scope": "annual planting capital appropriation",
    "page": "Passed 9 February 2026, PDF p. 20, projects 86 and 88",
    "tree_planting_usd": 700000,
    "other_tree_budget_usd": 800000
  },
  {
    "city": "Cincinnati,OH",
    "source_url": "https://www.cincinnati-oh.gov/sites/budget/assets/Volume-1---Approved-Operating.pdf#page=112",
    "verification": "verified",
    "notes": "Restricted operating fund for forestry assessments. The separate Urban Forestry Fund is outside this amount.",
    "fiscal_year": 2027,
    "department": "Forestry Assessments",
    "budget_scope": "forestry assessment fund operating budget",
    "page": "Approved biennial operating budget, PDF p. 112, fund 792, FY2027 Approved",
    "funding_sources": "Forestry assessments",
    "forestry_operating_usd": 3409330
  },
  {
    "city": "Cleveland,OH",
    "source_url": "https://www.clevelandohio.gov/sites/clevelandohio/files/finance-docs/documents/2026BudgetBook.pdf#page=179",
    "verification": "verified",
    "notes": "City appropriation under the division; capital or other agencies may have separate funds.",
    "fiscal_year": 2026,
    "department": "Division of Urban Forestry",
    "budget_scope": "designated forestry division operating budget",
    "page": "2026 Budget Book, PDF pp. 46 and 402, Total Division of Urban Forestry",
    "forestry_operating_usd": 4990235
  },
  {
    "city": "Columbus,OH",
    "source_url": "https://www.columbus.gov/files/sharedassets/city/v/1/finance/budget/2026/033-2026.pdf#page=5",
    "verification": "verified",
    "notes": "Master-plan budget combined with Forestry Program in 2025. The later number in this document is proposed.",
    "fiscal_year": 2025,
    "department": "Recreation and Parks",
    "budget_scope": "designated forestry program operating budget",
    "page": "PDF p. 8, Operating Budget by Program; FY2025 Budget vs FY2026 Proposed",
    "forestry_operating_usd": 4219516
  },
  {
    "city": "Toledo,OH",
    "source_url": "https://toledo.legistar.com/LegislationDetail.aspx?G=E5BDDE21-C978-430C-804D-EE97005A5E73&GUID=105C6084-CD10-43A7-A532-65D96E1C3CF1&ID=8337895&Options=&Search=",
    "verification": "unresolved",
    "notes": "Assessment resolution reports estimated program costs. Parks and Forestry budget lines bundle both departments, and the adopted staffing comparison covers selected occupations only."
  },
  {
    "city": "Portland,OR",
    "source_url": "https://www.portland.gov/budget/2026-2027-budget/documents/fy-26-27-adopted-budget-book-volume-2/download#page=941",
    "verification": "verified",
    "notes": "Entire Tree Maintenance program expense budget; includes planting and maintenance in parks and on other city-managed sites. A planting-only figure is unavailable.",
    "fiscal_year": 2027,
    "department": "Public Works / Portland Parks & Recreation",
    "budget_scope": "tree maintenance and planting program operating budget",
    "page": "FY2026/27 Adopted Budget Volume 2, PDF p. 941 program expense table; pp. 1003–1005 program detail",
    "funding_sources": null,
    "forestry_operating_usd": 33890618
  },
  {
    "city": "Philadelphia,PA",
    "source_url": "https://www.phila.gov/media/20260129130853/Mayors-FY2026-Operating-Budget-Detail-Book-II-Adopted.pdf#page=922",
    "verification": "unresolved",
    "notes": "Adopted budget details and council budget documents were screened. An appropriation exclusively covering forestry was not yet located."
  },
  {
    "city": "Pittsburgh,PA",
    "source_url": "https://www.pittsburghpa.gov/files/assets/city/v/4/omb/documents/operating-budgets/2025-operating-budget.pdf#page=267",
    "verification": "verified",
    "notes": "Dedicated trust fund for street-tree projects; other general-fund work is outside its scope. The $200,000 revenue estimate and beginning balance are different quantities.",
    "fiscal_year": 2025,
    "department": "Public Works / Shade Tree Trust Fund",
    "budget_scope": "designated shade-tree operating fund",
    "page": "FY2025 Operating Budget, Shade Tree Trust Fund 4000285300, printed p. 267, Expenditures Total",
    "funding_sources": "Bus-shelter advertising revenue",
    "forestry_operating_usd": 150000
  },
  {
    "city": "Arlington,TX",
    "source_url": "https://www.arlingtontx.gov/files/assets/city/v/1/finance/documents/budget-amp-business-plan/adopted-budget-documents/fy-2026-adopted-operating-budget-and-business-plan.pdf#page=165",
    "verification": "verified",
    "notes": "Forestry service line is separate from landscape/tree preservation fees.",
    "fiscal_year": 2026,
    "department": "General Fund / Forestry",
    "budget_scope": "designated forestry operating budget",
    "page": "General Fund summary, printed p. 123 / PDF p. 130, FY2026 adopted",
    "funding_sources": "General Fund",
    "forestry_operating_usd": 1709216
  },
  {
    "city": "Austin,TX",
    "source_url": "https://services.austintexas.gov/edims/document.cfm?id=476624#page=140",
    "verification": "verified_amended",
    "notes": "FY2025/26 amended program appropriation. The latest year in the document was proposed.",
    "fiscal_year": 2026,
    "department": "Community Tree Preservation",
    "budget_scope": "amended forestry program operating budget",
    "page": "City of Austin, operating budget by program, PDF p. 140, FY2025/26 amended",
    "forestry_operating_usd": 5327950
  },
  {
    "city": "Dallas,TX",
    "source_url": "https://dallascityhall.com/departments/budget/financialtransparency/AnnualBudget/FY%202025-26%20Adopted%20Annual%20Operating%20and%20Capital%20Budget.pdf#page=180",
    "verification": "verified",
    "notes": "Transportation and Public Works only. Other city departments also manage trees.",
    "fiscal_year": 2026,
    "department": "Transportation and Public Works",
    "budget_scope": "designated forestry program operating budget",
    "page": "FY2025/26 Adopted Annual Operating and Capital Budget, PDF p. 180, Urban Forestry",
    "funding_sources": "General Fund",
    "forestry_operating_usd": 990803
  },
  {
    "city": "El Paso,TX",
    "source_url": "https://www.elpasotexas.gov/assets/Documents/CoEP/Office-of-the-Comptroller/Fiscal-Reports/Financial-Reports/FY-2025-ACFR.pdf#page=207",
    "verification": "unresolved",
    "notes": "The FY2027 budget was accessible in indexed pages only during review; a separate municipal tree appropriation was not verified."
  },
  {
    "city": "Fort Worth,TX",
    "source_url": "https://www.fortworthtexas.gov/files/assets/public/v/1/the-fwlab/documents/budget/fy2027/recommended-budget/fy2027-recommended-budget-book-digital.pdf#page=186",
    "verification": "verified",
    "notes": "Entire dedicated program including salaries, operating maintenance and $180,000 transfer out; total is not the purchase cost of planting stock.",
    "fiscal_year": 2026,
    "department": "Parks and Recreation / Community Tree Planting",
    "budget_scope": "dedicated planting fund expenditure budget",
    "page": "Community Tree Planting Fund Summary, PDF p. 186, FY2026 adopted total expenses",
    "funding_sources": "Transfer in and use of fund balance",
    "tree_planting_usd": 748471
  },
  {
    "city": "Garland,TX",
    "source_url": "https://www.garlandtx.gov/DocumentCenter/View/9365/City-of-Garland-2020-21-Annual-Operating-Budget-PDF?bidId=#page=158",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Grand Prairie,TX",
    "source_url": "https://www.gptx.org/About-Grand-Prairie/Green-Grand-Prairie/Green-City-Programs/Greener-Parks",
    "verification": "unresolved",
    "notes": "FY2027 city book repeatedly truncated; no separable forestry appropriation was verified. Grande Prairie, Alberta sources were excluded."
  },
  {
    "city": "Houston,TX",
    "source_url": "https://houstontx.gov/sites/default/files/migrated/budget/27budadopt/V_PRK.pdf#page=25",
    "verification": "verified",
    "notes": "FY2025 actual planting performance reported by the program. FY2026 estimate and FY2027 target excluded.",
    "fiscal_year": 2027,
    "department": "Parks and Recreation / Urban Forestry",
    "budget_scope": "designated urban forestry program operating budget",
    "page": "FY2027 Adopted operating budget, PDF p. 25 / printed V-146; program 3600, expenditures in thousands and actual performance",
    "funding_sources": "General Fund",
    "forestry_operating_usd": 2159000,
    "trees_planted_per_year": 28027,
    "trees_planted_year": 2025
  },
  {
    "city": "Irving,TX",
    "source_url": "https://irvingtx.gov/urban-foresty-program",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Plano,TX",
    "source_url": "https://www.plano.gov/urban-forestry",
    "verification": "unresolved",
    "notes": "FY2026 Program of Service p. 109 reports zero for the particular Tree Assistance Program. General forestry is combined with other work; total forestry spending remains unknown."
  },
  {
    "city": "San Antonio,TX",
    "source_url": "https://www.sa.gov/files/assets/main/v/1/omb/documents/fy2027/inventory-of-city-programs.pdf#page=29",
    "verification": "verified",
    "notes": "Rounded to $0.1 million in the city table. Park-tree maintenance only; other funds and street trees are outside the estimate.",
    "fiscal_year": 2026,
    "department": "Parks and Recreation",
    "budget_scope": "tree maintenance operating component",
    "page": "FY2026 adopted program inventory, PDF p. 29, Tree Maintenance, amounts in millions",
    "funding_sources": "General Fund",
    "other_tree_budget_usd": 1000000
  },
  {
    "city": "Norfolk,VA",
    "source_url": "https://norfolk.gov/5457/Urban-Forestry",
    "verification": "unresolved",
    "notes": "City-specific records screened; a separable adopted tree appropriation was not established. Missing amounts are unknown."
  },
  {
    "city": "Richmond,VA",
    "source_url": "https://rva.gov/sites/default/files/2026-03/2026.03.19-BSP-FY27ProposedBudget.pdf#page=318",
    "verification": "verified",
    "notes": "A single general-fund service code; municipal forestry-related spending may occur in other codes.",
    "fiscal_year": 2026,
    "department": "Urban Forestry / service code SV1407",
    "budget_scope": "designated forestry service operating budget",
    "page": "PDF p. 523, General Fund expenditures by service code, FY2026 Adopted",
    "funding_sources": "General Fund",
    "forestry_operating_usd": 150000
  },
  {
    "city": "Spokane,WA",
    "source_url": "https://static.spokanecity.org/documents/budget/2025-2026/2025-2026-adopted-biennium-budget.pdf#page=23",
    "verification": "verified",
    "notes": "Fiscal year 2026 fund expenditures. The table separates beginning/ending fund balance and revenue.",
    "fiscal_year": 2026,
    "department": "Urban Forestry Fund",
    "budget_scope": "designated forestry fund total expenditure budget",
    "page": "Adopted 2025–26 Biennium Budget, PDF p. 23, fund 1390; 2026 expenditures",
    "funding_sources": "Urban Forestry Fund",
    "forestry_operating_usd": 2018081
  },
  {
    "city": "Vancouver,WA",
    "source_url": "https://www.cityofvancouver.us/wp-content/uploads/2026/05/2026-Stormwater-Mangement-Program-Plan.pdf#page=29",
    "verification": "verified",
    "notes": "City-reported annual budget from dedicated sources. Volunteer and other in-kind funds are outside this amount.",
    "fiscal_year": 2025,
    "department": "Public Works / Urban Forestry",
    "budget_scope": "dedicated urban forestry program budget",
    "page": "2025 Urban Forestry Annual Report within 2026 Stormwater Program Plan, PDF p. 29",
    "funding_sources": "Public Works Stormwater Utility Fund and Tree Fund",
    "forestry_operating_usd": 2441759
  },
  {
    "city": "Madison,WI",
    "source_url": "https://www.cityofmadison.com/finance/documents/budget/2026/2026CapitalBudget-Final.pdf#page=184",
    "verification": "verified",
    "notes": "Adopted project amount, $203,000 GO borrowing and $157,000 other. Project total may include non-planting work.",
    "fiscal_year": 2026,
    "department": "Streets Division",
    "budget_scope": "annual street-tree capital appropriation",
    "page": "2026 adopted capital budget, PDF p. 184, Street Tree Program",
    "funding_sources": "General obligation borrowing and other funds",
    "other_tree_budget_usd": 360000
  },
  {
    "city": "Milwaukee,WI",
    "source_url": "https://city.milwaukee.gov/ImageLibrary/Groups/doaBudgetOffice/2026-PLAN-AND-BUDGET-SUMMARY.pdf#page=141",
    "verification": "verified",
    "notes": "Operating expenditure budget excludes separate capital ($7,999,924) and grant ($261,633) budgets.",
    "fiscal_year": 2026,
    "department": "Public Works / Operations Division",
    "budget_scope": "designated forestry service operating budget",
    "page": "2026 adopted plan and budget summary, PDF p. 141, Forestry Services",
    "forestry_operating_usd": 24565574
  }
]
'''

# Interpret the footprint of the recorded dollars, not every service the city offers.
# Keys match the city/state identifiers in REVIEWED_ROWS. References without a URL
# point to the city's original source_url and page.
OPERATING = "operating"
CAPITAL = "capital"
UNIT = "whole unit"
PART = "component"
MIXED = "mixed"
CITY = "city department"
IN = "inside"
OUT = "outside"
UNKNOWN = None


def basis(kind, scope, maintenance, removal, staff, evidence, unit=CITY):
    return {
        "budget_type": kind,
        "function_scope": scope,
        "maintenance": maintenance,
        "removal": removal,
        "staff": staff,
        "government_unit": unit,
        "basis_notes": evidence,
    }


BASIS = {
    "Chandler,AZ": basis(UNKNOWN, PART, UNKNOWN, UNKNOWN, IN,
        "Increment only. PDF p. 73 funds a Parks Maintenance Lead and one-time other costs. The latter are not split by accounting class or tree activity."),
    "Phoenix,AZ": basis(UNKNOWN, PART, IN, UNKNOWN, UNKNOWN,
        "Approximate planting and maintenance allocation across two departments. Page 25 gives neither an account split nor a full operations roll-up."),
    "Chula Vista,CA": basis(OPERATING, PART, IN, OUT, UNKNOWN,
        "Routine contract work only. The separate removal allocation is excluded. City payroll is not itemized."),
    "Fresno,CA": basis("both", PART, IN, UNKNOWN, UNKNOWN,
        "Street trimming and emergencies are operating. Project 209900360 is planting capital. No payroll or removal breakout in these lines."),
    "Irvine,CA": basis(CAPITAL, PART, UNKNOWN, UNKNOWN, UNKNOWN,
        "Multiyear planting and replacement project. No annual or activity-level cost split."),
    "Long Beach,CA": basis(OPERATING, PART, IN, OUT, UNKNOWN,
        "General Fund one-time allocation, Attachment D p. 79 and p. 63. New-tree watering counts as care. The listed uses cover purchase, planting and watering only. Payroll is unspecified."),
    "Los Angeles,CA": basis(OPERATING, PART, OUT, OUT, OUT,
        "Equipment and vehicle costs only. Equipment repair is distinct from direct tree care, removal and employee compensation."),
    "Sacramento,CA": basis(CAPITAL, PART, UNKNOWN, UNKNOWN, UNKNOWN,
        "One planting and replacement project. The schedule gives no care, felling or payroll breakdown."),
    "San Diego,CA": basis(OPERATING, PART, IN, UNKNOWN, UNKNOWN,
        "General Fund one-time use, pp. 16–17, Table 12. Planting and maintenance are combined without removal or payroll detail."),
    "San Francisco,CA": basis(UNKNOWN, MIXED, IN, UNKNOWN, UNKNOWN,
        "StreetTreeSF includes sidewalk work. The review does not isolate forestry costs, accounting class, removals or staff.", "consolidated city-county department"),
    "Washington,DC": basis(OPERATING, UNIT, IN, IN, IN,
        "DDOT G3004 subtotal p. 9 reconciles to G03704 and includes Tree Management, Tree Services and nine approved FTEs. DDOT Urban Forestry, street tree services (pruning and removals): https://ddot.dc.gov/page/ddot-urban-forestry",
        "District of Columbia department"),
    "Boise City,ID": basis(CAPITAL, PART, IN, IN, UNKNOWN,
        "Capital repair project covers pruning and removals. The appropriation does not identify city payroll."),
    "Chicago,IL": basis(OPERATING, MIXED, IN, IN, IN,
        "All 23 bureau accounts, including payroll 0005. The bureau also supplies hoisting engineers for general city needs. The ordinance does not isolate this support. FY26 Budget Overview p. 97, program descriptions only: https://chicityclerk.s3.us-west-2.amazonaws.com/s3fs-public-1/2026%20Budget%20Overview_0.pdf#page=97"),
    "Boston,MA": basis(OPERATING, UNIT, IN, UNKNOWN, IN,
        "Program 7 p. 45 includes personnel and non-personnel, pruning and emergency response. Removal hearings alone do not establish payment for felling."),
    "Baltimore,MD": basis(OPERATING, UNIT, IN, IN, IN,
        "Service 654 all-fund operating total and 32 positions, adopted A4/A6 pp. 42–43: https://budget.baltimorecity.gov/sites/default/files/bbmr_baltimorecity_gov/attachments/FY2026%20Summary%20of%20the%20Adopted.pdf#page=42 . FY26 service 654 covers street and park care (budget presentation p. 14): https://bbmr.baltimorecity.gov/files/01-fy26-bcrp-slidespdf#page=14 . Removal duty carried forward from the same service code, FY22 description p. 11 (pruning and removals): https://bbmr.baltimorecity.gov/sites/default/files/7.%20Recreation%20and%20Parks.pdf#page=11"),
    "Detroit,MI": basis(OPERATING, PART, IN, IN, IN,
        "Non-park forestry only. Cost center 470200 has 33 positions, FY26 adopted column p. 552. Public tree duties: https://detroitmi.gov/departments/general-services-department/forestry-division"),
    "Minneapolis,MN": basis(OPERATING, UNIT, IN, IN, IN,
        "Independent municipal park board. Forestry description and salaries, pp. 114–115, cover boulevard and park tree pruning and removals.", "independent municipal park board"),
    "St. Paul,MN": basis(OPERATING, PART, IN, UNKNOWN, UNKNOWN,
        "Right-of-way maintenance only. Personnel return on p. 197 is at fund level. The service line does not identify removal or payroll shares. Forestry Support is separate on p. 215."),
    "St. Louis,MO": basis(UNKNOWN, MIXED, IN, IN, IN,
        "FY26 index and detail disagree. Detail shows $10,951,785 and salaries (510100), with no reconciliation to the recorded amount or capital split: https://www.stlouis-mo.gov/government/departments/budget/transparency/expenditure/cost-centers/cost-center.cfm?costCenter=214000&fiscalYear=2026 . The division also mows vacant lots. See division duties and mowing rotation: https://www.stlouis-mo.gov/government/departments/mayor/initiatives/citystat/parks/forestry-division.cfm"),
    "Charlotte,NC": basis(CAPITAL, PART, IN, IN, UNKNOWN,
        "Trim and Remove Trees project only. City payroll is not itemized."),
    "Lincoln,NE": basis(CAPITAL, PART, IN, IN, UNKNOWN,
        "Two capital projects. Maintenance and removal are in the $350,000 line only. The $222,900 line funds replacement planting. No city payroll breakdown."),
    "Jersey City,NJ": basis(OPERATING, UNIT, IN, IN, IN,
        "Both Forestry subaccounts 26-296 covering salaries and other expenses. DPW Forestry duties, pruning and removal: https://www.jerseycitynj.gov/cityhall/dpw/forestry"),
    "Newark,NJ": basis(UNKNOWN, PART, UNKNOWN, UNKNOWN, UNKNOWN,
        "One emergency grant appropriation. Stewardship purpose does not identify budget class or the activities and payroll charged."),
    "Albuquerque,NM": basis(UNKNOWN, PART, UNKNOWN, UNKNOWN, UNKNOWN,
        "One grant programme transfer. A capital funding source alone does not establish the recipient's expenditure class or cost mix."),
    "Buffalo,NY": basis(OPERATING, UNIT, IN, IN, IN,
        "Bureau 45, Care and Placement of Trees. FY26 adopted 1470 personnel, supplies and services, printed p. 306: https://www.buffalony.gov/DocumentCenter/View/16365/Parks-Department#page=10 . Street, park and lot tree maintenance and removals, Bureau responsibilities: https://www.buffalony.gov/358/Bureau-of-Forestry"),
    "New York,NY": basis(OPERATING, PART, OUT, OUT, IN,
        "FY26 planting salaries only, codes 3823–3824. Forestry and horticulture lines 3825–3826 are separate."),
    "Rochester,NY": basis(OPERATING, UNKNOWN, UNKNOWN, UNKNOWN, UNKNOWN,
        "Amended activity appropriation. The entry does not establish the full unit boundary or individual cost inclusions."),
    "Yonkers,NY": basis(CAPITAL, PART, UNKNOWN, UNKNOWN, UNKNOWN,
        "Remediation and planting project. Remediation is too broad to identify care or removal. Payroll is unspecified."),
    "Akron,OH": basis(CAPITAL, PART, IN, UNKNOWN, UNKNOWN,
        "Project 88 covers trimming, project 86 replacement planting. Neither the removal share nor payroll is specified."),
    "Cincinnati,OH": basis(OPERATING, PART, UNKNOWN, UNKNOWN, UNKNOWN,
        "Assessment fund 792 only. Fund 428 is separate. The combined agency description on p. 326 cannot assign activities or staff to 792."),
    "Cleveland,OH": basis(OPERATING, UNIT, IN, IN, IN,
        "Division programmes on p. 179 include pruning, removal and planting. Salaries and non-personnel accounts on pp. 180–181 reconcile to the p. 402 total."),
    "Columbus,OH": basis(OPERATING, UNIT, IN, IN, IN,
        "Forestry and its master plan, p. 8, 49 budgeted FTEs. Forestry description p. 10 includes planting, pruning and removal."),
    "Portland,OR": basis(OPERATING, PART, IN, UNKNOWN, IN,
        "Tree Maintenance only. Personnel and zero capital outlay on p. 1004. Emergency response on p. 1005 does not specify removal costs. Science and Outreach and Tree Regulation are separate."),
    "Pittsburgh,PA": basis(OPERATING, PART, IN, UNKNOWN, OUT,
        "Shade Tree Trust Fund only. Page 267 line 54201 covers maintenance, with no FY25 salaries or benefits and no specific removal entry."),
    "Arlington,TX": basis(OPERATING, UNKNOWN, UNKNOWN, UNKNOWN, UNKNOWN,
        "General Fund Forestry line, pp. 130 and 165. Page 164 discusses Forestry and Beautification jointly. No unit-specific duty or personnel reconciliation."),
    "Austin,TX": basis(OPERATING, PART, UNKNOWN, UNKNOWN, UNKNOWN,
        "Amended Community Tree Preservation programme only. The programme total gives no cost split."),
    "Dallas,TX": basis(OPERATING, PART, UNKNOWN, UNKNOWN, UNKNOWN,
        "One Transportation and Public Works service. The service table does not allocate payroll or tree activities across departments."),
    "Fort Worth,TX": basis(OPERATING, PART, IN, UNKNOWN, IN,
        "Planting fund includes salaries, tree farm care and a transfer out, p. 186. Removal coverage is unspecified."),
    "Houston,TX": basis(OPERATING, UNIT, IN, IN, IN,
        "General Fund Urban Forestry service. 3600 identifies the Parks business area. FY27 workshop p. 23 for programme duties, removal measure and FTEs: https://www.houstontx.gov/council/committees/fy27workshops/15-parks.pdf#page=23"),
    "San Antonio,TX": basis(OPERATING, PART, IN, UNKNOWN, IN,
        "Park-tree maintenance only. Inventory p. 29 lists trimming and 5.4 authorized positions without specifying removals."),
    "Richmond,VA": basis(OPERATING, PART, UNKNOWN, UNKNOWN, UNKNOWN,
        "General Fund code SV1407 only. PDF p. 523 gives no full division roll-up or activity and payroll breakdown."),
    "Spokane,WA": basis(UNKNOWN, PART, UNKNOWN, UNKNOWN, UNKNOWN,
        "Fund 1390 only. The fund summary does not distinguish operating and capital expenses, payroll or specific tree work."),
    "Vancouver,WA": basis(UNKNOWN, UNIT, IN, IN, IN,
        "Dedicated programme total with no explicit capital split. Annual report pp. 29, 31 and 37 show staff, hazard removals and pruning. Partners also contribute."),
    "Madison,WI": basis(CAPITAL, PART, UNKNOWN, UNKNOWN, UNKNOWN,
        "Street Tree capital project only. Funding sources do not establish the individual cost inclusions."),
    "Milwaukee,WI": basis(OPERATING, MIXED, IN, IN, IN,
        "Adopted p. 141 separates operations, capital, grants and 219.06 FTEs. Forestry Services also manages boulevard landscaping and beautification. See responsibilities and tree removal: https://city.milwaukee.gov/dpw/operations/forestry"),
}


def recode(frame):
    if not frame.verification.isin({"verified", "verified_amended", "verified_multiyear_only",
                                    "verified_mixed_only", "unresolved"}).all():
        raise ValueError("Unrecognized verification status")
    evidence = frame["verification"] != "unresolved"
    if set(frame.loc[evidence, "city"]) != BASIS.keys():
        raise ValueError("Review changed budget records before reusing the A3 scope coding.")
    codes = pd.DataFrame.from_dict(BASIS, orient="index")
    frame = frame.join(codes, on="city", validate="one_to_one")
    frame.loc[~evidence, "basis_notes"] = "Search lead only. No verified amount to classify. See notes."
    reasons = [[] for _ in range(len(frame))]

    def exclude(mask, reason):
        for i in frame.index[mask]:
            reasons[i].append(reason)

    for status, reason in {
        "unresolved": "No verified tree appropriation",
        "verified_amended": "Amended budget",
        "verified_mixed_only": "Inseparable sidewalk costs",
        "verified_multiyear_only": "Multiyear amount",
    }.items():
        exclude(frame.verification == status, reason)
    annual = frame.verification == "verified"
    exclude(annual & (frame.fiscal_year != 2026), "Outside FY2026")
    exclude(annual & (frame.government_unit != CITY), "Different government unit")
    exclude(annual & (frame.function_scope == PART), "Component only")
    exclude(annual & (frame.function_scope == MIXED), "Other functions included")
    exclude(annual & frame.function_scope.isna(), "Full unit boundary unresolved")
    exclude(annual & frame.budget_type.isna(), "Budget class unresolved")
    exclude(annual & frame.budget_type.isin([CAPITAL, "both"]), "Includes capital")
    for item in ("maintenance", "removal", "staff"):
        exclude(annual & (frame[item] == OUT), f"{item.capitalize()} outside")
        exclude(annual & frame[item].isna(), f"{item.capitalize()} unresolved")

    frame["comparison_exclusion"] = [", ".join(items) if items else pd.NA for items in reasons]
    eligible = frame.comparison_exclusion.isna()
    if frame.loc[eligible, "forestry_operating_usd"].isna().any():
        raise ValueError("Eligible unit lacks an operating appropriation.")
    frame["comparable_operating_usd"] = frame.forestry_operating_usd.where(eligible)
    print("Comparable FY2026 units:", frame.loc[eligible, "city_name"].tolist())
    return frame


BASIS_FIELDS = {
    "budget_type": ("string", "category", "Operating, capital or both across recorded lines. NA if class is unclear"),
    "function_scope": ("string", "category", "Whole unit = complete forestry service within the reporting agency. Component = narrower programme, fund, activity or project. Mixed = unrelated work bundled. NA = unresolved"),
    "maintenance": ("string", "inside / outside / NA", "Direct tree care including trimming, pruning and establishment watering. Excludes vehicle repair"),
    "removal": ("string", "inside / outside / NA", "Felling or removing trees. Replacement or emergency response alone does not establish coverage"),
    "staff": ("string", "inside / outside / NA", "Paid government staff assigned to the amount, evidenced by payroll, funded positions or FTEs. Excludes vendor labour"),
    "government_unit": ("string", "category", "Government reporting the budget. District of Columbia and independent municipal park board are distinguished from city departments"),
    "basis_notes": ("string", "evidence", "Record-specific boundaries and unresolved items. Additional locators and URLs supplement the original source and share its access date"),
    "comparison_exclusion": ("string", "reason", "Reasons for NA comparison amount. NA here identifies an included row. See basis_notes for the evidence"),
    "comparable_operating_usd": ("integer", "nominal FY2026 USD", "Original operating amount only for verified FY2026 city departments with a whole dedicated forestry unit including maintenance, removal and staff"),
}

BASIS_GUIDE = """
## Which column to compare

Use only `comparable_operating_usd`. Each included row is an adopted annual operating appropriation for the full dedicated forestry unit of a city department, with a fiscal year ending in 2026. The unit must cover routine tree care, removal and paid staff. An identified bundled non-forestry function, a narrower programme, a restricted fund alone or an unresolved required field disqualifies the record. District government and independent park board budgets have different reporting boundaries. This measure describes the reporting unit. It cannot establish total spending across every agency, actual outlays or money available for new planting.

The original dollar columns preserve the fiscal evidence, including components and amounts whose accounting class could not be established. For those records the re-coded fields take precedence over legacy column names. Never sum across columns to construct a total. A separable component is a lower bound only for the activity it finances. A mixed amount can include non-tree costs. A missing comparison value means the basis could not be established and carries no implication of zero spending.

## Reading the scope codes

The codes describe the union of the recorded lines for that city. Fresno has separate operating and capital figures. Lincoln and Akron each have two capital lines. Their `basis_notes` identify which line covers which work. Fiscal year is the ending year, including the end of Irvine's multiyear window.

- **Inside** means the line explicitly funds the item or the funded unit performs it as part of documented duties. Duty descriptions support scope only. They do not identify how many dollars were spent on an activity.
- **Outside** requires a stated exclusion or an exclusive purpose that rules the item out. **NA** means the evidence cannot settle the question. Silence alone never indicates exclusion.
- **Whole unit** applies at the department's forestry-service boundary. It cannot guarantee identical responsibilities for streets, parks, overhead or fringe benefits. **Component** includes individual planting or maintenance programmes even when the programme itself has a complete budget.
- **Verification** retains the original collection status. The 41 annual records form the candidate set. The other 32 receive no comparable amount. Read `comparison_exclusion`, `basis_notes` and `notes` together.

## Evidence and reproduction

Use `source_url`, `page` and `date_accessed` with the supplemental references in `basis_notes`. Page numbers in the latter refer to the same document unless another URL is given. Unresolved URLs are search leads. The original [fiscal evidence manifest](../external/municipal_forestry_budget_records/MANIFEST.md) records the source snapshot. Rebuild with `conda run -n invest python code/20c-city-forestry-budgets.py` from the project root.
"""


def main():
    raw = h.RAW / "municipal_forestry_budget_records"
    raw.mkdir(parents=True, exist_ok=True)
    source = raw / "municipal_fiscal_evidence.json"
    reviewed = json.loads(REVIEWED_ROWS)
    serialized = json.dumps(reviewed, ensure_ascii=False, indent=2)+"\n"
    if source.exists() and json.loads(source.read_text()) != reviewed:
        raise ValueError("The original fiscal evidence changed. Reconcile it before recoding.")
    if not source.exists():
        source.write_text(serialized)
    cities = pd.read_csv(h.CITIES, dtype=str)[["city_geoid","city_name","state"]]
    cities["city"] = cities.city_name + "," + cities.state
    frame = cities.merge(pd.DataFrame(reviewed),on="city",validate="one_to_one")
    assert len(frame) == len(cities) == 73
    frame["date_accessed"] = "2026-12-12"
    frame["page"] = frame["page"].fillna(frame.source_url.str.extract(r'#page=(\d+)',expand=False).radd("PDF p. ")).fillna("City-specific source in search log")
    frame = recode(frame)
    frame.loc[frame.city_name == "Houston", "page"] = (
        "FY2027 adopted operating budget, PDF p. 25 / printed V-146, Parks business area 3600, "
        "Urban Forestry service, expenditures in thousands and actual performance"
    )
    richmond = frame.city_name == "Richmond"
    frame.loc[richmond, "source_url"] = frame.loc[richmond, "source_url"].str.replace(
        "#page=318", "#page=523", regex=False
    )
    definitions = {
        "city_geoid":("string","seven-digit Census place FIPS","Study city identifier"),"city_name":("string","—","Study city"),"state":("string","US postal abbreviation","Study state"),
        "fiscal_year":("integer","FY ending year","Jurisdictional fiscal year in which the stated budget ends, including the end of a stated multiyear window"),
        "department":("string","—","Reported spending agency or funded organization"),
        "forestry_operating_usd":("integer","USD, nominal","Original ledger amount under forestry operations. See budget_type and function_scope for corrected class and coverage"),
        "tree_planting_usd":("integer","USD, nominal","Separable annual planting/replacement appropriation; includes related establishment costs if specified"),
        "trees_planted_per_year":("integer","trees","Observed annual planting performance, from the indicated year and scope; no proposed output or cumulative total"),
        "trees_planted_year":("integer","FY ending year","Reference year of observed planting performance"),
        "funding_sources":("string","—","Documented contributors to reported line, where identifiable"),
        "other_tree_budget_usd":("integer","USD, nominal","Separable, annual, tree-specific appropriation for a component such as maintenance, staffing, or an enacted grant; never presume full budget"),
        "multiyear_project_usd":("integer","USD, nominal","Approved capital allocation over multiple years; no annual apportionment"),
        "mixed_program_usd":("integer","USD, nominal","Budget includes identified non-forestry work that cannot be separated"),
        "budget_scope":("string","—","Denominator, coverage and budget type"),"source_url":("string","URL","Primary source for reported value or lead when unresolved"),
        "page":("string","—","Document locator/table/finance account; PDF pages number from one"),"date_accessed":("ISO date","—","Date of source review"),
        "verification":("string","—","verified = annual budget or enacted component; verified_amended = amended amount; verified_mixed_only or verified_multiyear_only = excluded from annual tree-only count; other statuses explained in notes"),
        "notes":("string","—","Original qualifications. Additional coding decisions and unknowns are explained in basis_notes")}
    definitions.update(BASIS_FIELDS)
    for col,(typ,_,_) in definitions.items():
        if col not in frame: frame[col] = pd.NA
        if typ=="integer":frame[col]=pd.array(frame[col],dtype="Int64")
    specs={k:(*v,"Study city list" if k in {"city_geoid","city_name","state"} else "Municipal evidence record; see source_url and page") for k,v in definitions.items()}
    for field in BASIS_FIELDS:
        specs[field] = (*definitions[field], "A3 rule and row evidence in source_url, page and basis_notes")
    h.table("city_forestry_budgets",frame[list(specs)],specs)
    with (h.OUT / "city_forestry_budgets.md").open("a") as dictionary:
        dictionary.write(BASIS_GUIDE)
    print(frame.verification.value_counts().to_string())
    if (raw / "MANIFEST.md").exists():
        return
    # Preserve original accession timestamps; each retained file is an evidence transcription.
    accession = raw / "first_accession.txt"
    if not accession.exists():accession.write_text(datetime.now().astimezone().isoformat(timespec="seconds")+"\n")
    accessed=accession.read_text().strip()
    man=["# Municipal urban forestry fiscal evidence","","Primary publishers are the municipal governments and park agencies identified in the city ledger. Version: sources reviewed 2026-12-12. Source-specific municipal publication terms apply. Curated facts and original descriptions are retained; complete budget books and private individuals' names are not stored.","","| File | Bytes | SHA-256 | Snapshot accession (ISO) | Retrieved by | Source |","|---|---:|---|---|---|---|"]
    for path in (source,accession):
        b=path.read_bytes()
        when = datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds") if path == source else accessed
        man.append(f"| {path.name} | {len(b)} | {hashlib.sha256(b).hexdigest()} | {when} | Codex / unknown (exact ID not shown) | Per-city source_url and page in municipal_fiscal_evidence.json |")
    man.extend(["","| Jurisdiction | Primary URL or screened source | Reviewed |","|---|---|---|"])
    for r in reviewed:man.append(f'| {r["city"]} | {r["source_url"]} | 2026-12-12 |')
    (raw/"MANIFEST.md").write_text("\n".join(man)+"\n")

if __name__ == "__main__":
    main()
