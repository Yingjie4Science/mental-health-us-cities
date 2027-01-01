"""Run planting scenarios: plan -> NDVI change (GAM) -> depression cases prevented and cost.

Usage:  python -m treeplant.run --config configs/default.json [--data-dir PATH] [--out PATH]
"""
import argparse
import json
import os
import time

import numpy as np
import pandas as pd

from .data import RunData
from .health import delta_ndvi, prevented_cases
from .paths import expand
from .planting import Conversion, STRATEGIES, plan

DEV_COLS = ['dev_open_net_pct', 'dev_low_net_pct', 'dev_med_net_pct', 'dev_high_net_pct']


def load_config(path, data_dir=None, out=None):
    with open(path, encoding='utf-8') as f:
        cfg = json.load(f)
    if data_dir:
        cfg['data_dir'] = data_dir
    if out:
        cfg['output_dir'] = out
    cfg['data_dir'] = expand(cfg['data_dir'])
    cfg['output_dir'] = expand(cfg['output_dir'])
    cfg.setdefault('gam_versions', ['a', 'b'])
    cfg.setdefault('tcc_cap', True)
    cfg.setdefault('min_tracts', 5)
    cfg.setdefault('write_tract_files', True)
    strategies = {}
    for s in cfg['strategies']:
        if isinstance(s, str):
            if s not in STRATEGIES:
                raise ValueError(f"unknown strategy {s!r}; built-in: {list(STRATEGIES)}")
            strategies[s] = STRATEGIES[s]
        else:
            strategies[s['name']] = s
    cfg['_strategies'] = strategies
    cfg['_conversions'] = [Conversion(name, c['cost_per_m2'], c.get('priority', 'cost'))
                           for name, c in cfg['conversions'].items()]
    return cfg


