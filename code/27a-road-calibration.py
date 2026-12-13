"""Run from project root. No live ownership input after the snapshot."""
from pathlib import Path
import hashlib, io, shutil, subprocess, datetime
import pandas as pd
import geopandas as gpd
import rasterio
import numpy as np
import requests
from rasterio.features import rasterize
from affine import Affine

D=Path('data/derived')
F=D/'i_road_20261212'
S=F/'tract_opportunity_land_by_ownership_pilot.csv'
K=['city_geoid','tract_geoid']
cities=['1150000','0667000','2507000','4805000']
assert hashlib.sha256(S.read_bytes()).hexdigest()=='f4010bdc865ee1fd9f9fccbcf6c503d31476e4e4cdc59e5b699940c2d70b60c9'
def load(path):
    return pd.read_csv(path,dtype=dict.fromkeys(K,str))

snap=load(S)
assert sorted(snap.nlcd_class.unique())==[21,22,31,52,71,81,82,90,95]
cost=load(D/'cost_per_m2_canopy_by_nlcd_rev1.csv')
assert set(cost.loc[cost.nlcd==22,'nlcd_name'])=={'Developed, Low Intensity'}
tab=snap[snap.nlcd_class==22].pivot(index=K,columns='ownership_class',values='area_m2').sort_index()
areas=load(D/'tract_opportunity_land_pilot.csv').set_index(K).sort_index()
pd.testing.assert_index_equal(tab.index,areas.index)
np.testing.assert_allclose(tab.sum(axis=1,min_count=1),areas.area_nlcd22_m2,rtol=0,atol=0,equal_nan=True)
print('checked',len(tab),areas.area_nlcd22_m2.isna().sum(),flush=True)
manifest=F/'MANIFEST.md'
if not manifest.exists():
    manifest.write_text('# US Census Bureau TIGER/Line 2025 county roads\n\nUS government public data. Source ZIP read in memory and discarded. Derived geometry and MTFCC only.\n\n|URL|Bytes|ZIP SHA256|Access time|Retrieved by|Derived file|Derived SHA256|\n|---|---:|---|---|---|---|---|\n')
def county(code):
    path=F/f'i_roads_{code}.gpkg'
    if path.exists():
        assert hashlib.sha256(path.read_bytes()).hexdigest() in manifest.read_text()
        return gpd.read_file(path)
    url=f'https://www2.census.gov/geo/tiger/TIGER2025/ROADS/tl_2025_{code}_roads.zip'
    subprocess.run(['df','-h','.'],check=True)
    if shutil.disk_usage('.').free < 10_500_000_000:
        raise RuntimeError("disk reserve")
    with requests.get(url,timeout=55,stream=True) as r:
        r.raise_for_status()
        buf=io.BytesIO()
        for block in r.iter_content(65536):
            buf.write(block)
            if buf.tell()>100_000_000:
                raise ValueError("oversize")
        data=buf.getvalue()
        assert data.startswith(b'PK'),(code,data[:50])
        g=gpd.read_file(data,columns=['MTFCC'],engine='pyogrio').to_crs(5070)
        g.to_file(path,index=False,driver="GPKG")
        with manifest.open('a') as out:
            out.write(f'|{url}|{len(data)}|{hashlib.sha256(data).hexdigest()}|{datetime.datetime.now().astimezone().isoformat()}|Codex Desktop / unknown (not shown by tool)|{path.name}|{hashlib.sha256(path.read_bytes()).hexdigest()}|\n')
        print(code,len(g),flush=True)
        return g

roads={}
for city in cities:
    roads[city]=pd.concat([county(code) for code in sorted(set(tab.loc[city].index.str[:5]))],ignore_index=True)

