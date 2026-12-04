"""Prepare the private catalog and the saved Google Maps observations for the dashboard."""

from dataclasses import dataclass
import os
from pathlib import Path

import pandas as pd

from places_publicos.satisfaction import satisfaction_level, satisfaction_rgba

from .analytics import catalog, rated
from .reports import review_frames
from .store import DEFAULT_DB, database


@dataclass(frozen=True)
class DashboardData:
    establishments: pd.DataFrame
    snapshots: pd.DataFrame
    observations: pd.DataFrame
    comments: pd.DataFrame
    review_history: pd.DataFrame
    metric_date: pd.Timestamp
    review_date: pd.Timestamp


def local_times(values):
    def local_time(value):
        timestamp = pd.Timestamp(value)
        return timestamp.tz_convert("America/Santiago").tz_localize(None) if timestamp.tzinfo else timestamp

    return pd.to_datetime(values.map(local_time))


def load_dashboard_data():
    path = Path(os.environ.get("GASTRONOMIA_DB", DEFAULT_DB))
    with database(path, readonly=True) as connection:
        connection.execute("BEGIN")
        source = catalog(connection)
        snapshots = pd.read_sql_query(
            "SELECT place_id, captured_at, rating, total AS user_rating_count "
            "FROM snapshots WHERE estado='ok' AND rating IS NOT NULL AND total IS NOT NULL",
            connection,
        )
        # Existing capture payloads identify reviews by their original Google Place ID.
        verified = (
            source.estado.eq("verificado")
            & source.match_estado.isin(["verificado_previo", "verificado_manual"])
            & source.place_id.notna()
        )
        observations, history, examples = review_frames(connection, set(source.loc[verified, "place_id"]))
        captures = pd.read_sql_query(
            "SELECT observed_at FROM cortes WHERE tipo IN ('tavelli','competidores','gastronomia')",
            connection,
        )

    establishments = source.rename(columns={
        "id": "institution_id", "nombre": "nombre_institucion", "categoria": "tipo_servicio",
        "subcategoria": "categoria", "maps_url": "google_maps_uri", "match_confianza": "score_match",
    })
    establishments["documentado"] = source.estado.isin(["verificado", "directorio_oficial"])
    establishments["ficha_verificada"] = verified
    establishments["tiene_rating_suficiente"] = source.index.isin(rated(source).index)
    establishments.loc[~verified, ["rating", "calificaciones"]] = float("nan")
    establishments.loc[~verified, "google_maps_uri"] = None
    for column in ("rating", "calificaciones", "score_match"):
        establishments[column] = pd.to_numeric(establishments[column], errors="coerce")
    for column in ("lat", "lng"):
        establishments[column] = pd.to_numeric(establishments.get(column, float("nan")), errors="coerce")
    establishments["captured_at"] = local_times(source.observado_el).where(verified)
    for column in ("region", "comuna", "tipo_servicio", "categoria"):
        establishments[column] = establishments[column].fillna("").replace("", "Sin especificar")
    establishments["nivel_satisfaccion"] = establishments.rating.map(
        lambda rating: satisfaction_level(rating) or "Sin rating"
    )
    establishments["rating_color"] = establishments.rating.map(satisfaction_rgba)
    establishments = establishments[establishments.estado.ne("cerrado")]

    metadata = ["place_id", "institution_id", "nombre_institucion", "marca", "tipo_servicio", "categoria", "comuna"]
    snapshots = snapshots.merge(establishments.loc[establishments.ficha_verificada, metadata], on="place_id")
    snapshots["captured_at"] = local_times(snapshots.captured_at)
    snapshots["cutoff"] = snapshots.captured_at.dt.normalize()
    observations = observations.reindex(columns=["place_id", "status", "captured_date", "observed_ratings"])
    # The sample provides individual stars. It has no observed change in the aggregate counter.
    observations["delta_count"] = 0
    observations["observed_at"] = observations.captured_date
    comments = pd.DataFrame(examples).reindex(columns=[
        "place_id", "date", "stars", "quote", "text", "author", "author_url", "specificity",
        "quote_truncated", "quote_leading_truncated",
    ])
    comments["day"] = pd.to_datetime(comments.date, errors="coerce")
    comments["text"] = comments.quote.combine_first(comments.text).astype("string").fillna("")
    for flag in ("quote_truncated", "quote_leading_truncated"):
        comments[flag] = comments[flag].eq(True)
    comments = comments[comments.text.str.strip().ne("") & comments.day.notna()].sort_values("day")
    return DashboardData(establishments, snapshots, observations, comments, history,
                         snapshots.cutoff.max(), local_times(captures.observed_at).dt.normalize().max())
