"""Verify DOI registrations and print full reference metadata, without saving raw responses.

Usage: python code/28b-check-dois.py DOI [DOI ...]
Exits 1 if any DOI fails, 2 if none are given.
"""
import requests,sys,time
from concurrent.futures import ThreadPoolExecutor

def check(doi):
    for i in range(3):
        try:
            res=requests.get("https://api.crossref.org/works/"+doi,timeout=18)
            res.raise_for_status()
            m=res.json()["message"]
            assert m["DOI"].lower()==doi.lower()
            authors=", ".join(a.get("family","")+" "+a.get("given","") for a in m.get("author",[]))
            return True,f'{authors} ({m["issued"]["date-parts"][0][0]}). [{m["title"][0]}](https://doi.org/{doi}). {m["container-title"][0]} {m.get("volume","")} {m.get("page",m.get("article-number",""))}.'
        except Exception as exc:
            if i==2:return False,f'{doi} ERROR {exc}'
            time.sleep(1)

if __name__=="__main__":
    dois=sys.argv[1:]
    if not dois:
        print(__doc__.strip(),file=sys.stderr)
        sys.exit(2)
    failed=0
    with ThreadPoolExecutor(5) as pool:
        for ok,ref in pool.map(check,dois):
            print(ref,flush=True)
            failed+=not ok
    if failed:
        print(f"{failed} of {len(dois)} DOI checks failed",file=sys.stderr)
        sys.exit(1)
