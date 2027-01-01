"""Exact legacy regression and explicit per-class cost audit; no input writes."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from treeplant.run import load_config
from treeplant.data import RunData
from treeplant.planting import plan

def verify(original, modified, config, output):
    original,modified,output=map(Path,(original,modified,output))
    rows=[]
    finite_rows=[]
    for p in sorted(original.rglob('*.csv*')):
        relative=p.relative_to(original)
        if relative.name=='reproduction_check.csv': continue
        other=modified/relative
        assert other.exists(), str(relative)
        a,b=pd.read_csv(p),pd.read_csv(other)
        assert a.shape==b.shape and list(a)==list(b),str(relative)
        if 'tracts' in relative.parts:
            metrics=['delta_tcc','cost_usd','delta_ndvi','pd_cases']
            count=int((~np.isfinite(b[metrics].to_numpy())).sum())
            assert count==0,str(relative)
            finite_rows.append(dict(file=str(relative),nonfinite=count))
        for col in a.select_dtypes(exclude='number').columns:
            assert a[col].equals(b[col]),(str(relative),col,'key/flag/text difference')
        cols=a.select_dtypes(include='number').columns
        diffs={}
        for col in cols:
            x,y=a[col].to_numpy(),b[col].to_numpy()
            assert np.array_equal(x,y,equal_nan=True),(str(relative),col)
            finite=np.isfinite(x)&np.isfinite(y)
            diffs[col]=float(np.max(np.abs(x[finite]-y[finite]))) if finite.any() else 0.
        rows.append(dict(file=str(relative),rows=len(a),numeric_columns=len(cols),max_difference=max(diffs.values(),default=0)))
    pd.DataFrame(rows).to_csv(output/'regression_exact.csv',index=False)
    pd.DataFrame(finite_rows).to_csv(output/'regression_finite.csv',index=False)
    cfg=load_config(config)
    costs=[]
    for run in cfg['runs']:
        data=RunData(cfg['data_dir'],run)
        for city,g in data.tracts.groupby('city',sort=True):
            if len(g)<cfg['min_tracts']: continue
            for conv in cfg['_conversions']:
                for target in cfg['targets_pp']:
                    for name,strategy in cfg['_strategies'].items():
                        p=plan(g.reset_index(drop=True),conv,target,strategy)
                        explicit=np.sum(p['conv_area']*np.array([conv.cost[c] for c in conv.priority])[None,:],axis=1)
                        err=float(np.max(np.abs(explicit-p['cost'])))
                        assert np.isfinite(p['cost']).all()
                        assert np.allclose(explicit,p['cost'],rtol=1e-14,atol=1e-6)
                        assert np.array_equal(np.round(explicit,2),np.round(p['cost'],2))
                        costs.append(dict(run=run,city=city,conversion=conv.name,target_pp=target,strategy=name,max_difference_usd=err))
    pd.DataFrame(costs).to_csv(output/'legacy_cost_sum_check.csv',index=False)
    print(json.dumps(dict(files=len(rows),numeric_regression_exact=True,legacy_plans=len(costs),max_cost_difference_usd=max(r['max_difference_usd'] for r in costs)),indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('original','modified','config','output'):p.add_argument('--'+key,required=True)
    args=p.parse_args()
    verify(args.original,args.modified,args.config,args.output)
