"""Check score calculations, units and missing values."""
import json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent.parent
rows=json.loads((ROOT/'data/processed/scenic_model_features.json').read_text())
config=json.loads((ROOT/'scenic_model_config.json').read_text())
assert abs(sum(config['weights'].values())-1)<1e-12
for r in rows:
    assert 0 <= r['scenic_score'] <= r['score_upper'] <= 100.01
    expected=100*sum(r['components'][k]*w for k,w in config['weights'].items())
    assert abs(r['scenic_score']-expected)<=.0051
    assert 0<=r['tree_fraction']+r['grass_fraction']+r['water_fraction']+r['hard_surface_fraction']<=1.000001
    if r['eligible']:
        assert not r['exclusion_reasons'] and not r['restricted_natural_area']
        assert r['raster_coverage']>=.8 and r['raster_cells']>=50
    if r['relief_m'] is None:
        assert r['elevation_samples']<5 and r['components']['terrain']==0
        assert abs(r['score_upper']-r['scenic_score']-20)<.011
    else:
        assert r['elevation_samples']>=5 and r['relief_m']>=0
    assert -74.3<r['longitude']<-73.6 and 40.45<r['latitude']<40.95
# Check map coverage and public access separately.
assert any(r['eligible'] and not r['mapped'] for r in rows)
source=(ROOT/'analysis/build_scenic_model.py').read_text()
for editorial_input in ['park_views.json','additional_parks.json','editorial_benchmarks.json','scenic_parks.json']:
    assert editorial_input not in source
assert any(r['park_name']=='Prospect Park' and r['eligible'] for r in rows)
print(f'PASS: {len(rows)} measured records; bounded scores, contribution sums, coordinates, missingness, eligibility and input separation.')
