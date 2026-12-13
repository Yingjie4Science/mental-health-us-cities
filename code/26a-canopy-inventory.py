"""Read the delivered model rasters, recording their identities without editing them."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime
import hashlib
import importlib
import pandas as pd
import numpy as np
import rasterio

root = importlib.import_module("20b-observed-canopy-change").shared() / "City500"
out = Path("data/derived")
keys = pd.read_csv("docs/tasks/study_tracts.csv", dtype=str)
def tree(city):
    return root / f"City_Folder_By_Num/City/{city}/treecover_{city}.tif"

def inspect(city):
    path = tree(city)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with rasterio.Env(GDAL_PAM_ENABLED="NO"), rasterio.open(path) as ds:
        x = ds.read(1)
        v = x[x <= 100]
        print(city, v.min(), v.max(), flush=True)
        return dict(city_geoid=city, path=str(path.relative_to(root)), sha256=digest,
                    modified=datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(),
                    bytes=path.stat().st_size, crs=ds.crs.to_wkt(), transform=str(tuple(ds.transform)),
                    dtype=ds.dtypes[0], nodata=ds.nodata, bands=ds.count, description=ds.descriptions[0],
                    minimum=v.min(), maximum=v.max(), zeros=(x==0).sum(), ones=(x==1).sum(),
                    invalid=(x>100).sum(), tags=str(ds.tags()))
if __name__ == "__main__":
    with ThreadPoolExecutor(10) as pool:
        inventory = pd.DataFrame(pool.map(inspect, keys.city_geoid.unique()))
    inventory.to_csv(out/"canopy_g_inventory.csv", index=False, na_rep="NA")
