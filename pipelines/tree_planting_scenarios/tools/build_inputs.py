"""
Build the tract-level input bundle used by `treeplant` from the full (raster) pipeline.

This script is only needed to (re)create the data folder. It runs on the original project data
(rasters, tract shapefiles, fitted GAM models) and needs the internal pipeline modules
(GamRunLowFirst.py, recompute_pd_popfix.py). Users of the scenario tool do not need it.

For each city / merged unit it writes:
  tracts.csv          one row per tract: current TCC, area, GAM features, SVI and, for EVERY NLCD class,
                      the net plantable area  net_m2_<code> = sum over class pixels of (1 - TCC/100) * 900 m2
                      (same definition as GamRunLowFirst.extract_tract_raster; which classes are actually
                      convertible is decided later by the scenario config)
  pop_prevalence.csv  population (WorldPop) aggregated by prevalence value inside each tract, on the native
                      population grid (= recompute_pd_popfix.city_pixels_aligned). PD is linear in population
                      for a fixed prevalence, so this reproduces the pixel-level PD exactly.
  cities.csv          per city: GAM tier / R2, TCC cap (max observed tract TCC), feature means (NaN fill)
  models/{a,b}/       fitted pygam models (joblib) + json metadata, copied unchanged
  health.json         odds ratio per 0.1 NDVI and cost per case

Usage:
  python build_inputs.py --run study77|units92 --out <data folder> --pipeline-dir <folder with the
         full-pipeline code (DC_Version/, PD_Fix_TCCcap/)> --effect-excel <xlsx> --cost-excel <xlsx>
  The shared-drive root comes from INVEST_SHARED_DRIVE (environment or .Renviron).
"""
import argparse
import json
import os
import shutil
import sys
from datetime import datetime

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from treeplant.paths import expand  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('--run', required=True, choices=['study77', 'units92'])
ap.add_argument('--out', required=True)
ap.add_argument('--pipeline-dir', required=True, help='folder with DC_Version/ and PD_Fix_TCCcap/')
ap.add_argument('--effect-excel', required=True, help='health_effect_size_table.xlsx')
ap.add_argument('--cost-excel', required=True, help='health_cost_table.xlsx')
A = ap.parse_args()
sys.argv = [sys.argv[0]]

sys.path.insert(0, os.path.join(A.pipeline_dir, 'DC_Version'))
sys.path.insert(1, os.path.join(A.pipeline_dir, 'PD_Fix_TCCcap'))
C5 = os.path.join(expand('${INVEST_SHARED_DRIVE}'), 'invest-health', 'City500')
SRC = {'study77': os.path.join(C5, 'NDVIfix_20261215_Study77'), 'units92': os.path.join(C5, 'NDVIfix_20261215_Units92')}
FIT = os.path.join(C5, 'NDVIfix_Final_20261217')
SVI_CSV = os.path.join(C5, 'SVI_NDVIfix_20261218', '01_tract_features_with_svi.csv')
EFFECT_EXCEL = A.effect_excel
COST_EXCEL = A.cost_excel
ALL_CODES = [11, 12, 21, 22, 23, 24, 31, 41, 42, 43, 52, 71, 81, 82, 90, 95]
FEAT_COLS = ['tcc_pct', 'dev_open_net_pct', 'dev_low_net_pct', 'dev_med_net_pct', 'dev_high_net_pct', 'elevation']

import geopandas as gpd          # noqa: E402
import GamRunLowFirst as glf     # noqa: E402
import recompute_pd_popfix as pf  # noqa: E402

# every class is "convertible" here, so nlcd_net holds the net area of every class
glf.CONVERSION_PRIORITY = list(ALL_CODES)
glf.NON_CONVERTIBLE = set()
glf.COST_PER_M2 = {c: 0.0 for c in ALL_CODES}

city_dir = os.path.join(SRC[A.run], 'Inputs')
nlcd_dir = os.path.join(SRC[A.run], 'Inputs_flat')
simple_dir = os.path.join(FIT, A.run, 'Simple_Features_TCCAdjusted')
gam_dir = os.path.join(FIT, A.run, 'GAM_Results_TCCAdjusted_Monotonic')
pf.CITY_DIR = city_dir

out = os.path.join(A.out, A.run)
if os.path.exists(out):
    sys.exit(f"exists, not overwriting: {out}")
os.makedirs(out)
tmp = os.path.join(out, '_tmp')
os.makedirs(tmp)

svi = pd.read_csv(SVI_CSV, dtype={'GEOID': str}, usecols=['GEOID', 'RPL_THEMES'], encoding='utf-8-sig')
svi = svi.drop_duplicates('GEOID').set_index('GEOID')['RPL_THEMES']

