# NYCGo

**[Open the app](https://nycgoo.streamlit.app)**

Find somewhere in NYC worth stepping outside for. NYCGo helps you explore parks, gardens, waterfronts and other scenic places, then check how to get there.

![NYCGo Home](assets/screenshots/home.png)

## What you can do

- Choose the scenery you want, like skyline views, gardens or wooded paths.
- Narrow the results by borough or search for a place.
- Open a place to see its photo, where to look and its location.
- Compare shortest and greener walks if both are available.
- Save places while you browse. Saved items last for the current session.


![NYCGo place cards](assets/screenshots/explore.png)



## How the recommendations work

We started with city park data and measured features that could make a place interesting to visit.
We also checked official park and visitor pages for scenery that map data can miss, such as a skyline view from a particular spot.

The current collection has **76 places**. Of those, **26 from our top 50 data list** and **50 are additional places supported by source research**. All 76 have scenery sources and a credited photo. These counts describe the current collection, not a measured accuracy rate.

### 1. Measure the landscape

We combined the park data with information about trees, grass, elevation, trails and landmarks. After combining duplicate records, we had 1,890 places. We kept 1,020 that fit the types of places we wanted to include, passed our public-access checks and had enough land-cover data to score.

Each component gets a value between 0 and 1. We combine them into a score out of 100:

| Component | Weight | What it measures |
| --- | ---: | --- |
| Vegetation | 30% | The share covered by trees and grass/shrubs|
| Landscape mix | 20% | A mix of trees, grass and water|
| Terrain | 20% | Elevation variation|
| Designed features | 20% | Scenic landmark overlap or mapped outdoor monuments. |
| Nature trails | 10% |trail length inside the place|

We chose these weights. The score helps us review places with promising landscape features. It cannot tell whether a skyline is visible or whether someone will find a place beautiful.

The top 50 go into a review list. A place needs scenery evidence and a photo with source and license details before we publish it. 
We also include source supported places outside that shortlist, so a low landscape score does not automatically rule out a waterfront or plaza.

**Dataset coverage is a separate count:** 68 of the 76 places match our city park boundary records. The other 8 come from official sources for places outside that export

### 2. Match what the visitor wants

The app reads the prepared collection rather than rerunning the geographic analysis.

- With no scenery selected, results appear alphabetically.
- With scenery selected, places matching more choices appear first. Ties use alphabetical order.
- “Match all selected scenery” keeps only places that have every selected tag.
- Borough and name filters narrow the results further.


## Walking routes

![A shortest and greener walking route for Aqueduct Walk](assets/screenshots/routes.jpg)

The transportation analysis starts at a nearby subway station and follows the pedestrian network toward the destination. It compares the shortest walk with up to five candidate paths. A greener alternative must add no more than 30% distance and improve greenery by at least 1 percentage point.

Greenery means tree and grass/shrub cover within 20 metres of a route. It does not measure shade or guarantee a better skyline view.

The exported data contains 1,958 shortest routes and 751 greener alternatives. Within our current 76 places:

| Available routes | Places |
| --- | ---: |
| Shortest and greener | 21 |
| Shortest only | 41 |
| No route in this export | 14 |

For places without a route, the app offers Google Maps directions. Walking times are estimates, and route endpoints are not verified entrances.

## Data and photos

| Source | What we use it for |
| --- | --- |
| [NYC Parks Properties](https://data.cityofnewyork.us/d/enfh-gkve) | Park IDs, names, boundaries, boroughs and locations |
| [NYC land cover, 2021](https://zenodo.org/records/14053441) | Tree, grass/shrub and water coverage. The park analysis uses a reduced-resolution overview. |
| [NYC elevation points](https://data.cityofnewyork.us/d/9uxf-ng6q) | Elevation variation inside a place |
| [NYC hydrography](https://data.cityofnewyork.us/d/pjs3-c3z5) | Lakes and ponds |
| [NYC Parks monuments](https://data.cityofnewyork.us/d/6rrm-vxj9) | Active outdoor monuments |
| [NYC Parks trails](https://data.cityofnewyork.us/d/vjbm-hsyr) | Mapped nature trails |
| [Scenic Landmarks](https://data.cityofnewyork.us/d/qexa-qpj6) | Official scenic landscape designations |
| [Forever Wild Natural Areas](https://data.cityofnewyork.us/d/48va-85tp) | Checks for restricted natural areas |
| Transportation analysis exports | Subway stations, route geometry, walking estimates and greenery |
| Official park/operator pages | Scenery descriptions, viewing spots and visitor links |
| Wikimedia Commons | Photos, authors and license information |

Each place in `data/processed/scenic_parks.json` keeps its source links and photo credits. Photos help visitors preview a place; they are not inputs to the landscape score. Photo dates vary, so they may not show current conditions. Image licenses remain with their creators.

## Built with

Python, Streamlit, pandas and Plotly power the app. The geographic analysis uses GeoPandas, Shapely, NumPy and Rasterio. The transportation analysis uses NetworkX. Streamlit Community Cloud hosts the public app.


## Main files

| File or folder | Purpose |
| --- | --- |
| `Parks.py` | App layout, filters, cards and dialogs |
| `park_recommendations.py` | Filtering and result order |
| `styles.css` | App appearance |
| `data/processed/scenic_parks.json` | Published places, scenery tags and source credits |
| `assets/parks/` | Place photos |
| `transportation/route_view.py` | Route comparison and maps |
| `transportation/data/alternative_routes.geojson` | Prepared walking routes |