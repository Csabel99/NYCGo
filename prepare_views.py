import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent


def build_catalog():
    # Reuse park IDs and locations.
    parks = pd.read_csv(ROOT / 'data/processed/park_features.csv')
    parks = parks[['park_id', 'park_name', 'borough', 'location', 'latitude', 'longitude']]
    # State, federal and independently operated parks missing from the city export.
    extra = pd.DataFrame(json.loads((ROOT / 'data/additional_parks.json').read_text()))
    parks = pd.concat([parks, extra], ignore_index=True)
    if parks['park_id'].duplicated().any():
        raise ValueError('Park identity IDs must be unique across both sources.')
    views = pd.DataFrame(json.loads((ROOT / 'data/park_views.json').read_text()))
    if views['park_id'].duplicated().any():
        raise ValueError('Each reviewed park must have exactly one view record.')
    catalog = views.merge(parks, on='park_id', how='left', validate='one_to_one', indicator=True)
    if not catalog['_merge'].eq('both').all():
        raise ValueError('A reviewed park ID is missing from park_features.csv.')
    catalog = catalog.drop(columns='_merge')

    # Match official landmark designations by name and borough.
    landmarks = json.loads((ROOT / 'data/raw/scenic_landmarks.json').read_text())
    boroughs = {'MN': 'Manhattan', 'BK': 'Brooklyn', 'BX': 'Bronx',
                'QN': 'Queens', 'SI': 'Staten Island'}
    designated = {
        (r['scen_lm_na'].casefold(), boroughs[r['borough']]): r['lp_number']
        for r in landmarks
        if r.get('current_') == 'Yes' and r.get('status') == 'DESIGNATED'
        and r.get('last_actio') == 'DESIGNATED'
    }
    catalog['landmark_id'] = catalog.apply(
        lambda r: designated.get((r['park_name'].casefold(), r['borough']), ''), axis=1
    )
    allowed_tags = {'Gardens', 'Skyline', 'River views', 'Bridges', 'Lakes & ponds', 'Bay & harbor views',
                    'Elevated views', 'Landmarks', 'Sunset', 'Wetland views'}
    for row in catalog.to_dict('records'):
        if not (-74.3 < row['longitude'] < -73.65 and 40.45 < row['latitude'] < 40.95):
            raise ValueError(f"Missing or invalid NYC coordinates for {row['park_id']}")
        if not row['view_tags'] or not set(row['view_tags']) <= allowed_tags:
            raise ValueError(f"Invalid view tags for {row['park_id']}")
        if not row['sources'] or not row['photo_license'] or not row['photo_author']:
            raise ValueError(f"Missing evidence or photo credit for {row['park_id']}")
        if not (ROOT / row['photo_path']).is_file():
            raise ValueError(f"Missing photo for {row['park_id']}")
    target = ROOT / 'data/processed/scenic_parks.json'
    guides = json.loads(catalog.to_json(orient='records'))
    features = json.loads((ROOT / 'data/processed/scenic_model_features.json').read_text())
    combined = {}
    member_lookup = {}
    for feature in features:
        if not feature['eligible'] or not feature['view_tags']:
            continue
        identity = feature['park_id']
        for member in feature['member_ids']:
            member_lookup[member] = identity
        combined[identity] = {
            **{key: feature[key] for key in ['park_id', 'park_name', 'borough', 'location', 'latitude', 'longitude']},
            'data_tags': feature['view_tags'], 'guide_tags': [],
            'has_data': True, 'has_guide': False, 'data_score': feature['scenic_score'],
            'data_reasons': feature['data_reasons'],
            'view_description': 'Mapped landscape features: ' + ', '.join(feature['view_tags']).lower() + '.',
            'viewpoint': 'Explore the public paths. Map markers show the park location, not a verified entrance or viewpoint.',
            'visit_note': 'Check the official park page for entrances, hours and closures. Landscape data does not guarantee an unobstructed view.',
            'official_url': 'https://nycgovparks.org/parks/' + identity,
            'photo_path': '', 'sources': [],
        }
    additions = ROOT / 'data/park_guide_additions.json'
    if additions.exists():
        identities = {item['park_id']: item for item in features}
        for guide in json.loads(additions.read_text()):
            identity = identities[guide['park_id']]
            guides.append({**{key: identity[key] for key in ['park_id', 'park_name', 'borough', 'location', 'latitude', 'longitude']}, **guide})
    for guide in guides:
        identity = member_lookup.get(guide['park_id'], guide['park_id'])
        base = combined.get(identity, {'data_tags': [], 'has_data': False, 'data_score': 0, 'data_reasons': []})
        combined[identity] = {**base, **guide, 'park_id': identity,
                              'guide_tags': guide['view_tags'], 'has_guide': True}
    for item in combined.values():
        item['view_tags'] = sorted(set(item['data_tags'] + item['guide_tags']))
        item.setdefault('photo_path', '')
    # Publish places with scenery sources and a credited photo.
    ranked = sorted((p for p in combined.values() if p['has_data']),
                    key=lambda p: (-p['data_score'], p['park_name']))
    top_ids = {p['park_id'] for p in ranked[:50]}
    published, review = [], []
    for item in combined.values():
        photo_ready = bool(item.get('photo_path')) and (ROOT / item['photo_path']).is_file()
        evidence_ready = bool(item.get('sources')) and item['has_guide']
        item['data_shortlisted'] = item['park_id'] in top_ids and evidence_ready and photo_ready
        if evidence_ready and photo_ready:
            for field in ['photo_author', 'photo_license', 'photo_license_url', 'photo_source_url']:
                if not item.get(field):
                    raise ValueError(f"Missing {field} for {item['park_id']}")
            published.append(item)
        if item['park_id'] in top_ids:
            review.append({'park_id': item['park_id'], 'park_name': item['park_name'],
                           'data_score': item['data_score'], 'published': item['data_shortlisted'],
                           'status': 'Source-supported scenery and credited photo' if item['data_shortlisted'] else 'Pending scenery/photo review; not a judgment that the park is unattractive',
                           'sources': item.get('sources', [])})
    (ROOT / 'data/validation/top_50_scenery_review.json').write_text(json.dumps(review, indent=2))
    target.write_text(json.dumps(published, indent=2, ensure_ascii=False, allow_nan=False))
    print(f'Published {len(published)} photographed parks, including {sum(p["data_shortlisted"] for p in published)} from the top-50 data shortlist.')



if __name__ == '__main__':
    build_catalog()
