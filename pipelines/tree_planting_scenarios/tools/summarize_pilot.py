"""Write local pilot dictionaries and report tables from completed outputs."""
from pathlib import Path
import argparse
import subprocess
import numpy as np
import pandas as pd

ROOT=Path('.')
OUT=ROOT/'docs/tasks/coordination/TPrules'

def markdown(df):
    def cell(v):
        if pd.isna(v):return 'NA'
        if isinstance(v,(float,np.floating)):return f'{v:.8g}'
        return str(v).replace('|','/')
    return '\n'.join(['| '+' | '.join(df.columns)+' |','| '+' | '.join(['---']*len(df.columns))+' |']+['| '+' | '.join(cell(v) for v in row)+' |' for row in df.itertuples(index=False,name=None)])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pilot-dir',default=str(OUT/'pilot5'))
    parser.add_argument('--dictionary',help='where to write the city dictionary; default <pilot-dir>/city_summary.md')
    args=parser.parse_args()
    p=Path(args.pilot_dir)
    city=pd.read_csv(p/'city_summary.csv',dtype={'city':str})
    totals=pd.read_csv(p/'totals.csv')
    a0=totals[totals.land_level=='A0'].set_index(['arm','gam_version'])
    a1=totals[totals.land_level=='A1'].set_index(['arm','gam_version'])
    contrast=pd.DataFrame({'A1_minus_A0_main_cases':a1.pd_cases-a0.pd_cases,
                           'A1_minus_A0_tcc_only_cases':a1.pd_cases_tcc_only-a0.pd_cases_tcc_only})
    contrast['difference_of_differences']=contrast.A1_minus_A0_main_cases-contrast.A1_minus_A0_tcc_only_cases
    contrast.to_csv(p/'a0_a1_diagnostic_bridge.csv')
    checks=pd.read_csv(p/'allocation_checks.csv')
    bridge=pd.read_csv(p/'bridge.csv',dtype={'city':str})
    addon=pd.read_csv('data/derived/treeplant_tract_addon.csv',dtype={'city':str,'GEOID':str})
    original=OUT/'reproduction_original/tracts/study77/lowtcc_V1_5pp_a.csv.gz'
    old=pd.read_csv(original,dtype={'city':str,'GEOID':str})
    old=old[old.city.isin(city.city.unique())]
    bridge0=dict(stage='original_V1',pd_cases=old.pd_cases.sum(),cost_usd=old.cost_usd.sum(),cost_usd_all=old.cost_usd.sum(),cases_missing=int(old.pd_cases.isna().sum()))
    order=['classes','exclusions','caps','within_tract_open_first','zero_response_cost','adults','places2024']
    bt=bridge.groupby('stage')[['pd_cases','cost_usd','cost_usd_all','cases_missing']].sum().reindex(order).reset_index()
    bt=pd.concat([pd.DataFrame([bridge0]),bt],ignore_index=True)
    bt['cases_change_from_previous']=bt.pd_cases.diff()
    bt.to_csv(p/'bridge_totals.csv',index=False)
    new=pd.read_csv(p/'A0_LowFirst_a.csv.gz',dtype={'city':str,'GEOID':str})
    denver=[]
    for label,d in [('original_V1',old),('new_A0',new)]:
        g=d[d.city=='0820000']; airport=g[g.GEOID=='08031980001']
        assert len(airport)==1
        row=airport.iloc[0]
        denver.append(dict(stage=label,city_cases=g.pd_cases.sum(min_count=1),airport_delta_tcc=row.delta_tcc,airport_cost_usd=row.cost_usd,airport_pd_cases=row.pd_cases))
    pd.DataFrame(denver).to_csv(p/'denver_before_after.csv',index=False)
    assert denver[1]['airport_delta_tcc']==0 and denver[1]['airport_cost_usd']==0 and denver[1]['city_cases']>0
    short=city[(city.gam_version=='a')&(city.arm=='LowFirst')&(city.shortfall_pp>1e-8)][['land_level','city','achieved_pp','shortfall_pp']]
    short.to_csv(p/'city_shortfalls.csv',index=False)
    levels=list(dict.fromkeys(city.land_level))
    combos=city.groupby(['land_level','arm','gam_version']).ngroups
    definitions={
        'city':('string','Census place GEOID','2020 city key, zero padded'),
        'land_level':('string','category',', '.join(levels)),
        'arm':('string','category','uniform, LowFirst, floor or SVI-first'),
        'gam_version':('string','category','Fitted GAM a or b'),
        'target_pp':('float','pp','Requested city canopy increase'),
        'tracts':('integer','rows','All city tract rows retained, including excluded'),
        'tracts_planted':('integer','rows','Rows with positive added canopy'),
        'target_area_m2':('float','m² canopy','0.05 times total city tract grid area'),
        'achieved_area_m2':('float','m² canopy','Sum of tract area times increment/100'),
        'shortfall_area_m2':('float','m² canopy','Nonnegative target minus achieved'),
        'achieved_pp':('float','pp','Area-weighted canopy increase'),
        'shortfall_pp':('float','pp','Nonnegative target minus achieved increase'),
        'cost_usd':('float','USD','V2 costs, excluding raw delta NDVI <=0 when configured'),
        'cost_usd_all':('float','USD','All planted canopy times unchanged V2 unit costs'),
        'pd_cases':('float','adult cases','Available tract case estimates summed; missing not imputed'),
        'pd_cases_tcc_only':('float','adult cases','Diagnostic: same increments with developed shares fixed'),
        'health_savings_usd':('float','USD','Legacy unit valuation times available cases; not new policy interpretation'),
        'cases_missing':('integer','rows','Tract rows missing cases due to missing prevalence/population'),
        'adult_pop':('float','adults','ACS total minus under-18 times inside-city population share'),
        'census_pop':('float','persons','ACS total times inside-city population share'),
        'baseline_cases':('float','adult cases','Available PLACES crude fraction times calibrated adults'),
        'gdp_usd':('float','USD','Existing 2024 city GDP estimate in dollars'),
    }
    n=city.city.nunique()
    dictionary=['# City summary dictionary','', f'One row per city × land level × arm × GAM; {n} × {len(levels)} × {city.arm.nunique()} × {city.gam_version.nunique()} = {len(city):,} rows. Coverage: {n}/73 cities. Missing case estimates remain missing in tract outputs; city totals sum available values and report cases_missing. Sources: local treeplant input bundle and models; tract add-on dictionary; V2 default unit costs; city_gdp_2024.csv (USD). Accessed 2026-12-28.','', '| Column | Type | Unit | Definition/source |','|---|---|---|---|']
    for col in city:
        typ,unit,desc=definitions[col]
        dictionary.append(f'| {col} | {typ} | {unit} | {desc} |')
    # Never overwrite the formal dictionary by default; pass --dictionary to choose the file.
    destination=Path(args.dictionary) if args.dictionary else p/'city_summary.md'
    destination.write_text('\n'.join(dictionary)+'\n')
    end=subprocess.check_output(['date','-Iseconds'],text=True).strip()
    facts=['# +5 pp pilot result tables',f'Generated from completed outputs at {end}; coverage {n}/73 cities. These are partial-city totals when coverage is below73.','', f'## All {combos} allocation × GAM totals',markdown(totals), '', '## Sequential bridge', 'Order changes the split. Extra within-tract and zero-response-cost stages keep those changes visible. Old V1 uses its original population/prevalence mixture; adults stage rescales that mixture to calibrated adults. Original stored cases/cost are rounded; new stages retain full precision.',markdown(bt),'','## Denver',markdown(pd.DataFrame(denver)),'','## Land-limited city rows', markdown(short),'','## Allocation checks',f'Rows: {len(checks)}; max area error pp*m²: {checks.area_error_pp_m2.max():.12g}; independent A0/A1 comparisons: {checks.independent_max_pp.notna().sum()}; max independent tract increment difference pp: {checks.independent_max_pp.max():.12g}.']
    (p/'result_tables.md').write_text('\n'.join(facts)+'\n')
    print('Wrote dictionaries, bridge/Denver/shortfall tables and result_tables.md')

if __name__=='__main__':main()
