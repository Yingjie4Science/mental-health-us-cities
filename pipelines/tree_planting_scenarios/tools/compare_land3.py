"""Checks and comparison for the 2027-01-02 land-rule rerun (decisions M10c, AB1, L2a).

Reads the new output folders and the formal 2026-12-30 run (pilot5_final), and writes:
- invariants.csv: tract- and city-level sanity checks per folder, scenario and GAM version
- national_diff.csv: national cases, cost, target area and shortfall cities, new vs pilot5_final
- shortfall_changes.csv: cities whose shortfall status changes, per scenario
- rule_decomposition.csv: cities short of the target and the national target area when each
  rule is switched on alone (allocation only; no GAM needed)

Usage (from the repository root; MAIN is the checkout holding data/ and docs/):
  python pipelines/tree_planting_scenarios/tools/compare_land3.py --main MAIN \
      --new DIR/main DIR/sens_whole_tract DIR/sens_med5271 --out DIR
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL))
from treeplant.data import RunData  # noqa: E402
from treeplant.paths import expand  # noqa: E402
from treeplant.pilot import joined  # noqa: E402
from treeplant.rules import prepare, allocate  # noqa: E402

KEYS = ['land_level', 'arm', 'gam_version']
TOL = 1e-6


def city_table(folder):
    return pd.read_csv(Path(folder) / 'city_summary.csv', dtype={'city': str}, float_precision='round_trip')


def invariants(folder):
    rows = []
    city = city_table(folder)
    for path in sorted(Path(folder).glob('*_*_*.csv.gz')):
        level, arm, ver = path.name[:-7].rsplit('_', 2)
        t = pd.read_csv(path, dtype={'city': str, 'GEOID': str},
                        usecols=['city', 'GEOID', 'pd_cases', 'baseline_cases', 'adult_pop', 'census_pop',
                                 'delta_tcc', 'headroom_pp', 'excluded_from_planting', 'add_52_pp', 'add_71_pp',
                                 'plantable_open_classes', 'total_area_m2'])
        v = t.pd_cases.notna()
        no5271 = ~t.plantable_open_classes.astype(str).str.contains('52')
        rows.append(dict(folder=Path(folder).name, land_level=level, arm=arm, gam_version=ver, tracts=len(t),
                         tract_cases_le_baseline=bool((t.pd_cases[v] <= t.baseline_cases[v] + TOL).all()),
                         tract_cases_le_adults=bool((t.pd_cases[v] <= t.adult_pop[v] + TOL).all()),
                         tract_adults_le_pop=bool((t.adult_pop <= t.census_pop + TOL).all()),
                         tract_cases_nonneg=bool((t.pd_cases[v] >= -TOL).all()),
                         increment_le_headroom=bool((t.delta_tcc <= t.headroom_pp + 1e-8).all()),
                         excluded_unplanted=bool((t.delta_tcc[t.excluded_from_planting.astype(bool)] <= 1e-9).all()),
                         no_5271_where_not_plantable=bool((t.loc[no5271, ['add_52_pp', 'add_71_pp']].abs() <= 1e-8).all().all())))
    c = city
    rows.append(dict(folder=Path(folder).name, land_level='all', arm='all', gam_version='all', tracts=int(c.tracts.sum()),
                     city_cases_le_baseline=bool((c.pd_cases <= c.baseline_cases + TOL).all()),
                     city_cases_le_adults=bool((c.pd_cases <= c.adult_pop + TOL).all()),
                     city_cost_le_gdp=bool((c.cost_usd_all <= c.gdp_usd).all()),
                     city_savings_le_gdp=bool((c.health_savings_usd <= c.gdp_usd).all()),
                     same_area_across_arms=bool(c.groupby(['city', 'land_level']).achieved_area_m2
                                               .agg(lambda x: x.max() - x.min()).le(1e-4).all())))
    return rows


def national(folder, label):
    c = city_table(folder)
    g = c.groupby(KEYS).agg(cases=('pd_cases', 'sum'), cost_usd=('cost_usd', 'sum'),
                            target_area_km2=('target_area_m2', lambda x: x.sum() / 1e6),
                            achieved_area_km2=('achieved_area_m2', lambda x: x.sum() / 1e6),
                            cities_short=('shortfall_pp', lambda x: int((x > 1e-8).sum())))
    return g.add_prefix(f'{label}_')


def decomposition(main_root, cfg_path):
    """Allocation-only switch of each rule, LowFirst (shortfall does not depend on the arm)."""
    cfg = json.loads(Path(cfg_path).read_text())
    for k in ['addon', 'ecoregion_csv']:
        cfg['rules'][k] = str(Path(main_root) / cfg['rules'][k])
    data = RunData(expand(cfg['data_dir']), 'study77')
    frames = joined(data, cfg)
    med = {'NORTH AMERICAN DESERTS': [21, 31], 'MEDITERRANEAN CALIFORNIA': [21, 31]}
    desert = {'NORTH AMERICAN DESERTS': [21, 31]}
    base = dict(cfg['rules'], ecoregion_open_classes=desert, area_basis='whole_tract', percentile_basis='all')
    variants = {
        'pilot5_final rules': {},
        'M10c only': dict(ecoregion_open_classes=med),
        'AB1 only': dict(area_basis='in_city'),
        'L2a only': dict(percentile_basis='non_excluded'),
        'all three (main)': dict(ecoregion_open_classes=med, area_basis='in_city', percentile_basis='non_excluded'),
    }
    rows, short = [], []
    for name, over in variants.items():
        opts = dict(base, **over)
        for level in ('A0', 'A1'):
            target = 0.
            for city, g in frames.groupby('city'):
                f = prepare(g.reset_index(drop=True), opts)
                al = allocate(f, level, 'LowFirst', 5., opts)
                target += al.attrs['target_area_m2']
                if al.attrs['shortfall_pp'] > 1e-8:
                    short.append(dict(variant=name, land_level=level, city=city,
                                      achieved_pp=al.attrs['achieved_pp']))
            n = sum(1 for s in short if s['variant'] == name and s['land_level'] == level)
            rows.append(dict(variant=name, land_level=level, cities_short=n, target_area_km2=target / 1e6))
    return pd.DataFrame(rows), pd.DataFrame(short)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--main', required=True, help='checkout that holds data/ and docs/ (read only)')
    p.add_argument('--formal', help='formal run folder; default MAIN/docs/tasks/coordination/TPpop/pilot5_final')
    p.add_argument('--new', nargs='+', required=True)
    p.add_argument('--config', default=str(TOOL / 'configs/pilot_5pp_land3_main.json'))
    p.add_argument('--out', required=True)
    a = p.parse_args()
    out = Path(a.out)
    formal = Path(a.formal or Path(a.main) / 'docs/tasks/coordination/TPpop/pilot5_final')
    inv = []
    for folder in a.new:
        inv += invariants(folder)
    inv = pd.DataFrame(inv)
    inv.to_csv(out / 'invariants.csv', index=False)
    flags = inv.drop(columns=['folder', 'land_level', 'arm', 'gam_version', 'tracts'])
    print('invariants: all true =', bool(flags.fillna(True).astype(bool).all().all()), f'({len(inv)} rows)')
    table = national(formal, 'pilot5_final')
    for folder in a.new:
        table = table.join(national(folder, Path(folder).name), how='right')
    label = Path(a.new[0]).name
    table[f'{label}_cases_change_pct'] = 100 * (table[f'{label}_cases'] / table['pilot5_final_cases'] - 1)
    table[f'{label}_target_change_pct'] = 100 * (table[f'{label}_target_area_km2'] / table['pilot5_final_target_area_km2'] - 1)
    table.reset_index().to_csv(out / 'national_diff.csv', index=False)
    fc = city_table(formal)
    changes = []
    for folder in a.new:
        nc = city_table(folder)
        m = nc.merge(fc, on=['city'] + KEYS, suffixes=('', '_formal'))
        m = m[(m.arm == 'LowFirst') & (m.gam_version == 'a')]
        flip = m[(m.shortfall_pp > 1e-8) != (m.shortfall_pp_formal > 1e-8)]
        for _, r in flip.iterrows():
            changes.append(dict(folder=Path(folder).name, land_level=r.land_level, city=r.city,
                                achieved_pp_formal=r.achieved_pp_formal, achieved_pp_new=r.achieved_pp,
                                change='now short' if r.shortfall_pp > 1e-8 else 'now meets +5 pp'))
    pd.DataFrame(changes).to_csv(out / 'shortfall_changes.csv', index=False)
    dec, short = decomposition(a.main, a.config)
    dec.to_csv(out / 'rule_decomposition.csv', index=False)
    short.to_csv(out / 'rule_decomposition_short_cities.csv', index=False)
    print(dec.to_string(index=False))


if __name__ == '__main__':
    main()
