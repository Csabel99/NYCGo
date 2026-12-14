import base64
from html import escape
import json
from math import log2
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from park_recommendations import recommend
from importlib import reload
from transportation import route_view

# Reload route changes without restarting Streamlit.
show_route = reload(route_view).show_route


ROOT = Path(__file__).parent
st.set_page_config(page_title='NYCGo | Explore', page_icon='🌳', layout='wide')
st.html('<style>' + (ROOT / 'styles.css').read_text() + '</style>')


@st.cache_data
def load_parks(catalog_version):
    return pd.DataFrame(json.loads((ROOT / 'data/processed/scenic_parks.json').read_text(encoding='utf-8')))

@st.cache_data
def photo_data(path, photo_version):
    return 'data:image/jpeg;base64,' + base64.b64encode((ROOT / path).read_bytes()).decode()


def photo_credit(park):
    return (f"Photo: {escape(park['photo_author'])} · "
            f"<a href='{escape(park['photo_license_url'], quote=True)}' target='_blank' rel='noopener noreferrer'>"
            f"{escape(park['photo_license'])}</a> · "
            f"<a href='{escape(park['photo_source_url'], quote=True)}' target='_blank' rel='noopener noreferrer'>Original</a>")


def park_photo(park, detail=False):
    path = park.get('photo_path')
    if not path:
        return "<div class='photo-placeholder'>Photo not available yet</div>"
    image = photo_data(path, (ROOT / path).stat().st_mtime_ns)
    css = 'detail-photo' if detail else 'card-photo'
    return f"<img class='{css}' src='{image}' alt='{escape(park.get('photo_description', park['park_name']), quote=True)}'>"


def show_park(park):
    st.html(park_photo(park, detail=True))
    if park.get('photo_path'):
        st.caption(park['photo_description'])
        st.html(f"<div class='photo-credit'>{photo_credit(park)}</div>")
    st.write(park['view_description'])
    for label, detail in [('Where to look', park['viewpoint']),
                          ('Park location', park['location'] + ' · ' + park['borough'])]:
        if detail:
            st.html(f"<section class='park-detail'><h3>{label}</h3><p>{escape(detail)}</p></section>")
    query = f"{park['park_name']}, {park['borough']}, New York City"
    map_url = 'https://www.google.com/maps/search/?' + urlencode({'api': 1, 'query': query})
    left, right = st.columns(2)
    left.link_button('View on Google Maps ↗', map_url, width='stretch')
    right.link_button('Official visitor information ↗', park['official_url'], width='stretch')
    if st.button('Scenic walking routes', key='detail_route_' + park['park_id'], width='stretch'):
        st.session_state.active_dialog = ('route', park['park_id'])
        st.rerun()
    


def clear_filters():
    st.session_state.scenery = []
    st.session_state.borough_filter = 'All boroughs'
    st.session_state.park_search = ''
    st.session_state.match_all = False
    st.session_state.visible_parks = 12


parks = load_parks((ROOT / 'data/processed/scenic_parks.json').stat().st_mtime_ns)
if 'saved_parks' not in st.session_state:
    st.session_state.saved_parks = []

hero = parks.loc[parks['park_id'] == 'Q471'].iloc[0]
background = photo_data(hero['photo_path'], (ROOT / hero['photo_path']).stat().st_mtime_ns)
st.html(f"<style>.stApp {{ background-image: linear-gradient(rgba(18,24,30,.32), rgba(18,24,30,.56)), url('{background}'); }}</style>")
page = st.query_params.get('page', 'parks')
if page not in ['parks', 'saved']:
    page = 'parks'


def navigate(destination):
    st.query_params['page'] = destination


# Keep saved places when switching pages.
with st.container(key='site_nav'):
    brand, links = st.columns([1, 1.4], vertical_alignment='center')
    with brand:
        st.html("<div class='brand'>NYCGo<span>NEW YORK CITY, OUTSIDE.</span></div>")
    with links:
        with st.container(horizontal=True, horizontal_alignment='right', gap='medium'):
            for destination, label in zip(
                    ['parks', 'saved'], ['Explore', 'Saved']):
                st.button(label, key='nav_' + destination, width='content',
                          type='primary' if page == destination else 'tertiary',
                          on_click=navigate, args=(destination,))
saved_only = page == 'saved'
title = 'Saved' if saved_only else 'Go for the view'
st.html(f"<section class='hero'><h1>{title}</h1></section>")
if saved_only:
    chosen, borough, search, match_all = [], 'All boroughs', '', False
    results = recommend(parks, chosen, borough, search, match_all)
    results = results[results['park_id'].isin(st.session_state.saved_parks)]
