"""Check park coverage of human beauty votes; not used by the ranking model.

Streams the authors' cleaned release; saves only park-level coverage, no images
or voter identifiers. This takes a ~481 MB network transfer.
"""
import json
from pathlib import Path
import geopandas as gpd
import pandas as pd
import requests
from build_scenic_model import park_boundaries

ROOT=Path(__file__).resolve().parent.parent

def audit():
    parts=[];total=0;comparisons=0
    with requests.get('https://ndownloader.figshare.com/files/21739137', stream=True, timeout=180) as response:
        response.raise_for_status()
        for chunk in pd.read_csv(response.raw,chunksize=50000):
            total+=len(chunk)
            chunk=chunk[chunk.study_question=='more beautiful']
            comparisons+=int(((chunk.place_name_left=='New York')|(chunk.place_name_right=='New York')).sum())
            for side in ['left','right']:
                selected=chunk[chunk['place_name_'+side]=='New York']
                # The cleaned export's lat/long headers are reversed: verify NYC coordinates below.
                parts.append(pd.DataFrame({'image_id':selected[side],
                    'latitude':selected['long_'+side], 'longitude':selected['lat_'+side],
                    'win':(selected.choice==side).astype(float)+.5*(selected.choice=='equal')}))
    points=pd.concat(parts).groupby('image_id').agg(latitude=('latitude','first'),
        longitude=('longitude','first'),votes=('win','count'),wins=('win','sum')).reset_index()
    assert points.latitude.between(40,42).all() and points.longitude.between(-75,-72).all()
    points['win_fraction']=points.wins/points.votes
    geo=gpd.GeoDataFrame(points, geometry=gpd.points_from_xy(points.longitude,points.latitude),crs=4326).to_crs(2263)
    parks=park_boundaries()
    matches=gpd.sjoin(geo,parks[['park_id','park_name','geometry']],predicate='within')
    coverage=matches.groupby(['park_id','park_name']).agg(sampled_locations=('image_id','nunique'),
        total_votes=('votes','sum'),mean_win_fraction=('win_fraction','mean')).sort_values('sampled_locations',ascending=False)
    coverage.to_csv(ROOT/'data/validation/placepulse_park_coverage.csv')
    print(json.dumps({'total_comparisons':total,'nyc_beauty_comparisons':comparisons,
        'nyc_locations':len(points),'inside_parks':matches.image_id.nunique(),
        'parks':len(coverage),'parks_with_3_locations':int((coverage.sampled_locations>=3).sum())},indent=2))
    print('Coverage audit only. Raw win fractions are not calibrated beauty scores.')

if __name__=='__main__':audit()
