import re
import unicodedata


def search_key(text):
    text = unicodedata.normalize('NFKD', text.casefold())
    return re.sub(r'[^a-z0-9]', '', text)


def recommend(parks, chosen_views, borough, search, match_all=False):
    results = parks.copy()
    if borough != 'All boroughs':
        results = results[results['borough'] == borough]
    query = search_key(search)
    if query:
        results = results[results['park_name'].map(search_key).str.contains(query, regex=False)]
    results['match_count'] = results['view_tags'].apply(
        lambda tags: len(set(chosen_views) & set(tags))
    )
    if chosen_views:
        minimum = len(set(chosen_views)) if match_all else 1
        results = results[results['match_count'] >= minimum]
    return results.sort_values(['match_count', 'park_name'], ascending=[False, True])
