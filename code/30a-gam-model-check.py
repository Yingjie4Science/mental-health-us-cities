"""Read-only audit of the study77 joblib GAMs; run from the project root.

Uses only the task venv. Outputs are restricted to the GAMcheck task's files.
"""
import argparse
from datetime import datetime
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import subprocess

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / 'docs/tasks/coordination/GAMcheck'
REPORT = ROOT / 'docs/tasks/reports/T-GAMcheck_report.md'
FEATURES = ['tcc_pct', 'dev_open_net_pct', 'dev_low_net_pct',
            'dev_med_net_pct', 'dev_high_net_pct', 'elevation']
TOL = 1e-10


def now():
    return subprocess.check_output(['date', '-Iseconds'], text=True).strip()


def shared_root():
    value = os.environ.get('INVEST_SHARED_DRIVE')
    if not value:
        for line in (ROOT / '.Renviron').read_text().splitlines():
            if line.startswith('INVEST_SHARED_DRIVE='):
                value = line.split('=', 1)[1].strip().strip('\"\'')
    if not value:
        raise RuntimeError('INVEST_SHARED_DRIVE missing')
    base = Path(value).expanduser()
    return base if base.name == 'invest-health' else base / 'invest-health'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def shape(model, term_idx, column, means, lo, hi, direction, grid_n):
    xx = np.tile(means, (grid_n, 1))
    xx[:, column] = np.linspace(lo, hi, grid_n)
    yy = np.asarray(model.partial_dependence(term=term_idx, X=xx))
    signed = yy if direction == 'positive' else -yy
    bad = np.maximum(0, -np.diff(signed))
    # Largest reversal between ANY ordered pair of grid points, in NDVI units.
    reversal = float(np.max(np.maximum.accumulate(signed) - signed))
    d2 = np.diff(yy, n=2)
    neg, pos = bool(np.any(d2 < -TOL)), bool(np.any(d2 > TOL))
    curvature = ('neither' if neg and pos else 'concave' if neg else
                 'convex' if pos else 'flat')
    return {'monotone': 'yes' if not np.any(bad > TOL) else 'no',
            'violation_steps': int(np.sum(bad > TOL)),
            'largest_violation': float(bad.max(initial=0)),
            'largest_pair_reversal': reversal, 'curvature': curvature,
            'second_diff_min': float(d2.min()), 'second_diff_max': float(d2.max())}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--grid-points', type=int, default=1001)
    args = ap.parse_args()
    if args.grid_points < 200:
        ap.error('at least 200 grid points required')
    started = now()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    base = shared_root()
    fit = base / 'City500/NDVIfix_Final_20261217'
    study = fit / 'study77'
    bundle = base / 'City500/TreePlanting_ScenarioTool_Data_20261227/study77'
    caps = pd.read_csv(bundle / 'cities.csv', dtype={'city': str}).set_index('city')
    provenance = []

    def record(p):
        provenance.append({'source': p.relative_to(base).as_posix(),
                           'bytes': p.stat().st_size, 'sha256': sha(p)})

    record(bundle / 'cities.csv')
    combined = {}
    for name in ['01_gam_fit_summary', '02_gam_model_params_long', '03_tract_features_gam_input']:
        p = fit / 'combined' / (name + '.csv')
        record(p)
        df = pd.read_csv(p, dtype={'city': str, 'GEOID': str})
        combined[name] = df[df['run'] == 'study77']
    source_paths = sorted(p.relative_to(base).as_posix() for p in base.rglob('GamRunLowFirst.py'))
    for name in ['treeplant/data.py', 'treeplant/health.py', 'tools/build_inputs.py', 'requirements.txt']:
        ref = 'origin/add-tree-planting-scenarios:pipelines/tree_planting_scenarios/' + name
        content = subprocess.check_output(['git', 'show', ref], cwd=ROOT, text=True)
        (SCRATCH / ('branch_' + name.replace('/', '_'))).write_text(content)
    commit = subprocess.check_output(['git', 'rev-parse', 'origin/add-tree-planting-scenarios'], cwd=ROOT, text=True).strip()
    rows, models, failures = [], [], []
    city_ids = sorted(set(caps.index) | {p.stem for v in 'ab' for p in
                         (study / f'GAM_Results_TCCAdjusted_Monotonic/models_version_{v}').glob('*.pkl')})
    for city in city_ids:
        training_path = study / 'Simple_Features_TCCAdjusted' / (city + '.csv')
        raw = pd.read_csv(training_path, dtype={'city': str, 'GEOID': str})
        record(training_path)
        for ver in 'ab':
            try:
                stem = study / f'GAM_Results_TCCAdjusted_Monotonic/models_version_{ver}' / city
                pp, jp = stem.with_suffix('.pkl'), stem.with_suffix('.json')
                record(pp); record(jp)
                meta = json.loads(jp.read_text())
                g = joblib.load(pp)
                features = meta['features']
                xraw = raw[features].to_numpy(float)
                yraw = raw.simple_ndvi.to_numpy(float)
                finite = np.isfinite(yraw) & np.all(np.isfinite(xraw), axis=1)
                x, y = xraw[finite], yraw[finite]
                pred = g.predict(x)
                r2 = float(1 - np.sum((y-pred)**2) / np.sum((y-y.mean())**2))
                rmse = float(np.sqrt(np.mean((y-pred)**2)))
                summ = combined['01_gam_fit_summary']
                summ = summ[(summ.city == city) & (summ.version == ver)]
                pars = combined['02_gam_model_params_long']
                pars = pars[(pars.city == city) & (pars.version == ver)]
                ct = combined['03_tract_features_gam_input']
                ct = ct[ct.city == city].set_index('GEOID').reindex(raw.GEOID)
                feature_diff = float(np.nanmax(np.abs(ct[features+['simple_ndvi']].to_numpy(float) - raw[features+['simple_ndvi']].to_numpy(float))))
                copied = bundle / 'models' / ver
                copy_equal = all(sha(src) == sha(copied / src.name) for src in [pp, jp])
                info = {'city': city, 'version': ver, 'class': type(g).__module__+'.'+type(g).__name__,
                        'link': str(g.link), 'distribution': str(g.distribution),
                        'n_raw': len(raw), 'n_used': len(y), 'n_excluded_nonfinite': int((~finite).sum()),
                        'n_meta': meta['n_samples'], 'n_object': int(g.statistics_['n_samples']),
                        'r2_recomputed': r2, 'r2_json': meta['r_squared'],
                        'r2_object': float(g.statistics_['pseudo_r2']['explained_deviance']),
                        'r2_summary': float(summ.r_squared.iloc[0]),
                        'r2_params': float(pars.r_squared.iloc[0]),
                        'r2_abs_diff': abs(r2-meta['r_squared']),
                        'rmse_recomputed': rmse, 'rmse_json': meta['rmse'],
                        'combined_max_abs_diff': feature_diff, 'bundle_models_identical': copy_equal,
                        'intercept_count': sum(t.isintercept for t in g.terms),
                        'intercept_value': float(g.coef_[-1]), 'terms': []}
                means = np.mean(x, axis=0)
                for idx, term in enumerate(g.terms):
                    if term.isintercept:
                        info['terms'].append({'index': idx, 'type': type(term).__name__, 'lam': term.lam, 'constraints': term.constraints})
                        continue
                    col = term.feature
                    feature = features[col]
                    direction = meta['directions'][feature]
                    lo, hi = float(x[:, col].min()), float(x[:, col].max())
                    stored = json.dumps(term.constraints)
                    implementation = ('unconstrained; direction is metadata only' if term.constraints == [None]
                                      else 'stored constraint on raw input')
                    rr = {'city_geoid': city, 'version': ver, 'feature': feature,
                          'model_class': info['class'], 'link': info['link'], 'distribution': info['distribution'],
                          'term_index': idx, 'term_type': type(term).__name__, 'basis': term.basis,
                          'n_splines': term.n_splines, 'spline_order': term.spline_order,
                          'lam': json.dumps(term.lam), 'stored_constraint': stored,
                          'labelled_direction': direction, 'direction_implementation': implementation,
                          'by': str(term.by), 'observed_min': lo, 'observed_max': hi,
                          'edge_knot_min': float(term.edge_knots_[0]), 'edge_knot_max': float(term.edge_knots_[-1]),
                          'edge_knots_match_raw': bool(np.allclose(term.edge_knots_, [lo, hi], rtol=0, atol=1e-8)),
                          'grid_points': args.grid_points, 'tolerance_ndvi': TOL,
                          'r2_recomputed': r2, 'r2_stored': meta['r_squared'], 'r2_abs_diff': info['r2_abs_diff']}
                    rr.update({f'observed_{k}': v for k,v in shape(g,idx,col,means,lo,hi,direction,args.grid_points).items()})
                    if feature == 'tcc_pct':
                        cap = float(caps.loc[city, 'tcc_cap'])
                        rr.update(tcc_cap=cap, cap_minus_observed_max=cap-hi)
                        rr.update({f'cap_{k}': v for k,v in shape(g,idx,col,means,0,cap,direction,args.grid_points).items()})
                    rows.append(rr)
                    info['terms'].append({k:rr[k] for k in ['term_index','feature','term_type','n_splines','spline_order','lam','stored_constraint','basis','by']})
                models.append(info)
            except Exception as exc:
                failures.append({'city': city, 'version': ver, 'error': repr(exc)})
        print(f'{city}: {len(models)} loaded, {len(failures)} failed', flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / 'data/derived/gam_term_check.csv', index=False, na_rep='NA')
    finished = now()
    details = {'started': started, 'finished': finished, 'python': platform.python_version(),
               'versions': {p:version(p) for p in ['pygam','numpy','scipy','joblib','pandas']},
               'branch_commit': commit, 'fitting_code_paths': source_paths,
               'failures': failures, 'models': models, 'inputs': provenance}
    (SCRATCH / 'audit_details.json').write_text(json.dumps(details, indent=2))
    write_dictionary(out)
    write_report(out, details)


