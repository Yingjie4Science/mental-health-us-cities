"""Build Census block shares from the project root. State checkpoints permit restart."""
import argparse
from contextlib import ExitStack
from datetime import datetime
import gzip
import hashlib
from itertools import zip_longest
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

import numpy as np
import pandas as pd

WORK = Path('docs/tasks/coordination/TPpop')
RAW = Path('data/external/census_2020_pl94171_blocks')
OUT = Path('data/derived/tract_city_pop_share_2020.csv')
LAYOUT = ('https://www2.census.gov/programs-surveys/decennial/2020/technical-documentation/'
          'complete-tech-docs/summary-file/2020Census_PL94_171Redistricting_StatesTechDoc_English.pdf')
BASE = 'https://www2.census.gov/programs-surveys/decennial/2020/data/01-Redistricting_File--PL_94-171'
NAMES = dict(pair.split(':') for pair in (
    'AZ:Arizona CA:California CO:Colorado DC:District_of_Columbia GA:Georgia ID:Idaho IL:Illinois '
    'KS:Kansas LA:Louisiana MA:Massachusetts MD:Maryland MI:Michigan MN:Minnesota MO:Missouri '
    'NC:North_Carolina NE:Nebraska NJ:New_Jersey NM:New_Mexico NV:Nevada NY:New_York OH:Ohio '
    'OR:Oregon PA:Pennsylvania TX:Texas VA:Virginia WA:Washington WI:Wisconsin').split())
KEYS = ['city_geoid', 'tract_geoid']
HEADER = 'tract_geoid,block,place,p1,p3\n'


def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def files(state):
    return [WORK / f'{state}_{suffix}' for suffix in ('blocks.csv.gz', 'totals.csv', 'receipt.txt')]


def process(state, tracts, cities, retriever):
    blocks, totals, receipt = files(state)
    if receipt.exists() and blocks.exists() and totals.exists():
        return
    st = state.lower()
    url = f'{BASE}/{NAMES[state]}/{st}2020.pl.zip'
    head = subprocess.check_output(['curl', '-fsSI', '--retry', '3', url], text=True)
    size = int(next(x.split(':')[1] for x in head.splitlines() if x.lower().startswith('content-length:')))
    subprocess.run(['df', '-h', '.'], check=True)
    if shutil.disk_usage('.').free - size < 10 * 2**30:
        raise RuntimeError('insufficient disk space')
    with tempfile.NamedTemporaryFile(dir=WORK, suffix='.zip') as tmp:
        subprocess.run(['curl', '-fsS', '--retry', '3', '--max-time', '120', '-o', tmp.name, url], check=True)
        stamp = now()
        if Path(tmp.name).stat().st_size != size:
            raise ValueError(f'incomplete download: {state}')
        sha = hashlib.sha256()
        for chunk in iter(lambda: tmp.read(2**20), b''):
            sha.update(chunk)
        parents = []
        sums = [0, 0]
        with ZipFile(tmp.name) as z, ExitStack() as stack, gzip.open(blocks, 'wt') as out:
            streams = [stack.enter_context(z.open(f'{st}{seg}2020.pl')) for seg in ('geo','00001','00002')]
            out.write(HEADER)
            # Figure 2-4 (zero-based): SUMLEV 2, LOGRECNO 7, STATE 12,
            # COUNTY 14, PLACE 29, TRACT 32, BLOCK 34. Segments 01 and
            # 02 have LOGRECNO at 4 and the respective table total at 5.
            # Split only through the last needed field; tail columns are unused.
            for geo, one, two in zip_longest(*streams):
                g = geo.split(b'|', 35)
                p = one.split(b'|', 6)
                a = two.split(b'|', 6)
                if not (g[7] == p[4] == a[4]):
                    raise ValueError('misaligned LOGRECNO')
                level = g[2]
                if level not in (b'040', b'160', b'750'):
                    continue
                total, adult = int(p[5]), int(a[5])
                tract = (g[12] + g[14] + g[32]).decode()
                city = (g[12] + g[29]).decode()
                if level == b'750':
                    sums[0] += total
                    sums[1] += adult
                    if tract in tracts:
                        out.write(f'{tract},{g[34].decode()},{g[29].decode()},{total},{adult}\n')
                elif level == b'040' or city in cities:
                    parents.append([level.decode(), city if level == b'160' else g[12].decode(), total, adult])
        parents.append(['750', next(iter(tracts))[:2], *sums])
        pd.DataFrame(parents, columns=['level','geoid','p1','p3']).to_csv(totals,index=False)
        receipt.write_text(f'| {url} | {stamp} | {size} | {sha.hexdigest()} | {retriever} |\n')
        print(state, sums, flush=True)


