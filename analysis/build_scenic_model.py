"""Calculate landscape features and scores from the map data."""
import json
from pathlib import Path
import re
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import shape, mapping
from shapely import make_valid
import rasterio
from rasterio.mask import mask
from rasterio.features import geometry_mask

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / 'data/raw/scenic_model'
OUT = ROOT / 'data/processed'
CONFIG = json.loads((ROOT / 'scenic_model_config.json').read_text())
T = CONFIG['thresholds']


def read_layer(name, geometry, crs=4326):
    rows = json.loads((RAW / f'{name}.json').read_text())
    rows = [r for r in rows if r.get(geometry)]
    return gpd.GeoDataFrame([{k:v for k,v in r.items() if k != geometry} for r in rows],
                           geometry=[make_valid(shape(r[geometry])) for r in rows], crs=crs).to_crs(2263)


def park_boundaries():
    p = gpd.read_file(ROOT / 'data/raw/Parks_Properties_20261126.geojson').to_crs(2263)
    p = p[p['retired'].astype(str).str.lower() != 'true'].copy()
    p['geometry'] = p.geometry.make_valid()
    p['park_name'] = p['signname'].fillna(p['name311']).fillna('Unnamed property')
    # Acquisitions and similarly named sub-properties are not separate destinations.
    p['group'] = p['borough'] + ':' + p['park_name'].str.casefold().str.replace(r'[^a-z0-9]', '', regex=True)
    p['member_id'] = p['gispropnum'].fillna(p['omppropid'])
    grouped = p.dissolve(by='group', aggfunc={'park_name':'first', 'borough':'first',
        'member_id':lambda v:sorted(set(v.dropna())), 'location':'first',
        'typecategory':lambda v:sorted(set(v.dropna())), 'mapped':lambda v:any(v.astype(str).str.lower()=='true')}).reset_index()
    grouped['park_id'] = grouped['member_id'].apply(lambda v:v[0])
    grouped['eligible_type'] = grouped['typecategory'].apply(lambda v: bool(set(v) & set(CONFIG['eligible_types'])))
    return grouped


def intersecting(layer, geometry):
    return layer.iloc[layer.sindex.query(geometry, predicate='intersects')]


