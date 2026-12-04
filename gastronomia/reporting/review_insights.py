"""Static textual taxonomy; no API calls, review storage or temporal tracking."""

from __future__ import annotations

import re
from typing import Any
import unicodedata


TOPICS = {
    "Comida y preparación": r"\b(?:comidas?|platos?|menu|porciones?|desayunos?|almuerzos?|cenas?|sandwich\w*|tortas?|pastel\w*|helados?|gallet\w*|postres?|pan|pollo|ensaladas?|pedidos?\s+equivocad\w*)\b",
    "Bebidas y coctelería": r"\b(?:cafes?|espress?o|express?o|capp?uccino|capuchino|latte|bebidas?|jugos?|tragos?|coctel\w*|cervezas?|vinos?|copas?|pisco|gin|vodka|ron|whisk\w*|mojito\w*|margarita\w*|mocktail\w*)\b",
    "Atención y trato": r"\b(?:atencion|servicio|personal|emplead\w*|garzon\w*|meser\w*|camarer\w*|barist\w*|bartender\w*|trato|amabl\w*|groser\w*|atendi\w*|atiend\w*|atender\w*)\b",
    "Tiempos de espera": r"\b(?:espera\w*|espere|demor\w*|tardaron|fila\w*|lento|lenta|lentitud|\d+\s*(?:horas?|minutos?))\b",
    "Precios y cobros": r"\b(?:precios?|car[oa]s?|costos?|costos[oa]s?|cuesta\w*|cobr\w*|propinas?|boletas?|facturas?|pag(?:o|os|ue|ado|ada|ar|amos|aron))\b",
    "Ambiente": r"\b(?:ambiente|musica|ruido|decoraci\w*|iluminaci\w*|acogedor\w*|bullici\w*|tranquil\w*|volumen\s+de\s+la\s+musica)\b",
    "Instalaciones": r"\b(?:instalaci\w*|infraestruct\w*|terraza\w*|mesas?|sillas?|asientos?|banos?|estacionamiento\w*|accesib\w*|aforo|climatiz\w*|aire\s+acondicionado|wifi|internet)\b",
    "Higiene y limpieza": r"\b(?:higien\w*|limpieza|suciedad|suci[oa]s?|banos?|moscas?|insectos?|cucarachas?|contamin\w*|intoxi(?:c|qu)\w*|con tierra|mal olor)\b",
}
SENTIMENTS = ["Frustración", "Incertidumbre", "Gratitud"]
POLARITIES = ["Positivo", "Negativo", "Mixto", "Neutral"]
CLASSIFIER_VERSION = "lexical-es-gastronomia-v2"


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
        "larga espera", "horas esperando", "espera interminable", "caro", "cara", "comida fria",
        "sin sabor", "quemado", "crudo",
    ))
    positive = stem_matches(cleaned, (
        "bueno", "buena", "excelen", "amabl", "cordial", "gracias", "agradec", "rapid",
        "eficien", "recomiendo", "resolvieron", "solucionaron", "limpio", "limpia", "muy bien",
        "delicios", "sabroso", "sabrosa", "rico", "rica", "acogedor",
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
        "topics": [label for label, pattern in TOPICS.items() if re.search(pattern, normalized)],
        "sentiments": sentiments,
        "polarity": polarity,
    }