def run_city(data, city, tracts, cfg, health):
    """All scenarios for one city. Returns (tract rows, city rows) as lists of DataFrames / dicts."""
    tract_out, city_out = [], []
    cap = float(data.cities.loc[city, 'tcc_cap']) if cfg['tcc_cap'] else None
    means = data.feature_means(city)
    models = {v: data.model(city, v) for v in cfg['gam_versions']}
    models = {v: m for v, m in models.items() if m is not None}
    if not models:
        return tract_out, city_out
    cur_tcc = tracts['current_tcc'].to_numpy(float)
    keys = list(zip([city] * len(tracts), tracts['GEOID']))
    pops = [data.pop.get(k, (np.zeros(0), np.zeros(0))) for k in keys]
    or_ = health['odds_ratio_per_0.1_ndvi']
    cost_case = health['cost_per_case_usd']

    for conv in cfg['_conversions']:
        for target in cfg['targets_pp']:
            for sname, strat in cfg['_strategies'].items():
                p = plan(tracts, conv, float(target), strat)
                # values are rounded to 4 decimals as in the original pipeline's intermediate files
                cur_r = np.round(cur_tcc, 4)
                dtcc_r = np.round(p['delta_tcc'], 4)
                new_r = np.round(cur_tcc + p['delta_tcc'], 4)
                planted = dtcc_r > 0
                tcc_used = new_r.copy()
                if cap is not None:
                    tcc_used = np.minimum(new_r, np.maximum(cap, cur_r))
                base = {'tcc_pct': cur_r, 'elevation': tracts['elevation'].to_numpy(float)}
                new = {'tcc_pct': tcc_used, 'elevation': base['elevation']}
                for c in DEV_COLS:
                    base[c] = tracts[c].to_numpy(float)
                    new[c] = np.round(p['new_dev'][c], 4)
                for ver, (model, feats) in models.items():
                    dnd = np.zeros(len(tracts))
                    if planted.any():
                        idx = np.where(planted)[0]
                        _, _, d, _ = delta_ndvi(model, feats, means,
                                                {f: base[f][idx] for f in feats}, {f: new[f][idx] for f in feats})
                        dnd[idx] = d
                    pdc = np.array([prevented_cases(pp[0], pp[1], or_, d) if d > 0 else 0.0
                                    for pp, d in zip(pops, dnd)])
                    df = pd.DataFrame({
                        'run': data.run, 'city': city, 'GEOID': tracts['GEOID'].to_numpy(),
                        'strategy': sname, 'conversion': conv.name, 'target_pp': target, 'gam_version': ver,
                        'current_tcc': cur_r, 'theoretical_max_tcc': np.round(p['theoretical_max_tcc'], 4),
                        'delta_tcc': dtcc_r, 'new_tcc': new_r, 'tcc_used_in_gam': tcc_used,
                        'land_constrained': p['land_constrained'], 'cost_usd': np.round(p['cost'], 2),
                        'delta_ndvi': dnd, 'pd_cases': np.round(pdc, 4),
                        'health_savings_usd': np.round(pdc * cost_case, 2),
                        'population': tracts['tract_pop_worldpop'].to_numpy(float),
                        'svi_rpl_themes': tracts['svi_rpl_themes'].to_numpy(float)})
                    for j, c in enumerate(conv.priority):
                        df[f'area_nlcd{c}_m2'] = np.round(p['conv_area'][:, j], 1)
                    tract_out.append(df)
                    city_out.append({
                        'run': data.run, 'city': city, 'strategy': sname, 'conversion': conv.name,
                        'target_pp': target, 'gam_version': ver, 'tracts': len(df),
                        'tracts_planted': int(planted.sum()),
                        'city_tcc_baseline': p['city_tcc_baseline'], 'city_tcc_target': p['city_tcc_target'],
                        'city_tcc_achieved': p['city_tcc_achieved'],
                        'target_reached': p['city_tcc_achieved'] >= p['city_tcc_target'] - 0.01,
                        'cost_usd': df['cost_usd'].sum(), 'pd_cases': df['pd_cases'].sum(),
                        'health_savings_usd': df['health_savings_usd'].sum()})
    return tract_out, city_out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--config', required=True)
    ap.add_argument('--data-dir', help='overrides data_dir in the config')
    ap.add_argument('--out', help='overrides output_dir in the config')
    ap.add_argument('--cities', nargs='*', help='only these city / unit ids (for quick tests)')
    a = ap.parse_args()
    cfg = load_config(a.config, a.data_dir, a.out)
    if cfg.get('rules'):
        from .pilot import run
        run(cfg)
        return
    out = cfg['output_dir']
    if os.path.exists(out) and os.listdir(out):
        raise SystemExit(f"output folder exists and is not empty, choose another: {out}")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'config_used.json'), 'w', encoding='utf-8') as f:
        json.dump({k: v for k, v in cfg.items() if not k.startswith('_')}, f, indent=2)

    t0 = time.time()
    city_rows = []
    for run in cfg['runs']:
        data = RunData(cfg['data_dir'], run)
        tract_parts = []
        ids = [c for c in data.city_ids() if not a.cities or c in a.cities]
        for k, city in enumerate(ids, 1):
            tracts = data.tracts[data.tracts['city'] == city].reset_index(drop=True)
            if len(tracts) < cfg['min_tracts']:
                print(f"  {run} {city}: {len(tracts)} tracts < min_tracts, skipped")
                continue
            t, c = run_city(data, city, tracts, cfg, data.health)
            tract_parts += t
            city_rows += c
            print(f"  [{run} {k}/{len(ids)}] {city}: {len(tracts)} tracts  ({time.time() - t0:.0f} s)", flush=True)
        if cfg['write_tract_files'] and tract_parts:
            res = pd.concat(tract_parts, ignore_index=True)
            d = os.path.join(out, 'tracts', run)
            os.makedirs(d, exist_ok=True)
            for key, g in res.groupby(['strategy', 'conversion', 'target_pp', 'gam_version']):
                g.to_csv(os.path.join(d, f'{key[0]}_{key[1]}_{key[2]:g}pp_{key[3]}.csv.gz'), index=False)

    cities = pd.DataFrame(city_rows)
    cities.to_csv(os.path.join(out, 'city_summary.csv'), index=False)
    keys = ['run', 'conversion', 'target_pp', 'gam_version', 'strategy']
    summary = (cities.groupby(keys, sort=False)
               .agg(cities=('city', 'size'), cities_target_reached=('target_reached', 'sum'),
                    tracts=('tracts', 'sum'), tracts_planted=('tracts_planted', 'sum'),
                    cost_usd=('cost_usd', 'sum'), pd_cases=('pd_cases', 'sum'),
                    health_savings_usd=('health_savings_usd', 'sum'))
               .reset_index())
    summary['cost_per_case_usd'] = summary['cost_usd'] / summary['pd_cases']
    summary.to_csv(os.path.join(out, 'summary.csv'), index=False)
    pd.set_option('display.width', 200)
    show = summary.copy()
    show['cost_usd_B'] = show.pop('cost_usd') / 1e9
    print(show[keys + ['pd_cases', 'cost_usd_B', 'cities_target_reached', 'cities']].round(1).to_string(index=False))
    print(f"\ndone in {time.time() - t0:.0f} s -> {out}")


if __name__ == '__main__':
    main()
