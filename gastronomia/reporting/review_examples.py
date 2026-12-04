"""Select short quoted excerpts, preserving the original words and attribution."""

from datetime import date
import re

from gastronomia.reporting.review_insights import normalize


def excerpt(text, max_words=20, max_characters=260):
    original = text.strip()
    words = list(re.finditer(r"\S+", original))
    if not words:
        return "", False
    selected = [piece for piece in words[:max_words] if piece.end() <= max_characters]
    end = selected[-1].end() if selected else min(len(original), max_characters)
    return original[:end], end < len(original)


SIGNALS = [
    (r"\b(?:buena|excelente|rapida|amable|cordial)\s+atencion\b|\batencion\s+(?:excelente|amable|cordial|rapida)\b|\b(?:personal|equipo|garzon\w*)\b.{0,32}\b(?:amabl\w*|atent\w*|cordial\w*)\b", "destaca la atención del personal"),
    (r"\b(?:mal[ao]?|pesima|horrible|lenta)\s+atencion\b|\batencion\s+(?:mala|pesima|horrible|lenta)\b|\b(?:maltrato|mal trato|groser\w*)\b", "critica la atención o el trato"),
    (r"\b(?:hora\w*|minuto\w*)\b.{0,24}\besper\w*\b|\besper\w*\b.{0,34}\b(?:hora\w*|minuto\w*|mucho)\b|\b(?:se demor\w+|mucha demora|larga espera)\b", "menciona una demora en la atención o el pedido"),
    (r"\b(?:rico|excelente|buen|delicioso)\s+cafe\b|\bcafe\s+(?:rico|excelente|delicioso)\b", "valora el café"),
    (r"\b(?:rico|excelente|buen|delicioso)\s+helado\b|\bhelados?\s+(?:ricos?|excelentes?|deliciosos?)\b", "valora los helados"),
    (r"\bhelados?\b.{0,30}\b(?:derretid\w*|sin sabor)\b|\b(?:derretid\w*|sin sabor)\b.{0,20}\bhelados?\b", "cuestiona el sabor o el estado del helado"),
    (r"\b(?:buen\w*|agradable|acogedor|grato|lindo)\s+ambiente\b|\bambiente\s+(?:acogedor|agradable|grato)\b", "valora el ambiente del local"),
    (r"\b(?:precio\w*\s+(?:caros?|altos?|excesiv\w*)|muy caro|muy cara|excesivamente caro)\b", "considera alto el precio"),
    (r"\b(?:porcion\w*\s+peque\w*|peque\w*\s+porcion\w*|poca cantidad)\b", "cuestiona el tamaño de las porciones"),
    (r"\b(?:buenos?|ricos?|deliciosos?)\s+(?:pastel\w+|sandwich\w*|desayunos?|churros)\b|\b(?:pastel\w+|sandwich\w*|desayunos?|churros)\s+(?:ricos?|deliciosos?|excelentes?)\b", "destaca lo que pidió para comer"),
    (r"\b(?:comida|torta\w*|pastel\w*|pedido|sandwich\w*)\b.{0,26}\b(?:fri[oa]\w*|crud\w*|quemad\w*|seco|malo|mala)\b", "reporta un problema con el producto que recibió"),
    (r"\b(?:estacionamiento\w*|estacionar)\b", "menciona el estacionamiento"),
    (r"\b(?:recomiend\w*|recomendable)\b", "comenta si recomendaría el local"),
]

SUBJECTS = [
    (r"\b(?:atencion|trato|servicio|garzon\w*|personal|equipo)\b", "la atención"),
    (r"\b(?:cafe|espresso|capuchino|cappuccino|latte)\b", "el café"),
    (r"\b(?:helado\w*|gelato)\b", "los helados"),
    (r"\b(?:pastel\w*|torta\w*|churro\w*|postre\w*)\b", "la pastelería y los postres"),
    (r"\b(?:sandwich\w*|comida\w*|desayun\w*|almuerz\w*|once|plato\w*)\b", "la comida"),
    (r"\b(?:precio\w*|caro|cara|costoso|barato)\b", "los precios"),
    (r"\b(?:ambiente|local|terraza|decoraci\w*)\b", "el local"),
    (r"\b(?:tiempo|espera\w*|demor\w*|fila\w*)\b", "el tiempo de espera"),
    (r"\b(?:horario\w*|abiert\w*|cerrad\w*)\b", "el horario"),
]


def summarize_review(text, stars, published):
    clean = normalize(text).strip()
    if not re.search(r"[a-z]{2,}", clean):
        return None
    findings = []
    for pattern, description in SIGNALS:
        for match in re.finditer(pattern, clean):
            prefix = clean[max(0, match.start() - 30):match.start()]
            if description.startswith(("destaca", "valora")) and re.search(r"\b(?:no|nunca|sin)(?:\s+\w+){0,3}\s+$", prefix):
                continue
            findings.append(description)
            break
    subjects = [description for pattern, description in SUBJECTS if re.search(pattern, clean)]
    if findings:
        summary = "La reseña " + " y ".join(findings[:2]) + "."
    elif subjects:
        summary = "El comentario se refiere a " + " y a ".join(subjects[:2]) + "."
    else:
        return None
    return {
        "date": published.isoformat(),
        "stars": stars,
        "text": summary,
        "specificity": min(len(findings), 2) * 3 + min(len(subjects), 2),
    }


def select_examples(candidates, start, end, *, count=2):
    """Pick substantive examples published within the analysis period."""
    candidates = sorted(
        (e for e in candidates if start <= date.fromisoformat(e['date']) <= end),
        key=lambda e: (e['specificity'], e['date']), reverse=True,
    )
    positive = next((e for e in candidates if e["stars"] >= 4), None)
    critical = next((e for e in candidates if e["stars"] <= 2), None)
    if positive and critical:
        other_branch = next((e for e in candidates if e['stars'] <= 2 and e['place_id'] != positive['place_id']), None)
        return [positive, other_branch or critical][:count]
    return candidates[:count]
