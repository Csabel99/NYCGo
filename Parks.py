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
from budget_planner import (
    load_activities,
    get_park_activities,
    recommend_parks_for_budget,
)
from importlib import reload
from transportation import route_view

# Reload route changes without restarting Streamlit.
show_route = reload(route_view).show_route


ROOT = Path(__file__).parent
st.set_page_config(page_title='NYCGo | Explore', page_icon='🌳', layout='wide')
st.html('<style>' + (ROOT / 'styles.css').read_text() + '</style>')


@st.cache_data
def load_parks(catalog_version):
    return pd.DataFrame(json.loads((ROOT / 'data/processed/scenic_parks.json').read_text()))


@st.cache_data
def load_nearby(activities_version):
    return load_activities(ROOT / 'data/nearby_activities.json')


@st.cache_data
def photo_data(path, photo_version):
    return 'data:image/jpeg;base64,' + base64.b64encode((ROOT / path).read_bytes()).decode()


def photo_credit(park):
    return (f"Photo: {escape(park['photo_author'])} · "
            f"<a href='{escape(park['photo_license_url'], quote=True)}' target='_blank' rel='noopener noreferrer'>"
            f"{escape(park['photo_license'])}</a> · "
            f"<a href='{escape(park['photo_source_url'], quote=True)}' target='_blank' rel='noopener noreferrer'>Original</a>")


def activity_card_html(act, index=None):
    prefix = f"{index}. " if index is not None else ""
    src_url = act.get('source_url', '')
    src_title = act.get('source_title', 'Reference')
    source_link = (
        f"<div class='photo-credit'>Source: "
        f"<a href='{escape(src_url, quote=True)}' target='_blank' rel='noopener noreferrer'>"
        f"{escape(src_title)} ↗</a></div>"
        if src_url else ""
    )
    return (
        f"<div class='activity-row'>"
        f"<strong>{prefix}{escape(act['title'])}</strong> "
        f"<span class='tag'>{escape(act['category'])}</span> "
        f"<span class='tag'>{escape(act['cost_label'])} · {act['duration_mins']} min + {act['walk_mins']} min walk</span>"
        f"<p>{escape(act['description'])}</p>"
        f"{source_link}"
        f"</div>"
    )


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

    # Nearby activities & quick budget planner inside dialog
    st.html("<section class='park-detail'><h3>Nearby activities &amp; budget check</h3></section>")
    b_col1, b_col2 = st.columns([2, 1], vertical_alignment='center')
    with b_col1:
        quick_budget = st.slider(
            'Your budget for this outing ($)',
            min_value=0, max_value=150, value=25, step=5,
            key='dialog_budget_' + park['park_id'],
        )
    with b_col2:
        round_trip = st.checkbox(
            'Include transit ($5.80)', value=True,
            key='dialog_transit_' + park['park_id'],
        )

    plan = get_park_activities(
        activities, park, max_budget=quick_budget, include_subway=round_trip
    )

    if round_trip and not plan['transit_affordable']:
        st.warning(f"Budget (${quick_budget:.2f}) is below the ${plan['requested_transit']:.2f} round-trip transit fare—showing walk-up options within budget.")

    m1, m2, m3 = st.columns(3)
    m1.metric('Estimated Spend', f"${plan['total_cost']:.2f}")
    m2.metric('Remaining', f"${plan['remaining_budget']:.2f}")
    m3.metric('Total Time (incl. walk)', f"{plan['total_duration_mins']} min")

    if plan['recommended_plan']:
        st.caption('Recommended combined itinerary within your budget:')
        for act in plan['recommended_plan']:
            st.html(activity_card_html(act))
    else:
        st.info('No activities match this budget. Try increasing your budget.')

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
activities_file = ROOT / 'data/nearby_activities.json'
activities = load_nearby(activities_file.stat().st_mtime_ns if activities_file.exists() else 0)

if 'saved_parks' not in st.session_state:
    st.session_state.saved_parks = []

hero = parks.loc[parks['park_id'] == 'Q471'].iloc[0]
background = photo_data(hero['photo_path'], (ROOT / hero['photo_path']).stat().st_mtime_ns)
st.html(f"<style>.stApp {{ background-image: linear-gradient(rgba(18,24,30,.32), rgba(18,24,30,.56)), url('{background}'); }}</style>")
page = st.query_params.get('page', 'parks')
if page not in ['parks', 'saved', 'planner']:
    page = 'parks'


def navigate(destination):
    st.query_params['page'] = destination


