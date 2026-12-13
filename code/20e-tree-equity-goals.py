"""Aggregate official 2026 block-group fields over their urban land area."""
from importlib import import_module
import zipfile
import pandas as pd
h=import_module("22_funding_io")
u="https://tes-app-data-share.s3.amazonaws.com/2026/national/national_csv.zip"
folder="american_forests_tes_2026"
p=h.snapshot(folder,"national_csv.zip",u,40_000_000)
day=h.manifest(folder,"American Forests","Tree Equity Score National Explorer CSV","2026 national; object modified December 1, 2026",
    "Copyright American Forests. Website terms at https://www.treeequityscore.org/privacy ; separate unrestricted redistribution licence not verified",
    [(p.name,u)],"Official download selector: https://www.treeequityscore.org/methodology?tab=data-download . Archive contains field definitions. National zip estimated 30.2 MB by HEAD.")
from datetime import datetime
manifest_path=h.RAW/folder/"MANIFEST.md"
file_time=datetime.fromtimestamp(getattr(p.stat(),"st_birthtime",p.stat().st_mtime)).astimezone().isoformat(timespec="seconds")
with manifest_path.open("a") as manifest_file:
    manifest_file.write(f"\n{p.name} | access time (local snapshot): {file_time} | retrieved by: Codex Desktop / unknown (not shown by tool)\n")
with zipfile.ZipFile(p) as z:
    d=pd.read_csv(z.open("national_tes.csv"),dtype={"GEOID":str},usecols=["GEOID","tc_goal","treecanopy","tes","priority_i","ej_disadva","land_area"])
assert d.GEOID.is_unique and d.GEOID.str.fullmatch(r"\d{12}").all()
t=pd.read_csv(h.TRACTS,dtype=str)
d["tract_geoid"]=d.GEOID.str[:11]
x=t.merge(d,on="tract_geoid")
fields={"tes_canopy_goal_pct":("tc_goal",100),"tes_canopy_pct":("treecanopy",100),"tes_score":("tes",1),"tes_priority":("priority_i",1)}
for name,(col,factor) in fields.items():
    assert x[col].notna().all()
    x[name]=x[col]*x.land_area*factor
x["ej_designated_area"]=x.ej_disadva.eq("Yes")*x.land_area
for keys,name in [(["city_geoid","tract_geoid"],"tract_tree_equity_goals"),(["city_geoid"],"city_tree_equity_goals")]:
    g=x.groupby(keys)
    f=g[list(fields)+["land_area","ej_designated_area"]].sum()
    f["n_block_groups"]=g.size()
    f["ej_flagged_share"]=f.ej_designated_area/f.land_area
    for col in fields:f[col]=f[col]/f.land_area
    f=t[keys].drop_duplicates().merge(f.drop(columns="ej_designated_area").reset_index(),on=keys,how="left")
    f["n_block_groups"]=f.n_block_groups.fillna(0).astype(int)
    f["notes"]=f.n_block_groups.eq(0).map({True:"No covered TES urban block group.",False:"Covered urban block groups of study tracts; whole block groups, including at place boundaries."})
    f["weighting"]="TES land_area";f["source"]=u;f["date_accessed"]=day
    defs={k:("string","GEOID","Study geography",str(h.TRACTS)) for k in keys}
    for k,(col,scale) in fields.items():defs[k]=("number","%" if scale==100 else "index","Land-area weighted mean of "+col,"national_tes.csv "+col)
    defs.update(land_area=("number","km²","Covered block-group land area","land_area"),n_block_groups=("integer","block groups","Covered distinct block groups","GEOID"),
        ej_flagged_share=("number","fraction","Area with affirmative source flag; blank source records lack affirmative designation","ej_disadva"),
        notes=("string","—","Coverage limitations","join"),weighting=("string","—","Averaging weight","land_area"),source=("string","URL","Primary archive","American Forests"),date_accessed=("date","day","Acquisition date","manifest"))
    h.table(name,f,defs);print(name,len(f),f.tes_score.count())
