"""Display shortest and greener walking routes."""
import json
from pathlib import Path
from math import log2
from urllib.parse import urlencode
import plotly.graph_objects as go
import streamlit as st

DATA = Path(__file__).parent / 'data' / 'alternative_routes.geojson'
COLORS = {'Shortest': '#72bed5', 'Greener': '#d8e8b3'}
LABELS = {'Shortest': 'Shortest walk', 'Greener': 'Greener walk'}

# Satellite imagery source
SATELLITE_TILES = (
    "https://server.arcgisonline.com/ArcGIS/rest/services/"
    "World_Imagery/MapServer/tile/{z}/{y}/{x}"
)

@st.cache_data
def load_routes(version):
    routes = {}
    for feature in json.loads(DATA.read_text(encoding='utf-8'))['features']:
        info = feature['properties']
        routes.setdefault(info['park_id'], {})[info['route_type']] = feature
    return routes


def show_route(park):
    routes = load_routes(DATA.stat().st_mtime_ns).get(park['park_id'], {})
    if not routes:
        st.write('No scenic route is available right now.')
        destination = f"{park['park_name']}, {park['borough']}, New York City"
        url = 'https://www.google.com/maps/dir/?' + urlencode({'api': 1, 'destination': destination})
        st.link_button('Get directions in Google Maps ↗', url, width='stretch')
        return

    options = [kind for kind in LABELS if kind in routes]
    choice = st.radio('Choose your walk', options, format_func=LABELS.get,
                      horizontal=True, key='route_choice_' + park['park_id']) if len(options) > 1 else options[0]

    # Select the map background
    map_view = st.radio(
        'Choose your map view',
        ['Street map', 'Satellite view'],
        index=1 if choice == 'Greener' else 0,
        horizontal=True,
        key=f"map_view_{park['park_id']}_{choice}"
    )

    info = routes[choice]['properties']
    st.write(f"From **{info['nearest_station']}** subway station")
    st.write(f"**{LABELS[choice]} · {info['estimated_walking_time_minutes']:.0f} minutes · {info['estimated_distance_miles']:.2f} miles**")
    st.write(f"**{info['greenery_percentage']:.1f}% greenery around this walk**")
    if choice == 'Greener':
        st.caption(f"{info['additional_time_minutes']:.1f} extra minutes · {info['greenery_gain_pp']:.1f} percentage points more greenery than the shortest walk")

    # Shared bounds keep both routes visible on the map.
    all_coords = [point for route in routes.values() for point in route['geometry']['coordinates']]
    lon, lat = zip(*all_coords)
    fig = go.Figure()

    # Draw the selected route last, so overlapping sections remain visible.
    for kind in sorted(options, key=lambda kind: kind == choice):
        coords = routes[kind]['geometry']['coordinates']
        width, opacity = (5, 1) if kind == choice else (3, .5)
        xs, ys = zip(*coords)
        fig.add_trace(go.Scattermap(lon=xs, lat=ys, mode='lines',
            line=dict(width=width, color=COLORS[kind]), opacity=opacity,
            name=LABELS[kind], hovertemplate=LABELS[kind]+'<extra></extra>'))

    coords = routes[choice]['geometry']['coordinates']
    fig.add_trace(go.Scattermap(lon=[coords[0][0],coords[-1][0]], lat=[coords[0][1],coords[-1][1]],
        mode='markers', marker=dict(size=12, color=['#72bed5','#d8e8b3']),
        text=['Start near station','End near park boundary'], hovertemplate='%{text}<extra></extra>', showlegend=False))

    span = max(max(lon)-min(lon), (max(lat)-min(lat))*1.4, .005)

    # Configure the map background.
    map_settings = dict(
        style='carto-positron',
        center=dict(lon=(max(lon)+min(lon))/2,
                    lat=(max(lat)+min(lat))/2),
        zoom=max(8,min(16,log2(180/span)))
    )

    # Apply satellite imagery when selected.
    if map_view == 'Satellite view':
        map_settings['style'] = 'white-bg'
        map_settings['layers'] = [
            dict(
                below='traces',
                sourcetype='raster',
                source=[SATELLITE_TILES],
                sourceattribution='Esri World Imagery'
            )
        ]

    fig.update_layout(map=map_settings, height=340,
        margin=dict(l=0,r=0,t=0,b=0), paper_bgcolor='rgba(0,0,0,0)', showlegend=False)

    st.plotly_chart(fig, width='stretch', theme=None,
                    config={'displayModeBar':False,'scrollZoom':True})

    st.caption('Blue: shortest walk · Light green: greener walk' if len(options)>1 else 'Blue: shortest walk')