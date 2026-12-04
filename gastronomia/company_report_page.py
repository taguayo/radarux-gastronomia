"""Hoja de reportes RadarUX para una cadena o empresa del catálogo."""

from collections import Counter
from html import escape
import os
from pathlib import Path
import re

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from .catalogo import normalize_text
from .reporting.executive_report import build_report, comparison_html, number, report_html, table
from .reporting.review_examples import select_examples
from .reporting.review_insights import classify_text
from .store import DEFAULT_DB


# Centros identificados en los informes de referencia y en las fichas del catálogo.
SHARED_CENTERS = (
    ("Parque Arauco", "Las Condes", "5413"),
    ("Arauco Maipú", "Maipú", "399"),
    ("Florida Center", "La Florida", "6100"),
    ("Plaza Egaña", "La Reina", "5862"),
    ("Los Dominicos", "Las Condes", "875"),
)
REFERENCE_CHAINS = {"Tavelli", "Cory", "Emporio La Rosa", "Coppelia"}


def center_table(pool, brand):
    rows = []
    for center, commune, street_number in SHARED_CENTERS:
        at_center = pool[
            pool.comuna.eq(commune)
            & pool.direccion.fillna("").str.contains(rf"\b{street_number}\b", regex=True)
            & pool.nombre_institucion.map(normalize_text).str.contains(normalize_text(center), regex=False)
        ]
        own = at_center[at_center.marca.eq(brand)]
        if len(own) == 1:
            rows.extend((center, own.rating.iloc[0], peer.marca, peer.rating)
                        for peer in at_center[at_center.marca.ne(brand)].itertuples(index=False))
    peers = {row[2] for row in rows}
    if len(peers) == 1:
        headers = ("Centro comercial", brand, next(iter(peers)))
        cells = [[escape(center), number(own, 1), number(peer, 1)] for center, own, _, peer in rows]
    else:
        headers = ("Centro comercial", brand, "Competidor")
        cells = [[escape(center), number(own, 1), f"{escape(name)} · {number(peer, 1)}"]
                 for center, own, name, peer in rows]
    return table(headers, cells, empty="Sin fichas comparables en los mismos centros comerciales.")


def report_comparison(report, pool, sample, as_of, month):
    brand = report["category"]
    regions = report["regions"]
    regions_with_data = [row["region"] for row in regions]
    one_region = len(regions_with_data) == 1
    if one_region:
        pool = pool[pool.region.isin(regions_with_data)]
    own = pool[pool.marca.eq(brand)]
    priorities = []
    for name, branch in pool[pool.marca.ne(brand)].groupby("marca"):
        reference = brand in REFERENCE_CHAINS and name in REFERENCE_CHAINS
        same_format = bool(set(branch.categoria) & set(own.categoria))
        shared_communes = len(set(branch.comuna) & set(own.comuna))
        priorities.append((not reference, not same_format, -shared_communes, -len(branch), name))
    peers = {item[-1] for item in sorted(priorities)[:3]}
    pool = pool[pool.marca.isin(peers | {brand})]
    by_brand = []
    for name, places in pool.groupby("marca"):
        peer = report if name == brand else build_report(
            places.assign(categoria=name, estado_revision="verified", score_match=100),
            sample.observations, sample.review_history.iloc[:0], report["through"], name, as_of=as_of, month=month,
        )
        by_brand.append({key: peer[key] for key in ("category", "offices", "rating", "recent", "new_count")})
    by_brand.sort(key=lambda row: (row["category"] != brand, -row["rating"], row["category"].casefold()))
    if one_region:
        region = regions_with_data[0].replace("Metropolitana de Santiago", "Región Metropolitana")
        rows = [[escape(row["category"]), number(row["rating"], 2), number(row["recent"], 2),
                 number(row["new_count"] if row["recent"] is not None else None), number(row["offices"])]
                for row in by_brand]
        regional_table = table(("Cadena", "Rating", "Rating mes", "Nuevas", "Locales"), rows)
        return (
            '<section class="peer-comparison"><h2>Comparación con la competencia</h2><div class="market-tables">'
            f'<div><h3>Por cadena · {escape(region)}</h3>{regional_table}</div>'
            f'<div><h3>En los mismos centros comerciales</h3>{center_table(pool, brand)}</div></div></section>'
        )
    return comparison_html({
        "title": "Comparación por región", "first_column": "Región",
        "rows": [dict(row, category=row["region"]) for row in regions],
    }, brand) + comparison_html({
        "title": "Comparación con la competencia", "first_column": "Cadena", "rows": by_brand,
    }, brand)


