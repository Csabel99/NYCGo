import json
from pathlib import Path
from typing import Optional
import pandas as pd


def load_activities(path: Path) -> pd.DataFrame:
    """Loads curated nearby activities from JSON into a DataFrame."""
    if not path.exists():
        return pd.DataFrame(
            columns=[
                "activity_id",
                "park_id",
                "title",
                "category",
                "estimated_cost",
                "cost_label",
                "duration_mins",
                "walk_mins",
                "description",
                "source_title",
                "source_url",
                "checked_on",
            ]
        )
    return pd.DataFrame(json.loads(path.read_text()))


def get_park_activities(
    activities_df: pd.DataFrame,
    park: dict,
    max_budget: float,
    categories: Optional[list] = None,
    include_subway: bool = True,
    subway_fare: float = 5.80,
) -> dict:
    """
    Filters nearby activities for a single park within `max_budget` and builds
    a combined itinerary that strictly respects `max_budget` (never exceeding it).
    """
    requested_transit = float(subway_fare) if include_subway else 0.0
    transit_affordable = max_budget >= requested_transit
    transit_cost = requested_transit if transit_affordable else 0.0
    remaining_for_activities = max(0.0, max_budget - transit_cost)

    park_acts = activities_df[activities_df["park_id"] == park["park_id"]].copy()

    # Fallback free walk grounded in the park's official_url from scenic_parks.json
    if park_acts.empty:
        park_acts = pd.DataFrame([
            {
                "activity_id": f"default_{park['park_id']}",
                "park_id": park["park_id"],
                "title": f"{park['park_name']} Scenic Overlook & Walk",
                "category": "Waterfront & Outdoors",
                "estimated_cost": 0.0,
                "cost_label": "Free",
                "duration_mins": 60,
                "walk_mins": 0,
                "description": park.get("viewpoint", "Explore the main scenic paths."),
                "source_title": "Official park visitor page",
                "source_url": park.get("official_url", "https://www.nycgovparks.org/"),
                "checked_on": park.get("checked_on", "2026-12-14"),
            }
        ])

    if categories:
        park_acts = park_acts[park_acts["category"].isin(categories)]

    affordable = park_acts[park_acts["estimated_cost"] <= remaining_for_activities].sort_values(
        ["estimated_cost", "walk_mins"]
    )

    chosen_plan = []
    spent = transit_cost
    used_categories = set()

    # Pass 1: maximize distinct activity categories within remaining budget
    for _, row in affordable.iterrows():
        cost = float(row["estimated_cost"])
        if round(spent + cost, 2) <= round(max_budget, 2) and row["category"] not in used_categories:
            chosen_plan.append(row.to_dict())
            spent += cost
            used_categories.add(row["category"])

    # Pass 2: fill any leftover budget with remaining affordable activities
    chosen_ids = {item["activity_id"] for item in chosen_plan}
    for _, row in affordable.iterrows():
        cost = float(row["estimated_cost"])
        if row["activity_id"] not in chosen_ids and round(spent + cost, 2) <= round(max_budget, 2):
            chosen_plan.append(row.to_dict())
            spent += cost

    activity_mins = sum(int(x["duration_mins"]) for x in chosen_plan)
    walking_mins = sum(int(x["walk_mins"]) for x in chosen_plan)

    return {
        "affordable_activities": affordable.to_dict("records"),
        "recommended_plan": chosen_plan,
        "transit_affordable": transit_affordable,
        "requested_transit": round(requested_transit, 2),
        "transit_cost": round(transit_cost, 2),
        "total_cost": round(spent, 2),
        "remaining_budget": round(max(0.0, max_budget - spent), 2),
        "activity_duration_mins": activity_mins,
        "walking_duration_mins": walking_mins,
        "total_duration_mins": activity_mins + walking_mins,
    }


def recommend_parks_for_budget(
    parks_df: pd.DataFrame,
    activities_df: pd.DataFrame,
    max_budget: float,
    borough: str = "All boroughs",
    categories: Optional[list] = None,
    include_subway: bool = True,
    subway_fare: float = 5.80,
) -> pd.DataFrame:
    """
    Ranks parks by how many activities fit *together* in the combined itinerary
    for the user's budget and selected activity categories.
    """
    filtered = parks_df.copy()
    if borough != "All boroughs":
        filtered = filtered[filtered["borough"] == borough]

    rows = []
    for _, park in filtered.iterrows():
        plan = get_park_activities(
            activities_df,
            park.to_dict(),
            max_budget=max_budget,
            categories=categories,
            include_subway=include_subway,
            subway_fare=subway_fare,
        )
        rows.append({
            "park_id": park["park_id"],
            "park_name": park["park_name"],
            "borough": park["borough"],
            "plan_stops": len(plan["recommended_plan"]),
            "affordable_count": len(plan["affordable_activities"]),
            "estimated_total": plan["total_cost"],
            "remaining_budget": plan["remaining_budget"],
            "total_duration_mins": plan["total_duration_mins"],
            "highlights": " · ".join(a["title"] for a in plan["recommended_plan"][:3]),
        })

    return pd.DataFrame(rows).sort_values(
        ["plan_stops", "affordable_count", "estimated_total", "park_name"],
        ascending=[False, False, True, True],
    )
