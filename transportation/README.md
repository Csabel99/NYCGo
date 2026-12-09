Transportation export: origin/alternative-routes, commit b3b4607 (2026-12-09).

The app loads alternative_routes.geojson: 1,958 shortest routes and 751 greener alternatives. The notebook evaluates up to five shortest simple paths, allows at most 30% extra distance, and requires at least one percentage point more greenery within 20 metres. The greener choice is the greenest qualifying candidate, not a globally optimal scenic route.

The prior scenic_routes.geojson is superseded. Accessibility and station files are unchanged upstream and retained. No notebook or heavy routing computation runs in the app.
