"""Write the source inventory and field-level dictionaries for Task D."""
from pathlib import Path
import pandas as pd

out=Path("data/derived")
sam="https://www.samhsa.gov/data/data-we-collect/nsduh-national-survey-drug-use-and-health/substate-releases/2021-2023"
cdc="https://data.cdc.gov/d/k9zj-b28y"
cms="https://data.cms.gov/mmd-population/map.html"
gbd="https://vizhub.healthdata.org/gbd-results/"
gov="Public US federal statistics"
inventory=[
["SAMHSA NSDUH","Adult MDE","Major Depressive Episode in the Past Year","past year","Civilian noninstitutionalized residents 18+","Substate; state and US also supplied","2021–2023 pooled","open download",gov,sam,"Table 36 title and notes, CSV (unpaginated). DSM-5 symptom criteria for an episode lasting at least two weeks. Region boundaries use earlier Census geography."],
["CDC PLACES","DEPRESSION","ever told they have a depressive disorder","lifetime","Adults 18+; BRFSS noninstitutionalized respondents","2020 Census tract","2024 release / 2022 BRFSS used; 2025 release / 2023 BRFSS screened","open API",gov,cdc,"depression_crudeprev; diagnosed depression including major depression, dysthymia or minor depression. Modelled crude percent."],
["CDC PLACES","MHLTH","14 or more mentally unhealthy days during the past 30 days","past 30 days","Adults 18+; BRFSS noninstitutionalized respondents","2020 Census tract","2024 release / 2022 BRFSS used; 2025 release / 2023 BRFSS screened","open API",gov,"https://www.cdc.gov/places/measure-definitions/health-status.html","Frequent mental distress section (HTML); mhlth_crudeprev in GIS-friendly tract release. Includes stress and emotional problems."],
["CDC BRFSS SMART","Depressive disorder","Ever told by a health professional of a depressive disorder","lifetime","Noninstitutionalized adults 18+","Selected metropolitan/micropolitan areas","Annual SMART series; 2023 overlaps PLACES","open download",gov,"https://www.cdc.gov/brfss/smart/Smart_data.htm","Annual core depression item ADDEPEV3; MMSA survey geography, not national tract coverage. CDC also published modelled county lifetime estimates for 2020."],
["CDC BRFSS county study","Depression diagnosis","self-reporting a lifetime diagnosis of depression","lifetime","Noninstitutionalized adults 18+","County (modelled)","2020","open article",gov,"https://www.cdc.gov/mmwr/volumes/72/wr/mm7224a1.htm","MMWR pp. 644–650, county estimates. Overlaps the BRFSS information in PLACES."],
["IHME GBD","Depressive disorders","Prevalent cases of major depressive disorder and dysthymia","current","Modelled population by age and sex","US state; no open comparable county series identified","GBD 2023; open state burden supplement for 2021","Results download requires account","IHME non-commercial terms",gbd,"Cause hierarchy: depressive disorders. Incidence counts new cases, YLD measures disability and DALY combines YLD and years of life lost."],
["IHME GBD","Major depressive disorder","Current cases meeting the GBD major depressive disorder case definition","current","Modelled population by age and sex","US state requested; open national comparison verified","GBD 2023; published national MDD comparison for 2021","Results download requires account","IHME non-commercial terms",gbd,"Cause distinct from parent depressive disorders; supplement S3/S4 reports parent only."],
["CMS Mapping Medicare Disparities","Depression prevalence","Beneficiaries with depression identified in Medicare claims","claims lookback","Medicare FFS beneficiaries, all eligible ages, including institutional residents","County","2023","open API",gov,cms,"Population View: FFS, prevalence, depression (condition 14), crude, all strata. Exact diagnosis lookback for this release unconfirmed. External validation only."],
["New York State SPARCS","Inpatient diagnosis","Principal diagnosis recorded for an inpatient discharge","encounter","Inpatients in covered NY hospitals, all ages","Public discharge files; ZIP information restricted in granularity","Annual discharge files","open public use files; detailed research files restricted","NY Health Data public-use terms","https://www.health.ny.gov/statistics/sparcs/access/","Candidate only. Discharges can recur for one person and omit untreated cases. No population-based tract or ZIP past-year prevalence verified. No patient records downloaded."]]
cols=["source","measure","definition","recall_period","population","finest_geography","years","access","licence","url","notes"]
inventory.append(["Colorado Department of Public Health and Environment","Depression","Adults reporting a depressive disorder diagnosis","lifetime","Colorado adults 18+, BRFSS survey universe","Census tract","2014–2017","open ArcGIS service","CDPHE public map service; specific reuse licence unverified","https://www.cohealthmaps.dphe.state.co.us/arcgis/rest/services/OPEN_DATA/cdphe_community_level_estimates/MapServer/layers","Depression layer. Modelled survey measure, restricted geographic scope."])
inv=pd.DataFrame(inventory,columns=cols)
inv["definition_excerpt"]=[
    "Major Depressive Episode in the Past Year: Among People Aged 18 or Older",
    "ever been told by a doctor, nurse, or other health professional they had a depressive disorder",
    "14 or more mentally unhealthy days during the past 30 days",
    "ever told you that you had a depressive disorder",
    "self-reporting a lifetime diagnosis of depression",
    "Depressive disorders","Major depressive disorder",
    "the proportion of beneficiaries who are found to have the condition",
    "NA","Percent of Adults who have been told they have a Depressive Disorder"]
