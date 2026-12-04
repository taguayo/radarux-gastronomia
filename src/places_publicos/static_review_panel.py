"""Static review charts. Rendering never makes a Google or OpenAI request."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from places_publicos.review_insights import CLASSIFIER_VERSION, POLARITIES, SENTIMENTS, TOPICS


from places_publicos.chart_palette import POLARITY_COLORS, SENTIMENT_COLORS


def static_distribution(summary: pd.DataFrame, signals: pd.DataFrame, group: str, kind: str) -> pd.DataFrame:
    labels = list(TOPICS) if kind == "topic" else SENTIMENTS if kind == "sentiment" else POLARITIES
    if summary.empty or "text_reviews" not in summary:
        return pd.DataFrame()
    valid = summary[summary["status"].eq("ok") & summary["classifier_version"].eq(CLASSIFIER_VERSION)].copy()
    valid["text_reviews"] = pd.to_numeric(valid["text_reviews"], errors="coerce").fillna(0)
    valid = valid.drop_duplicates("place_id")
    denominators = valid.groupby(group)["text_reviews"].sum()
    counts = {}
    if kind == "polarity":
        for label in labels:
            values = pd.to_numeric(valid[f"polarity_{label.lower()}"], errors="coerce").fillna(0)
            if not values.between(0, valid["text_reviews"]).all():
                raise ValueError("Invalid polarity count.")
            counts[label] = values.groupby(valid[group]).sum().to_dict()
        if not (valid[[f"polarity_{p.lower()}" for p in POLARITIES]].apply(pd.to_numeric, errors="coerce").sum(axis=1) == valid["text_reviews"]).all():
            raise ValueError("Polarity does not reconcile with analyzable texts.")
    elif not signals.empty:
        selected = signals.merge(valid[["place_id", group]], on="place_id", suffixes=("_old", ""), how="inner")
        selected = selected.drop_duplicates(["place_id", kind])
        field = f"reviews_with_{kind}"
        for label in labels:
            counts[label] = selected[selected[kind].eq(label)].groupby(group)[field].sum().to_dict()
    rows = []
    for group_value, total in denominators.items():
        if total <= 0:
            continue
        for label in labels:
            count = int(counts.get(label, {}).get(group_value, 0))
            if count < 0 or count > total:
                raise ValueError("Review counts exceed the text denominator.")
            rows.append({
                "Grupo": group_value, "Clase": label, "Reseñas": count,
                "Total reseñas": int(total), "Porcentaje": count / total,
                "Etiqueta": f"{count / total:.0%}",
            })
    return pd.DataFrame(rows)


def static_topic_chart(data: pd.DataFrame) -> alt.LayerChart:
    axis = alt.Axis(labelAngle=-38, labelFontSize=10, labelLimit=230, labelOverlap=False, labelAlign="right")
    base = alt.Chart(data).encode(
        x=alt.X("Grupo:N", title=None, axis=axis),
        y=alt.Y("Clase:N", title=None, sort=list(TOPICS), axis=alt.Axis(labelLimit=260, labelFontSize=11)),
        tooltip=[
            alt.Tooltip("Grupo:N"), alt.Tooltip("Clase:N", title="Tema"),
            alt.Tooltip("Reseñas:Q", title="Reseñas que mencionan el tema", format=",.0f"),
            alt.Tooltip("Total reseñas:Q", title="Textos analizados", format=",.0f"),
            alt.Tooltip("Porcentaje:Q", format=".1%"),
        ],
    )
    cells = base.mark_rect().encode(color=alt.Color("Porcentaje:Q", scale=alt.Scale(domain=[0, 1], scheme="tealblues"), legend=alt.Legend(format="%"), title="Reseñas"))
    labels = base.mark_text(fontSize=11).encode(text="Etiqueta:N", color=alt.condition(alt.datum.Porcentaje > .5, alt.value("white"), alt.value("#273444")))
    return alt.layer(cells, labels).properties(height=300)


def static_polarity_chart(data: pd.DataFrame) -> alt.Chart:
    return alt.Chart(data).mark_bar(height=14).encode(
        x=alt.X("Porcentaje:Q", title="Porcentaje de reseñas", stack="zero", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%")),
        y=alt.Y("Grupo:N", title=None, scale=alt.Scale(paddingInner=0.3, paddingOuter=0.15), axis=alt.Axis(labelLimit=165, labelFontSize=10)),
        color=alt.Color("Clase:N", title=None, scale=alt.Scale(domain=POLARITIES, range=POLARITY_COLORS), legend=alt.Legend(orient="bottom", columns=2)),
        order=alt.Order("Orden:Q"),
        tooltip=[alt.Tooltip("Grupo:N"), alt.Tooltip("Clase:N", title="Polaridad"), alt.Tooltip("Reseñas:Q", format=",.0f"), alt.Tooltip("Total reseñas:Q", title="Textos analizados", format=",.0f"), alt.Tooltip("Porcentaje:Q", format=".1%")],
    ).properties(height=380)


def static_sentiment_chart(data: pd.DataFrame) -> alt.LayerChart:
    total = int(data.drop_duplicates("Grupo")["Total reseñas"].sum())
    counts = data.groupby("Clase", as_index=False)["Reseñas"].sum()
    counts["Total reseñas"] = total
    counts["Porcentaje"] = counts["Reseñas"] / total
    counts["Etiqueta"] = counts["Porcentaje"].map(lambda x: f"{x:.0%}")
    base = alt.Chart(counts).encode(
        x=alt.X("Porcentaje:Q", title="Porcentaje de reseñas", scale=alt.Scale(domain=[0, 1.08]), axis=alt.Axis(format="%", values=[0, .25, .5, .75, 1])),
        y=alt.Y("Clase:N", title=None, sort=SENTIMENTS),
        tooltip=[alt.Tooltip("Clase:N", title="Sentimiento"), alt.Tooltip("Reseñas:Q", format=",.0f"), alt.Tooltip("Total reseñas:Q", title="Textos analizados", format=",.0f"), alt.Tooltip("Porcentaje:Q", format=".1%")],
    )
    bars = base.mark_bar(height=28).encode(color=alt.Color("Clase:N", legend=None, scale=alt.Scale(domain=SENTIMENTS, range=SENTIMENT_COLORS)))
    labels = base.mark_text(align="left", dx=5, fontSize=12).encode(text="Etiqueta:N", color=alt.value("#273444"))
    return alt.layer(bars, labels).properties(height=380)


def render_static_reviews(summary: pd.DataFrame, topics: pd.DataFrame, sentiments: pd.DataFrame, candidates: pd.DataFrame, newest: bool = False) -> None:
    st.caption("Últimas cinco reseñas recuperadas por establecimiento; temas, polaridad y sentimiento calculados de sus textos. Es una muestra, no una serie de reseñas nuevas." if newest else "Muestra de hasta cinco reseñas por establecimiento. Incluye las más recientes recuperadas en la tanda nacional y las muestras anteriores. Es un análisis agregado, no un historial diario.")
    if summary.empty:
        st.info("No hay una muestra de reseñas disponible.")
        return
    compatible = summary.get("classifier_version", pd.Series("", index=summary.index)).eq(CLASSIFIER_VERSION)
    if not compatible.any():
        st.info("El corte conservado no contiene la nueva clasificación textual.")
        return
    month = str(summary.loc[compatible, "captured_month"].max())
    selected = summary[compatible & summary["captured_month"].astype(str).eq(month)].copy()
    active_ids = set(candidates["place_id"].astype(str))
    selected = selected[selected["place_id"].astype(str).isin(active_ids)].copy()
    # Refresh classification labels from current metadata, not the old sample labels.
    meta = candidates.drop_duplicates("place_id")[["place_id", "nombre_institucion", "tipo_servicio", "categoria", "comuna"]]
    selected = selected.drop(columns=["nombre_institucion", "tipo_servicio", "categoria", "comuna"], errors="ignore").merge(meta, on="place_id", how="inner")
    successful = selected[selected["status"].eq("ok")].copy()
    if successful.empty:
        st.info("No hay reseñas de esta muestra para los filtros seleccionados.")
        return
    selected_topics = topics[topics["captured_month"].astype(str).eq(month)] if not topics.empty else pd.DataFrame()
    selected_sentiments = sentiments[sentiments["captured_month"].astype(str).eq(month)] if not sentiments.empty else pd.DataFrame()
    grouping = st.radio("Comparar análisis por", ["Tipo de servicio", "Categoría"], horizontal=True, key="static_review_grouping")
    group = "tipo_servicio" if grouping == "Tipo de servicio" else "categoria"
    values = sorted(successful[group].dropna().astype(str).unique())
    chosen = st.selectbox(grouping, ["Todos"] + values, key=f"static_review_value_{group}")
    institution_options = successful[["place_id", "nombre_institucion", "comuna"]].copy()
    if chosen != "Todos":
        successful = successful[successful[group].eq(chosen)]
        institution_options = institution_options[institution_options["place_id"].isin(successful["place_id"])]
    institution_options["label"] = institution_options["nombre_institucion"] + " — " + institution_options["comuna"]
    institution = st.selectbox("Establecimiento", ["Todas"] + sorted(institution_options["label"].tolist()), key=f"static_review_institution_{group}_{chosen}")
    if institution != "Todas":
        chosen_places = institution_options.loc[institution_options["label"].eq(institution), "place_id"]
        successful = successful[successful["place_id"].isin(chosen_places)]
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Corte de la muestra", month)
    k2.metric("Establecimientos consultados", len(successful.drop_duplicates("place_id")))
    k3.metric("Reseñas disponibles", int(successful["reviews_returned"].sum()))
    k4.metric("Textos analizados", int(successful["text_reviews"].sum()))
    st.markdown(f"**Temas por {grouping.lower()}**")
    topic_data = static_distribution(successful, selected_topics, group, "topic")
    if topic_data.empty:
        st.info("No hay textos analizables para esta selección.")
    else:
        st.altair_chart(static_topic_chart(topic_data), use_container_width=True)
        st.caption("Porcentaje de textos que menciona cada tema. Una reseña puede mencionar varios.")
    polarity = static_distribution(successful, pd.DataFrame(), group, "polarity")
    feelings = static_distribution(successful, selected_sentiments, group, "sentiment")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Polaridad de las reseñas**")
        if polarity.empty:
            st.info("No hay textos clasificables.")
        else:
            polarity["Orden"] = polarity["Clase"].map({label: i for i, label in enumerate(POLARITIES)})
            st.altair_chart(static_polarity_chart(polarity), use_container_width=True)
        st.caption("Positivo, negativo, mixto y neutral: clasificación del texto, no de las estrellas.")
    with c2:
        st.markdown("**Análisis de sentimiento**")
        if feelings.empty:
            st.info("No hay textos analizables.")
        else:
            st.altair_chart(static_sentiment_chart(feelings), use_container_width=True)
        st.caption("Frustración, incertidumbre y gratitud pueden coexistir o no aparecer.")
    st.caption("Clasificación por reglas lingüísticas; puede contener errores. Los porcentajes usan únicamente textos analizables. Fuente: Google Maps.")