def write_dictionary(out):
    definitions = {
        'city_geoid': ('string','none','7-character Census place identifier, preserve leading zeros; model filename'),
        'version': ('string','none','Model version a or b; model directory'),
        'feature': ('string','none','Feature name from JSON and object feature index'),
        'model_class': ('string','none','Fully qualified loaded object class'),
        'link': ('string','none','Stored model link'), 'distribution': ('string','none','Stored model distribution'),
        'term_index': ('integer','none','Zero-based object term index'),
        'term_type': ('string','none','Loaded term class'), 'basis': ('string','none','Stored spline basis'),
        'n_splines': ('integer','count','Stored number of spline coefficients'),
        'spline_order': ('integer','degree','Stored spline polynomial degree'),
        'lam': ('JSON list','none','Stored smoothing penalty parameter(s)'),
        'stored_constraint': ('JSON list','none','Stored constraint(s); [null] means unconstrained'),
        'labelled_direction': ('string','none','Positive/negative label in model JSON'),
        'direction_implementation': ('string','none','Interpretation of constraint on raw input, supported by edge knots and raw-input R2'),
        'by': ('string','none','Stored by-feature; None means no multiplicative feature'),
        'observed_min': ('float','feature units','Minimum finite training feature'),
        'observed_max': ('float','feature units','Maximum finite training feature'),
        'edge_knot_min': ('float','feature units','Stored lower spline boundary'),
        'edge_knot_max': ('float','feature units','Stored upper spline boundary'),
        'edge_knots_match_raw': ('boolean','none','Both knots match raw observed limits to absolute 1e-8'),
        'grid_points': ('integer','count','Evenly spaced grid size per evaluated interval'),
        'tolerance_ndvi': ('float','NDVI','Absolute threshold for first and second differences'),
        'r2_recomputed': ('float','none','1-SSE/SST, raw unweighted complete finite training rows'),
        'r2_stored': ('float','none','r_squared in model JSON'),
        'r2_abs_diff': ('float','none','Absolute difference between recomputed and JSON R2'),
        'tcc_cap': ('float','percentage points','cities.csv tcc_cap; only TCC rows'),
        'cap_minus_observed_max': ('float','percentage points','Cap minus maximum finite training TCC; negative means lower cap')}
    for prefix in ['observed','cap']:
        interval = 'observed min–max' if prefix == 'observed' else '0–TCC cap (only TCC rows)'
        for suffix, typ, unit, desc in [
            ('monotone','string','none','yes when all adjacent changes obey labelled direction within tolerance'),
            ('violation_steps','integer','count','Adjacent changes violating labelled direction beyond tolerance'),
            ('largest_violation','float','NDVI','Largest wrong-direction adjacent change, including sub-tolerance values'),
            ('largest_pair_reversal','float','NDVI','Largest wrong-direction difference between any ordered grid pair'),
            ('curvature','string','none','concave if significant negative second differences only; convex if positive only; neither if both; flat if neither'),
            ('second_diff_min','float','NDVI','Minimum unscaled second difference'),
            ('second_diff_max','float','NDVI','Maximum unscaled second difference')]:
            definitions[prefix+'_'+suffix] = (typ,unit,desc+'; interval '+interval+'; computed from object partial_dependence')
    text = '# GAM term check data dictionary\n\nOne row per city × version × retained feature. Source: read-only study77 model objects/JSON, Simple_Features_TCCAdjusted CSVs, and scenario-tool cities.csv.\n\nFeature units: percentage points for *_pct; elevation in the source CSV units (unit not independently documented). NA in cap columns means not a TCC term.\n\n| Column | Type | Unit | Definition and source |\n|---|---|---|---|\n'
    text += '\n'.join('| '+c+' | '+' | '.join(definitions[c])+' |' for c in out.columns)+'\n'
    (ROOT / 'data/derived/gam_term_check.md').write_text(text)


