"""Task E source caching, CSV documentation and NLCD planting crosswalk."""
from datetime import datetime
from pathlib import Path
from hashlib import sha256
import os
import re
import shutil
import subprocess
import pandas as pd
import requests

OUT = Path("data/derived")
RAW = Path("data/external")
DATE = "2026-12-12"
NLCD = "https://www.mrlc.gov/data/legends/national-land-cover-database-2011-nlcd2011-legend"
TREG = "https://www.frontiersin.org/journals/sustainable-cities/articles/10.3389/frsc.2022.944823/full"
def fetch(dataset, filename, url, title, terms, cap):
    folder = RAW / dataset
    target = folder / filename
    manifest = folder / "MANIFEST.md"
    if target.exists():
        assert sha256(target.read_bytes()).hexdigest() in manifest.read_text()
        return target
    subprocess.run(["df","-h","."],check=True)
    if shutil.disk_usage(".").free-cap < 10*1024**3:
        raise RuntimeError("Disk reserve")
    with requests.get(url,timeout=90,stream=True) as r:
        r.raise_for_status()
        data=bytearray()
        for piece in r.iter_content(65536):
            data.extend(piece)
            if len(data)>cap: raise ValueError("Exceeded download budget")
    folder.mkdir(exist_ok=True)
    target.write_bytes(data)
    with manifest.open("a") as f:
        f.write(f"\n## {filename}\n\nPublisher, title and version: {title}\n\nSource: {url}\n\nAccessed: {datetime.now().astimezone().isoformat(timespec='seconds')}\n\nRetrieved by: {os.environ.get('TASK_E_TOOL','unknown (not shown by tool)')} / {os.environ.get('TASK_E_MODEL','unknown (not shown by tool)')}\n\nTerms: {terms}\n\nBytes: {len(data)}\n\nSHA-256: {sha256(data).hexdigest()}\n")
    return target

def write(name,frame,definitions):
    frame.to_csv(OUT/(name+".csv"),index=False,na_rep="NA")
    rows=["Column | Type | Unit | Definition | Source","---|---|---|---|---"]
    for col in frame:
        unit,meaning,source=definitions[col]
        typ="string" if pd.api.types.is_string_dtype(frame[col]) else str(frame[col].dtype)
        rows.append(" | ".join([col,typ,unit,meaning,source]))
    (OUT/(name+".md")).write_text("# "+name+"\n\n"+"\n".join(rows)+"\n")

CLASSES=[
(11,"Open Water","areas of open water","water","none","excluded"),
(12,"Perennial Ice/Snow","areas characterized by a perennial cover of ice and/or snow","permanent ice","none","excluded"),
(21,"Developed, Open Space","mostly vegetation in the form of lawn grasses","parks, cemeteries, lawns, road verges","park","main"),
(22,"Developed, Low Intensity","Impervious surfaces account for 20% to 49% percent of total cover","residential yards and verges","yard/street","si"),
(23,"Developed, Medium Intensity","Impervious surfaces account for 50% to 79% of the total cover","developed neighborhoods","street pit","si"),
(24,"Developed, High Intensity","Impervious surfaces account for 80% to 100% of the total cover","dense built blocks","street pit","si"),
(31,"Barren Land (Rock/Sand/Clay)","areas of bedrock, desert pavement, scarps, talus, slides","screened vacant lots; excludes unsuitable quarry, sand and rock","vacant lot","main"),
(41,"Deciduous Forest","areas dominated by trees generally greater than 5 meters tall","existing deciduous canopy","none","excluded"),
(42,"Evergreen Forest","areas dominated by trees generally greater than 5 meters tall","existing evergreen canopy","none","excluded"),
(43,"Mixed Forest","areas dominated by trees generally greater than 5 meters tall","existing mixed canopy","none","excluded"),
(52,"Shrub/Scrub","areas dominated by shrubs","scrub and semi-natural land","natural restoration","main"),
(71,"Grassland/Herbaceous","areas dominated by gramanoid or herbaceous vegetation","open herbaceous land","natural restoration","main"),
(81,"Pasture/Hay","areas of grasses, legumes, or grass-legume mixtures planted for livestock grazing","peri-urban pasture or hay","farmland afforestation","si_upper_bound"),
(82,"Cultivated Crops","areas used for the production of annual crops","peri-urban cropland","farmland afforestation","si_upper_bound"),
(90,"Woody Wetlands","the soil or substrate is periodically saturated with or covered with water","riparian and forested wetlands","riparian planting","si_upper_bound"),
(95,"Emergent Herbaceous Wetlands","perennial herbaceous vegetation accounts for greater than 80% of vegetative cover","emergent marsh","riparian planting","si_upper_bound")]
if __name__=="__main__":
    f=pd.DataFrame(CLASSES,columns=["nlcd","nlcd_name","definition_excerpt","urban_context","setting","analysis_status"])
    f["yard_share"]=f.nlcd.map({22:0.6878})
    f["street_share"]=f.nlcd.map({22:0.3122})
    f["source"]=NLCD
    f["locator"]="Class row keyed by NLCD code (unpaginated)"
    f["date_accessed"]=DATE
    f["notes"]="Task E policy or illustrative urban interpretation; excluded classes have no planting cost."
    f.loc[f.nlcd==22,"notes"]="Scenario shares of added canopy. NYC citywide 68.78% private opportunity (Fig. 4A); complement assigned to street as a two-setting assumption. Neither NLCD-22-specific nor measured yard/street shares. "+TREG
    f.loc[f.nlcd.isin([52,71,90,95]),"notes"]="Conditional on site suitability and ecological review. Native open habitats are not a planting recommendation."
    write("nlcd_planting_setting_crosswalk",f,{c:("fraction" if "share" in c else "text" if c!="nlcd" else "code",d,"MRLC class row; Task E decisions; Treglia Fig. 4A for mix") for c,d in zip(f,["NLCD class code","Official class name","Short official definition excerpt","Possible urban interpretation","Model planting setting","Main/SI eligibility","Assumed yard canopy share in mixed setting","Complementary street share","Official legend URL","Source field","Source review date","Limits and assumptions"])})
