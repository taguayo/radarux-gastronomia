"""Hojas de reseñas, agente y reporte del dashboard gastronómico."""

from collections import Counter

import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from places_publicos.chart_palette import POLARITY_COLORS, RATING_PALETTE, SENTIMENT_COLORS
from places_publicos.matching import normalize_text
from places_publicos.observed_ratings import parse_ratings
from places_publicos.recent_review_panel import analysis_view
from places_publicos.static_review_panel import static_polarity_chart, static_sentiment_chart

from . import preview_charts as charts
from .preview import DIMENSIONS, establishments_grid, number, rating_label, variation
from .preview_style import AGENT_STYLE
from .reporting.executive_report import build_report, report_html
from .reporting.review_examples import select_examples
from .reporting.review_insights import POLARITIES, SENTIMENTS, TOPICS, classify_text

SIGNALS = {
    "topics": (tuple(TOPICS), RATING_PALETTE),
    "polarity": (POLARITIES, POLARITY_COLORS),
    "sentiments": (SENTIMENTS, SENTIMENT_COLORS),
}


@st.cache_data(show_spinner=False)
def classify_comments(comments):
    classifications = {text: classify_text(text) for text in comments.text.unique()}
    return comments.assign(
        topics=comments.text.map(lambda text: classifications[text]["topics"]),
        polarity=comments.text.map(lambda text: [classifications[text]["polarity"]]),
        sentiments=comments.text.map(lambda text: classifications[text]["sentiments"]),
    )


def select_place(data, key):
    options = data.loc[data.ficha_verificada].set_index("place_id").nombre_institucion.to_dict()
    return st.selectbox("Establecimiento", ["", *sorted(options, key=options.get)],
                        format_func=lambda pid: options.get(pid, "Todos"), key=key)


def signal_rows(data, group, signal):
    labels, _ = SIGNALS[signal]
    rows = []
    for label, sample in data.groupby(group, sort=True):
        counts = Counter(value for values in sample[signal] for value in values)
        for order, name in enumerate(labels):
            rows.append({"Grupo": label, "Clase": name, "Reseñas": counts[name],
                         "Total reseñas": len(sample), "Porcentaje": counts[name] / len(sample),
                         "Etiqueta": f"{counts[name] / len(sample):.0%}", "Orden": order})
    return pd.DataFrame(rows)


def topic_heatmap(rows):
    base = alt.Chart(rows).encode(
        x=alt.X("Grupo:N", title=None, axis=alt.Axis(labelAngle=-38, labelLimit=230, labelFontSize=10)),
        y=alt.Y("Clase:N", sort=list(TOPICS), title=None, axis=alt.Axis(labelLimit=260, labelFontSize=11)),
        tooltip=["Grupo:N", alt.Tooltip("Clase:N", title="Tema"), "Reseñas:Q", "Total reseñas:Q",
                 alt.Tooltip("Porcentaje:Q", format=".1%")],
    )
    cells = base.mark_rect().encode(color=alt.Color("Porcentaje:Q", title="Reseñas",
                                                  scale=alt.Scale(domain=[0, 1], scheme="tealblues"),
                                                  legend=alt.Legend(format="%")))
    values = base.mark_text(fontSize=11).encode(
        text="Etiqueta:N", color=alt.condition(alt.datum.Porcentaje > .5, alt.value("white"), alt.value("#273444")),
    )
    return (cells + values).properties(height=300)


def dated_signal_rows(comments, aggregate, signal):
    totals = signal_rows(comments, "day", signal).rename(
        columns={"Grupo": "Fecha", "Total reseñas": "Textos analizados"})
    column = {"topics": "topic_counts", "polarity": "polarity_counts", "sentiments": "sentiment_counts"}[signal]
    rows = []
    for date, day in aggregate.groupby("day"):
        counts = Counter()
        for values in day[column]:
            counts.update(values)
        for index, label in enumerate(SIGNALS[signal][0]):
            rows.append({"Fecha": date, "Clase": label, "Reseñas": counts[label],
                         "Textos analizados": int(day.text_reviews.sum()), "Orden": index})
    if not rows:
        return totals
    combined = pd.concat([totals, pd.DataFrame(rows)], ignore_index=True)
    combined = combined.groupby(["Fecha", "Clase", "Orden"], as_index=False)[["Reseñas", "Textos analizados"]].sum()
    combined["Porcentaje"] = combined["Reseñas"] / combined["Textos analizados"]
    return combined