def share(numerator, denominator, control, area):
    fallback = denominator.eq(0) & control.gt(0)
    value = numerator.div(denominator.where(denominator.gt(0))).where(denominator.gt(0), 0.)
    return value.mask(fallback, area), fallback


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--retrieved-by', default='unknown (not shown by tool)')
    args = parser.parse_args()
    RAW.mkdir(exist_ok=True, parents=True)
    WORK.mkdir(exist_ok=True, parents=True)
    keys = pd.read_csv('docs/tasks/study_tracts.csv',dtype=str)
    cities = pd.read_csv('docs/tasks/study_cities_73.csv',dtype={'city_geoid':str})
    states = sorted(cities.state.unique())
    manifest = RAW / 'SOURCE.md'
    intro = (f'# U.S. Census Bureau, 2020 P.L. 94-171 state summary files\n\n'
             f'2020 Census, August 2021 redistricting release. Public federal statistical data. '
             f'[Official record layout]({LAYOUT}), Figure 2-4 and chapter 6, segments 01 and 02. '
             'Block fields are tract GEOID, four-digit block, five-digit PLACE, P0010001 and P0030001. '
             'Only blocks of study tracts retained. Each downloaded ZIP is removed after streaming.\n\n'
             '| URL | Access time | Bytes | SHA-256 | Retrieved by |\n|---|---|---:|---|---|\n')
    for state in states:
        ids = set(cities.loc[cities.state.eq(state),'city_geoid'])
        process(state, set(keys.loc[keys.city_geoid.isin(ids),'tract_geoid']), ids, args.retrieved_by)
        manifest.write_text(intro + ''.join(files(s)[2].read_text() for s in states if files(s)[2].exists()))
    b = pd.concat([pd.read_csv(files(s)[0],dtype=dict.fromkeys(['tract_geoid','block','place'],str)) for s in states])
    assert not b.duplicated(['tract_geoid','block']).any()
    b.to_csv(RAW/'study_blocks.csv.gz',index=False)
    b['city_geoid'] = b.tract_geoid.str[:2] + b.place
    counts = ['p1','p3']
    d = keys.join(b.groupby('tract_geoid')[counts].sum().add_suffix('_tract'),on='tract_geoid')
    d = d.join(b.groupby(KEYS)[counts].sum().add_suffix('_city'),on=KEYS)
    d[['p1_city','p3_city']] = d[['p1_city','p3_city']].fillna(0).astype(int)
    old = pd.read_csv(WORK/'before/treeplant_tract_addon.csv',dtype=dict.fromkeys(KEYS,str))
    d = d.merge(old[KEYS+['area_share_in_city','census_pop_whole','adult_pop_whole']],on=KEYS,validate='1:1')
    for label, field, control, result in [('total','p1','census_pop_whole','census_pop'),('adult','p3','adult_pop_whole','adult_pop')]:
        assert d[field+'_tract'].notna().all()
        ratio, flag = share(d[field+'_city'], d[field+'_tract'], d[control], d.area_share_in_city)
        d['share_'+label], d['area_fallback_'+label] = ratio, flag
        d[result] = ratio * d[control]
        assert ratio.between(0,1).all() and d.groupby('tract_geoid')['share_'+label].sum().max() <= 1+1e-12
    d['pop_share_method'] = np.select([d.area_fallback_total & d.area_fallback_adult,d.area_fallback_total,d.area_fallback_adult],
        ['area_fallback_both','area_fallback_total','area_fallback_adult'],default='census_blocks')
    assert len(d)==len(keys)
    d.to_csv(OUT,index=False)
    totals = pd.concat([pd.read_csv(files(s)[1],dtype={'level':str,'geoid':str}) for s in states])
    totals.to_csv(WORK/'official_totals.csv',index=False)
    groups = {level: group.set_index('geoid')[counts].sort_index() for level,group in totals.groupby('level')}
    assert groups['040'].equals(groups['750'])
    assert set(cities.city_geoid)==set(groups['160'].index)

    with manifest.open('a') as log:
        layout = WORK/'layout.pdf'
        if layout.is_file():
            stamp = datetime.fromtimestamp(layout.stat().st_mtime).astimezone().isoformat(timespec='seconds')
            log.write(f'| {LAYOUT} | {stamp} | {layout.stat().st_size} | '
                      f'{hashlib.sha256(layout.read_bytes()).hexdigest()} | {args.retrieved_by} |\n')
        trimmed = RAW/'study_blocks.csv.gz'
        log.write(f'\nDerived subset: {trimmed.name}, {len(b):,} unique blocks, '
                  f'{trimmed.stat().st_size} bytes, SHA-256 '
                  f'{hashlib.sha256(trimmed.read_bytes()).hexdigest()}.\n')


if __name__ == '__main__':
    main()
