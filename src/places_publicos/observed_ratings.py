from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping, Sequence

import pandas as pd

from places_publicos.config import get_settings


OBSERVED_STATUS_OK = "ok"
OBSERVED_STATUS_PLACE_MISMATCH = "place_mismatch"
OBSERVED_STATUS_COUNTER_ADJUSTMENT = "counter_adjustment"
OBSERVED_FAILURE_STATUSES = {
    "place_mismatch",
    "not_recent",
    "incomplete",
    "date_ambiguous",
    "same_day_excluded",
    "error",
}
OBSERVED_COLUMNS = [
    "captured_date",
    "observed_at",
    "place_id",
    "institution_ids",
    "delta_count",
    "observed_ratings",
    "relative_times",
    "status",
    "notes",
]


def observed_new_ratings_path() -> Path:
    return Path(get_settings().project_output_dir) / "observed_new_ratings.csv"


def observed_ratings_queue_path() -> Path:
    return Path(get_settings().project_output_dir) / "observed_ratings_queue.csv"


def parse_ratings(value: object) -> list[float]:
    if value is None or pd.isna(value):
        return []
    ratings: list[float] = []
    for item in str(value).split("|"):
        try:
            rating = float(item.strip())
        except ValueError:
            continue
        if 1.0 <= rating <= 5.0:
            ratings.append(rating)
    return ratings


def prepare_observed_ratings(data: pd.DataFrame) -> pd.DataFrame:
    prepared = data.copy()
    if prepared.empty:
        return prepared
    prepared["captured_date"] = pd.to_datetime(
        prepared["captured_date"], errors="coerce"
    ).dt.normalize()
    prepared["delta_count"] = pd.to_numeric(
        prepared["delta_count"], errors="coerce"
    ).fillna(0).astype(int)
    prepared["rating_values"] = prepared["observed_ratings"].apply(parse_ratings)
    prepared["observed_count"] = prepared["rating_values"].apply(len)
    return prepared.dropna(subset=["captured_date", "place_id"])