else:
    with st.container(key='filters'):
        scenery_order = [
            'Skyline', 'Elevated views', 'Sunset', 'Gardens', 'Wooded scenery',
            'Nature trails', 'Lawns & shrubs', 'Varied terrain', 'Historic landscapes',
            'Landmarks', 'Sculptures & monuments', 'Bridges', 'Lakes & ponds',
            'Wetland views', 'River views', 'Bay & harbor views', 'Ocean & beach views',
        ]
        available_tags = [tag for tag in scenery_order
                          if any(tag in tags for tags in parks['view_tags'])]
        first, second, third = st.columns([2.2, 1, 1.3])
        with first:
            chosen = st.multiselect('Views & scenery', available_tags, placeholder='Any scenery', key='scenery')
        with second:
            borough = st.selectbox('Borough', ['All boroughs'] + sorted(parks['borough'].unique()), key='borough_filter')
        with third:
            search = st.text_input('Find a place', placeholder='Try Sunset Park', key='park_search')
        match_all = st.checkbox('Match all selected scenery', key='match_all',
                                help='When off, parks matching any selected scenery are included.')
        st.button('Clear filters', on_click=clear_filters, key='clear_filters')
    results = recommend(parks, chosen, borough, search, match_all)
sort_note = "Best matches first · A–Z for ties" if chosen else "Sorted alphabetically · A–Z"
st.html(f"<div class='results-heading'><h2>{len(results)} {'saved places' if saved_only else 'places to explore'}</h2></div>")
st.caption(sort_note)
if results.empty:
    st.info('No saved places yet. Use Save for later on a place to keep it here.' if saved_only
            else 'No places match these filters. Try another view or borough, or clear the filters.')
else:
    filters = (tuple(chosen), borough, search, saved_only, match_all)
    if st.session_state.get('active_filters') != filters:
        st.session_state.active_filters = filters
        st.session_state.visible_parks = 12
    records = results.head(st.session_state.visible_parks).to_dict('records')
    for start in range(0, len(records), 3):
        columns = st.columns(3, gap='medium')
        for column, park in zip(columns, records[start:start + 3]):
            with column, st.container(border=True, key='card_' + park['park_id']):
                tags = ''.join(f"<span class='tag'>{escape(tag)}</span>" for tag in park['view_tags'])
                st.html(f"""<article class='park-card'>
{park_photo(park)}
{('<details class="photo-credit"><summary>Photo credit</summary>' + photo_credit(park) + '</details>') if park.get('photo_path') else ''}
<div class='card-borough'>{escape(park['borough'])}</div><h3>{escape(park['park_name'])}</h3>
<div class='tags'>{tags}</div>
</article>""")
                if st.button('Take a closer look', key='detail_' + park['park_id'], width='stretch'):
                    st.session_state.active_dialog = ('detail', park['park_id'])
                if st.button('Scenic walking routes', key='route_' + park['park_id'], width='stretch'):
                    st.session_state.active_dialog = ('route', park['park_id'])
                saved = park['park_id'] in st.session_state.saved_parks
                if st.button('Saved ✓' if saved else 'Save for later +', key='save_' + park['park_id'],
                             width='stretch', type='secondary'):
                    if saved:
                        st.session_state.saved_parks.remove(park['park_id'])
                    else:
                        st.session_state.saved_parks.append(park['park_id'])
                    st.rerun()

    if len(results) > len(records):
        st.caption(f'Showing {len(records)} of {len(results)} matching parks.')
        if st.button('Show more places', key='show_more'):
            st.session_state.visible_parks += 12
            st.rerun()

with st.container(key='park_map'):
    st.subheader('See these parks on a map')
    if results.empty:
        st.write('Choose some parks above to see them here.')
    else:
        span = max(results['longitude'].max() - results['longitude'].min(),
                   (results['latitude'].max() - results['latitude'].min()) * 1.4, 0.015)
        zoom = max(8, min(14, log2(180 / span)))
        fig = go.Figure(go.Scattermap(
            lon=results['longitude'], lat=results['latitude'],
            mode='markers', text=results['park_name'],
            customdata=results[['borough']],
            marker=dict(size=14, color='#376e57', opacity=.9),
            hovertemplate='<b>%{text}</b><br>%{customdata[0]}<extra></extra>'
        ))
        fig.update_layout(
            map=dict(style='carto-positron', zoom=zoom,
                     center=dict(lon=(results['longitude'].min() + results['longitude'].max()) / 2,
                                 lat=(results['latitude'].min() + results['latitude'].max()) / 2)),
            margin=dict(l=0, r=0, t=0, b=0), height=480,
            paper_bgcolor='rgba(0,0,0,0)',
            hoverlabel=dict(bgcolor='#f4f5ec', font_color='#263a33'),
            showlegend=False
        )
        st.plotly_chart(fig, width='stretch', theme=None,
                        config={'displayModeBar': False, 'scrollZoom': True})

st.html(f"<footer><span>NYCGo</span><span class='photo-credit'>Background: {photo_credit(hero)} · Cropped to fit.</span></footer>")


def close_dialog():
    st.session_state.pop('active_dialog', None)


# Only one dialog can be open at a time.
active_dialog = st.session_state.get('active_dialog')
if active_dialog:
    kind, park_id = active_dialog
    selected_park = parks.loc[parks['park_id'] == park_id].iloc[0].to_dict()
    title = selected_park['park_name']
    if kind == 'route':
        title += ' · Scenic walking routes'
    st.dialog(title, width='large', on_dismiss=close_dialog)(show_route if kind == 'route' else show_park)(selected_park)
