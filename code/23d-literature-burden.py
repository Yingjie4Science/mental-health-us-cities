"""Extract the open GBD state tables."""
from pathlib import Path
import re
import subprocess
import pandas as pd

out = Path("data/derived")
raw = Path("data/external")
states = pd.read_csv(raw/"census_state_identifiers_task_d/state.txt", sep="|", dtype=str)
study = pd.read_csv("docs/tasks/study_cities_73.csv",dtype=str)
states = states[states.STUSAB.isin(study.state)].set_index("STATE_NAME").STATE
pages = subprocess.check_output(["pdftotext","-layout",str(raw/"gbd_us_2021_state_burden_appendix/appendix.pdf"),"-"]).decode().split("\f")
records = {}
for page_num,page in enumerate(pages,1):
    match = re.search(r"Table S[34]: Cause-specific (YLDs|DALYs) by US state in 2021 and percentage change between 1990 and 2021, (.+)",page)
    if not match:
        continue
    measure,state = match.groups()
    state = state.strip().replace("Washington, DC","District of Columbia")
    if state not in states:
        continue
    lines = page.splitlines()
    matches = [i for i,line in enumerate(lines) if "Depressive disorders" in line]
    assert len(matches)==1,(state,measure)
    i = matches[0]
    values = lines[i-1].split()
    assert len(values)==5 and len(re.findall(r"\([\d.]+–[\d.]+\)",lines[i]))>=3
    key = measure.lower()
    row = records.setdefault(states[state],{})
    row[key] = round(float(values[1])*1e6)
    row[key+"_asr"] = float(values[2])
    row[key+"_page"] = page_num
assert len(records)==len(states) and all(len(r)==6 for r in records.values())
frame = pd.DataFrame.from_dict(records,orient="index").rename_axis("state_fips").reset_index()
frame = frame.assign(year=2021,cause="Depressive disorders",age="All ages",sex="Both",
                     prevalence_number=None,prevalence_rate=None,incidence=None,daly_per_prevalent_case=None,
                     notes="All-age context only. Tables S3/S4 lack age-sex-specific denominators, incidence and MDD.")
frame.to_csv(out/"gbd_depression_state.csv",index=False,na_rep="NA")