city_ids = sorted(f[:-4] for f in os.listdir(os.path.join(gam_dir, 'models_version_b')) if f.endswith('.pkl'))
tract_rows, pop_rows, city_rows = [], [], []
t0 = datetime.now()
for ci, city in enumerate(city_ids, 1):
    meta = {v: json.load(open(os.path.join(gam_dir, f'models_version_{v}', f'{city}.json'))) for v in 'ab'
            if os.path.exists(os.path.join(gam_dir, f'models_version_{v}', f'{city}.json'))}
    tracts = gpd.read_file(os.path.join(city_dir, city, f'city_{city}_tract.shp'))
    if tracts.crs.to_epsg() != 5070:
        tracts = tracts.to_crs(glf.TARGET_CRS)
    tracts = tracts[tracts.area > 100].reset_index(drop=True)
    gcol = 'GEOID' if 'GEOID' in tracts.columns else 'geoid'
    tracts[gcol] = tracts[gcol].astype(str).str.strip().str.zfill(11)
    simple = pd.read_csv(os.path.join(simple_dir, f'{city}.csv'))
    simple['GEOID'] = simple['GEOID'].astype(str).str.strip().str.zfill(11)
    col_means = {c: float(simple[c].mean()) for c in FEAT_COLS if c in simple.columns and simple[c].notna().sum() > 0}

    nlcd_prj = os.path.join(tmp, f'nlcd_{city}.tif')
    tcc_prj = os.path.join(tmp, f'tcc_{city}.tif')
    glf.reproject_raster(os.path.join(nlcd_dir, f'NLCD_full_{city}.tif'), nlcd_prj, glf.TARGET_CRS)
    glf.reproject_raster(os.path.join(city_dir, city, f'treecover_{city}.tif'), tcc_prj, glf.TARGET_CRS)

    geoids = []
    for order, tr in tracts.iterrows():
        g = tr[gcol]
        sm = simple[simple['GEOID'] == g]
        if len(sm) == 0:
            continue
        td, err = glf.extract_tract_raster(tr.geometry, nlcd_prj, tcc_prj, sm.iloc[0].to_dict())
        if td is None:
            continue
        r = {'city': city, 'GEOID': g, 'tract_order': order,
             'current_tcc': td['current_tcc'], 'total_area_m2': td['total_area_m2'],
             'n_valid_pixels': td['n_valid_pixels'],
             'dev_open_net_pct': td['dev_open_net_pct'], 'dev_low_net_pct': td['dev_low_net_pct'],
             'dev_med_net_pct': td['dev_med_net_pct'], 'dev_high_net_pct': td['dev_high_net_pct'],
             'elevation': td['elevation'], 'observed_ndvi': td['observed_ndvi'],
             'svi_rpl_themes': float(svi.get(g, np.nan))}
        for c in ALL_CODES:
            r[f'net_m2_{c}'] = td['nlcd_net'].get(c, 0.0)
        for c in ALL_CODES:
            r[f'pct_nlcd{c}'] = td['nlcd_pct'].get(c, 0.0)
        tract_rows.append(r)
        geoids.append(g)

    arrays, pop_tot = pf.city_pixels_aligned(city, sorted(set(geoids)))
    for g in geoids:
        a = arrays.get(g)
        if a is None or len(a[0]) == 0:
            continue
        d = pd.DataFrame({'p': a[0], 'P': a[1]}).groupby('p', sort=True)['P'].sum()
        for p, P in d.items():
            pop_rows.append({'city': city, 'GEOID': g, 'prevalence': p, 'population': P})
    for r in tract_rows[len(tract_rows) - len(geoids):]:
        r['tract_pop_worldpop'] = pop_tot.get(r['GEOID'], 0.0)

    cr = {'city': city, 'n_tracts': len(geoids), 'tcc_cap': float(simple['tcc_pct'].max()),
          'tier': (meta.get('a') or meta.get('b'))['tier']}
    for v in 'ab':
        cr[f'r2_{v}'] = meta[v]['r_squared'] if v in meta else np.nan
    for c in FEAT_COLS:
        cr[f'mean_{c}'] = col_means.get(c, np.nan)
    city_rows.append(cr)
    for f in (nlcd_prj, tcc_prj):
        try:
            os.remove(f)
        except OSError:
            pass
    print(f"[{ci}/{len(city_ids)}] {city}: {len(geoids)} tracts  ({datetime.now() - t0})", flush=True)

shutil.rmtree(tmp, ignore_errors=True)
pd.DataFrame(tract_rows).to_csv(os.path.join(out, 'tracts.csv'), index=False)
pd.DataFrame(pop_rows).to_csv(os.path.join(out, 'pop_prevalence.csv'), index=False)
pd.DataFrame(city_rows).to_csv(os.path.join(out, 'cities.csv'), index=False)
for v in 'ab':
    shutil.copytree(os.path.join(gam_dir, f'models_version_{v}'), os.path.join(out, 'models', v))

es = pd.read_excel(EFFECT_EXCEL, sheet_name='Sheet1', usecols='A:D')
row = es[es['health_indicator'] == 'depression'].iloc[0]
cost = pd.read_excel(COST_EXCEL)
health = {'outcome': 'depression', 'odds_ratio_per_0.1_ndvi': float(row['effect_size']),
          'cost_per_case_usd': float(cost.loc[cost['region'] == 'USA', 'cost_value'].values[0])}
json.dump(health, open(os.path.join(out, 'health.json'), 'w'), indent=2)
print(f"done -> {out}  ({datetime.now() - t0})")
