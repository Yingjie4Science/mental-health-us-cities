"""Count publicly inventoried planting sites by 2020 study tract; run from repo root."""
import csv
import gzip
import hashlib
import io
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/external/task_b5_street_site_extracts'
OUT = ROOT / 'data/derived/street_tree_planting_sites_pilot.csv'
def tract_path():
    if 'B5_TRACTS' in os.environ:
        return Path(os.environ['B5_TRACTS'])
    drive=os.environ.get('INVEST_SHARED_DRIVE')
    if not drive and (ROOT/'.Renviron').exists():
        for line in (ROOT/'.Renviron').read_text().splitlines():
            if line.startswith('INVEST_SHARED_DRIVE='):
                drive=line.split('=',1)[1].strip().strip('"').strip("'")
                break
    if not drive: raise RuntimeError('Set B5_TRACTS or INVEST_SHARED_DRIVE to the configured shared drive root.')
    return Path(drive)/'invest-health/shp/cb_2020_us_tract_500k/cb_2020_us_tract_500k.shp'

ARC = 'https://services.arcgis.com/'
# Key, city, unit, publisher, period, coverage, endpoint, SQL filter, locator/rule, terms.
DEN = "SITE_DESIGNATION IN ('City maintained street tree','HOA street tree','Private Maintained Street Tr','Street Tree','Tree Lawn','Median','Sidewalk')"
BOS = "park IS NULL"
DC = 'https://maps2.dcgis.dc.gov/dcgis/rest/services/DDOT/UFATrees2/MapServer/0'
SOURCES = [
 ('ny-tree','3651000','trees','NYC Parks','2015–2016','all streets','https://data.cityofnewyork.us/resource/uvpi-gqnh.csv',"status='Alive'",'2015 decadal street tree census, live trees only. Vacancies are from a later operational inventory.','NYC Open Data terms'),
 ('ny-site','3651000','vacant_sites','NYC Parks','2026 snapshot','all streets','https://data.cityofnewyork.us/resource/82zj-84is.csv',"pssite='Street' AND psstatus='Empty'",'ForMS street spaces marked Empty. Excludes Empty - DNP, retired and unknown. Prefer longitude/latitude fields, using WGS84 point geometry only where missing; many redundant geometry values lie outside the city. Sites may still require permission.','NYC Open Data terms'),
 ('phl','4260000','mixed_trees','Philadelphia Parks & Recreation','2026 snapshot','partial','https://services.arcgis.com/fLeGjb7u4uXqeF9q/arcgis/rest/services/ppr_tree_inventory_2026/FeatureServer/0','1=1','OpenDataPhilly resource labelled street trees but metadata describes inventoried trees throughout city. No park/street or vacancy field. Mixed counts supplied separately.','City of Philadelphia open data terms'),
 ('dc-tree','1150000','trees','District of Columbia DDOT','2026 snapshot','partial',DC,"TBOX_STAT = 'Plant' AND OWNERSHIP <> 'Private' AND (CONDITION IS NULL OR CONDITION <> 'Dead')",'District DDOT Street Trees in Washington DC web map, public street-tree layer definition plus exclusion of explicitly dead trees.','DC Open Data terms'),
 ('dc-site','1150000','vacant_sites','District of Columbia DDOT','2026 snapshot','partial',DC,"TBOX_STAT = 'Open'",'Matches the DDOT public map layer Open Tree Space (item fea6079cf9bc4310a8b6c94f8c2bf1da). Some records retain older species or condition attributes. Operational status governs the classification.','DC Open Data terms'),
 ('bos-tree','2507000','trees','Boston Parks & Recreation','2026 snapshot','all streets',ARC+'sFnw0xNflSi8J0uh/arcgis/rest/services/BPRD_Trees/FeatureServer/0',BOS+" AND spp_com IS NOT NULL AND spp_com <> 'Stump' AND spp_com NOT LIKE 'Vacant%' AND spp_com NOT LIKE '%Planting Site%'",'Analyze Boston BPRD Trees: remove non-null park for street sites; species field also encodes stumps, empty sites and scheduled plantings.','Open Data Commons PDDL'),
 ('bos-site','2507000','vacant_sites','Boston Parks & Recreation','2026 snapshot','all streets',ARC+'sFnw0xNflSi8J0uh/arcgis/rest/services/BPRD_Trees/FeatureServer/0',BOS+" AND (spp_com IN ('Empty Pit/Planting Site','Vacant site small','Vacant site medium','Vacant site large'))",'Explicit empty/vacant sites, excluding retired and already scheduled sites.','Open Data Commons PDDL'),
 ('den-tree','0820000','trees','Denver Parks & Recreation','2026 snapshot','partial','https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_PARK_TREEINVENTORY_P/FeatureServer/241',DEN+" AND SPECIES_COMMON IS NOT NULL AND LOWER(SPECIES_COMMON) NOT LIKE '%vacant%' AND LOWER(SPECIES_COMMON) NOT LIKE '%stump%' AND LOWER(SPECIES_COMMON) <> 'test site'",'City-managed tree layer filtered by street, sidewalk, tree lawn and median site designations; excludes known stump/vacancy/test labels. No health test.','Denver Open Data Catalog terms'),
 ('den-site','0820000','vacant_sites','Denver Parks & Recreation','2026 snapshot','partial','https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_PARK_TREEINVENTORY_P/FeatureServer/241',DEN+" AND SPECIES_COMMON IN ('_Vacant Site','_Vacant site - new')",'Explicit vacant/new site only; nonplantable sites and stumps excluded.','Denver Open Data Catalog terms'),
 ('aus-tree','4805000','mixed_trees','City of Austin','2020 compilation','partial',ARC+'0L95CJ0VTaxqcmED/arcgis/rest/services/Tree_Inventory/FeatureServer/0',"SPECIES IS NOT NULL AND SPECIES NOT LIKE 'Vacant%' AND SPECIES NOT IN ('Stump','Dead')",'Public inventory as of 2020-03-13 includes streets, parks, schools and other public sites; duplicate records possible. No setting field.','City of Austin Open Data terms'),
 ('aus-site','4805000','mixed_vacant_sites','City of Austin','2020 compilation','partial',ARC+'0L95CJ0VTaxqcmED/arcgis/rest/services/Tree_Inventory/FeatureServer/0',"SPECIES LIKE 'Vacant%'",'Published Vacant species/site codes; cannot isolate public ROW from other public planting sites.','City of Austin Open Data terms'),
 ('pdx','4159000','trees','Portland Parks & Recreation','2022–2024','partial',ARC+'quVN97tn06YNGj9s/ArcGIS/rest/services/Street_Tree_Inventory_Second_Edition_2024/FeatureServer/297','1=1','2022–24 inventory of street trees; additional trees in naturalized/unimproved ROW estimated separately. Site dimensions on occupied tree do not mean vacancy. Counts include inventoried standing trees regardless of condition.','City of Portland open GIS access; no separate layer license identified'),
 ('sf','0667000','trees','San Francisco Public Works','2026 snapshot','all streets','https://data.sf.gov/resource/tkzw-k3nq.csv','1=1','Street-tree inventory excludes potential planting sites and empty basins. A separate November 2026 Public Works release on empty sites has no coordinates (records request 26-11056).','Open Data Commons PDDL'),
]

