"""Independent allocation QA; whole-tract basis is not the in-city health pilot."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from treeplant.data import RunData
from treeplant.paths import expand
from treeplant.pilot import joined
from treeplant.rules import prepare, allocate

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config',required=True)
    p.add_argument('--basis',choices=['in_city','whole_tract'],required=True)
    p.add_argument('--out',required=True)
    args=p.parse_args()
    cfg=json.loads(Path(args.config).read_text())
    options={**cfg['rules'],'exclusion_basis':args.basis}
    spec=importlib.util.spec_from_file_location('independent_e2',options['independent_code'])
    reference=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reference)
    data=RunData(expand(cfg['data_dir']),'study77')
    d=joined(data,cfg)
    rows=[]
    for city,g in d.groupby('city',sort=True):
        f=prepare(g.reset_index(drop=True),options)
        a,c,s=[f[k].to_numpy(float) for k in ['total_area_m2','current_tcc','svi_rpl_themes']]
        for level in ['A0','A1']:
            for rule in ['uniform','LowFirst','floor','SVI-first']:
                al=allocate(f,level,rule,5,options)
                h=al.headroom_pp.to_numpy(float)
                q=min(float(a.sum()*5),float(a@h))
                independent=reference.allocate(rule,a,c,s,h,q)
                diff=float(np.max(np.abs(independent-al.delta_tcc.to_numpy(float))))
                err=abs(float(a@al.delta_tcc.to_numpy(float))-q)
                assert diff<1e-7 and err<max(1e-5,q*1e-10)
                rows.append(dict(city=city,land_level=level,arm=rule,exclusion_basis=args.basis,
                                 tracts=len(f),excluded=int(f.excluded_from_planting.sum()),
                                 requested_main_population_missing=int(f.census_pop.isna().sum()),
                                 max_difference_pp=diff,area_error_pp_m2=err,Q_m2=q/100))
    pd.DataFrame(rows).to_csv(args.out,index=False)
    print(json.dumps(dict(cities=d.city.nunique(),rows=len(rows),basis=args.basis,
                          max_difference_pp=max(x['max_difference_pp'] for x in rows)),indent=2))

if __name__=='__main__':main()