def recommendations(report, comments, history):
    def describe_places(counts, guidance):
        items = []
        for place_id, topics in sorted(counts.items(), key=lambda pair: (-sum(pair[1].values()), report["names"][pair[0]]))[:3]:
            label, count = topics.most_common(1)[0]
            mention = "mención" if count == 1 else "menciones"
            items.append(f'<p><strong>{escape(report["names"][place_id])}.</strong> '
                         f'{count} {mention} de {escape(label.lower())}. {guidance}</p>')
        return "".join(items)

    low, high = {}, {}
    for review in comments.itertuples(index=False):
        if pd.isna(review.stars):
            continue
        analysis = classify_text(review.text)
        if review.stars <= 2 and analysis["topics"]:
            low.setdefault(review.place_id, Counter()).update(analysis["topics"])
        if review.stars >= 4 and analysis["polarity"] == "Positivo" and analysis["topics"]:
            high.setdefault(review.place_id, Counter()).update(analysis["topics"])
    if not history.empty:
        days = pd.to_datetime(history.published_date)
        monthly = history[history.place_id.isin(report["ids"]) & days.between(report["start"], report["end"])]
        for label, counts in (("negative_counts", low), ("positive_counts", high)):
            for place, period in monthly.dropna(subset=[label]).groupby("place_id"):
                topics = Counter()
                for value in period[label]:
                    topics.update(value)
                if topics:
                    counts[place] = topics
    correct = describe_places(low, "Revisar los casos con el equipo del local.")
    replicate = describe_places(high, "Identificar y documentar la práctica valorada.")
    summary = (
        f'{number(report["texts"])} reseñas con texto analizadas en {escape(report["month_label"])}.'
        if report["texts"] else "Sin análisis de reseñas con texto para el mes seleccionado."
    )
    return (
        f'<section class="recommendations recommendations-expanded"><h2>Recomendaciones por local</h2>'
        f'<p class="recommendation-summary">{summary}</p><div class="recommendation-columns">'
        '<div><h3>Corregir fallas recurrentes</h3>'
        f'{correct or "<p>Sin reseñas de 1 o 2 estrellas con temas identificables por local.</p>"}</div>'
        '<div><h3>Replicar prácticas bien valoradas</h3>'
        f'{replicate or "<p>Sin reseñas favorables con temas identificables por local.</p>"}'
        '<h3>Medir en el próximo corte</h3>'
        '<p>Registrar por local el rating, las calificaciones y la frecuencia de los temas observados.</p>'
        '</div></div></section>'
    )


def company_report(sample, selected, paper, as_of):
    brand = selected.marca.iloc[0]
    valid = selected[selected.tiene_rating_suficiente]
    own_cut = valid.captured_at.max()
    establishments = sample.establishments
    pool = establishments[
        establishments.tiene_rating_suficiente & establishments.tipo_servicio.isin(valid.tipo_servicio)
    ]
    through = pool.captured_at.max()
    month = min(through.to_period("M"), as_of.to_period("M") - 1)
    candidates = valid.assign(categoria=brand, estado_revision="verified", score_match=100)
    report = build_report(candidates, sample.observations, sample.review_history, through, brand, as_of=as_of, month=month)
    report["api_coverage"] = {"branches": report["offices"]}
    comparisons = report_comparison(report, pool, sample, as_of, month)
    oldest, newest = pool.captured_at.min(), pool.captured_at.max()
    if oldest.date() != newest.date():
        comparisons += (f'<p class="micro">Mediciones de la comparación entre el {oldest:%d-%m-%Y} '
                        f'y el {newest:%d-%m-%Y}.</p>')
    comments = sample.comments[
        sample.comments.place_id.isin(report["ids"]) & sample.comments.day.between(report["start"], report["end"])
    ]
    urls = valid.set_index("place_id").google_maps_uri.to_dict()
    examples = [
        dict(row, rating=row["stars"], office=report["names"][row["place_id"]],
             maps=urls[row["place_id"]], source=f'{row["date"]} · Google Maps')
        for row in select_examples(comments.to_dict("records"), report["start"].date(), report["end"].date())
    ]
    scope = f'{len(selected)} locales documentados · {report["offices"]} fichas con métricas · Cobertura parcial'
    if own_cut.date() != through.date():
        scope += f' · Último corte de la cadena: {own_cut:%d-%m-%Y}'
    return report_html(report, examples, paper, scope, executive_only=False,
                       recommendations=recommendations(report, comments, sample.review_history),
                       company_comparison=comparisons)


def render_company_report(sample):
    documented = sample.establishments[sample.establishments.documentado]
    brands = documented.set_index("marca_id").marca.to_dict()
    if not brands:
        st.info("El catálogo todavía no tiene cadenas o empresas documentadas.")
        return
    options = sorted(brands, key=lambda key: brands[key].casefold())
    rated_brands = set(documented.loc[documented.tiene_rating_suficiente, "marca_id"])
    default = next((key for key in options if brands[key] == "Tavelli" and key in rated_brands),
                   next((key for key in options if key in rated_brands), options[0]))
    left, right = st.columns([3, 1])
    brand = left.selectbox("Cadena o empresa", options, index=options.index(default), format_func=brands.get,
                           help="El reporte incluye toda la red documentada en el catálogo.")
    selected = documented[documented.marca_id.eq(brand)]
    filename = normalize_text(brands[brand]).replace(" ", "-")
    db_path = Path(os.environ.get("GASTRONOMIA_DB", DEFAULT_DB))
    archived = db_path.parent / "reportes-archivados"
    pattern = re.compile(rf"{re.escape(filename)}-(\d{{4}}-(?:0[1-9]|1[0-2]))\.html")
    saved = {
        match[1]: file for file in archived.glob("*.html")
        if (match := pattern.fullmatch(file.name)) and file.is_file()
    }
    if saved and st.checkbox("Ver informe guardado"):
        period = right.selectbox("Mes del informe guardado", sorted(saved, reverse=True))
        archive = saved[period]
        document = archive.read_text(encoding="utf-8")
        st.download_button("Descargar informe guardado", document.encode("utf-8"), archive.name, "text/html")
        components.html(document, height=1250, scrolling=True)
        return
    paper = right.selectbox("Formato de impresión", ["A4", "A3"], key="company_report_paper")
    if brand not in rated_brands:
        st.info(f"{len(selected)} locales documentados. Aún no hay fichas con al menos 10 calificaciones verificadas.")
        return
    as_of = pd.Timestamp.now(tz="America/Santiago").tz_localize(None)
    document = company_report(sample, selected, paper, as_of)
    st.download_button("Descargar reporte HTML", document.encode("utf-8"), f"reporte-{filename}.html", "text/html")
    components.html(document, height=1550 if paper == "A3" else 1250, scrolling=True)