# Keep saved places when switching pages.
with st.container(key='site_nav'):
    brand, links = st.columns([1, 1.6], vertical_alignment='center')
    with brand:
        st.html("<div class='brand'>NYCGo<span>NEW YORK CITY, OUTSIDE.</span></div>")
    with links:
        with st.container(horizontal=True, horizontal_alignment='right', gap='medium'):
            for destination, label in zip(
                    ['parks', 'saved', 'planner'], ['Explore', 'Saved', 'Day Planner']):
                st.button(label, key='nav_' + destination, width='content',
                          type='primary' if page == destination else 'tertiary',
                          on_click=navigate, args=(destination,))

if page == 'planner':
    st.html("<section class='hero'><h1>Plan your day</h1><p>Set a budget to build a scenic park + neighborhood itinerary.</p></section>")
    with st.container(key='filters'):
        c1, c2, c3, c4 = st.columns([1.2, 1.2, 1.5, 1.1])
        with c1:
            user_budget = st.number_input('Total budget ($)', min_value=0.0, max_value=500.0, value=25.0, step=5.0)
        with c2:
            plan_borough = st.selectbox('Borough', ['All boroughs'] + sorted(parks['borough'].unique()), key='planner_borough')
        with c3:
            act_cats = sorted(activities['category'].unique()) if not activities.empty else []
            chosen_cats = st.multiselect('Activity types', act_cats, placeholder='All activities', key='planner_cats')
        with c4:
            transit_fare = st.number_input(
                'Transit fare ($)', min_value=0.0, max_value=50.0, value=5.80, step=2.90,
                help='Default $5.80 = 2 MTA subway rides. Set to $0.00 if walking or using an unlimited pass.',
                key='planner_transit_fare',
            )

    include_transit = transit_fare > 0
    ranked_plans = recommend_parks_for_budget(
        parks, activities, max_budget=user_budget, borough=plan_borough,
        categories=chosen_cats or None, include_subway=include_transit, subway_fare=transit_fare,
    )
    matching_parks = ranked_plans[ranked_plans['plan_stops'] > 0]
    st.html(f"<div class='results-heading'><h2>{len(matching_parks)} matching park plans</h2></div>")

    park_options = matching_parks['park_name'].tolist() if not matching_parks.empty else ranked_plans['park_name'].tolist()
    selected_name = st.selectbox('Choose a park to customize your itinerary', park_options)
    chosen_park = parks.loc[parks['park_name'] == selected_name].iloc[0].to_dict()
    itinerary = get_park_activities(
        activities, chosen_park, max_budget=user_budget,
        categories=chosen_cats or None, include_subway=include_transit, subway_fare=transit_fare,
    )

    if include_transit and not itinerary['transit_affordable']:
        st.warning(f"Your ${user_budget:.2f} budget doesn't cover the ${transit_fare:.2f} transit fare, so transit was excluded.")

    col_left, col_right = st.columns([1.3, 1], gap='large')
    with col_left:
        st.subheader(f"Recommended itinerary near {chosen_park['park_name']}")
        if itinerary['transit_cost'] > 0:
            st.write(f"🚇 **Transit allowance:** ${itinerary['transit_cost']:.2f}")
        if itinerary['recommended_plan']:
            for idx, act in enumerate(itinerary['recommended_plan'], start=1):
                st.html(activity_card_html(act, index=idx))
        else:
            st.info('No activities match those filters within your budget. Try clearing activity filters or increasing your budget.')

    with col_right:
        with st.container(border=True, key='card_budget_summary'):
            st.subheader('Budget & Time Breakdown')
            st.write(f"**Target Budget:** ${user_budget:.2f}")
            st.write(f"**Transit:** ${itinerary['transit_cost']:.2f}")
            st.write(f"**Activities:** ${max(0.0, itinerary['total_cost'] - itinerary['transit_cost']):.2f}")
            st.write(f"**Total Planned Spend:** ${itinerary['total_cost']:.2f}")
            st.write(f"**Remaining Budget:** ${itinerary['remaining_budget']:.2f}")
            st.write(f"**Total Time:** {itinerary['total_duration_mins']} min ({itinerary['activity_duration_mins']} min activities + {itinerary['walking_duration_mins']} min walking)")
            if st.button('Open park details & photos', key='planner_open_' + chosen_park['park_id'], width='stretch'):
                st.session_state.active_dialog = ('detail', chosen_park['park_id'])
            if st.button('Scenic walking routes', key='planner_route_' + chosen_park['park_id'], width='stretch'):
                st.session_state.active_dialog = ('route', chosen_park['park_id'])

else:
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
