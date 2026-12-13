"""Fetch only official mapped ROW geometry and categorical status; no owner names."""
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from pathlib import Path
import argparse
import gzip
import json

import geopandas as gpd

public=import_module("21b-public-land")
SOURCES={
    "1150000":("District DOT","https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/Transportation_WebMercator/FeatureServer/81","1=1","Public space along DC-managed segments; survey-based ROW. https://dcatlas.dcgis.dc.gov/metadata/RightofWayPly.html"),
    "0667000":("San Francisco Public Works, served by SFMTA","https://services.sfmta.com/arcgis/rest/services/ROW/rightofway/MapServer/6","1=1","Published street and intersection ROW polygons; 2014 analysis, approximate. https://data.sf.gov/City-Infrastructure/Right-of-Way-Polygons/a2mg-gwmg/about"),
    "4805000":("Austin GIS","https://services.arcgis.com/0L95CJ0VTaxqcmED/arcgis/rest/services/PLANNINGCADASTRE_right_of_way/FeatureServer/0","UPPER(RIGHT_OF_WAY_STATUS) IN ('DEDICATED','PUBLIC')","Recorded dedicated/public ROW only; cadastral layer under construction. An easement can overlap private underlying title. https://catalog.data.gov/dataset/planningcadastre_right_of_way"),
    "2507000":("Boston GIS","https://gisportal.boston.gov/arcgis/rest/services/Basemaps/basemap_IPS/MapServer/13","poly_type='ROW'","Public ROW only from the unjoined cadastral map. https://www.mass.gov/doc/standard-for-digital-parcels-and-related-data-sets-version-3/download"),
}
def collect(city,bbox):
    title,url,where,notes=SOURCES[city]
    root=Path("data/external")/f"task_b_right_of_way_{city}"
    if city=="2507000": root=root.with_name("task_b_boston_cadastral_right_of_way")
    raw=root/"public_row.geojsonl.gz"
    public.get_features(url,bbox,where,[],raw,chunk={"2507000":8,"4805000":45}.get(city,250))
    public.manifest(root,"Street right of way",title,url,"Snapshot at retrieval","Local agency open access; consult publisher terms before redistribution.",notes+" Filter: "+where+". A recorded easement or street corridor does not establish municipal fee ownership or planting permission.")
    with gzip.open(raw,"rt") as src:rows=[json.loads(l) for l in src]
    if not rows:
        print(city,"No documented features returned",flush=True)
        return
    g=public.polygon_frame(gpd.GeoDataFrame.from_features(rows,crs=4326))[["geometry"]]
    g["public_class"]=g["ownership_class"]="public_row"
    g["source"]=title
    dest=public.DERIVED/f"{city}_row.gpkg"
    tmp=dest.with_name(f"{city}_row.pending.gpkg")
    g.to_file(tmp,layer="public_row",index=False)
    tmp.replace(dest)
    print(city,"ROW polygons",len(g),flush=True)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--cities",nargs="+",default=list(SOURCES),choices=list(SOURCES))
    args=parser.parse_args()
    b=public.envelopes()
    with ThreadPoolExecutor(3) as pool:
        futures={c:pool.submit(collect,c,b[c]) for c in args.cities}
        for c,f in futures.items():
            try:f.result()
            except Exception as exc:print(c,"FAILED",repr(exc),flush=True)