def corridor(g, widths, ds, size):
    # As 21b3, half-width buffer with flat caps. Burn binary union in tiles.
    from rasterio.windows import Window
    from shapely.geometry import box
    w=g.MTFCC.map(dict(zip(['S1100','S1200','S1400'],widths)))
    use=w>0
    shapes=g.loc[use].geometry.buffer(w[use]*0.3048/2,cap_style='flat',join_style='round')
    totals=np.zeros(size+1,dtype='int64')
    for row in range(0,ds.height,256):
        for col in range(0,ds.width,256):
            win=Window(col,row,min(256,ds.width-col),min(256,ds.height-row))
            lc,keys=ds.read(window=win)
            mask=(lc==22)&(keys>0)
            if not mask.any(): continue
            sel=shapes.sindex.query(box(*ds.window_bounds(win)))
            if not len(sel): continue
            y,x=lc.shape
            fine=rasterize(shapes.iloc[sel].tolist(),out_shape=(y*6,x*6),
                           transform=ds.window_transform(win)*Affine.scale(1/6),dtype='uint8')
            count=fine.reshape(y,6,x,6).sum(axis=(1,3))
            totals+=np.bincount(keys[mask],weights=count[mask],minlength=size+1).astype('int64')
    return totals[1:]*25

frames=[]
for city in cities:
    ref=tab.loc[city]
    f=ref[['public_row','private_residential','unknown']].copy()
    f['city_geoid']=city
    f['gross_m2']=ref.sum(axis=1)
    with rasterio.open(D/'opportunity_land_grids_pilot'/f'{city}.tif') as ds:
        lc,ids=ds.read()
        np.testing.assert_array_equal(np.bincount(ids[lc==22],minlength=len(f)+1)[1:]*900,f.gross_m2)
        for name,widths in [('proxy_m2',(120,100,60)),('narrow_m2',(100,80,60)),('local_m2',(0,0,60))]:
            f[name]=corridor(roads[city],widths,ds,len(f))
    frames.append(f.reset_index())
    print(city,f.proxy_m2.sum(),f.public_row.sum(),flush=True)
tract=pd.concat(frames,ignore_index=True)
city=tract.drop(columns='tract_geoid').groupby('city_geoid').sum()
city['relative_error']=city.proxy_m2/city.public_row-1
city['gate']=np.where(city.index=='4805000','control',np.where(city.relative_error.abs()<=.15,'pass','fail'))
den=city.private_residential+city.public_row+city.unknown
city['ref_private_if_unknown_row']=city.private_residential/den
city['ref_private_if_unknown_private']=(city.private_residential+city.unknown)/den
print(city.to_string())
spec={
'city_geoid':('string','GEOID','7-digit city','Study keys'),
'tract_geoid':('string','GEOID','11-digit tract','Study keys'),
'gate':('string','state','Absolute relative error ≤0.15, Austin excluded','27a'),
'relative_error':('number','fraction','Primary proxy divided by reference ROW minus one','27a')}
for k in ['private_residential','public_row','unknown','gross_m2']:
    spec[k]=('number','m²','Class 22 '+('all owners' if k=='gross_m2' else k.replace('_',' ')),'I frozen pilot')
for k,w in zip(['proxy_m2','narrow_m2','local_m2'],['120/100/60','100/80/60','0/0/60']):
    spec[k]=('integer','m²','Class 22 corridor using '+w+' ft, primary/secondary/local','2025 TIGER roads × 21a')
for k in ['row','private']:
    spec['ref_private_if_unknown_'+k]=('number','fraction','Reference residential share of residential + ROW + unknown assigning unknown to '+k,'Frozen pilot, diagnostic only')
for name,df in [('i_row_proxy_by_tract',tract),('i_row_calibration',city.reset_index())]:
    df.to_csv(F/(name+'.csv'),index=False)
    lines=['# '+name,'','Opportunity land only. Refer to CODEX_I_report.md for provenance.','','|Field|Type|Unit|Definition|Source|','|---|---|---|---|---|']
    for k in df: lines.append('|'+'|'.join([k,*spec[k]])+'|')
    (F/(name+'.md')).write_text('\n'.join(lines)+'\n')