def signal_history(rows, signal):
    labels, colors = SIGNALS[signal]
    view = st.radio(f"Vista de {signal}", ["Acumulado", "Diario"], horizontal=True,
                    label_visibility="collapsed", key=f"gastro_view_{signal}")
    values = analysis_view(rows, view)
    historical = view == "Acumulado"
    field = "Reseñas acumuladas" if historical else "Reseñas del día"
    if historical:
        totals = values[values.Fecha.eq(values.Fecha.max())].set_index("Clase")["Reseñas acumuladas"]
        labels = sorted(labels, key=lambda name: -totals[name])
        color_by_label = dict(zip(SIGNALS[signal][0], colors))
        colors = [color_by_label[name] for name in labels]
    values["Orden"] = values.Clase.map({name: order for order, name in enumerate(labels)})
    base = alt.Chart(values)
    mark = base.mark_area(interpolate="linear") if historical else base.mark_bar()
    chart = mark.encode(
        x=alt.X("Periodo:N", title=None, sort=values.Periodo.drop_duplicates().tolist(), axis=alt.Axis(labelAngle=-40)),
        y=alt.Y(f"{field}:Q", title="Participación acumulada" if historical else "Total de reseñas",
                stack="normalize" if historical else "zero",
                axis=alt.Axis(format="%" if historical else "d")),
        color=alt.Color("Clase:N", title=None, scale=alt.Scale(domain=list(labels), range=list(colors[:len(labels)])),
                        legend=alt.Legend(orient="bottom", columns=2)),
        order=alt.Order("Orden:Q", sort="ascending"),
        tooltip=["Periodo:N", "Clase:N", alt.Tooltip(f"{field}:Q"), alt.Tooltip("Porcentaje:Q", format=".1%")],
    ).properties(height=380)
    st.altair_chart(chart, use_container_width=True)