inv["excerpt_locator"]=[
    "SAMHSA Table 36 title (unpaginated CSV)",
    "CDC PLACES Health Outcomes, Depression among adults, Model-based measure (HTML)",
    "CDC PLACES Health Status, Frequent mental distress, Summary (HTML)",
    "CDC MMWR 72, p. 644, BRFSS question footnote",
    "CDC MMWR 72, p. 644, opening paragraph",
    "GBD 2021 US supplement, Table S4, PDF p. 123 (cause label)",
    "GBD 2021 national MDD comparison, Table 1, PDF p. 4 (cause label)",
    "CMS MMDT Technical Document, printed p. 4, prevalence definition",
    "No ZIP depression prevalence measure identified in SPARCS public documentation",
    "CDPHE open service depression layer title (unpaginated)"]

inv["date_accessed"]="2026-12-12"
inv.to_csv(out/"depression_source_inventory.csv",index=False)

fields={}
def add(names,typ,unit,desc,source):
    for n in names.split():
        fields[n]=(typ,unit,desc,source)
add("city_geoid","string","7 digits","Census place identifier, preserving shared memberships","study_tracts.csv")
add("tract_geoid","string","11 digits","2020 Census tract identifier","study_tracts.csv")
add("county_fips state_fips","string","FIPS","County (first 5) or state (first 2) digits of GEOID","Census tract GEOID / Census state reference")
add("region_id","string","identifier","Official REG_FIP; table36- plus Order for unmapped Texas subdivisions; state-FIPS for fallback","SAMHSA boundary attribute REG_FIP and Table 36 Order")
add("region_area_share","number","fraction","Share of 2020 tract land area in best mapped parent geography (water for zero-land tracts); before Texas county refinement","Census 2010/2020 relationships and SAMHSA definitions")
add("region_name","string","name","Published name of calibration geography","SAMHSA Table 36 Substate Region")
add("assignment","string","method","How the 2020 tract was assigned to the estimate geography","23b; SAMHSA definitions and Census tract relationships")
add("nsduh_pct nsduh_lo nsduh_hi","number","percent","Regional MDE point estimate / lower / upper 95% Bayesian interval respectively","SAMHSA Table 36 point and 95% CI columns")
add("survey_years","string","years","Pooled NSDUH survey years","SAMHSA Table 36")
add("adult_population","integer","persons","Residents aged 18+ including group quarters","ACS 2018–22 B01003_E001 minus B09001_E001")
add("depression_pct","number","percent","Modelled crude lifetime diagnosed depression","CDC PLACES 2024 depression_crudeprev")
add("mhlth_pct","number","percent","Modelled crude frequent mental distress","CDC PLACES 2024 mhlth_crudeprev")
add("region_mean_dep region_mean_mhlth","number","percent","Regional adult-weighted mean of the corresponding tract proxy","23c; ACS and PLACES")
add("scale_dep scale_mhlth","number","ratio","Tract proxy divided by its regional mean, respectively depression or distress","23c; ACS and PLACES")
add("mde_py_flat","number","fraction","Annual MDE prevalence assigned uniformly within source geography","SAMHSA point estimate divided by 100")
add("mde_py_ratio_dep mde_py_ratio_mhlth","number","fraction","Flat MDE times the corresponding proxy scale factor","23c; SAMHSA, ACS and PLACES")
add("notes","string","text","Limitations, reasons for absent values, or source locator","Task D source review and processing")
add("year","integer","calendar year","GBD estimate year, or publication year for the Liu inventory","GBD supplement or included study")
add("cause age sex","string","category","Published cause, age group or sex stratum","GBD state supplement S3/S4")
add("ylds dalys","number","years","YLDs or DALYs, converted from rounded millions","GBD 2021 US Appendix 1 S3/S4")
add("ylds_asr dalys_asr","number","years per 100,000","Age-standardized YLD or DALY rate","GBD 2021 US Appendix 1 S3/S4")
add("ylds_page dalys_page","integer","PDF page","Page of the corresponding YLD or DALY estimate","GBD 2021 US Appendix 1 S3/S4")
add("prevalence_number","number","persons","Point-prevalent cases in the specified stratum","GBD; unavailable in open state tables")
add("prevalence_rate","number","per 100,000","Point prevalence rate","GBD; unavailable in open state tables")
add("incidence","number","cases/year","Incident case count","GBD; unavailable in open state tables")
add("daly_per_prevalent_case","number","years/case","DALYs divided by matching point-prevalent case count","GBD; missing denominator")
add("first_author country design outcome recall_period exposure_buffer source","string","text","Study or source attribute as named in the column","Liu study table if accessible; for inventory see row URL/locator")
add("n","integer","participants","Study sample size","Liu study table; inaccessible")
add("weight","number","percent","Meta-analytic weight in NDVI depression pool","Liu forest plot; inaccessible")
for n,desc in {"definition_excerpt":"Verbatim excerpt from the identified measure or label, where available","excerpt_locator":"Page, table, or unpaginated source field of excerpt","measure":"Measure name","definition":"Brief definition (wording or paraphrase); see row locator","population":"Age and survey/claims universe","finest_geography":"Smallest relevant public geographic unit found","years":"Release and observation period reviewed","access":"Public access route or gate","licence":"Publisher terms or federal public-data status","url":"Official source landing page","date_accessed":"Date consulted"}.items():
    add(n,"string","text",desc,"Source URL and notes in inventory row")
for name in ["depression_source_inventory","tract_geography_crosswalk","tract_pastyear_mde","gbd_depression_state"]:
    file=out/(name+".csv")
    columns=pd.read_csv(file,nrows=0).columns
    rows=[" | ".join([n,*fields[n]]) for n in columns]
    note={"gbd_depression_state":"All-age context only. Adult-only valuation and DALYs per case unavailable."}.get(name,"See Task D report and source manifests for access dates and methods.")
    file.with_suffix(".md").write_text(f"# {name}\n\n{note}\n\nColumn | Type | Unit | Definition | Source\n---|---|---|---|---\n"+"\n".join(rows)+"\n")