def period_bounds(reference_date: pd.Timestamp, grain_label: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    reference = pd.Timestamp(reference_date).normalize()
    if grain_label == "Inicial":
        return pd.Timestamp("1970-01-01"), reference
    if grain_label == "Últimos 7 días":
        return reference - pd.Timedelta(days=6), reference
    if grain_label == "Últimos 30 días":
        return reference - pd.Timedelta(days=29), reference
    if grain_label == "Mes":
        start = reference.to_period("M").start_time
        return start, reference
    if grain_label == "Semana":
        start = reference.to_period("W-SUN").start_time
        return start, reference
    return reference, reference


def observed_period_stats(
    data: pd.DataFrame,
    place_ids: Iterable[str],
    grain_label: str,
    reference_date: pd.Timestamp,
) -> dict[str, float | int]:
    empty = {
        "average": float("nan"),
        "observed_count": 0,
        "expected_count": 0,
        "reviewed_places": 0,
        "changed_places": 0,
    }
    if data.empty:
        return empty

    selected = prepare_observed_ratings(data)
    if selected.empty:
        return empty
    start, end = period_bounds(reference_date, grain_label)
    selected = selected[
        selected["place_id"].astype(str).isin({str(value) for value in place_ids})
        & selected["captured_date"].between(start, end)
    ].copy()
    if selected.empty:
        return empty

    # One Google Place can be linked to more than one institutional record.
    selected = selected.sort_values("observed_at").drop_duplicates(
        ["captured_date", "place_id"], keep="last"
    )
    effective = selected[
        selected["status"] != OBSERVED_STATUS_COUNTER_ADJUSTMENT
    ].copy()
    valid = effective[effective["status"] == OBSERVED_STATUS_OK]
    ratings = [rating for values in valid["rating_values"] for rating in values]
    return {
        "average": sum(ratings) / len(ratings) if ratings else float("nan"),
        "observed_count": len(ratings),
        "expected_count": int(effective["delta_count"].clip(lower=0).sum()),
        "reviewed_places": int(valid["place_id"].nunique()),
        "changed_places": int(effective["place_id"].nunique()),
    }


def counter_adjustments_by_place(
    data: pd.DataFrame,
    place_ids: Iterable[str],
    grain_label: str,
    reference_date: pd.Timestamp,
) -> dict[str, int]:
    """Return confirmed counter corrections that must not count as new ratings."""
    if data.empty:
        return {}
    selected = prepare_observed_ratings(data)
    if selected.empty:
        return {}
    start, end = period_bounds(reference_date, grain_label)
    selected = selected[
        selected["place_id"].astype(str).isin({str(value) for value in place_ids})
        & selected["captured_date"].between(start, end)
        & selected["status"].eq(OBSERVED_STATUS_COUNTER_ADJUSTMENT)
    ].copy()
    if selected.empty:
        return {}
    selected = selected.sort_values("observed_at").drop_duplicates(
        ["captured_date", "place_id"], keep="last"
    )
    return {
        str(place_id): int(group["delta_count"].clip(lower=0).sum())
        for place_id, group in selected.groupby("place_id")
    }


def observed_trend_data(
    data: pd.DataFrame,
    place_ids: Iterable[str],
    grain_label: str,
) -> pd.DataFrame:
    columns = ["Periodo", "Nota nuevas observadas", "Calificaciones nuevas observadas"]
    if data.empty:
        return pd.DataFrame(columns=columns)

    selected = prepare_observed_ratings(data)
    if selected.empty:
        return pd.DataFrame(columns=columns)
    selected = selected[
        selected["place_id"].astype(str).isin({str(value) for value in place_ids})
    ].copy()
    if selected.empty:
        return pd.DataFrame(columns=columns)

    selected["observed_at"] = pd.to_datetime(selected["observed_at"], errors="coerce", utc=True)
    selected = selected.sort_values("observed_at").drop_duplicates(
        ["captured_date", "place_id"], keep="last"
    )
    if grain_label == "Mes":
        selected["Periodo"] = selected["captured_date"].dt.to_period("M").dt.start_time
    elif grain_label == "Semana":
        selected["Periodo"] = selected["captured_date"].dt.to_period("W-SUN").dt.start_time
    else:
        selected["Periodo"] = selected["captured_date"]

    periods = selected[["Periodo"]].drop_duplicates().sort_values("Periodo")
    valid = selected[selected["status"].eq(OBSERVED_STATUS_OK)].explode("rating_values")
    valid["rating_value"] = pd.to_numeric(valid["rating_values"], errors="coerce")
    valid = valid.dropna(subset=["rating_value"])
    if valid.empty:
        periods["Nota nuevas observadas"] = float("nan")
        periods["Calificaciones nuevas observadas"] = 0
        return periods.reindex(columns=columns)

    stats = (
        valid.groupby("Periodo", as_index=False)
        .agg(
            **{
                "Nota nuevas observadas": ("rating_value", "mean"),
                "Calificaciones nuevas observadas": ("rating_value", "size"),
            }
        )
    )
    result = periods.merge(stats, on="Periodo", how="left")
    result["Calificaciones nuevas observadas"] = (
        result["Calificaciones nuevas observadas"].fillna(0).astype(int)
    )
    return result.reindex(columns=columns)


def observed_place_stats(
    data: pd.DataFrame,
    place_ids: Iterable[str],
    grain_label: str,
    reference_date: pd.Timestamp,
) -> dict[str, dict[str, float | int]]:
    if data.empty:
        return {}
    selected = prepare_observed_ratings(data)
    if selected.empty:
        return {}
    start, end = period_bounds(reference_date, grain_label)
    selected = selected[
        selected["place_id"].astype(str).isin({str(value) for value in place_ids})
        & selected["captured_date"].between(start, end)
        & selected["status"].eq(OBSERVED_STATUS_OK)
    ].copy()
    if selected.empty:
        return {}
    selected = selected.sort_values("observed_at").drop_duplicates(
        ["captured_date", "place_id"], keep="last"
    )
    stats: dict[str, dict[str, float | int]] = {}
    for place_id, group in selected.groupby("place_id"):
        ratings = [rating for values in group["rating_values"] for rating in values]
        if ratings:
            stats[str(place_id)] = {
                "average": sum(ratings) / len(ratings),
                "count": len(ratings),
            }
    return stats


def observed_place_averages(
    data: pd.DataFrame,
    place_ids: Iterable[str],
    grain_label: str,
    reference_date: pd.Timestamp,
) -> dict[str, float]:
    return {
        place_id: float(values["average"])
        for place_id, values in observed_place_stats(
            data,
            place_ids,
            grain_label,
            reference_date,
        ).items()
    }


def latest_mismatched_place_ids(data: pd.DataFrame) -> set[str]:
    if data.empty or "place_id" not in data:
        return set()
    prepared = data.copy()
    prepared["observed_at"] = pd.to_datetime(prepared["observed_at"], errors="coerce", utc=True)
    latest = (
        prepared.dropna(subset=["place_id"])
        .sort_values("observed_at")
        .drop_duplicates("place_id", keep="last")
    )
    return set(
        latest.loc[
            latest["status"].eq(OBSERVED_STATUS_PLACE_MISMATCH), "place_id"
        ].astype(str)
    )


def build_daily_queue(
    snapshots: pd.DataFrame,
    target_date: str | None = None,
    excluded_place_ids: Iterable[str] | None = None,
) -> pd.DataFrame:
    columns = [
        "captured_date",
        "previous_date",
        "place_id",
        "institution_ids",
        "institution_names",
        "delta_count",
        "rating_previous",
        "rating_current",
    ]
    if snapshots.empty:
        return pd.DataFrame(columns=columns)

    data = snapshots.copy()
    captured = pd.to_datetime(data["captured_at"], errors="coerce", utc=True)
    data["captured_date"] = captured.dt.tz_convert("America/Santiago").dt.strftime("%Y-%m-%d")
    data["user_rating_count"] = pd.to_numeric(
        data["user_rating_count"], errors="coerce"
    ).fillna(0).astype(int)
    data["rating"] = pd.to_numeric(data["rating"], errors="coerce")
    data = data.dropna(subset=["captured_date", "institution_id"])
    data = (
        data.sort_values("captured_at")
        .groupby(["captured_date", "institution_id"], as_index=False)
        .tail(1)
    )
    dates = sorted(data["captured_date"].unique())
    current_date = target_date or (dates[-1] if dates else None)
    if current_date not in dates:
        return pd.DataFrame(columns=columns)
    prior_dates = [date for date in dates if date < current_date]
    if not prior_dates:
        return pd.DataFrame(columns=columns)
    previous_date = prior_dates[-1]

    current = data[data["captured_date"] == current_date]
    previous = data[data["captured_date"] == previous_date]
    merged = current.merge(
        previous[["institution_id", "place_id", "rating", "user_rating_count"]],
        on="institution_id",
        how="inner",
        suffixes=("_current", "_previous"),
    )
    merged = merged[
        merged["place_id_current"].fillna("").ne("")
        & merged["place_id_current"].eq(merged["place_id_previous"])
    ].copy()
    excluded = {str(value) for value in (excluded_place_ids or [])}
    if excluded:
        merged = merged[~merged["place_id_current"].astype(str).isin(excluded)]
    merged["delta_count"] = (
        merged["user_rating_count_current"] - merged["user_rating_count_previous"]
    )
    merged = merged[merged["delta_count"] > 0]
    if merged.empty:
        return pd.DataFrame(columns=columns)

    rows = []
    for place_id, group in merged.groupby("place_id_current", sort=True):
        rows.append(
            {
                "captured_date": current_date,
                "previous_date": previous_date,
                "place_id": place_id,
                "institution_ids": "|".join(sorted(group["institution_id"].astype(str).unique())),
                "institution_names": "|".join(
                    sorted(group["nombre_oficial"].dropna().astype(str).unique())
                ),
                # Shared Places represent one physical counter change, not one per database row.
                "delta_count": int(group["delta_count"].max()),
                "rating_previous": group["rating_previous"].iloc[0],
                "rating_current": group["rating_current"].iloc[0],
            }
        )
    return pd.DataFrame(rows, columns=columns)


def write_daily_queue(
    snapshots_path: Path,
    output_path: Path,
    target_date: str | None = None,
    excluded_place_ids: Iterable[str] | None = None,
) -> pd.DataFrame:
    queue = build_daily_queue(
        pd.read_csv(snapshots_path),
        target_date=target_date,
        excluded_place_ids=excluded_place_ids,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    queue.to_csv(output_path, index=False, encoding="utf-8-sig")
    return queue


def replace_queue_observations(
    queue: pd.DataFrame,
    existing: pd.DataFrame,
    status: str,
    notes: str,
    observed_at: str | None = None,
) -> pd.DataFrame:
    if queue.empty:
        return existing.reindex(columns=OBSERVED_COLUMNS)
    timestamp = observed_at or datetime.now(timezone.utc).isoformat()
    rows = pd.DataFrame(
        [
            {
                "captured_date": row["captured_date"],
                "observed_at": timestamp,
                "place_id": row["place_id"],
                "institution_ids": row.get("institution_ids", ""),
                "delta_count": row["delta_count"],
                "observed_ratings": "",
                "relative_times": "",
                "status": status,
                "notes": notes,
            }
            for _, row in queue.iterrows()
        ],
        columns=OBSERVED_COLUMNS,
    )
    if existing.empty:
        return rows
    prepared = existing.reindex(columns=OBSERVED_COLUMNS).copy()
    keys = set(zip(rows["captured_date"].astype(str), rows["place_id"].astype(str)))
    keep = [
        (str(row["captured_date"]), str(row["place_id"])) not in keys
        for _, row in prepared.iterrows()
    ]
    return pd.concat([prepared.loc[keep], rows], ignore_index=True)


def write_queue_observation_status(
    queue_path: Path,
    output_path: Path,
    status: str,
    notes: str,
) -> pd.DataFrame:
    queue = pd.read_csv(queue_path)
    existing = pd.read_csv(output_path) if output_path.exists() else pd.DataFrame()
    combined = replace_queue_observations(queue, existing, status=status, notes=notes)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(output_path, index=False, encoding="utf-8-sig")
    return combined


def browser_observation_rows(
    records: Sequence[Mapping[str, object]],
    queue: pd.DataFrame,
    observed_at: str,
) -> pd.DataFrame:
    """Convert privacy-preserving browser observations into daily Place rows.

    Browser records use compact keys: ``p`` (Place ID), ``d`` (expected count),
    ``v`` (rating, ISO date, relative label triples) and ``s`` (status). A
    successful Place is accepted only when every expected rating has a precise,
    in-interval calendar date. This deliberately favors auditable gaps over
    invented daily values.
    """
    queue_by_place = {
        str(row["place_id"]): row for _, row in queue.iterrows()
    }
    rows: list[dict[str, object]] = []

    for record in records:
        place_id = str(record.get("p", "")).strip()
        if not place_id or place_id not in queue_by_place:
            continue
        queue_row = queue_by_place[place_id]
        current_date = pd.Timestamp(queue_row["captured_date"]).normalize()
        previous_date = pd.Timestamp(queue_row["previous_date"]).normalize()
        institution_ids = str(queue_row.get("institution_ids", ""))
        expected = max(int(record.get("d", queue_row.get("delta_count", 0)) or 0), 0)
        status = str(record.get("s", "error") or "error").strip().lower()
        values = record.get("v", []) or []

        if status != OBSERVED_STATUS_OK:
            failure_status = status if status in OBSERVED_FAILURE_STATUSES else "error"
            source_note = (
                "Place Details (Legacy): reseñas más recientes sin conciliación completa."
                if record.get("source") == "places_legacy"
                else "Ficha no validada; excluida de promedios recientes."
            )
            rows.append(
                {
                    "captured_date": current_date.strftime("%Y-%m-%d"),
                    "observed_at": observed_at,
                    "place_id": place_id,
                    "institution_ids": institution_ids,
                    "delta_count": expected,
                    "observed_ratings": "",
                    "relative_times": "",
                    "status": failure_status,
                    "notes": source_note,
                }
            )
            continue

        parsed: list[tuple[float, pd.Timestamp, str]] = []
        failure_status = ""
        for value in values:
            if not isinstance(value, (list, tuple)) or len(value) < 3:
                failure_status = "incomplete"
                break
            try:
                rating = float(value[0])
            except (TypeError, ValueError):
                failure_status = "error"
                break
            raw_date = str(value[1] or "").strip()
            if not raw_date:
                failure_status = "date_ambiguous"
                break
            try:
                rating_date = pd.Timestamp(datetime.strptime(raw_date, "%Y-%m-%d")).normalize()
            except ValueError:
                failure_status = "date_ambiguous"
                break
            if not 1.0 <= rating <= 5.0:
                failure_status = "error"
                break
            if rating_date < previous_date or rating_date > current_date:
                failure_status = "not_recent"
                break
            parsed.append((rating, rating_date, str(value[2] or "").strip()))

        if failure_status or len(parsed) != expected:
            rows.append(
                {
                    "captured_date": current_date.strftime("%Y-%m-%d"),
                    "observed_at": observed_at,
                    "place_id": place_id,
                    "institution_ids": institution_ids,
                    "delta_count": expected,
                    "observed_ratings": "",
                    "relative_times": "",
                    "status": failure_status or "incomplete",
                    "notes": "Lectura incompleta o sin fecha diaria precisa; excluida de promedios.",
                }
            )
            continue

        grouped: dict[pd.Timestamp, list[tuple[float, str]]] = {}
        for rating, rating_date, relative_time in parsed:
            grouped.setdefault(rating_date, []).append((rating, relative_time))
        for rating_date, daily_values in sorted(grouped.items()):
            rows.append(
                {
                    "captured_date": rating_date.strftime("%Y-%m-%d"),
                    "observed_at": observed_at,
                    "place_id": place_id,
                    "institution_ids": institution_ids,
                    "delta_count": len(daily_values),
                    "observed_ratings": "|".join(
                        f"{rating:g}" for rating, _ in daily_values
                    ),
                    "relative_times": "|".join(
                        relative_time for _, relative_time in daily_values
                    ),
                    "status": OBSERVED_STATUS_OK,
                    "notes": (
                        "Place Details (Legacy): fecha de publicación; sin nombres, fotos ni textos."
                        if record.get("source") == "places_legacy"
                        else "Lectura agrupada por fecha visible; sin nombres, fotos ni textos."
                    ),
                }
            )

    return pd.DataFrame(rows, columns=OBSERVED_COLUMNS)


def replace_cut_observations(
    existing: pd.DataFrame,
    incoming: pd.DataFrame,
    cut_date: str,
) -> pd.DataFrame:
    """Replace one attempted cut and merge valid same-day observations."""
    prepared = existing.reindex(columns=OBSERVED_COLUMNS).copy()
    if not prepared.empty:
        observed_at = pd.to_datetime(
            prepared["observed_at"], format="mixed", errors="coerce", utc=True
        )
        local_cut = observed_at.dt.tz_convert("America/Santiago").dt.strftime("%Y-%m-%d")
        prepared = prepared.loc[local_cut.ne(cut_date)].copy()

    for _, row in incoming.iterrows():
        key_mask = (
            prepared["captured_date"].astype(str).eq(str(row["captured_date"]))
            & prepared["place_id"].astype(str).eq(str(row["place_id"]))
        )
        previous = prepared.loc[key_mask].sort_values("observed_at").tail(1)
        merged = row.to_dict()
        if (
            not previous.empty
            and str(previous.iloc[0]["status"]) == OBSERVED_STATUS_OK
            and str(row["status"]) == OBSERVED_STATUS_OK
        ):
            old = previous.iloc[0]
            old_ratings = str(old.get("observed_ratings", "") or "").strip("|")
            new_ratings = str(row.get("observed_ratings", "") or "").strip("|")
            old_times = str(old.get("relative_times", "") or "").strip("|")
            new_times = str(row.get("relative_times", "") or "").strip("|")
            merged["delta_count"] = int(old["delta_count"]) + int(row["delta_count"])
            merged["observed_ratings"] = "|".join(
                value for value in (old_ratings, new_ratings) if value
            )
            merged["relative_times"] = "|".join(
                value for value in (old_times, new_times) if value
            )
            merged["notes"] = "Observaciones validas del mismo dia consolidadas."
        prepared = prepared.loc[~key_mask]
        prepared = pd.concat(
            [prepared, pd.DataFrame([merged], columns=OBSERVED_COLUMNS)],
            ignore_index=True,
        )

    prepared["captured_date"] = prepared["captured_date"].astype(str)
    return prepared.sort_values(
        ["captured_date", "place_id", "observed_at"], kind="stable"
    ).reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare selective Google Maps rating queue.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    queue_parser = subparsers.add_parser("build-queue")
    queue_parser.add_argument(
        "--snapshots",
        type=Path,
        default=Path(get_settings().project_output_dir) / "metric_snapshots.csv",
    )
    queue_parser.add_argument("--output", type=Path, default=observed_ratings_queue_path())
    queue_parser.add_argument("--date", default=None)
    status_parser = subparsers.add_parser("record-queue-status")
    status_parser.add_argument("--queue", type=Path, default=observed_ratings_queue_path())
    status_parser.add_argument("--output", type=Path, default=observed_new_ratings_path())
    status_parser.add_argument("--status", required=True)
    status_parser.add_argument("--notes", default="")
    apply_parser = subparsers.add_parser("apply-browser-observations")
    apply_parser.add_argument("--input", type=Path, required=True)
    apply_parser.add_argument("--queue", type=Path, default=observed_ratings_queue_path())
    apply_parser.add_argument("--output", type=Path, default=observed_new_ratings_path())
    apply_parser.add_argument("--cut-date", required=True)
    apply_parser.add_argument("--observed-at", default=None)
    args = parser.parse_args()

    if args.command == "build-queue":
        observed_path = observed_new_ratings_path()
        mismatched = (
            latest_mismatched_place_ids(pd.read_csv(observed_path))
            if observed_path.exists()
            else set()
        )
        queue = write_daily_queue(
            args.snapshots,
            args.output,
            target_date=args.date,
            excluded_place_ids=mismatched,
        )
        print(
            f"Queue: {len(queue)} unique Places, "
            f"{int(queue['delta_count'].sum()) if not queue.empty else 0} new ratings"
        )
        return
    if args.command == "record-queue-status":
        combined = write_queue_observation_status(
            args.queue,
            args.output,
            status=args.status,
            notes=args.notes,
        )
        print(f"Stored queue status for {len(pd.read_csv(args.queue))} unique Places")
        return
    if args.command == "apply-browser-observations":
        with args.input.open("r", encoding="utf-8") as source:
            records = json.load(source)
        queue = pd.read_csv(args.queue)
        existing = pd.read_csv(args.output) if args.output.exists() else pd.DataFrame()
        observed_at = args.observed_at or datetime.now(timezone.utc).isoformat()
        incoming = browser_observation_rows(records, queue, observed_at)
        combined = replace_cut_observations(existing, incoming, args.cut_date)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        combined.to_csv(args.output, index=False, encoding="utf-8-sig")
        valid = incoming[incoming["status"].eq(OBSERVED_STATUS_OK)]
        observed = sum(len(parse_ratings(value)) for value in valid["observed_ratings"])
        expected = int(queue["delta_count"].sum()) if not queue.empty else 0
        print(
            f"Applied {len(incoming)} daily rows: {observed}/{expected} observed "
            f"({(observed / expected * 100) if expected else 0:.1f}% coverage)"
        )


if __name__ == "__main__":
    main()