def render_insights(data, sample):
    st.subheader("Reseñas, sentimientos y temas")
    historical = st.radio("Fuente de reseñas", ["Muestra guardada", "Por fecha de publicación"],
                          horizontal=True) == "Muestra guardada"
    st.markdown("**Leer reseñas por establecimiento**")
    category = st.selectbox("Categoría", ["Todos", *sorted(data.tipo_servicio.unique())], key="gastro_review_category")
    candidates = data if category == "Todos" else data[data.tipo_servicio.eq(category)]
    place = select_place(candidates, f"gastro_review_place_{category}")
    if st.button("Ver reseñas guardadas", disabled=not place) and place:
        selected = sample.comments[sample.comments.place_id.eq(place)]
        if selected.empty:
            st.info("No hay extractos guardados para esta ficha.")
        url = candidates.loc[candidates.place_id.eq(place), "google_maps_uri"].iloc[0]
        for review in selected.tail(5).iloc[::-1].itertuples():
            with st.container(border=True):
                st.markdown(f"**{'★' * int(review.stars)} · Google Maps**")
                author = f" · {review.author}" if pd.notna(review.author) and review.author else ""
                st.caption(f"{review.day:%d-%m-%Y}{author}")
                prefix = "[…] " if review.quote_leading_truncated else ""
                suffix = " […]" if review.quote_truncated else ""
                st.write(prefix + review.text + suffix)
                if isinstance(url, str) and url.startswith("https://"):
                    st.link_button("Ver ficha de Google Maps", url)
    st.markdown("---")
    if data.empty:
        st.info("No hay establecimientos para los filtros seleccionados.")
        return
    st.caption("Muestra parcial. La vista por fecha incluye el análisis de las reseñas recuperadas por la API.")
    group = st.radio("Comparar análisis por", ["Categoría", "Subcategoría"], horizontal=True)
    field = DIMENSIONS[group]
    chosen = st.selectbox(group, ["Todos", *sorted(data[field].unique())], key=f"gastro_signals_{group}")
    filtered = data if chosen == "Todos" else data[data[field].eq(chosen)]
    place_filter = select_place(filtered, f"gastro_signals_place_{group}_{chosen}")
    if place_filter:
        filtered = filtered[filtered.place_id.eq(place_filter)]
    comments = classify_comments(sample.comments)
    comments = comments.merge(filtered[["place_id", field]], on="place_id", how="inner")
    aggregate = pd.DataFrame(columns=["day"])
    if not historical and not sample.review_history.empty:
        aggregate = sample.review_history[
            sample.review_history.place_id.isin(filtered.place_id) & sample.review_history.topic_counts.notna()
        ].copy()
        aggregate["day"] = pd.to_datetime(aggregate.published_date)
        # Cada ficha y día usa el análisis de la lectura o los extractos archivados.
        keys = pd.MultiIndex.from_frame(aggregate[["place_id", "day"]])
        comments = comments[~pd.MultiIndex.from_frame(comments[["place_id", "day"]]).isin(keys)]
    observed = sample.observations[sample.observations.place_id.isin(filtered.place_id)]
    count = observed.observed_ratings.map(lambda raw: len(parse_ratings(raw))).sum()
    cut = sample.review_date.strftime("%d-%m-%Y") if pd.notna(sample.review_date) else "s/d"
    for col, label, value in zip(
        st.columns(4), ["Corte de la muestra", "Fichas con muestra", "Estrellas observadas",
                        "Extractos con texto" if historical else "Reseñas con texto analizadas"],
        [cut, observed.place_id.nunique(), int(count), len(comments) + int(aggregate.get("text_reviews", pd.Series()).sum())],
        strict=True,
    ):
        col.metric(label, value)
    if comments.empty and aggregate.empty:
        st.info("Faltan reseñas con texto para calcular temas, polaridad y sentimiento en esta selección.")
    elif historical:
        st.markdown(f"**Temas por {group.lower()}**")
        st.altair_chart(topic_heatmap(signal_rows(comments, field, "topics")), use_container_width=True)
        left, right = st.columns(2)
        with left:
            st.markdown("**Polaridad de las reseñas**")
            st.altair_chart(static_polarity_chart(signal_rows(comments, field, "polarity")), use_container_width=True)
        with right:
            st.markdown("**Análisis de sentimiento**")
            st.altair_chart(static_sentiment_chart(signal_rows(comments, field, "sentiments")), use_container_width=True)
    else:
        st.markdown("**Temas por fecha de publicación**")
        signal_history(dated_signal_rows(comments, aggregate, "topics"), "topics")
        left, right = st.columns(2)
        with left:
            st.markdown("**Polaridad de las reseñas**")
            signal_history(dated_signal_rows(comments, aggregate, "polarity"), "polarity")
        with right:
            st.markdown("**Análisis de sentimiento**")
            signal_history(dated_signal_rows(comments, aggregate, "sentiments"), "sentiments")
    st.markdown("---")
    st.subheader("Rating vs calificaciones")
    data = data[data.tiene_rating_suficiente]
    if data.empty:
        st.info("Faltan fichas con métricas para mostrar la dispersión y los resultados por establecimiento.")
        return
    left, right, _ = st.columns([1, 1, 4])
    maximum = int(data.calificaciones.max())
    low = left.number_input("Calif. mín. del gráfico", 0, maximum, int(data.calificaciones.min()))
    high = right.number_input("Calif. máx. del gráfico", 0, maximum, maximum)
    points = data[data.calificaciones.between(low, high)]
    if points.empty:
        st.info("No hay fichas medidas dentro del rango.")
    else:
        st.altair_chart(charts.scatter_chart(points), use_container_width=True)
    st.subheader("Resultados críticos")
    critical = data[data.rating.lt(3)].nsmallest(10, "rating")
    if critical.empty:
        st.info("Ninguna ficha medida de esta selección obtuvo menos de 3,0.")
    else:
        establishments_grid(critical, "gastro_critical", 410)
    st.subheader("Mayor volumen de calificaciones")
    establishments_grid(data.nlargest(10, "calificaciones"), "gastro_high_volume", 410)


