"""Supplement pilot rights of way from ordinance records and documented public street segments."""
import argparse
import gzip
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from importlib import import_module
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

pub = import_module('21b-public-land')
ROOT = pub.ROOT
TIME = lambda: datetime.now().astimezone().isoformat(timespec='seconds')
DEN = 'https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/'
NY = 'https://services5.arcgis.com/GfwWNkhOj9bNBqoJ/arcgis/rest/services/DCM_Street_Center_Line/FeatureServer/0'

def get_source(city, key, title, url, where, fields, bounds, notes, chunk=400):
    folder = ROOT/'data/external'/('task_b_corridor_'+key)
    raw = folder/'geometry.geojsonl.gz'
    if not raw.exists():
        pub.space_check(65_000_000)
        folder.mkdir(parents=True,exist_ok=True)
        # A single range query avoids oversized object-ID URLs. Verify ordered
        # identities against the authoritative matching ID set before publishing.
        common=dict(where=where,geometry=','.join(map(str,bounds)),geometryType='esriGeometryEnvelope',
                    inSR=4326,spatialRel='esriSpatialRelIntersects')
        ids=pub.api(url+'/query',dict(common,f='json',returnIdsOnly='true'))
        oid=ids['objectIdFieldName']
        target=set(ids.get('objectIds') or [])
        size=min(chunk,500)
        def page(offset):
            query=dict(common,f='geojson',outFields=','.join([oid,*fields]),returnGeometry='true',
                       outSR=4326,geometryPrecision=7,orderByFields=oid,resultOffset=offset,resultRecordCount=size)
            return pub.api(url+'/query',query)['features']
        tmp=raw.with_suffix('.tmp')
        seen=set()
        with gzip.open(tmp,'wt',compresslevel=3) as f, ThreadPoolExecutor(max_workers=4) as pool:
            for rows in pool.map(page,range(0,len(target),size)):
                for feature in rows:
                    identity=feature['properties'][oid]
                    if identity in seen:raise ValueError('Duplicate ID in '+key)
                    seen.add(identity)
                    f.write(json.dumps(feature,separators=(',',':'))+'\n')
        if seen!=target:raise ValueError('Inventory count mismatch in '+key)
        tmp.replace(raw)
    info=folder/'receipt.json'
    if not info.exists():
        receipt=dict(publisher=title,url=url,where=where,fields=fields,accessed=TIME(),scope=notes,
                     bytes=raw.stat().st_size,sha256=hashlib.sha256(raw.read_bytes()).hexdigest())
        info.write_text(json.dumps(receipt,indent=2)+'\n')
    else:
        receipt=json.loads(info.read_text())
        if receipt['where']!=where or receipt['fields']!=fields or receipt['sha256']!=hashlib.sha256(raw.read_bytes()).hexdigest():
            raise RuntimeError('Prior download has different provenance: '+str(raw))
    when=receipt['accessed']
    header=[f'# {title} — {key}',url,'Live snapshot. '+pub.TERMS[city], 'Filter: '+where,'Fields: geometry, returned object identifier, '+', '.join(fields),notes]
    for file in (raw,info):
        header.append(f'{file.name} | {when} | {file.stat().st_size} bytes | SHA-256 {hashlib.sha256(file.read_bytes()).hexdigest()} | retrieved by Codex Desktop / unknown (not shown by tool).')
    (folder/'MANIFEST.md').write_text('\n\n'.join(header)+'\n')
    with gzip.open(raw,'rt') as f: features=[json.loads(row) for row in f]
    print(city,key,len(features),flush=True)
    if not features: raise ValueError('No features in '+key)
    return gpd.GeoDataFrame.from_features(features,crs=4326)

def dedications(bounds):
    city='0820000'
    def action(key,path,where):
        return get_source(city,'denver_'+key,'Denver City Surveyor, ordinance ROW records',DEN+path,where,[],bounds,
            'Source: https://www.denvergov.org/Government/Agencies-Departments-Offices/Agencies-Departments-Offices-Directory/Department-of-Transportation-and-Infrastructure/Programs-Services/Right-of-Way-Survey . The supplemental ordinance layers mainly cover post-1996 acquisitions and disposals. Historical linen records are incomplete.')
    with ThreadPoolExecutor(3) as pool:
        jobs=[pool.submit(action,*params) for params in [
            ('dedications','ODC_ENG_SRVDEDICATION_A/FeatureServer/42',"UPPER(ACTION) IN ('DEDICATION','ROW DEDICATION')"),
            ('vacations','ODC_ENG_SRVVACATION_A/FeatureServer/57','1=1'),
            ('vacations_in_dedications','ODC_ENG_SRVDEDICATION_A/FeatureServer/42',"UPPER(ACTION) = 'VACATION'")]]
        positives,vacations,other_vacations=[job.result() for job in jobs]
    positives=pub.polygon_frame(positives)[['geometry']]
    exclusions=pub.polygon_frame(pd.concat([vacations,other_vacations],ignore_index=True))[['geometry']]
    clean=positives.overlay(exclusions,how='difference',keep_geom_type=True)
    # Overlapping deed actions must occupy land only once.
    geom=clean.to_crs(5070).geometry.union_all()
    unique=gpd.GeoDataFrame(geometry=[geom],crs=5070).explode(index_parts=False).reset_index(drop=True)
    return unique,'Denver City Surveyor: ordinance dedications minus all recorded vacation footprints'

def new_york(bounds):
    g=get_source('3651000','nyc_cco','NYC Department of City Planning',NY,
        "CCO_ST = 'Y' AND Build_Status = 'Improved' AND Paper_ST = 'N' AND Feat_status IN ('City_St','Way_on_record')",
        ['Streetwidth'],bounds,'CCO means a dedication making the street eligible for public use and capital improvements. Retain physically improved, non-paper, extant city streets or ways on record with a single numeric mapped width. Approximate width, width ranges and variable-width records are excluded. See https://s-media.nyc.gov/agencies/dcp/assets/files/pdf/data-tools/bytes/dcm_street_centerline.pdf .')
    width=g['Streetwidth'].fillna('').str.strip()
    good=width.str.fullmatch(r'\d+(?:\.\d+)?') & pd.to_numeric(width,errors='coerce').gt(0)
    g=g.loc[good].to_crs(2263).copy()
    g.geometry=g.geometry.buffer(width.loc[good].astype(float)/2,cap_style='flat',join_style='round')
    return g,'NYC DCP: CCO public dedication; improved street, recorded single ROW width; approximate geometry'

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--cities',nargs='+',choices=['0820000','3651000'],default=['0820000','3651000'])
    cities=parser.parse_args().cities
    bounds=pub.envelopes()
    def run(city):
        g,source=(dedications if city=='0820000' else new_york)(bounds[city])
        g=g.to_crs(5070)[['geometry']].copy()
        if g.empty or not g.is_valid.all() or not g.geom_type.isin(['MultiPolygon','Polygon']).all():raise ValueError('Invalid output '+city)
        g['source']=source
        g['ownership_class']=g['public_class']='public_row'
        dest=pub.DERIVED/f'{city}_row.gpkg'
        temp=dest.with_name(f'{city}_row.pending.gpkg')
        g.to_file(temp,layer='public_row',index=False)
        temp.replace(dest)
        print(TIME(),city,len(g),g.geometry.union_all().area/1e6,'unique km2 before study clipping',flush=True)
    with ThreadPoolExecutor(2) as pool:list(pool.map(run,cities))
if __name__=='__main__':main()
