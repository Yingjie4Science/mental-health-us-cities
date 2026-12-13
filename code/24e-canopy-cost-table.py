"""Join cost recipes to regional crown area, with separate arid irrigation scenarios."""
import math
import runpy
import statistics
import pandas as pd

b=runpy.run_path("code/24b-planting-costs.py")
out=b["common"]["OUT"]
cost=pd.read_csv(out/"planting_cost_by_setting.csv").set_index("source_id")
assert cost.index.is_unique
classes=pd.read_csv(out/"nlcd_planting_setting_crosswalk.csv")
cities=pd.read_csv(out/"city_tree_guide_region.csv",dtype={"city_geoid":str})
areas=pd.read_csv(out/"crown_area_by_region.csv").query("size=='medium' and age_years==20").set_index("region").area_m2
maintenance=pd.read_csv(out/"tree_survival_maintenance.csv")
maint=maintenance.query("record_type=='maintenance' and includes_planting==False and survival_adjusted==False")
_,rpps=b["price_data"]()
acre=4046.8564224

def recipe(nlcd,mode,A,yard_share):
    ids=[]
    def price(key):
        r=cost.loc[key]
        assert not r.includes_planting and not r.survival_adjusted
        ids.append(key)
        return r.cost_usd2024_us_average
    def cover(density):
        # Randomly located crowns, allowing overlap within a large contiguous stand.
        return acre*(-math.expm1(-density*A/acre))
    def annual(key):
        rates=maint.loc[maint.source_id==key,"national_usd2024"]
        assert len(rates)
        return rates.tolist()
    def envelope(v):
        return [min(v),statistics.median(v),max(v)]
    def per_tree(values):
        return [v/A for v in values]
    def per_acre(key,density):
        return price(key)/cover(density)
    mnote="Post-establishment pruning proxy (use year 6 onward for blended sources), excludes unpriced inspection and other ongoing care."
    quality="good"
    if nlcd==21:
        up=per_tree(envelope([price("phl_park"),price("atx_park")]))
        m=per_tree(envelope(annual("des_prune")+annual("la_trim")))
        note="Park installation + early care. Median of Austin and Philadelphia."
        mids="des_prune|la_trim"
    elif nlcd==22:
        yard=envelope([price("phl_yard"),price("phx_yard")])
        street=envelope([price("phl_street"),price("ny24")])
        up=per_tree([yard_share*y+(1-yard_share)*s for y,s in zip(yard,street)])
        sm=envelope(annual("des_prune")+annual("la_trim"))
        m=per_tree([yard_share*annual("des_yardprune")[0]+(1-yard_share)*s for s in sm])
        mids="des_yardprune|des_prune|la_trim"
        note="68.78% yard, 31.22% street by added canopy. Weighted setting medians and endpoints. Transfer of NYC citywide private opportunity."
        quality="assumed"
    elif nlcd in (23,24):
        ec=price("ec_plant")+price("ec_care")+price("ec_cut")+8*price("ec_extra")
        base=price("la_plant")+price("la_care")
        lo,hi=[base+24*price(k) for k in ("la_cutlo","la_cuthi")]
        up=per_tree([min(ec,lo),(ec+(lo+hi)/2)/2,max(ec,hi)])
        m=per_tree(envelope(annual("la_trim")))
        mids="la_trim"
        note="24 ft² opening; El Cerrito (15 gal) and LA County (24-in box), three-year establishment. Central averages two city recipes."
    elif nlcd==31:
        up=per_tree(envelope([price("oh_lot")/2,price("phl_lot")/2]))
        m=per_tree(annual("phl_lotmaint")*3)
        m=[v/2 for v in m]
        mids="phl_lotmaint"
        mnote="Annual routine lot maintenance after installation; two trees per lot."
        note="Screen first. Two trees per lot from Youngstown transferred to Philadelphia. Includes grading and fence; excludes hazardous-site remediation."
    elif mode in ("irrigated","unirrigated"):
        dry=[price("des_public"),price("phx_box"),price("phx_box")]
        if mode=="irrigated":
            kit=price("phx_kit")
            water=[price(k) for k in ("phx_water0","phx_water","phx_water2")]
            dry=[v+kit+2*w for v,w in zip(dry,water)]
        up=per_tree(dry)
        m=per_tree(envelope(annual("des_prune")+annual("phx_prune")))
        mids="des_prune|phx_prune"
        mnote="Phoenix maintenance starts in year 3; alternative Southwest guide mature pruning starts in year 6; no post-establishment water budget modeled."
        note="Dispersed tree installation proxy. Low uses Desert Southwest public box; central/high Phoenix. Irrigated adds equipment + two years of metered water. Dry omits both. Regional guide crowns are conditional on successful growth; dry growth may be smaller."
        quality="assumed"
    elif nlcd in (52,71):
        low=(price("south_hand")+price("south_prep"))/cover(608)
        sl=price("mw_sapling_acre0")
        sh=price("mw_sapling_acre1")
        up=[min(low,sl/cover(600)),(sl+sh)/2/cover(375),sh/cover(150)]
        m=[annual("md_mow")[0]/cover(375)]*3
        mids="md_mow"
        mnote="Once yearly, buffer mowing transferred to restoration; no dispersion estimate. Start after establishment if included in local budget."
        note="Sapling stand, 375/acre central (midpoint of 150–600). Lower envelope includes prepared southern seedling stand; excludes ongoing management."
    elif nlcd in (81,82):
        lo=per_acre("south_machine",614)
        central=(price("south_hand")+price("south_prep"))/cover(608)
        hi=per_acre("mw_sapling_acre1",150)
        up=[lo,central,hi]
        m=[annual("md_mow")[0]/cover(608)]*3
        mids="md_mow"
        mnote="Annual riparian mowing transfer; uncertainty unquantified. Year 1 onward if required."
        note="Forest structure. Machine planting low; hand planting plus mechanical prep central; high transfers intensive MWCOG saplings."
    else:
        lo=(price("pa_light")+price("pa_lightguard"))/cover(150)
        central=(price("md_plant")+price("md_guard"))/cover(300)
        hi=(price("pa_plant")+price("pa_guard")+price("pa_prep"))/cover(435)
        up=[min(lo,central,hi),central,max(lo,central,hi)]
        m=[annual("md_mow")[0]/cover(300)]*3
        mids="md_mow"
        mnote="Annual Maryland buffer mowing. PA early mowing/herbicide is an alternative in E5 for years 1–5 only."
        note="Forest structure. Sheltered riparian buffers, PA and MD; 300 stems/acre central. Medium-tree area proxy for planted mix. Hydrologic earthworks excluded."
        if nlcd==95:
            quality="assumed"
            note+=" Assumed wooded buffer analogue only on screened sites compatible with forest establishment."
    if nlcd == 52:
        note += (
            " Philadelphia's $26,000/acre natural-lands management budget (phl_manage)"
            " does not isolate one-time planting and establishment costs. Including the"
            " full budget upfront could double-count ongoing care priced separately."
        )
    return up,m,sorted(set(ids)),mids,note,mnote,quality