SUGGESTIONS = (
    "Resume la selección actual", "Compara las categorías", "Compara las cadenas",
    "Identifica las sucursales con menor rating", "Compara las comunas", "Describe el último cambio",
)


def agent_answer(question, data, sample):
    valid = data[data.tiene_rating_suficiente]
    query = normalize_text(question)
    if any(word in query for word in ("cambio", "variacion", "evolucion")):
        compared = variation(valid, sample, "Últimos 7 días")
        if compared.empty:
            return "Para medir el cambio hacen falta dos cortes comparables de las mismas fichas en el período."
        return (f"En los últimos siete días del corte se compararon **{len(compared)} locales**. "
                f"La diferencia media fue de **{compared['Variación rating'].mean():+.2f} estrellas**.")
    scope = f"**{len(data)} sucursales documentadas**, con métricas en **{len(valid)} fichas**"
    if valid.empty:
        return f"La selección reúne {scope}. Faltan calificación y volumen para el análisis de Google Maps."
    dates = valid.captured_at.dt.normalize().dropna().unique()
    cutoff = f" · Corte {pd.Timestamp(dates[0]):%d-%m-%Y}" if len(dates) == 1 else " · Último corte disponible por ficha"
    if any(word in query for word in ("menor", "critico", "peor")):
        return f"{scope}{cutoff}.\n\n**Locales medidos con menor rating**\n\n" + "\n".join(
            f"- {row.nombre_institucion} · {rating_label(row.rating, 1)} / 5"
            for row in valid.nsmallest(5, "rating").itertuples()
        )
    for field, keywords in (("marca", ("cadena", "marca")), ("comuna", ("comuna",)), ("tipo_servicio", ("categoria",))):
        if any(word in query for word in keywords):
            groups = valid.groupby(field)
            denominators = data.groupby(field).size()
            values = sorted(((name, charts.weighted_rating(group), len(group)) for name, group in groups),
                            key=lambda item: -item[1])
            rows = [f"- {name} · {rating_label(value)} / 5 · {count} de {denominators[name]} fichas medidas"
                    for name, value, count in values]
            rows.extend(f"- {name} · sin fichas medidas" for name in denominators.index if name not in groups.groups)
            return f"{scope}{cutoff}.\n\n**Calificación ponderada**\n\n" + "\n".join(rows)
    if not any(term in query for term in ("resum", "seleccion", "rating", "calificacion",
                                          "establecimiento", "sucursal", "ficha", "cobertura")):
        return "Puedes usar las preguntas sugeridas para comparar cadenas, categorías y comunas o revisar el último cambio."
    weighted = rating_label(charts.weighted_rating(valid))
    return (f"La selección incluye {scope}{cutoff}. Las fichas reúnen "
            f"**{number(valid.calificaciones.sum())} calificaciones** y promedian **{weighted} / 5** ponderado por volumen.")


def render_agent(data, sample):
    st.markdown(AGENT_STYLE, unsafe_allow_html=True)
    st.subheader("Agente de análisis")
    st.caption("El agente calcula sus respuestas sobre los datos guardados y los filtros de la selección.")
    title, clear = st.columns([5, 1])
    title.markdown("**Preguntas sugeridas**")
    if clear.button("Limpiar", use_container_width=True):
        st.session_state.pop("gastro_saved_messages", None)
    history = st.session_state.setdefault("gastro_saved_messages", [])
    selected = None
    columns = st.columns(3)
    for index, suggestion in enumerate(SUGGESTIONS):
        if columns[index % 3].button(suggestion, use_container_width=True):
            selected = suggestion
    with st.container(height=430, border=True):
        if not history:
            with st.chat_message("assistant"):
                st.markdown(agent_answer("Resume la selección actual", data, sample))
        for message in history:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])
    typed = st.chat_input("Pregunta sobre los datos filtrados")
    if question := (selected or typed):
        history.extend(({"role": "user", "content": question},
                        {"role": "assistant", "content": agent_answer(question, data, sample)}))
        st.rerun()
    st.markdown('<div style="height: 5rem;"></div>', unsafe_allow_html=True)


