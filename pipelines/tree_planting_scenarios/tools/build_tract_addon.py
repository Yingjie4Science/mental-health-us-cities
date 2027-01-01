"""Build the tract add-on with 2020 block shares. Shared inputs are opened read-only, including cloud files."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

def shared_root(root):
    value = os.environ.get('INVEST_SHARED_DRIVE')
    if not value:
        for line in (root / '.Renviron').read_text().splitlines():
            if line.startswith('INVEST_SHARED_DRIVE='):
                value = line.split('=', 1)[1].strip().strip('\"').strip("'")
    if not value:
        raise ValueError('INVEST_SHARED_DRIVE is unavailable')
    p = Path(value)
    return p if (p / 'City500').exists() else p / 'invest-health'


def acs(root, table):
    field = f'{table.upper()}_E001'
    d = pd.read_csv(root / f'data/external/census_acs_2018_2022_adult_weights/acsdt5y2022-{table}.dat',
                    sep='|', usecols=['GEO_ID', field], dtype={'GEO_ID': str})
    d = d.loc[d.GEO_ID.str.startswith('1400000US')].copy()
    d['GEOID'] = d.GEO_ID.str[-11:]
    return d.set_index('GEOID')[field].where(lambda x: x >= 0)


def excluded(ids, pop):
    special = ids.str[5:9].astype(int).between(9800, 9899)
    reason = np.where(pop < 50, 'population_below_50',
                      np.where(special & (pop < 500), 'special_use_population_below_500', ''))
    reason = pd.Series(reason, index=ids.index).mask(pop.isna(), 'population_unavailable')
    return ((pop < 50) | (special & (pop < 500))).astype('boolean').mask(pop.isna(), pd.NA), reason


def cap_adults(scaled_adults, residents):
    return np.minimum(scaled_adults, residents), scaled_adults.gt(residents)


def build(root):
    start = datetime.now().astimezone().isoformat(timespec='seconds')
    shared = shared_root(root)
    bundle = shared / 'City500/TreePlanting_ScenarioTool_Data_20261227/study77/tracts.csv'
    tr = pd.read_csv(bundle, dtype={'city': str, 'GEOID': str})
    keys = pd.read_csv(root / 'docs/tasks/study_tracts.csv', dtype=str).rename(
        columns={'city_geoid': 'city', 'tract_geoid': 'GEOID'})
    d = keys.merge(tr[['city', 'GEOID', 'tract_pop_worldpop']], on=['city', 'GEOID'], validate='1:1')
    d['census_pop_whole'] = d.GEOID.map(acs(root, 'b01003'))
    d['under18_pop_whole'] = d.GEOID.map(acs(root, 'b09001'))
    d['adult_pop_whole'] = d.census_pop_whole - d.under18_pop_whole
    assert d.adult_pop_whole.between(0, d.census_pop_whole).all()
    p = pd.read_csv(root / 'data/external/cdc_places_2024_tract_depression_distress/proxies.csv', dtype={'tractfips': str})
    assert not p.tractfips.duplicated().any()
    d['prevalence_2024'] = d.GEOID.map(p.set_index('tractfips').depression_crudeprev) / 100
    d['prevalence_missing_reason'] = np.where(d.prevalence_2024.isna(), 'no_PLACES_2024_crude_depression_value', '')
    svi = pd.read_csv(root / 'data/derived/svi_2022_tract.csv', dtype={'FIPS': str}).set_index('FIPS').RPL_THEMES
    d['svi_rpl_themes'] = d.GEOID.map(svi.where(svi.between(0, 1)))
    eco = pd.read_csv(root / 'data/derived/study_cities_ecoregion.csv', dtype={'city_geoid': str}).set_index('city_geoid').main_L1
    assert d.city.isin(eco.index).all()
    d['arid_city'] = d.city.map(eco).eq('NORTH AMERICAN DESERTS')
    base = root / 'docs/tasks/coordination/TPpop'
    ids = ['city','GEOID']
    old = pd.read_csv(base / 'before/treeplant_tract_addon.csv', dtype=dict.fromkeys(ids,str))
    old = old.rename(columns={'pop_share_in_city':'old_pop_share_in_city',
                              'pop_share_method':'old_pop_share_method'})
    comparison = ['area_share_in_city','area_share_source_raw','old_pop_share_in_city',
                  'old_pop_share_method','worldpop_whole','wholly_inside_city']
    d = d.merge(old[ids+comparison],on=ids,how='left',validate='1:1')
    shares = pd.read_csv(root/'data/derived/tract_city_pop_share_2020.csv',
                         dtype={'city_geoid':str,'tract_geoid':str}).rename(
                             columns={'city_geoid':'city','tract_geoid':'GEOID'})
    d = d.merge(shares[ids+['share_total','share_adult','pop_share_method']],on=ids,how='left',validate='1:1')
    if len(d) != len(keys) or d[['share_total','share_adult']].isna().any().any():
        raise ValueError('incomplete share coverage')
    d['pop_share_in_city'] = d.share_total
    d['pop_share_notes'] = d.pop_share_method.map({'census_blocks': '2020 block counts; see tract_city_pop_share_2020.csv for denominators', 'area_fallback_total': 'zero Census total; positive ACS total', 'area_fallback_adult': 'zero Census adults; positive ACS adults', 'area_fallback_both': 'zero Census counts; positive ACS controls'})
    d['census_pop'] = d.census_pop_whole * d.share_total
    scaled_adults = d.adult_pop_whole * d.share_adult
    d['adult_pop'], d['adult_pop_capped'] = cap_adults(scaled_adults, d.census_pop)
    d['excluded_from_planting'], d['exclusion_reason'] = excluded(d.GEOID, d.census_pop)
    d['excluded_whole_tract'], d['exclusion_reason_whole_tract'] = excluded(d.GEOID, d.census_pop_whole)
    d['exclusion_basis_differs'] = d.excluded_from_planting.ne(d.excluded_whole_tract).mask(d.census_pop.isna(), pd.NA)
    d['exclusion_population_basis'] = 'in_city'
    d['city_geoid'] = d.city
    d['tract_geoid'] = d.GEOID
    out = root / 'data/derived/treeplant_tract_addon.csv'
    d.to_csv(out, index=False, na_rep='NA')
    d.loc[d.exclusion_basis_differs.fillna(False)].to_csv(base / 'addon_exclusion_basis_differences.csv', index=False)
    shared_tracts = d.loc[d.GEOID.duplicated(keep=False)].groupby('GEOID').agg(n_cities=('city', 'size'), sum_population_share=('pop_share_in_city', lambda x: x.sum(min_count=len(x))), sum_area_share=('area_share_in_city', lambda x: x.sum(min_count=len(x))))
    shared_tracts['complete'] = shared_tracts.sum_population_share.notna() & shared_tracts.sum_area_share.notna()
    shared_tracts.to_csv(base / 'addon_shared_tract_shares.csv')
    summary = {'started': start, 'finished': datetime.now().astimezone().isoformat(timespec='seconds'), 'n_rows': len(d), 'n_cities': d.city.nunique(), 'methods': d.pop_share_method.value_counts().to_dict(), 'adults_area_fallback': float(d.loc[d.pop_share_method.isin(['area_fallback_adult','area_fallback_both']), 'adult_pop'].sum()), 'missing_prevalence': int(d.prevalence_2024.isna().sum()), 'missing_prevalence_acs_ge50': int((d.prevalence_2024.isna() & d.census_pop_whole.ge(50)).sum()), 'missing_pop_share': int(d.pop_share_in_city.isna().sum()), 'exclusion_basis_comparable': int(d.exclusion_basis_differs.notna().sum()), 'exclusion_basis_differences': int(d.exclusion_basis_differs.fillna(False).sum()), 'arid_cities': int(d.loc[d.arid_city, 'city'].nunique()), 'sum_adults': float(d.adult_pop.sum()), 'excluded_in_city': int(d.excluded_from_planting.sum()), 'shared_tracts': len(shared_tracts)}
    summary.update(adult_pop_rule='min(adult_pop_whole * share_adult, census_pop)',
                   adult_pop_capped_rows=int(d.adult_pop_capped.sum()),
                   adult_pop_reduction=float((scaled_adults - d.adult_pop).sum()))
    (base / 'addon_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    return d, summary


def dictionary(root, d, summary):
    definitions = {
        'city': ('string', '7-digit Census place ID', 'study_tracts.csv'),
        'GEOID': ('string', '11-digit 2020 Census tract ID', 'study_tracts.csv'),
        'tract_pop_worldpop': ('persons', 'In-city WorldPop sum supplied by modeller', 'study77/tracts.csv'),
        'census_pop_whole': ('persons', 'ACS total population B01003_E001, whole tract', 'ACS'),
        'under18_pop_whole': ('persons', 'ACS under-18 population B09001_E001, whole tract', 'ACS'),
        'adult_pop_whole': ('persons', 'B01003_E001 minus B09001_E001', 'ACS; computed'),
        'prevalence_2024': ('fraction', 'PLACES2024 crude depression percentage / 100; NA preserved', 'PLACES'),
        'prevalence_missing_reason': ('text', 'Reason value is unavailable; empty if observed', 'computed'),
        'svi_rpl_themes': ('fraction', 'National 2022 SVI percentile; invalid ranks become NA', 'SVI'),
        'arid_city': ('boolean', 'main_L1 equals NORTH AMERICAN DESERTS', 'study_cities_ecoregion.csv'),
        'area_share_source_raw': ('fraction', 'Unclipped geometric overlay ratio stored in original DBF', 'geometry'),
        'area_share_in_city': ('fraction', 'Existing geometric intersection area / original full tract area, stored overlap_ra; clipped to [0,1]', 'geometry'),
        'pop_share_in_city': ('fraction', 'Alias of share_total', 'computed'),
        'worldpop_whole': ('persons', 'Whole-tract native WorldPop sum when verified for partial tract; NA otherwise', 'resident ppp raster'),
        'wholly_inside_city': ('boolean', 'Stored geometric overlay ratio equals exactly1 (not an arbitrary cutoff); NA if geometry unavailable', 'geometry'),
        'pop_share_method': ('text', 'census_blocks or area_fallback_total/adult/both', 'computed'),
        'share_total': ('fraction','All-age city share','tract_city_pop_share_2020.csv'),
        'share_adult': ('fraction','Age 18+ city share','tract_city_pop_share_2020.csv'),
        'old_pop_share_method': ('text','Original method used in the preceding pilot','TPpop/before'),
        'old_pop_share_in_city': ('fraction','Original share applied to both ages','TPpop/before'),
        'pop_share_notes': ('text', 'Per-row provenance, clipping and fallback reasons', 'computed'),
        'census_pop': ('persons', 'ACS whole-tract total times pop_share_in_city', 'computed'),
        'adult_pop': ('persons', 'Minimum of ACS whole-tract adults times share_adult and in-city census_pop', 'computed'),
        'adult_pop_capped': ('boolean', 'True when scaled adults exceeded in-city census_pop before capping', 'computed'),
        'excluded_from_planting': ('boolean', 'In-city total<50 or 98xx and total<500; reason marks unavailable population', 'computed'),
        'exclusion_reason': ('text', 'In-city exclusion reason', 'computed'),
        'excluded_whole_tract': ('boolean', 'Same exclusion thresholds applied to whole-tract ACS total', 'computed'),
        'exclusion_reason_whole_tract': ('text', 'Whole-tract exclusion reason', 'computed'),
        'exclusion_basis_differs': ('boolean', 'Whether exclusion changes between in-city and whole-tract bases; NA if in-city unavailable', 'computed'),
        'exclusion_population_basis': ('text', 'in_city', 'task brief'),
        'city_geoid': ('string', 'Alias of city', 'study keys'),
        'tract_geoid': ('string', 'Alias of GEOID', 'study keys'),
    }
    lines = ['# Treeplant tract add-on', '', f"Built {summary['finished']}; {len(d):,} rows. Shared study bundle opened read-only. The stored area fraction and old method come from the frozen prior add-on. See tract_city_pop_share_2020.md for block/ACS definitions.", '', '| Column | Type/unit | Definition | Source |', '|---|---|---|---|']
    for c in d:
        unit, desc, source = definitions[c]
        lines.append(f'| {c} | {unit} | {desc} | {source} |')
    lines += ['', '## Sources and access', '', f"Local/shared inputs read {summary['started']}–{summary['finished']}. Access dates for original downloads follow their existing manifests; no web retrieval was performed.", '', '- ACS: US Census Bureau,2018–2022 ACS detailed tables B01003_E001 and B09001_E001. https://www2.census.gov/programs-surveys/acs/summary_file/2022/table-based-SF/data/5YRData/ (local MANIFEST:2026-12-12).', '- PLACES: CDC PLACES GIS-friendly tract2024, BRFSS2022, depression_crudeprev. https://data.cdc.gov/resource/k9zj-b28y.csv (local MANIFEST:2026-12-12).', '- SVI: data/derived/svi_2022_tract.csv, national CDC2022 RPL_THEMES, https://svi.cdc.gov/ . Existing dictionary and data/external/svi_2022/SOURCE.md retain source provenance.', '- Geometry:2020 Census cartographic boundaries, existing modeller overlay; https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.2020.html .', '- WorldPop raster metadata/vintage is inherited from the supplied city input files; independent source/version verification unavailable in this offline task.', '', '## Reproduce', '', 'From main checkout: `conda run -n invest python -I .claude/worktrees/treeplant-rules/pipelines/tree_planting_scenarios/tools/build_tract_addon.py --project-root .`', '', 'Summary: `' + json.dumps(summary, sort_keys=True) + '`', '']
    (root / 'data/derived/treeplant_tract_addon.md').write_text('\n'.join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-root', default='.')
    args = parser.parse_args()
    root = Path(args.project_root).resolve()
    d, summary = build(root)
    dictionary(root, d, summary)
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == '__main__':
    main()
