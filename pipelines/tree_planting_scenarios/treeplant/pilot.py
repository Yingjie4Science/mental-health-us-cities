"""Opt-in decided planting rules, pilot and external allocation scoring.

Run from the project root with ``python -m treeplant.run --config ...pilot_5pp.json``.
External allocations: ``python -m treeplant.pilot --config CONFIG --allocation CSV --land-level A1``.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import numpy as np
import pandas as pd
from .data import RunData
from .paths import expand
from .rules import prepare, allocate, validate_allocation, score

KEYS = ['city', 'GEOID']

def joined(data, cfg):
    addon = pd.read_csv(expand(cfg['rules']['addon']), dtype=dict.fromkeys(KEYS, str))
    if addon.duplicated(KEYS).any():
        raise ValueError('duplicate addon city/GEOID')
    base = data.tracts[data.tracts.city.isin(addon.city.unique())].copy()
    # Only explicitly supplied addon fields override legacy columns.
    base = base.drop(columns=[c for c in addon if c in base and c not in KEYS])
    frame = base.merge(addon, on=KEYS, how='inner', validate='one_to_one')
    if len(frame) != len(addon):
        raise ValueError('addon keys do not all occur in input bundle')
    eco_csv = cfg['rules'].get('ecoregion_csv')
    if eco_csv:
        eco = pd.read_csv(expand(eco_csv), dtype={'city_geoid': str})
        if eco.city_geoid.duplicated().any() or not frame.city.isin(eco.city_geoid).all():
            raise ValueError('ecoregion_csv must have one row for every city')
        frame = frame.merge(eco[['city_geoid', 'main_L1']].rename(columns={'city_geoid': 'city'}),
                            on='city', how='left', validate='many_to_one')
    return frame.sort_values(KEYS).reset_index(drop=True)

def city_summary(df, alloc, city, level, rule, ver):
    a = df.total_area_m2.to_numpy(float)
    target = float(alloc.attrs['target_area_m2'])
    achieved = float(np.dot(a, df.delta_tcc) / 100)
    return dict(city=city, land_level=level, arm=rule, gam_version=ver, target_pp=alloc.attrs['target_pp'],
                tracts=len(df), tracts_planted=int((df.delta_tcc > 0).sum()),
                target_area_m2=target, achieved_area_m2=achieved,
                shortfall_area_m2=max(0., target-achieved),
                achieved_pp=achieved/a.sum()*100, shortfall_pp=max(0.,alloc.attrs['target_pp']-achieved/a.sum()*100),
                cost_usd=df.cost_usd.sum(), cost_usd_all=df.cost_usd_all.sum(),
                pd_cases=df.pd_cases.sum(min_count=1), pd_cases_tcc_only=df.pd_cases_tcc_only.sum(min_count=1),
                health_savings_usd=df.health_savings_usd.sum(min_count=1),
                cases_missing=int(df.pd_cases.isna().sum()),
                adult_pop=df.adult_pop.sum(), census_pop=df.census_pop.sum(), baseline_cases=df.baseline_cases.sum(min_count=1))

def run(cfg, allocation_path=None, land_level='A1'):
    if len(cfg['targets_pp']) != 1:
        raise ValueError('each pilot output requires one target in targets_pp')
    magnitude = float(cfg['targets_pp'][0])
    if not np.isfinite(magnitude) or magnitude <= 0:
        raise ValueError('target must be finite and positive')
    required_rows, required_cities = cfg['expected_rows'], cfg['expected_cities']
    options = cfg['rules'].copy()
    options['cost_per_m2'] = cfg['conversions']['V2']['cost_per_m2']
    out = Path(expand(cfg['output_dir']))
    if out.exists() and any(out.iterdir()):
        raise ValueError(f'output folder not empty: {out}')
    out.mkdir(parents=True, exist_ok=True)
    (out/'config_used.json').write_text(json.dumps({k:v for k,v in cfg.items() if not k.startswith('_')}, indent=2)+'\n')
    data = RunData(expand(cfg['data_dir']), 'study77')
    frames = joined(data,cfg)
    if len(frames)!=required_rows or frames.city.nunique()!=required_cities:
        raise ValueError(f'pilot requires exactly {required_rows} rows in {required_cities} cities')
    missing = frames[['adult_pop','census_pop']].isna().any(axis=1)
    coverage=frames.assign(missing=missing).groupby('city').agg(tracts=('GEOID','size'),missing_population=('missing','sum'))
    coverage.to_csv(out/'input_coverage.csv')
    unavailable=coverage.index[coverage.missing_population>0]
    if len(unavailable):
        if not options.get('allow_partial',False):
            raise ValueError(f'population shares unavailable: {int(coverage.missing_population.sum())} rows in {len(unavailable)} cities; full pilot blocked')
        frames=frames[~frames.city.isin(unavailable)].copy()
        if frames.empty:
            raise ValueError('no city has complete population shares for an available-city preview')
        print(f'PARTIAL PREVIEW: {frames.city.nunique()}/{required_cities} cities, {len(frames)}/{required_rows} tract rows; canonical output withheld',flush=True)
    # Population ordering is independent of allocation and GAM. Record it once
    # and finish the other checks before deciding whether to publish results.
    invalid_population = frames.loc[frames.adult_pop > frames.census_pop + 1e-7,
                                    KEYS + ['adult_pop', 'census_pop']]
    if not invalid_population.empty:
        invalid_population.to_csv(out / 'invalid_population.csv', index=False)
        out = out / 'diagnostic_only'
        out.mkdir()
    expected_rows=len(frames)
    external = None
    if allocation_path:
        external = pd.read_csv(allocation_path, dtype=dict.fromkeys(KEYS,str))
        if external.duplicated(KEYS).any() or not pd.MultiIndex.from_frame(external[KEYS]).isin(pd.MultiIndex.from_frame(frames[KEYS])).all():
            raise ValueError('external allocation has duplicate or unknown keys')
    reference = None
    if options.get('independent_code'):
        spec = importlib.util.spec_from_file_location('independent_e2', options['independent_code'])
        reference = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reference)
    checks, cities, bridge = [], [], []
    parts = {}
    for city, g in frames.groupby('city',sort=True):
        f = prepare(g.reset_index(drop=True), options)
        levels = [land_level] if external is not None else cfg['land_levels']
        for level in levels:
            for rule in (['external'] if external is not None else cfg['siting_rules']):
                alloc = (validate_allocation(f,external[external.city==city],level,options)
                         if external is not None else allocate(f,level,rule,magnitude,options))
                if external is not None:
                    alloc.attrs.update(land_level=level, arm=rule, target_pp=magnitude,
                                       target_area_m2=float(f.total_area_m2.sum()*magnitude/100))
                a=f.total_area_m2.to_numpy(float)
                x=alloc.delta_tcc.to_numpy(float)
                h=alloc.headroom_pp.to_numpy(float)
                q=min(magnitude*a.sum(),float(a@h))
                error=abs(float(a@x)-q)
                if external is None:
                    assert error <= max(1e-5, q*1e-10), (city,level,rule,error)
                assert (x>=-1e-9).all() and (x<=h+1e-8).all()
                diff=np.nan
                if reference and level in ('A0','A1') and external is None:
                    check=reference.allocate(rule,a,f.current_tcc.to_numpy(float),f.svi_rpl_themes.to_numpy(float),h,q)
                    diff=float(np.max(np.abs(check-x)))
                    assert diff<1e-7,(city,level,rule,diff)
                checks.append(dict(city=city,land_level=level,arm=rule,area_error_pp_m2=error,independent_max_pp=diff))
                for ver in cfg['gam_versions']:
                    df=score(data,city,f,alloc,ver,options)
                    df['land_level'],df['arm'],df['gam_version']=level,rule,ver
                    if df is None: raise ValueError(f'missing GAM {city} {ver}')
                    assert not df.loc[df.excluded_from_planting,'delta_tcc'].gt(1e-9).any()
                    assert (df.pd_cases.dropna()>=-1e-9).all()
                    valid=df.pd_cases.notna()
                    assert (df.loc[valid,'pd_cases']<=df.loc[valid,'prevalence_2024']*df.loc[valid,'adult_pop']+1e-7).all()
                    assert (df.loc[valid,'pd_cases_tcc_only']<=df.loc[valid,'baseline_cases']+1e-7).all()
                    assert (df.loc[valid,'baseline_cases']<=df.loc[valid,'adult_pop']+1e-7).all()
                    assert (df.loc[valid,'pd_cases']<=df.loc[valid,'census_pop']+1e-7).all()
                    if level=='A0': assert df.add_22_pp.abs().max()<1e-8
                    allowed=set(f.plantable_open_classes.iloc[0].split(','))
                    for k in ('21','31','52','71'):
                        if k not in allowed: assert df[f'add_{k}_pp'].abs().max()<1e-8
                    parts.setdefault((level,rule,ver),[]).append(df)
                    cities.append(city_summary(df,alloc,city,level,rule,ver))
        if external is None:
            # Sequential bridge: each stage retains all changes from preceding stages.
            stages=[('classes',dict(apply_exclusions=False,percentile=None,gain_cap_pp=None,health_population='legacy',prevalence_source='legacy',legacy_gam_cap=True,within_tract_rule='cheapest',exclude_zero_response_cost=False)),
                    ('exclusions',dict(percentile=None,gain_cap_pp=None,health_population='legacy',prevalence_source='legacy',legacy_gam_cap=True,within_tract_rule='cheapest',exclude_zero_response_cost=False)),
                    ('caps',dict(health_population='legacy',prevalence_source='legacy',within_tract_rule='cheapest',exclude_zero_response_cost=False)),
                    ('within_tract_open_first',dict(health_population='legacy',prevalence_source='legacy',exclude_zero_response_cost=False)),
                    ('zero_response_cost',dict(health_population='legacy',prevalence_source='legacy')),
                    ('adults',dict(prevalence_source='legacy')),
                    ('places2024',{})]
            for stage,overrides in stages:
                opt={**options,**overrides}
                pf=prepare(g.reset_index(drop=True),opt)
                al=allocate(pf,'A0','LowFirst',magnitude,opt)
                df=score(data,city,pf,al,'a',opt)
                bridge.append(dict(city=city,stage=stage,pd_cases=df.pd_cases.sum(min_count=1),cases_missing=int(df.pd_cases.isna().sum()),cost_usd=df.cost_usd.sum(),cost_usd_all=df.cost_usd_all.sum(),added_canopy_m2=float(df.total_area_m2@df.delta_tcc/100)))
        print(f'{city}: complete',flush=True)
    for (level,rule,ver), tables in parts.items():
        df=pd.concat(tables,ignore_index=True)
        assert len(df)==expected_rows
        df.to_csv(out/f'{level}_{rule}_{ver}.csv.gz', index=False)
    result=pd.DataFrame(cities)
    assert (result.pd_cases<=result.baseline_cases+1e-6).all()
    assert (result.baseline_cases<=result.adult_pop+1e-6).all()
    if external is None:
        for _,g in result.groupby(['city','land_level']):
            assert g.achieved_area_m2.max()-g.achieved_area_m2.min() <= max(1e-4,g.target_area_m2.iloc[0]*1e-10)
        q=result.groupby(['city','land_level']).achieved_area_m2.first().unstack()
        assert (q.A1>=q.A0-1e-6).all()
    if options.get('gdp'):
        gdp=pd.read_csv(options['gdp'],dtype={'city':str}).set_index('city').gdp_usd
        result['gdp_usd']=result.city.map(gdp)
        assert result.gdp_usd.notna().all() and (result.cost_usd_all<=result.gdp_usd).all()
        assert (result.health_savings_usd<=result.gdp_usd).all()
    result.to_csv(out/'city_summary.csv',index=False)
    pd.DataFrame(checks).to_csv(out/'allocation_checks.csv',index=False)
    pd.DataFrame(bridge).to_csv(out/'bridge.csv',index=False)
    totals=result.groupby(['land_level','arm','gam_version']).agg(cities=('city','size'),tracts=('tracts','sum'),cost_usd=('cost_usd','sum'),cost_usd_all=('cost_usd_all','sum'),pd_cases=('pd_cases','sum'),pd_cases_tcc_only=('pd_cases_tcc_only','sum'),cities_shortfall=('shortfall_pp',lambda x:int((x>1e-8).sum()))).reset_index()
    totals['cost_per_case_usd']=totals.cost_usd/totals.pd_cases
    totals.to_csv(out/'totals.csv',index=False)
    if not invalid_population.empty:
        raise ValueError(f'{len(invalid_population)} tract rows have adult_pop > census_pop; '
                         'strict validation failed, canonical output withheld')
    if options.get('city_output') and external is None and expected_rows==required_rows and not options.get('allow_partial',False):
        result.to_csv(options['city_output'],index=False)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config',required=True)
    p.add_argument('--allocation')
    p.add_argument('--land-level',default='A1')
    p.add_argument('--out')
    p.add_argument('--allow-partial',action='store_true',help='explicit available-city preview; never writes the canonical city output')
    args=p.parse_args()
    cfg=json.loads(Path(args.config).read_text())
    if args.out: cfg['output_dir']=args.out
    if args.allow_partial: cfg.setdefault('rules',{})['allow_partial']=True
    run(cfg,args.allocation,args.land_level)

if __name__=='__main__': main()