def render_report(data, sample):
    st.subheader("Reporte ejecutivo")
    if data.empty:
        st.info("No hay categorías para los filtros seleccionados.")
        return
    left, center, right = st.columns([2, 2, 1])
    categories = sorted(data.tipo_servicio.unique())
    coverage = data.groupby("tipo_servicio").tiene_rating_suficiente.sum()
    category = left.selectbox("Categoría del reporte", categories, index=categories.index(coverage.idxmax()))
    paper = right.selectbox("Formato de impresión", ["A3", "A4"])
    category_data = data[data.tipo_servicio.eq(category)]
    brand = center.selectbox("Cadena del reporte", ["Todas", *sorted(category_data.marca.unique())])
    selected = category_data if brand == "Todas" else category_data[category_data.marca.eq(brand)]
    valid = selected[selected.tiene_rating_suficiente]
    st.caption(f"{len(selected)} sucursales documentadas · {len(valid)} fichas con métricas.")
    if valid.empty:
        st.info("Faltan fichas con calificación y volumen para generar el reporte de esta selección.")
        return
    subject = category if brand == "Todas" else brand
    through = valid.captured_at.max()
    as_of = pd.Timestamp.now(tz="America/Santiago").tz_localize(None)
    month = min(through.to_period("M"), as_of.to_period("M") - 1)
    candidates = selected.assign(categoria=subject, estado_revision=selected.ficha_verificada.map(
        {True: "verified", False: "source_only"}), score_match=selected.ficha_verificada.astype(int) * 100)
    report = build_report(candidates, sample.observations, sample.review_history, through, subject,
                          as_of=as_of, month=month)
    report["api_coverage"] = {"branches": len(valid)}
    report['comparison'] = {'title': 'Comparación por región', 'first_column': 'Región',
                            'rows': [dict(stats, category=stats['region']) for stats in report['regions']]}
    peer_pool = category_data[category_data.tiene_rating_suficiente]
    if brand != "Todas":
        peer_pool = peer_pool[peer_pool.comuna.isin(valid.comuna)]
    competitors = []
    for name, group in peer_pool.groupby("marca"):
        stats = build_report(group.assign(categoria=name, estado_revision="verified", score_match=100),
                             sample.observations, pd.DataFrame(), through, name, as_of=as_of, month=month)
        competitors.append({key: stats[key] for key in ("category", "offices", "rating", "recent", "new_count")})
    report['competitors'] = {'title': 'Comparación con la competencia', 'first_column': 'Cadena',
                             'note': ('Fichas medidas en las comunas de la cadena y dentro de los filtros activos.'
                                      if brand != "Todas" else 'Fichas medidas dentro de los filtros activos.'),
                             'rows': competitors}
    comments = sample.comments[sample.comments.place_id.isin(report["ids"])]
    urls = valid.set_index("place_id").google_maps_uri.to_dict()
    examples = []
    for example in select_examples(comments.to_dict("records"), report["start"].date(), report["end"].date()):
        pid = example["place_id"]
        examples.append(dict(example, rating=example["stars"], office=report["names"][pid],
                             maps=urls[pid], source=f'{example["date"]} · Google Maps'))
    scope = f"{len(selected)} sucursales documentadas · {len(valid)} fichas con métricas · Cobertura parcial"
    document = report_html(report, examples, paper, scope, executive_only=False)
    if report["texts"] == 0:
        st.info("Sin reseñas con texto en el mes del reporte para esta selección.")
    if st.button("Preparar descarga"):
        st.session_state["gastro_export"] = (subject, paper, document)
    if st.session_state.get("gastro_export") == (subject, paper, document):
        st.download_button("Descargar reporte preparado", document.encode("utf8"),
                           f"reporte-gastronomia-{normalize_text(subject).replace(' ', '-')}.html", "text/html")
    components.html(document, height=1550 if paper == "A3" else 1250, scrolling=True)
