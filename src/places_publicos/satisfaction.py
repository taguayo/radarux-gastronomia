from typing import Any

import pandas as pd


SATISFACTION_LEVELS: list[dict[str, Any]] = [
    {
        "label": "Crítico",
        "range": "1,0 a 2,9",
        "risk": "Alta",
        "action": "Intervención urgente: auditar el servicio y reestructurar procesos.",
        "color": "#D64B4B",
        "rgb": [214, 75, 75],
    },
    {
        "label": "Regular",
        "range": "3,0 a 3,9",
        "risk": "Media-Alta",
        "action": "Mejora requerida: implementar planes correctivos a mediano plazo.",
        "color": "#E67E22",
        "rgb": [230, 126, 34],
    },
    {
        "label": "Bueno",
        "range": "4,0 a 4,4",
        "risk": "Media-Baja",
        "action": "Monitorear y ajustar detalles según las quejas puntuales.",
        "color": "#D6B52C",
        "rgb": [214, 181, 44],
    },
    {
        "label": "Excelente",
        "range": "4,5 a 5,0",
        "risk": "Baja",
        "action": "Mantener, reconocer buenas prácticas y replicar el modelo de gestión.",
        "color": "#2E8B57",
        "rgb": [46, 139, 87],
    },
]

SATISFACTION_LABELS = [level["label"] for level in SATISFACTION_LEVELS]
SATISFACTION_COLORS = {level["label"]: level["color"] for level in SATISFACTION_LEVELS}
SATISFACTORY_THRESHOLD = 4.0
EXCELLENT_THRESHOLD = 4.5


def clamp_rating(rating: float | None) -> float:
    if rating is None or pd.isna(rating):
        return float("nan")
    return min(5.0, max(1.0, float(rating)))


def estimate_new_rating(
    current_rating: float,
    current_count: float,
    previous_rating: float,
    previous_count: float,
) -> float:
    values = [current_rating, current_count, previous_rating, previous_count]
    if any(pd.isna(value) for value in values):
        return float("nan")
    new_count = current_count - previous_count
    if new_count <= 0 or abs(current_rating - previous_rating) < 1e-9:
        return float("nan")
    estimate = (
        current_rating * current_count - previous_rating * previous_count
    ) / new_count
    return estimate if 1.0 <= estimate <= 5.0 else float("nan")


def satisfaction_level(rating: float | None) -> str | None:
    if rating is None or pd.isna(rating):
        return None
    if rating < 3.0:
        return SATISFACTION_LABELS[0]
    if rating < 4.0:
        return SATISFACTION_LABELS[1]
    if rating < 4.5:
        return SATISFACTION_LABELS[2]
    return SATISFACTION_LABELS[3]


def satisfaction_rgba(rating: float | None, alpha: int = 190) -> list[int]:
    label = satisfaction_level(rating)
    if label is None:
        return [120, 120, 120, alpha]
    level = next(item for item in SATISFACTION_LEVELS if item["label"] == label)
    return [*level["rgb"], alpha]
