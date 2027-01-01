"""
Compare treeplant output (configs/default.json) with the reference results of the full pipeline
(City500/Strategy_20261218/<strategy>_<run>, step-8 PopFix files). Internal check, read-only.

Usage: python check_reproduction.py <treeplant output folder> [reference root]
"""
import glob
import os
import sys

import pandas as pd

OUT = sys.argv[1]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from treeplant.paths import expand  # noqa: E402

REF = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
    expand('${INVEST_SHARED_DRIVE}'), 'invest-health', 'City500', 'Strategy_20261218')
COLS = [('delta_tcc', 'actual_delta_tcc'), ('cost_usd', 'total_cost_usd'),
        ('delta_ndvi', 'delta_ndvi'), ('pd_cases', 'pd_cases')]
rows = []
for f in sorted(glob.glob(os.path.join(OUT, 'tracts', '*', '*.csv.gz'))):
    run = os.path.basename(os.path.dirname(f))
    name = os.path.basename(f)[:-7]                       # <strategy>_<conv>_<t>pp_<ver>
    ver = name.rsplit('_', 1)[1]
    head, t = name.rsplit('_', 2)[0], name.rsplit('_', 2)[1]
    strategy, conv = head.rsplit('_', 1)
    tag = f"abs{int(t[:-2]):02d}pp"
    rf = glob.glob(os.path.join(REF, f'{strategy}_{run}', 'Cost_NDVI_TCCAdjusted_LowFirst_PDfix_TCCcap_PopFix',
                                conv, tag, 'PD_Results', f'results_with_pd_{conv.lower()}_{tag}_{ver}_*_PopFix.csv'))
    if len(rf) != 1:
        print(f"no reference for {run} {name}")
        continue
    a = pd.read_csv(f, dtype={'city': str, 'GEOID': str}).set_index(['city', 'GEOID'])
    b = pd.read_csv(rf[0], dtype={'city': str, 'GEOID': str})
    b['city'] = b['city'].str.zfill(7)
    b = b.set_index(['city', 'GEOID'])
    r = {'run': run, 'strategy': strategy, 'conversion': conv, 'target': tag, 'version': ver,
         'tracts_tool': len(a), 'tracts_ref': len(b), 'same_tracts': set(a.index) == set(b.index)}
    j = a.join(b, how='inner', rsuffix='_ref')
    for mine, ref in COLS:
        rc = ref if ref not in a.columns else f'{ref}_ref'
        r[f'maxdiff_{mine}'] = float((j[mine].astype(float) - j[rc].astype(float)).abs().max())
    r['pd_tool'], r['pd_ref'] = a['pd_cases'].sum(), b['pd_cases'].sum()
    r['cost_tool'], r['cost_ref'] = a['cost_usd'].sum(), b['total_cost_usd'].sum()
    rows.append(r)
res = pd.DataFrame(rows)
res.to_csv(os.path.join(OUT, 'reproduction_check.csv'), index=False)
pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 30)
print(res.round(6).to_string(index=False))
print("\nmax over all files:")
print(res.filter(like='maxdiff').max().to_string())
print("all tract sets identical:", bool(res['same_tracts'].all()), "| files compared:", len(res))
