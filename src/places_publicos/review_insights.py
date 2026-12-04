"""Static textual taxonomy; no API calls, review storage or temporal tracking."""

from __future__ import annotations

import re
from typing import Any
import unicodedata


TOPICS = {
    "Resolución": (
        "resol", "solucion", "error", "volver", "pendiente", "rechaz",
        "tramite fall", "tramite complet", "entregaron", "obtuv",
    ),
    "Trato": ("amabl", "cordial", "respet", "trato", "groser", "maltrat", "empati", "indiferen"),
    "Información": ("inform", "requisit", "explic", "orient", "instruccion", "horario", "senal"),
    "Tiempo de espera": ("esper", "fila", "demor", "lent", "rapid", "puntual", "tard", "hora", "minuto"),
    "Infraestructura y accesibilidad": (
        "infraestruct", "limpi", "suci", "bano", "comod", "edificio", "rampa", "acces",
        "discapaci", "estacionamiento", "telefon", "llamad", "internet", "canal", "web",
    ),
    "Seguridad": ("segur", "riesgo", "robo", "vigil", "guardia", "peligro"),
}
SENTIMENTS = ["Frustración", "Incertidumbre", "Gratitud"]
POLARITIES = ["Positivo", "Negativo", "Mixto", "Neutral"]
CLASSIFIER_VERSION = "lexical-es-v2"


def normalize(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", value.lower()) if not unicodedata.combining(c))


def stem_matches(text: str, stems: tuple[str, ...]) -> bool:
    tokens = re.findall(r"[a-z]+", text)
    return any(stem in text if " " in stem else any(t.startswith(stem) for t in tokens) for stem in stems)


def classify_text(text: str) -> dict[str, Any]:
    normalized = normalize(text).strip()
    if not re.search(r"[a-z]", normalized):
        return {"has_text": False, "topics": [], "sentiments": [], "polarity": ""}
    # Negated positive phrases must not create positive or mixed polarity.
    cleaned = re.sub(
        r"\b(?:no|nunca|nada)\s+(?:es\s+|fue\s+|son\s+|muy\s+)?"
        r"(?:buena?|amable\w*|rapid\w*|eficient\w*|resolvi\w*|solucion\w*|recomend\w*|clar\w*)",
        " negativo ", normalized,
    )
    negative = stem_matches(cleaned, (
        "negativo", "mal", "pesim", "groser", "lento", "lenta", "demor", "suci", "error",
        "decepcion", "inoper", "frustr", "indiferen", "robo", "peligro", "lamentable", "caid",
        "no resolv", "no solucion", "sin solucion", "no funciona", "sistema caido",
        "no queda claro", "no entiendo", "no inform", "no atiend", "no explic", "no hay informacion",
        "larga espera", "horas esperando", "espera interminable",
    ))
    positive = stem_matches(cleaned, (
        "bueno", "buena", "excelen", "amabl", "cordial", "gracias", "agradec", "rapid",
        "eficien", "recomiendo", "resolvieron", "solucionaron", "limpio", "limpia", "muy bien",
    ))
    polarity = "Mixto" if positive and negative else "Positivo" if positive else "Negativo" if negative else "Neutral"
    sentiments = []
    if negative and stem_matches(normalized, (
        "frustr", "pesim", "reclamo", "inoper", "burocr", "demor", "lent", "groser", "mal",
        "no resolv", "no solucion", "sin solucion", "caid", "esperando", "espera interminable",
    )):
        sentiments.append("Frustración")
    if stem_matches(normalized, (
        "duda", "no queda claro", "no entiendo", "no se si", "nadie explica", "informacion contradictoria",
        "no inform", "no hay informacion", "no explic", "confus", "desconozco",
    )):
        sentiments.append("Incertidumbre")
    if stem_matches(cleaned, ("gracias", "agradec", "felicit", "excelen", "amabl", "cordial")):
        sentiments.append("Gratitud")
    return {
        "has_text": True,
        "topics": [label for label, stems in TOPICS.items() if stem_matches(normalized, stems)],
        "sentiments": sentiments,
        "polarity": polarity,
    }
