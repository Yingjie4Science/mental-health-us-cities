"""Retrieve fixed Task D inputs. Run from project root in the invest environment."""
from pathlib import Path
from datetime import datetime
import hashlib
import subprocess
import shutil
import requests

ROOT = Path("data/external")
SAM = "https://www.samhsa.gov/data/sites/default/files/reports/"
ACS = "https://www2.census.gov/programs-surveys/acs/summary_file/2022/table-based-SF/data/5YRData/"

def fetch(folder, publisher, title, url, filename, limit, terms, upstream=None, dbf=False):
    directory = ROOT / folder
    directory.mkdir(exist_ok=True)
    target = directory / filename
    manifest = directory / "MANIFEST.md"
    if target.exists():
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if digest not in manifest.read_text():
            raise ValueError(f"Checksum mismatch for {target}")
        return
    subprocess.run(["df","-h","."], check=True)
    if shutil.disk_usage(".").free - limit < 10 * 1024**3:
        raise RuntimeError("Insufficient free space")
    session = requests.Session()
    from urllib3.util.retry import Retry
    retry = Retry(total=6, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504))
    session.mount("https://", requests.adapters.HTTPAdapter(max_retries=retry))
    import os
    headers = {"Range": "bytes=0-114600"} if dbf else {}
    with session.get(url, headers=headers, stream=True, timeout=(30,120)) as response:
        response.raise_for_status()
        tmp = target.with_suffix(f".{os.getpid()}.part")
        try:
            with tmp.open("wb") as out:
                for chunk in response.iter_content(2**18):
                    out.write(chunk)
                    if out.tell() > limit:
                        raise ValueError("Download exceeded size estimate")
            if dbf:
                # First ZIP member is a deflated DBF. Verify its name, length and CRC.
                import struct, zlib
                data=tmp.read_bytes()
                sig,version,flags,method,tm,dt,crc,nbytes,size,nlen,xlen=struct.unpack("<4s5H3I2H",data[:30])
                assert sig==b"PK\x03\x04" and method==8 and data[30:30+nlen].decode()==filename
                offset=30+nlen+xlen
                payload=zlib.decompress(data[offset:offset+nbytes],-15)
                assert len(payload)==size and zlib.crc32(payload)==crc
                tmp.write_bytes(payload)
            if filename.endswith(".zip"):
                import zipfile
                with zipfile.ZipFile(tmp) as archive:
                    if archive.testzip():
                        raise ValueError("Damaged archive")
            if not filename.endswith(".htm") and tmp.read_bytes()[:60].lower().lstrip().startswith((b'<html', b'<!doctype')):
                raise ValueError("Unexpected HTML")
            tmp.rename(target)
        finally:
            tmp.unlink(missing_ok=True)
    with manifest.open("a") as out:
        out.write(f"\n## {filename}\n\nPublisher: {publisher}\n\nTitle/version: {title}\n\nSource: {upstream or url}\n\nRetrieved URL: {url}\n\nAccessed: {datetime.now().astimezone().isoformat(timespec='seconds')}\n\nRetrieved by: Codex Desktop / {os.environ.get('TASK_D_RETRIEVER_MODEL', 'unknown (not shown by tool)')}\n\nTerms: {terms}\n\nBytes: {target.stat().st_size}\n\nSHA-256: {hashlib.sha256(target.read_bytes()).hexdigest()}\n")

def main():
    for table in ["b01003","b09001"]:
        name = "acsdt5y2022-"+table+".dat"
        fetch("census_acs_2018_2022_adult_weights","US Census Bureau","2018–2022 ACS five-year detailed tables "+table,ACS+name,name,35*2**20,"Public federal statistics")
    fetch("census_2022_tract_internal_points","US Census Bureau","2022 Census tract gazetteer","https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2022_Gazetteer/2022_Gaz_tracts_national.zip","tracts.zip",5*2**20,"Public federal statistics")
    url=requests.Request("GET","https://data.cdc.gov/resource/yjkw-uj5s.csv",params={"$select":"tractfips,depression_crudeprev,mhlth_crudeprev","$order":"tractfips","$limit":100000}).prepare().url
    fetch("cdc_places_2025_tract_depression_distress","CDC","PLACES GIS-friendly tract 2025, BRFSS 2023",url,"proxies.csv",8*2**20,"Public federal estimates")
    url_2024=url.replace("yjkw-uj5s","k9zj-b28y")
    fetch("cdc_places_2024_tract_depression_distress","CDC","PLACES GIS-friendly tract 2024, BRFSS 2022",url_2024,"proxies.csv",8*2**20,"Public federal estimates")
    url=SAM+"rpt56948/2023-nsduh-sae-sub-percent-tabs-csvs/2023-nsduh-sae-sub-percent-csvs.zip"
    fetch("samhsa_nsduh_substate_estimates_2021_2023","SAMHSA/CBHSQ","2021–2023 substate prevalence tables","https://web.archive.org/web/20260116035118id_/"+url,"tables.zip",2**20,"Public federal release; archived official file",url)
    extra_sources()

def extra_sources():
    fetch("census_state_identifiers_task_d","US Census Bureau","State ANSI/FIPS reference, STATE and STATE_NAME","https://www2.census.gov/geo/docs/reference/state.txt","state.txt",10000,"Public federal statistics")
    fetch("census_national_county_identifiers_task_d","US Census Bureau","2020 national county identifiers","https://www2.census.gov/geo/docs/reference/codes2020/national_county2020.txt","counties.txt",250000,"Public federal statistics")
    fetch("census_county_identifiers_task_d","US Census Bureau","2020 county identifiers, Texas","https://www2.census.gov/geo/docs/reference/codes2020/cou/st48_tx_cou2020.txt","tx.txt",100000,"Public federal statistics")
    defs = SAM + "rpt56947/2023-nsduh-sae-sub-region-defs/2023-nsduh-sae-sub-region-defs.htm"
    fetch("samhsa_nsduh_substate_definitions_2021_2023","SAMHSA/CBHSQ","2021–2023 NSDUH substate region definitions, geographic tables and map descriptions","https://web.archive.org/web/20260213112440id_/"+defs,"definitions.htm",2**20,"Public federal release; archived official file",defs)
    shape=SAM+"rpt56951/2023-sae-sub-region-shape-file/2023-substate-shapefile-metadata.zip"
    fetch("samhsa_nsduh_substate_boundaries_2021_2023","SAMHSA/CBHSQ","2021–2023 substate shapefile, identifier attributes only","https://web.archive.org/web/20260116035125id_/"+shape,"SubstateRegionData212223.dbf",2**20,"Public federal release. First member extracted from archived bytes 0–114600; ZIP CRC verified.",shape,dbf=True)
    cms = "https://data.cms.gov/data-api/v1/mmd-tool/?_source=prev_final_long_fltr12_racecat_all_sexcat_all_23_p&year=23&geography=c&measure=v&condition=14&sexcat=.&agecat=.&dual=.&eligcat=.&racecat=.&fltr=1&_size=5001"
    fetch("cms_mmd_2023_county_depression","CMS","Mapping Medicare Disparities 2023 FFS crude county prevalence, condition 14",cms,"county.json",2*2**20,"Public aggregate federal statistics")
    fetch("gbd_us_2021_state_burden_appendix","US GBD 2021 collaborators","US burden of diseases 1990–2021, Appendix 1, Table S4","https://repository.up.ac.za/server/api/core/bitstreams/0c41f5db-98bc-48f6-979a-4f6b1ba1428f/content","appendix.pdf",45*2**20,"Open author supplement hosted by University of Pretoria; underlying IHME terms apply")
if __name__ == "__main__":
    main()