rows=[]
for region,places in cities.groupby("region"):
    A=areas[region]
    factor=statistics.median(rpps[b["states"][s]] for s in places.state.unique())/100
    arid=places.arid_52_71.all()
    for cl in classes.itertuples():
        modes=("irrigated","unirrigated") if arid and cl.nlcd in (52,71) else ("standard",)
        for mode in modes:
            r=dict(nlcd=cl.nlcd,nlcd_name=cl.nlcd_name,setting=cl.setting,region=region,
                irrigation_scenario=mode,analysis_status=cl.analysis_status)
            if cl.analysis_status=="excluded":
                rows.append(r)
                continue
            up,m,ids,mids,note,mnote,quality=recipe(cl.nlcd,mode,A,cl.yard_share)
            for name,values in [("upfront",up),("annual_maint",m)]:
                for label,num in zip(("low","central","high"),values):
                    r[f"{name}_usd2024_per_m2_{label}"]=num*factor
            r.update(crown_area_m2_used=A,crown_age_years=20,rpp_adjusted=True,region_rpp_2025=factor*100,
                source_ids="|".join(ids),n_sources=cost.loc[ids,"publication"].nunique(),maintenance_ids=mids,
                evidence_quality=quality,notes=note,maintenance_notes=mnote,survival_adjusted=False)
            # Per-stem replacement proxy must undo the stand-level conversion at central stocking.
            density=None
            if cl.nlcd in (81,82): density=608
            elif cl.nlcd in (90,95): density=300
            elif cl.nlcd in (52,71) and mode=="standard": density=375
            effective=A if density is None else acre*(-math.expm1(-density*A/acre))/density
            r["central_stems_per_acre"]=density
            r["replacement_usd2024_per_dead_tree"]=up[1]*factor*effective
            if cl.nlcd==22:r["setting"]="yard 68.78% / street 31.22%"
            rows.append(r)
f=pd.DataFrame(rows)
central="upfront_usd2024_per_m2_central"
for mode in ("irrigated","unirrigated"):
    eligible=f.irrigation_scenario.isin(["standard",mode])
    f.loc[eligible,"rank_"+mode]=f[eligible].groupby("region")[central].rank(method="dense")
f["cost_rank_in_region"]=f.rank_irrigated.fillna(f.rank_unirrigated)
assert not f.duplicated(["region","nlcd","irrigation_scenario"]).any()
eligible=f.analysis_status!="excluded"
for prefix in ["upfront","annual_maint"]:
    low,med,high=[f.loc[eligible,f"{prefix}_usd2024_per_m2_{k}"] for k in ("low","central","high")]
    assert ((low>0)&(low<=med)&(med<=high)).all()
units={c:"2024 USD / m² of age-20 canopy"+(" / year" if c.startswith("annual") else "") for c in f if "usd2024" in c}
units.update(central_stems_per_acre="stems/acre",replacement_usd2024_per_dead_tree="2024 USD/dead tree, separate task F parameter",crown_area_m2_used="m²/live tree",crown_age_years="years",region_rpp_2025="US=100")
b["common"]["write"]("cost_per_m2_canopy_by_nlcd",f,b["dictionary"](f,units,
    dict(region_rpp_2025="Median RPP of distinct study states represented in region",source_ids="Pipe-delimited upfront cost source rows",maintenance_ids="E5 maintenance rows, via cost source ID",cost_rank_in_region="Dense rank, ties retained; irrigated default in arid regions, dry row ranked in dry scenario",rank_unirrigated="Dense rank in no-irrigation alternative, includes common classes",rank_irrigated="Dense rank in irrigation alternative, includes common classes",n_sources="Independent upfront cost source families",crown_area_m2_used="Single tree projection before forest overlap adjustment",evidence_quality="good: multiple direct setting sources; thin: one; assumed: transferred setting or split"),"E1 crosswalk, E2 prices, E3 RPP, E4 crowns and E5 maintenance; recipe in notes and 24e"))