def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')

def get(url, params):
    for attempt in range(5):
        try:
            r=requests.get(url, params=params, timeout=(12,100))
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(2**attempt)

def arc(url, params):
    j=get(url,dict(params,f='json')).json()
    if 'error' in j:
        raise ValueError(j['error'])
    return j

def download(s):
    key,_,_,_,_,_,url,where,*_=s
    file=RAW/(key+'.csv.gz')
    info=RAW/(key+'.json')
    if file.exists() and info.exists():
        if hashlib.sha256(file.read_bytes()).hexdigest() != json.loads(info.read_text())['sha256']:
            raise ValueError('checksum mismatch: '+key)
        meta=json.loads(info.read_text())
        if meta['where']==where and meta['url']==url and meta.get('coordinate_method','columns')==('longitude/latitude with point fallback' if key=='ny-site' else 'columns'):
            return
    # Every acquisition checks actual free space before retrieving the first page.
    print(subprocess.check_output(['df','-h','.'],text=True).strip(),flush=True)
    fs=os.statvfs(ROOT)
    if fs.f_bavail*fs.f_frsize < 10*1024**3+100_000_000:
        raise RuntimeError('insufficient free space')
    start=now()
    soc=url.endswith('.csv')
    if soc:
        count=int(get(url,{'$select':'count(*) AS n','$where':where}).text.splitlines()[1].strip('"'))
        chunk=30000
    else:
        meta=arc(url,{})
        oid=next(f['name'] for f in meta['fields'] if f['type']=='esriFieldTypeOID')
        chunk=min(meta['maxRecordCount'],2000)
        count=arc(url+'/query',{'returnCountOnly':'true','where':where})['count']
    if count*64>70_000_000 or sum(p.stat().st_size for p in RAW.iterdir() if p.is_file())+count*64>760_000_000:
        raise RuntimeError('acquisition exceeds B5 budget')
    def page(offset):
        if soc:
            # Public point fields only; use stable asset id solely for server-side ordering.
            order={'ny-tree':'tree_id','ny-site':'objectid','sf':'treeid'}[key]
            cols='longitude,latitude,location' if key=='ny-site' else 'longitude,latitude'
            res=get(url,{'$select':cols,'$where':where,'$order':order,'$limit':chunk,'$offset':offset})
            rows=[]
            for record in csv.DictReader(io.StringIO(res.text)):
                xy=(record['longitude'],record['latitude'])
                loc=record.get('location','')
                if (not xy[0] or not xy[1]) and loc.startswith('POINT'):
                    xy=tuple(loc.split('(',1)[1].split(')',1)[0].split())
                rows.append(xy)
            return rows
        j=arc(url+'/query',{'where':where,'outFields':oid,'returnGeometry':'true','outSR':4326,'geometryPrecision':7,
                            'orderByFields':oid,'resultOffset':offset,'resultRecordCount':chunk})
        return [(g.get('geometry',{}).get('x'),g.get('geometry',{}).get('y')) for g in j['features']]
    n=0
    tmp=file.with_suffix('.part')
    try:
        with gzip.open(tmp,'wt',newline='') as f,ThreadPoolExecutor(max_workers=4) as pool:
            w=csv.writer(f);w.writerow(['lon','lat'])
            for rows in pool.map(page,range(0,count,chunk)):
                w.writerows(rows);n+=len(rows)
        if n!=count: raise ValueError(f'{key} expected {count}, got {n}')
        tmp.replace(file)
        info.write_text(json.dumps(dict(started=start,finished=now(),n=n,coordinate_method='longitude/latitude with point fallback' if key=='ny-site' else 'columns',bytes=file.stat().st_size,sha256=hashlib.sha256(file.read_bytes()).hexdigest(),url=url,where=where),indent=2)+'\n')
        print(key,n,now(),flush=True)
    finally:
        tmp.unlink(missing_ok=True)

