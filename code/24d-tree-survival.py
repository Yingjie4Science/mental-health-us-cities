"""Task F survival assumptions and maintenance evidence, separate from installation."""
import runpy
import pandas as pd

builder=runpy.run_path("code/24b-planting-costs.py")
common=builder["common"]
out=common["OUT"]
hilbert="https://doi.org/10.48044/jauf.2019.015"
roman="https://doi.org/10.1016/j.ufug.2011.05.008"
lu="https://doi.org/10.15365/cate.3152010"
nevada="https://cemp.dri.edu/cemp/tribalRevegetationProject.pdf#page=46"
mesquite="https://4ee4d644-66b1-4710-aa06-55efaabb062e.filesusr.com/ugd/04eed9_adfb1cedda1c4658b9750b56d22da2da.pdf?index=true"
rows=[]
def curve(setting,region,mode,early,url,notes):
    row=dict(record_type="conditional survival curve",setting=setting,region=region,irrigation=mode,
        source=url,page="Hilbert p.174; arid reports pp.33–36 and mesquite Table 1 where applicable",
        notes=notes, replacement_rule="For each dead stem, charge the same installation price per planted stem under its recipe. Full-repeat proxy; no replacement charged in E.")
    for phase,values in [("years1_5",early),("years6_plus",(.962,.967,.972))]:
        for k,v in zip(("low","central","high"),values):row[f"survival_{phase}_{k}"]=v
    rows.append(row)
for setting in ["park","yard","street","street pit","vacant lot","natural restoration","farmland afforestation","riparian planting"]:
    curve(setting,"national","standard",(.930,.932,.934),hilbert,"Mixed planting cohort transfer; scenarios use median mortality ranges by phase. Forestry and wetland use are assumptions.")
for mode,early,notes in [
    ("irrigated",(.23**(1/3.5),.77**(1/3),.91**(1/3)),"Low: surface-watered mesquite (3.5 y); central: Nevada mixed native outplants (3 y); high: spring watered creosote (3 y)."),
    ("unirrigated",(.31**(1/3),.51**(1/3),.77**(1/3)),"Central: unwatered Nevada mixed native outplants (3 y). Low/high: 31% and 77% in unsupplemented fall/spring creosote controls, Table S-2a.")]:
    curve("natural restoration","arid",mode,early," | ".join([nevada,mesquite,hilbert]),notes+" Annual equivalent held to year 5. Mature phase from general urban cohorts. These are transfers to canopy trees.")
for setting,v in [("all",.743),("1–2 family",.827),("multifamily",.723),("industrial/parking",.662),("mixed/commercial",.629),("open/vacant",.603)]:
    rows.append(dict(record_type="observed cumulative survival",setting=setting,region="New York City",observed_survival=v,
        source=lu,page="Table 5, p.8",notes="Young street trees and adjacent land use; varying elapsed time. Do not annualize or multiply by the model curve."))
rows.append(dict(record_type="pooled street evidence",setting="street",region="pooled",source=roman,page="Fig. 2, Table 2",
    notes="Annual survival 0.949–0.965 across follow-up durations; no establishment-phase split."))
cost=pd.read_csv(out/"planting_cost_by_setting.csv").set_index("source_id")
for key,start,end,period in [
    ("phx_kit",1,1,1),("phx_water0",1,2,1),("phx_water",1,2,1),("phx_water2",1,2,1),
    ("phx_prune",3,40,1),("des_prune",6,40,1),("des_yardprune",6,40,1),
    ("la_trim",4,40,3),("la_trim",4,40,6),("la_yard",1,40,1),("la_public",1,40,1),
    ("pa_mow",1,5,1),("md_mow",1,40,1),("phl_lotmaint",1,40,1)]:
    r=cost.loc[key]
    unit=r.cost_unit.split("-")[0].replace("pruning event","tree")
    rows.append(dict(record_type="establishment irrigation" if key.startswith("phx_water") or key=="phx_kit" else "maintenance",
        setting=r.setting,region=r.city_or_region,source_id=key,source=r.url,page=r.page,
        includes_planting=r.includes_planting,survival_adjusted=r.survival_adjusted,unit=unit,
        local_usd2024=r.cost_usd2024/period,national_usd2024=r.cost_usd2024_us_average/period,
        start_year=start,end_year=end,cycle_years=period,notes=r.components_included+". Application years are model windows; default post-establishment start year 4 prevents overlap. Kit is one time."))
if __name__=="__main__":
    f=pd.DataFrame(rows)
    f["date_accessed"]=common["DATE"]
    units={c:"annual fraction" for c in f if c.startswith("survival_years")}
    units.update(observed_survival="cumulative fraction",local_usd2024="local USD per unit/year",national_usd2024="US-average USD per unit/year")
    common["write"]("tree_survival_maintenance",f,builder["dictionary"](f,units,dict(source_id="Cost table row, where applicable",cycle_years="Divisor for annualizing a recurring pruning operation",start_year="First modeled year for expense",end_year="Last modeled year for expense"),"Source and page on row; model transfers identified in notes"))
