"""Download the data used in the scenery analysis."""
import hashlib
import json
from pathlib import Path
import tempfile

import rasterio
from rasterio.shutil import copy as copy_raster
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

RAW = Path(__file__).resolve().parent.parent / 'data/raw/scenic_model'
SOURCES = {'natural_areas':'48va-85tp', 'trails':'vjbm-hsyr',
           'monuments':'6rrm-vxj9', 'elevation':'9uxf-ng6q',
           'hydrography':'pjs3-c3z5', 'scenic_landmarks':'qexa-qpj6'}
SESSION = requests.Session()
SESSION.mount('https://', HTTPAdapter(max_retries=Retry(total=4, backoff_factor=1,
              status_forcelist=[429,500,502,503,504])))


def get(url, **kwargs):
    response = SESSION.get(url, timeout=180, **kwargs)
    response.raise_for_status()
    return response


def fetch_table(name, dataset_id):
    target = RAW / f'{name}.json'
    if target.exists():
        print(f'Keeping existing snapshot: {target.name}')
        return
    api = f'https://data.cityofnewyork.us/resource/{dataset_id}.json'
    count = int(get(api, params={'$select':'count(*)'}).json()[0]['count'])
    rows = []
    for offset in range(0, count, 100000):
        rows.extend(get(api, params={'$limit':100000, '$offset':offset, '$order':':id'}).json())
    if len(rows) != count:
        raise ValueError(f'{name}: source changed during download; retry a fresh snapshot')
    metadata = get(f'https://data.cityofnewyork.us/api/views/{dataset_id}.json').json()
    (RAW / f'{name}_metadata.json').write_text(json.dumps(metadata, indent=2))
    partial = target.with_suffix('.partial')
    partial.write_text(json.dumps(rows))
    partial.replace(target)
    print(name, len(rows), 'rows')


def fetch_landcover():
    target = RAW / 'landcover_2021_overview.tif'
    if target.exists():
        print('Keeping existing land-cover overview')
        return
    # Pinned Zenodo version: this byte range includes the TIFF directory and
    # complete factor-16 overview, avoiding the 1.7 GB full-resolution download.
    url = 'https://zenodo.org/api/records/14053441/files/landcover_nyc_2021_6in.tif/content'
    last_byte = 37330558
    with tempfile.TemporaryDirectory() as folder:
        prefix = Path(folder) / 'publisher_prefix.tif'
        with get(url, headers={'Range':f'bytes=0-{last_byte}'}, stream=True) as response:
            if response.status_code != 206 or not response.headers.get('Content-Range','').startswith(f'bytes 0-{last_byte}/'):
                raise ValueError('Publisher no longer serves the expected version/range')
            with prefix.open('wb') as out:
                for block in response.iter_content(1024*1024):
                    out.write(block)
        if prefix.stat().st_size != last_byte+1:
            raise ValueError('Incomplete raster prefix')
        with rasterio.open(prefix, OVERVIEW_LEVEL=3) as src:
            assert src.shape == (20043,19428) and src.crs.to_epsg() == 2263
            copy_raster(src, target.with_suffix('.partial.tif'), driver='GTiff', compress='LZW', tiled=True)
        target.with_suffix('.partial.tif').replace(target)
    record = get('https://zenodo.org/api/records/14053441').json()
    xml = next(f for f in record['files'] if f['key']=='landcover_nyc_2021_6in.tif.xml')
    (RAW/'landcover_2021_metadata.xml').write_bytes(get(xml['links']['self']).content)


if __name__ == '__main__':
    RAW.mkdir(parents=True, exist_ok=True)
    for name, dataset_id in SOURCES.items():
        fetch_table(name, dataset_id)
    fetch_landcover()
    # Save new checksums separately from the original source manifest.
    hashes = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in RAW.iterdir()
              if p.suffix in {'.json','.tif','.xml'} and p.name not in {'manifest.json','download_hashes.json'}}
    (RAW/'download_hashes.json').write_text(json.dumps(hashes, indent=2))