def measure():
    parks = park_boundaries()
    natural = read_layer('natural_areas','shape1')
    trails = read_layer('trails','shape')
    monuments = read_layer('monuments','shape')
    # Count active outdoor monuments only.
    monuments = monuments[(monuments.extant=='Y') & (monuments.featurestatus=='Active')].copy()
    interior = monuments['location'].fillna('').str.contains(r'office|floor|interior|inside|storage|warehouse',case=False,regex=True)
    monuments = monuments[~interior]
    landmarks = read_layer('scenic_landmarks','the_geom',2263)
    landmarks = landmarks[(landmarks.current_=='Yes') & (landmarks.status=='DESIGNATED') & (landmarks.last_actio=='DESIGNATED')]
    elevation = read_layer('elevation','the_geom')
    elevation['elevation'] = pd.to_numeric(elevation['elevation'],errors='coerce') * .3048006096
    elevation = elevation[elevation.elevation.between(-10,150)]
    hydro = read_layer('hydrography','the_geom')
    # Hydrography codes: 2600 = lakes/reservoirs, 2610 = ponds.
    lakes = hydro[hydro.feat_code.isin(['2600','2610'])]
    measured=[]
    with rasterio.open(RAW / 'landcover_2021_overview.tif') as raster:
        for _, p in parks.iterrows():
            geom=p.geometry
            if geom.is_empty: continue
            image, transform = mask(raster,[mapping(geom)],crop=True,filled=False)
            inside = geometry_mask([mapping(geom)],out_shape=image.shape[1:],transform=transform,invert=True)
            cells=image.compressed()
            valid=cells[(cells>=1)&(cells<=8)]
            coverage=len(valid)/max(int(inside.sum()),1)
            shares=np.array([(valid==i).mean() if len(valid) else 0 for i in range(1,9)])
            tree, grass, bare, water = shares[:4]
            natural_shares=np.array([tree,grass,water])
            total=natural_shares.sum()
            proportions=natural_shares[natural_shares>0]/max(total,1e-9)
            mix=float(-(proportions*np.log(proportions)).sum()/np.log(3)*min(total/.8,1))
            pts=intersecting(elevation,geom)
            z=pts.elevation.dropna().to_numpy()
            relief=float(np.percentile(z,90)-np.percentile(z,10)) if len(z)>=T['min_elevation_samples'] else None
            land=intersecting(landmarks,geom)
            landmark_area=land.geometry.intersection(geom).union_all().area if len(land) else 0
            designated=landmark_area/max(geom.area,1) >= .05
            mons=intersecting(monuments,geom)
            mon_count=mons['number'].nunique()
            tr=intersecting(trails,geom)
            trail_m=float(tr.geometry.intersection(geom).union_all().length*.3048006096) if len(tr) else 0
            areas=intersecting(natural,geom)
            # Access restrictions apply only when restricted natural areas cover most of the park.
            closed=areas[areas['accessible_to_public']==False]
            closed_area=closed.geometry.intersection(geom).union_all().area if len(closed) else 0
            restricted=closed_area/max(geom.area,1)>.5
            pond=intersecting(lakes,geom)
            pond_area=pond.geometry.intersection(geom).union_all().area*.0929034116 if len(pond) else 0
            components={'vegetation':min((tree+grass)/T['vegetation_full'],1),
                'landscape_mix':mix, 'terrain':min(relief/T['terrain_full_m'],1) if relief is not None else 0,
                'designed_features':max(float(designated),min(mon_count/T['monuments_full'],1)),
                'nature_trails':min(trail_m/T['trail_full_m'],1)}
            score=sum(components[k]*w for k,w in CONFIG['weights'].items())*100
            good_raster=coverage>=T['min_raster_coverage'] and len(valid)>=T['min_raster_cells']
            in_scope = p.eligible_type or (CONFIG.get('include_designated_landscapes', False) and designated)
            eligible=bool(in_scope and not restricted and good_raster)
            tags=[]
            if tree>=.3:tags.append('Wooded scenery')
            if grass>=.2:tags.append('Lawns & shrubs')
            if pond_area>=100:tags.append('Lakes & ponds')
            if relief is not None and relief>=10:tags.append('Varied terrain')
            if designated:tags.append('Historic landscapes')
            if mon_count:tags.append('Sculptures & monuments')
            if trail_m>=100:tags.append('Nature trails')
            center=gpd.GeoSeries([geom.representative_point()],crs=2263).to_crs(4326).iloc[0]
            reasons=[]
            if tree>=.3:reasons.append(f'{tree:.0%} tree canopy in the 2021 land-cover map')
            if grass>=.2:reasons.append(f'{grass:.0%} grass/shrub cover in the 2021 land-cover map')
            if pond_area>=100:reasons.append('mapped lake or pond within the park')
            if relief is not None and relief>=10:reasons.append(f'{relief:.0f} m of elevation variation among mapped points')
            if designated:reasons.append('overlaps a designated NYC scenic landscape')
            if mon_count:reasons.append(f'{mon_count} mapped outdoor monument(s)')
            if trail_m>=100:reasons.append(f'{trail_m/1000:.1f} km of mapped nature trails')
            measured.append({'park_id':p.park_id,'member_ids':p.member_id,'park_name':p.park_name,
                'borough':{'M':'Manhattan','B':'Brooklyn','Q':'Queens','X':'Bronx','R':'Staten Island'}.get(p.borough,p.borough),
                'location':p.location,'latitude':center.y,'longitude':center.x,'property_types':p.typecategory,
                'eligible':eligible,'exclusion_reasons': ([] if in_scope else ['Property category outside park scope']) + (['Majority overlaps a restricted natural area'] if restricted else []) + ([] if good_raster else ['Insufficient land-cover coverage']), 'restricted_natural_area':bool(restricted),'mapped':bool(p.mapped),
                'raster_cells':len(valid),'raster_coverage':coverage,'tree_fraction':tree,'grass_fraction':grass,
                'water_fraction':water,'hard_surface_fraction':float(shares[4:].sum()),'elevation_samples':len(z),
                'relief_m':relief,'scenic_designation':bool(designated),'monument_count':int(mon_count),
                'trail_m':trail_m,'pond_area_m2':pond_area,'components':components,'scenic_score':round(score,2),
                'score_upper':round(score+(100*CONFIG['weights']['terrain'] if relief is None else 0),2),
                'view_tags':tags,'data_reasons':reasons,'area_acres':geom.area/43560})
    return measured


if __name__=='__main__':
    records=measure()
    (OUT/'scenic_model_features.json').write_text(json.dumps(records,indent=2))
    flat=pd.json_normalize(records)
    flat.to_csv(OUT/'scenic_model_features.csv',index=False)
    eligible=flat[flat.eligible].sort_values(['scenic_score','park_name'],ascending=[False,True])
    print(f'{len(records)} properties grouped; {len(eligible)} eligible destinations')
    print(eligible[['park_name','borough','scenic_score','relief_m','tree_fraction','grass_fraction']].head(25).to_string(index=False))
