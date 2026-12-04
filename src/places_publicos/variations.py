import pandas as pd

from places_publicos.observed_ratings import observed_place_stats, period_bounds


def variation_cutoffs(
    snapshots: pd.DataFrame,
    grain_label: str,
    reference_date: pd.Timestamp,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Timestamp, pd.Timestamp]:
    start, end = period_bounds(reference_date, grain_label)
    history = snapshots[
        snapshots["captured_at"].dt.normalize() <= end
    ].sort_values("captured_at")
    current = history.groupby("institution_id", as_index=False).tail(1)
    current_places = current[["institution_id", "place_id"]].drop_duplicates()
    history = history.merge(current_places, on=["institution_id", "place_id"], how="inner")
    if grain_label == "Inicial":
        previous = history.groupby("institution_id", as_index=False).head(1)
    else:
        previous = (
            history[history["captured_at"].dt.normalize() < start]
            .groupby("institution_id", as_index=False)
            .tail(1)
        )
    return previous, current, start, end


def attach_observed_period_ratings(
    variation: pd.DataFrame,
    observed: pd.DataFrame,
    grain_label: str,
    reference_date: pd.Timestamp,
) -> pd.DataFrame:
    result = variation.copy()
    place_ids = result["place_id_actual"].fillna("").astype(str)
    stats = observed_place_stats(observed, set(place_ids), grain_label, reference_date)
    result["Rating nuevas calif. v2"] = place_ids.map(
        lambda place_id: stats.get(place_id, {}).get("average")
    )
    result["Calificaciones observadas v2"] = place_ids.map(
        lambda place_id: stats.get(place_id, {}).get("count", 0)
    ).astype(int)
    result["nuevas_calificaciones"] = result["Calificaciones observadas v2"]
    # Sparse snapshots cannot locate a net counter increase within a calendar day.
    result["rating_nuevas_calificaciones"] = float("nan")
    return result
