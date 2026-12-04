from copy import deepcopy
from typing import Any

import pandas as pd

from places_publicos.matching import normalize_text
from places_publicos.satisfaction import satisfaction_level, satisfaction_rgba


SATISFACTION_MODE = "Calificación"
SERVICE_COUNT_MODE = "Cantidad de servicios"
COMMUNE_MAP_MODES = [SATISFACTION_MODE, SERVICE_COUNT_MODE]


def satisfaction_color(rating: float | None) -> list[int]:
    if rating is None or pd.isna(rating):
        return [207, 214, 221, 190]
    return satisfaction_rgba(rating, alpha=210)


def service_count_color(count: int, maximum: int) -> list[int]:
    if count <= 0 or maximum <= 0:
        return [232, 236, 240, 190]
    ratio = min(1.0, count / maximum)
    start = (211, 235, 233)
    end = (15, 116, 121)
    return [round(start[index] + (end[index] - start[index]) * ratio) for index in range(3)] + [215]


def commune_key(commune):
    name = normalize_text(commune)
    return {'san vicente de tagua tagua': 'san vicente', 'puerto natales': 'natales', 'la calera': 'calera', 'puerto williams': 'cabo de hornos'}.get(name, name)


def commune_metrics(data: pd.DataFrame) -> dict[str, dict[str, Any]]:
    metrics: dict[str, dict[str, Any]] = {}
    if data.empty:
        return metrics

    group_columns = ["codigo_region", "comuna"] if "codigo_region" in data else "comuna"
    for identity, group in data.groupby(group_columns):
        if isinstance(identity, tuple):
            region, commune = identity
            key = (str(int(float(region))).zfill(2), commune_key(commune))
        else:
            commune = identity
            key = commune_key(commune)
        rated = group[
            group["tiene_rating_suficiente"]
            & group["rating"].notna()
            & (group["calificaciones"] > 0)
        ]
        total_ratings = int(rated["calificaciones"].sum())
        weighted = (
            float((rated["rating"] * rated["calificaciones"]).sum() / total_ratings)
            if total_ratings
            else None
        )
        metrics[key] = {
            "service_count": int(group["institution_id"].nunique()),
            "below_minimum_count": int(
                group.loc[group["calificaciones"] < 10, "institution_id"].nunique()
            ),
            "above_ten_count": int(
                group.loc[group["calificaciones"] >= 10, "institution_id"].nunique()
            ),
            "rated_count": int(rated["institution_id"].nunique()),
            "rating": weighted,
            "total_ratings": total_ratings,
        }
    return metrics


def enrich_commune_geojson(
    boundaries: dict[str, Any],
    data: pd.DataFrame,
    mode: str,
) -> tuple[dict[str, Any], int]:
    result = deepcopy(boundaries)
    metrics = commune_metrics(data)
    maximum = max((item["service_count"] for item in metrics.values()), default=0)

    for feature in result.get("features", []):
        properties = feature.setdefault("properties", {})
        commune = str(properties.get("COMUNA", ""))
        values = metrics.get(
            (str(properties.get("CUT_REG", "13")).zfill(2), commune_key(commune)) if "codigo_region" in data else commune_key(commune),
            {
                "service_count": 0,
                "below_minimum_count": 0,
                "above_ten_count": 0,
                "rated_count": 0,
                "rating": None,
                "total_ratings": 0,
            },
        )
        rating = values["rating"]
        fill_color = (
            satisfaction_color(rating)
            if mode == SATISFACTION_MODE
            else service_count_color(values["service_count"], maximum)
        )
        properties.update(
            {
                "commune_label": commune,
                "service_count": values["service_count"],
                "below_minimum_count": values["below_minimum_count"],
                "above_ten_count": values["above_ten_count"],
                "rated_count": values["rated_count"],
                "rating_value": rating,
                "rating_label": f"{rating:.2f}" if rating is not None else "s/d",
                "satisfaction_label": satisfaction_level(rating) or "Sin rating",
                "total_ratings": values["total_ratings"],
                "fill_color": fill_color,
            }
        )
    return result, maximum