def write_report(out, d):
    mm = pd.DataFrame(d['models'])
    tcc = out[out.feature == 'tcc_pct']
    counts = out.groupby(['feature','labelled_direction']).agg(terms=('feature','size'), failures=('observed_monotone',lambda s:int((s=='no').sum())), steps=('observed_violation_steps','sum'), worst_step=('observed_largest_violation','max'), worst_pair=('observed_largest_pair_reversal','max'))
    count_text = counts.reset_index().to_csv(index=False)
    worst = out.nlargest(5,'observed_largest_violation')[['city_geoid','version','feature','labelled_direction','observed_largest_violation','observed_largest_pair_reversal']]
    unique = out[['feature','version','n_splines','spline_order','lam','stored_constraint']].drop_duplicates().sort_values(['feature','version','n_splines'])
    lines = ['# T-GAMcheck report', '', '## Run metadata', '',
             '| Field | Value |','|---|---|', '| Tool | Codex agent; version unknown (not shown by tool) |',
             '| Model exact ID | unknown (not shown by tool) |','| Reasoning effort | unknown (not shown by tool) |',
             '| Session started | 2026-12-28T13:26:51+08:00 |', f'| Audit started–finished | {d["started"]} – {d["finished"]} |',
             '| Subtasks | Q1–Q4 processed together per model during audit interval |',
             '| Resumed/re-run | Initial default-Python venv incompatible; recreated task venv using Python 3.11; no invest-environment change |',
             f'| Python | {d["python"]} |', f'| Installed pins | {json.dumps(d["versions"])} |','',
             '## Summary and status','',
             f'Loaded {len(mm)} / 154 expected models across {mm.city.nunique()} cities and versions a/b; {len(d["failures"])} load/check failures. Wrote term table ({len(out)} rows), dictionary, this report and scratch audit_details.json (per-model statistics, terms, input hashes). No shared-drive writes, model fitting, commits or pushes. This is a numerical audit of saved models, not external validation.',
             '', '## 1. What is stored?', '',
             f'Model classes: {mm["class"].value_counts().to_dict()}; links: {mm.link.value_counts().to_dict()}; distributions: {mm.distribution.value_counts().to_dict()}.',
             f'Each loaded model has {sorted(mm.intercept_count.unique().tolist())} intercept term(s). Intercept is an Intercept term with lam=None and constraints=None; spline counts/orders are not applicable. Per-model intercept values and all terms are in scratch/audit_details.json. All feature rows are SplineTerm objects with basis={sorted(out.basis.unique().tolist())}.',
             '', 'Unique feature/version specifications (CSV; multiple rows mean city-specific settings):', '', '```csv', unique.to_csv(index=False).strip(),'```','',
             '## 2. What does a negative direction mean?', '',
             f'Object constraint counts by label: {out.groupby(["labelled_direction","stored_constraint"]).size().to_dict()}.',
             f'Direction labels are city/version specific, not a universal four-negative-feature specification: {int((out.groupby(["city_geoid","feature"]).labelled_direction.nunique() > 1).sum())} city–feature pairs change label between versions a and b. All {int((out.labelled_direction == "negative").sum())} negative-labelled terms are unconstrained.',
             f'{int(out.edge_knots_match_raw.sum())}/{len(out)} feature boundaries match raw training min/max. All by fields: {out["by"].value_counts().to_dict()}. Predictions for R² use the raw features in JSON order, without sign flips. These observations support the table\'s implementation classifications: [null] is unconstrained, and a direction label alone does not enforce shape.',
             'The scenario branch loads joblib objects and calls predict on raw feature columns; it does not apply direction-based sign flips. health.py subsequently floors nonpositive total scenario NDVI changes to zero; that does not impose individual term monotonicity.',
             f'Searched the available invest-health shared-drive tree recursively for GamRunLowFirst.py: {source_paths_text(d)}. The fitting algorithm and intent therefore cannot be verified from fitting code.',
             '', '## 3. Do partial effects obey labelled directions?', '',
             f'For each feature, evaluate object partial_dependence on {int(out.grid_points.iloc[0])} evenly spaced points over its finite training min–max, holding other features at training means. A wrong-direction adjacent change > {TOL:g} NDVI is a violation. The largest adjacent violation includes sub-tolerance values; a second metric gives the largest wrong-direction reversal between any ordered grid pair. These are finite-grid diagnostics, not a proof of global monotonicity. No predictions were clipped.',
             f'Observed-range failures: {int((out.observed_monotone == "no").sum())}/{len(out)} terms, across {len(out[out.observed_monotone == "no"][["city_geoid","version"]].drop_duplicates())} models and {out[out.observed_monotone == "no"].city_geoid.nunique()} cities. The TCC check tolerates tiny soft-constraint/numerical reversals; it does not claim exact mathematical monotonicity.',
             '', '```csv', count_text.strip(),'```','',
             'Five largest adjacent violations (NDVI units):','','```csv',worst.to_csv(index=False).strip(),'```','',
             f'TCC over 0–cap: {(tcc.cap_monotone == "no").sum()} / {len(tcc)} fail; worst adjacent violation {tcc.cap_largest_violation.max():.12g} NDVI; worst ordered-pair reversal {tcc.cap_largest_pair_reversal.max():.12g} NDVI.',
             'TCC observed-range curvature counts by version (second differences on the same uniform grid; threshold 1e-10 NDVI; flat kept separate):', '', '```csv',
             tcc.groupby(['version','observed_curvature']).size().reindex(pd.MultiIndex.from_product([['a','b'], ['concave','convex','neither','flat']], names=['version','observed_curvature']), fill_value=0).rename('models').reset_index().to_csv(index=False).strip(), '```','',
             f'Cap minus observed maximum: min {tcc.cap_minus_observed_max.min():.12g}, max {tcc.cap_minus_observed_max.max():.12g} percentage points. {(tcc.cap_minus_observed_max > 1e-8).sum()} models have caps beyond observed maxima, {(tcc.cap_minus_observed_max < -1e-8).sum()} below. 0–cap also tests below observed minimum for {(tcc.observed_min > 0).sum()} models. Curvature classification is resolution/tolerance dependent; concavity is not implied by monotonic_inc.',
             '', '## 4. Can stored R² be reproduced?', '',
             'Computed unweighted training R² = 1 − sum((simple_ndvi − predict(X))²) / sum((simple_ndvi − mean(simple_ndvi))²), using raw features in JSON order and rows finite in outcome and all model features. No outlier removal, sign flip, or feature imputation was added.',
             f'Largest absolute difference from JSON R²: {mm.r2_abs_diff.max():.16g}; from object explained_deviance: {np.max(np.abs(mm.r2_recomputed-mm.r2_object)):.16g}; from combined fit summary: {np.max(np.abs(mm.r2_recomputed-mm.r2_summary)):.16g}; from combined model params: {np.max(np.abs(mm.r2_recomputed-mm.r2_params)):.16g}. Largest RMSE difference from JSON: {np.max(np.abs(mm.rmse_recomputed-mm.rmse_json)):.16g}.',
             f'Nonfinite rows excluded (summed across versions): {mm.n_excluded_nonfinite.sum()}; models whose used count disagrees with JSON/object: {int(((mm.n_used!=mm.n_meta)|(mm.n_used!=mm.n_object)).sum())}. Largest combined-vs-per-city feature/outcome difference: {mm.combined_max_abs_diff.max():.12g}. Scenario-tool model/JSON copies byte-identical: {int(mm.bundle_models_identical.sum())}/{len(mm)}.',
             f'Models with excluded nonfinite training rows: {mm.loc[mm.n_excluded_nonfinite > 0, ["city","version","n_raw","n_used"]].to_dict("records")}.',
             'Per-model R² is repeated in the term CSV; sample counts, RMSE and comparisons are in scratch/audit_details.json. Reproduction establishes training fit, not held-out predictive accuracy.',
             '', '## Decisions, limitations and open questions', '',
             '- Used study77 only; combined tables were filtered by run=study77 and city/version. Preserved leading-zero city and tract keys.',
             '- No external sources or DOI claims were needed. Input bytes and branch sources are the evidence; SHA-256 inventory is in scratch/audit_details.json. Historical Windows paths in the params table were not used to locate files.',
             '- Please provide the actual fitting source and confirm whether non-TCC direction labels were intended as hard constraints or descriptive metadata. If hard constraints were intended, refitting and scenario re-evaluation is a modeller decision.',
             '- Confirm whether TCC concavity is an intended requirement; monotonicity alone allows convex or mixed curvature.',
             '- Only task-owned files changed. The task\'s explicit “change no other file” rule takes precedence over generic RUN_LOG/STATUS append instructions; no such files were edited.',
             '', 'Failures: '+json.dumps(d['failures']), '', '## Reproduce', '',
             'Run from the repository root. Use an installed Python 3.11 interpreter for the first command; no modification to the invest conda environment is needed.', '', '```sh',
             'python3.11 -m venv docs/tasks/coordination/GAMcheck/.venv',
             'docs/tasks/coordination/GAMcheck/.venv/bin/python -m pip install --no-cache-dir pygam==0.10.1 numpy==2.2.5 scipy==1.15.2 joblib==1.5.2 pandas==2.2.3',
             'docs/tasks/coordination/GAMcheck/.venv/bin/python -I code/30a-gam-model-check.py', '```','',
             '## Sources (local, read-only; no public URLs)', '', f'Accessed {d["started"]}–{d["finished"]}. Paths are relative to invest-health; per-file sizes and hashes in scratch/audit_details.json.', '',
             '- City500/NDVIfix_Final_20261217/study77/GAM_Results_TCCAdjusted_Monotonic/models_version_{a,b}/*.{pkl,json}: class, terms, parameters, labels and fit statistics.',
             '- City500/NDVIfix_Final_20261217/study77/Simple_Features_TCCAdjusted/*.csv: raw feature/outcome rows.',
             '- City500/NDVIfix_Final_20261217/combined/{01_gam_fit_summary,02_gam_model_params_long,03_tract_features_gam_input}.csv: cross-checks.',
             '- City500/TreePlanting_ScenarioTool_Data_20261227/study77/cities.csv: city universe and tcc_cap; models/{a,b}: byte comparison.',
             f'- Git origin/add-tree-planting-scenarios at {d["branch_commit"]}: pipelines/tree_planting_scenarios/treeplant/data.py, treeplant/health.py, tools/build_inputs.py, requirements.txt (read with git show; scratch snapshots saved).', '']
    REPORT.write_text('\n'.join(lines))


def source_paths_text(d):
    return '; '.join(d['fitting_code_paths']) if d['fitting_code_paths'] else 'not found (available mounted tree only)'


if __name__ == '__main__':
    main()
