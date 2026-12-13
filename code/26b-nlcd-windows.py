"""Fetch bounded NLCD windows matching existing Science tiles and record provenance."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import importlib
from pathlib import Path
import struct
import requests
import rasterio
import numpy as np
from rasterio.windows import Window, from_bounds

base = importlib.import_module("20b-observed-canopy-change")
folder = Path("data/external/nlcd_tcc_g_v2023_5")
url = base.SOURCE+"docs/v2023-5/nlcd_tcc_CONUS_2021_v2023-5_wgs84.zip"
methods = base.SOURCE + "docs/TCC_v2023-5_Methods.pdf"

def member():
    with requests.get(url, headers={"Range":"bytes=0-255"}, stream=True, timeout=30) as response:
        assert response.status_code == 206
        b = response.raw.read(256)
    n, e = struct.unpack_from("<HH", b, 26)
    assert b[30:30+n] == f"nlcd_tcc_conus_wgs84_{version}_20210101_20211231.tif".encode()
    assert struct.unpack_from("<H", b, 8)[0] == 0
    size, stored = struct.unpack_from("<QQ", b, 34+n)
    assert size == stored
    return f"/vsisubfile/{30+n+e}_{size},/vsicurl/{url}"

def collect(path):
    for attempt in range(4):
        try:
            return snapshot(path)
        except rio_error:
            if attempt == 3:
                raise

rio_error = rasterio.errors.RasterioIOError

def snapshot(path):
    target = folder/path.name
    if target.exists():
        return
    with rasterio.Env(**base.ENV), rasterio.open(path) as ref, rasterio.open(uri) as ds:
        w = from_bounds(*ref.bounds, transform=ds.transform).round_offsets().round_lengths()
        assert ds.crs == ref.crs and ds.window_transform(w).almost_equals(ref.transform)
        raw = np.full(ref.shape, 255, dtype="uint8")
        blocks = (Window(j,i,min(1024,ref.width-j),min(1024,ref.height-i))
                  for i in range(0,ref.height,1024) for j in range(0,ref.width,1024))
        for block in blocks:
            keep = ref.read(1, window=block) <= 100
            if keep.any():
                win = Window(w.col_off+block.col_off,w.row_off+block.row_off,block.width,block.height)
                v = ds.read(1, window=win)
                raw[block.toslices()] = np.where(keep & (v<=100), v, 255)
        temp = target.with_suffix(".part.tif")
        with rasterio.open(temp, "w", **ref.profile) as output:
            output.write(raw, 1)
            output.update_tags(product=f"NLCD TCC {version}", year=2021, source_url=url)
        temp.replace(target)
        print(target.name, flush=True)

def manifest():
    lines = [f"# USDA Forest Service · NLCD TCC {version}, CONUS 2021",
             "Publisher and methods at "+base.SOURCE,
             "USFS data, verify suitability before use. No warranty. See publisher terms. "
             "For v2023-5 the GEE gee:terms_of_use field permits use without fees or extra permission and requests attribution "
             "(https://earthengine-stac.storage.googleapis.com/catalog/USGS/USGS_NLCD_RELEASES_2023_REL_TCC_v2023-5.json).",
             "Range reads of stored TIFF tiles only, masked to existing valid Science cells. 255 is excluded.",
             "", "|File|Bytes|SHA-256|URL|Access time|Retrieved by|","|---|---:|---|---|---|---|"]
    for f in sorted(folder.iterdir()):
        if f.suffix not in (".tif",".pdf") or ".part." in f.name:
            continue
        stamp = datetime.fromtimestamp(f.stat().st_mtime).astimezone().isoformat()
        lines.append(f"|{f.name}|{f.stat().st_size}|{hashlib.sha256(f.read_bytes()).hexdigest()}|{methods if f.suffix=='.pdf' else url}|{stamp}|Codex Desktop / gpt-6.3-astra|")
    (folder/"MANIFEST.md").write_text("\n".join(lines)+"\n")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--version",choices=["v2023-5","v2025-6"],default="v2023-5")
    version = parser.parse_args().version
    if version == "v2025-6":
        folder = Path("data/external/nlcd_tcc_g_city_windows")
        url = url.replace("v2023-5",version).replace("CONUS","conus")
        methods = methods.replace("v2023-5",version)
    base.space(500_000_000)
    folder.mkdir(exist_ok=True)
    pdf = folder/f"TCC_{version}_Methods.pdf"
    paths = sorted(base.ROOT.glob("*_2021.tif"))
    assert len(paths) == 73
    try:
        if any(not (folder/p.name).exists() for p in paths):
            uri = member()
            with ThreadPoolExecutor(12) as pool:
                list(pool.map(collect,paths))
        if not pdf.exists():
            import subprocess
            tmp = pdf.with_suffix(".tmp")
            subprocess.run(["curl","-fsSL","--retry","4","--retry-all-errors","-o",str(tmp),methods],check=True)
            tmp.replace(pdf)
    finally:
        manifest()