def aggregate(s,tracts):
    key,city,*_=s
    df=pd.read_csv(RAW/(key+'.csv.gz')).apply(pd.to_numeric,errors='coerce')
    d=df[df.lon.between(-180,180)&df.lat.between(-90,90)]
    pts=gpd.GeoDataFrame(geometry=gpd.points_from_xy(d.lon,d.lat),crs=4326,index=d.index)
    joined=pts.sjoin(tracts,how='inner',predicate='intersects')
    duplicates=joined.index.duplicated(keep=False)
    # Deterministic boundary tie-break; never double-count a site.
    joined=joined.sort_values('GEOID').loc[lambda v:~v.index.duplicated()]
    return joined['GEOID'].value_counts(),f'{key}: {len(df)} source rows; {len(df)-len(d)} missing/invalid coordinates; {len(d)-len(joined)} outside study tract geometry; {duplicates.sum()} boundary match rows before deduplication.'

def main():
    RAW.mkdir(exist_ok=True,parents=True)
    requested=set(sys.argv[1:]) or {s[0] for s in SOURCES}
    jobs=[s for s in SOURCES if s[0] in requested]
    if len(jobs)!=len(requested): raise SystemExit('invalid dataset key')
    with ThreadPoolExecutor(max_workers=3) as pool:
        for f in as_completed([pool.submit(download,s) for s in jobs]):
            try:f.result()
            except Exception as e:print('Incomplete source:',e,file=sys.stderr,flush=True)
    if sys.argv[1:]: return
    keys=pd.read_csv(ROOT/'docs/tasks/study_tracts.csv',dtype=str)
    study=keys[keys.city_geoid.isin(s[1] for s in SOURCES)].copy()
    polygons=gpd.read_file(tract_path(),columns=['GEOID'],engine='pyogrio').to_crs(4326)
    data=[];audit=[];manifest=['# B5 municipal tree inventory extracts','', 'Retrieved by Codex Desktop / unknown (not shown by tool). The gzip CSV files contain only selected coordinates; the class is fixed by the query for each file. Source access times and checksums follow. JSON files contain per-extract request/provenance metadata. Municipal terms apply.']
    for city,df in study.groupby('city_geoid'):
        table=df.copy()
        for k in ['trees','vacant_sites','mixed_trees','mixed_vacant_sites']:table['n_'+k]=pd.NA
        src=[s for s in SOURCES if s[1]==city]
        table['inventory_year']=src[0][4]
        table['vacancy_inventory_year']=next((s[4] for s in src if 'vacant' in s[2]),pd.NA)
        table['inventory_coverage']=src[0][5]
        table['source_url']=src[0][6]
        table['vacancy_source_url']=next((s[6] for s in src if 'vacant' in s[2]),pd.NA)
        table['notes']=' '.join(s[8] for s in src)
        gt=polygons[polygons.GEOID.isin(df.tract_geoid)]
        if len(gt)!=len(df): raise ValueError('missing/duplicated geometry '+city)
        for s in src:
            name=s[0]; ip=RAW/(name+'.json');raw=RAW/(name+'.csv.gz')
            if not ip.exists() or not raw.exists():
                table['notes']+=' '+name+' extract unavailable.';audit.append(name+': unavailable.');continue
            meta=json.loads(ip.read_text())
            if meta['url']!=s[6] or meta['where']!=s[7]:
                table['notes']+=' '+name+' matching source query unavailable.'
                audit.append(name+': stale source cache excluded.');continue
            series,diag=aggregate(s,gt)
            table['n_'+s[2]]=df.tract_geoid.map(series).fillna(0).astype('Int64')
            audit.append(diag)
            manifest.extend(['',f'## {name} — {s[3]}',f'Source: {s[6]} . Version: {s[4]}. Terms: {s[9]}.',f'Filter: {s[7]}. Scope: {s[8]}',f'{raw.name} | {meta["finished"]} | {meta["bytes"]} bytes | SHA-256 {meta["sha256"]} | retrieved by Codex Desktop / unknown (not shown by tool).',f'{ip.name} | {meta["finished"]} | {ip.stat().st_size} bytes | SHA-256 {hashlib.sha256(ip.read_bytes()).hexdigest()} | retrieved by Codex Desktop / unknown (not shown by tool).',diag])
        data.append(table)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    pd.concat(data).to_csv(OUT,index=False,na_rep='NA')
    (RAW/'MANIFEST.md').write_text('\n'.join(manifest)+'\n')
    print('\n'.join(audit))
if __name__=='__main__':main()
