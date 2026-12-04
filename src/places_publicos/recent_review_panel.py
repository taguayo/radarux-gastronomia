"""Temporal charts from validated daily aggregates, never from live samples."""

from pathlib import Path

import pandas as pd
import streamlit as st

from places_publicos.review_insights import CLASSIFIER_VERSION, POLARITIES, SENTIMENTS, TOPICS


def label_columns(kind):
    labels = list(TOPICS) if kind == "topic" else SENTIMENTS if kind == "sentiment" else POLARITIES
    return {label: f"{kind}_{i}" for i, label in enumerate(labels)}


def history_distribution(history, candidates, through, kind, group, chosen="Todos"):
    if history.empty:
        return pd.DataFrame()
    columns = label_columns(kind)
    required = {"place_id", "published_date", "text_reviews", "status", "classifier_version", *columns.values()}
    if not required.issubset(history.columns):
        raise ValueError("El historial no contiene las columnas necesarias para el análisis.")
    valid = history[history.status.eq("ok") & history.classifier_version.eq(CLASSIFIER_VERSION)].copy()
    valid["Fecha"] = pd.to_datetime(valid.published_date, errors="coerce").dt.normalize()
    valid = valid[valid.Fecha.notna() & valid.Fecha.le(pd.Timestamp(through).normalize())]
    if valid.duplicated(["place_id", "Fecha"]).any():
        raise ValueError("El historial contiene cortes diarios duplicados por establecimiento.")
    metadata = candidates.drop_duplicates("place_id")[["place_id", group]]
    valid = valid.drop(columns=[group], errors="ignore").merge(metadata, on="place_id", how="inner")
    if chosen != "Todos":
        valid = valid[valid[group].eq(chosen)]
    numeric = ["text_reviews", *columns.values()]
    valid[numeric] = valid[numeric].apply(pd.to_numeric, errors="coerce")
    if valid[numeric].isna().any().any() or (valid[numeric] < 0).any().any() or (valid[numeric] % 1 != 0).any().any():
        raise ValueError("El historial contiene conteos no válidos.")
    if valid[list(columns.values())].gt(valid.text_reviews, axis=0).any().any():
        raise ValueError("Una clasificación supera el número de textos analizados.")
    if kind == "polarity" and not valid[list(columns.values())].sum(axis=1).eq(valid.text_reviews).all():
        raise ValueError("La polaridad no coincide con el total de textos analizados.")
    if valid.empty:
        return pd.DataFrame()
    daily = valid.groupby("Fecha")[numeric].sum()
    rows, segment = [], 0
    for day in pd.date_range(daily.index.min(), pd.Timestamp(through).normalize(), freq="D"):
        total = int(daily.loc[day, "text_reviews"]) if day in daily.index else 0
        if total == 0:
            segment += 1
        for label, column in columns.items():
            count = int(daily.loc[day, column]) if total else None
            rows.append({"Fecha": day, "Clase": label, "Reseñas": count, "Textos analizados": total,
                         "Porcentaje": count / total if total else None, "Segmento": str(segment) + label})
    return pd.DataFrame(rows)


def analysis_view(data, view):
    """Keep daily counts, or accumulate those counts through each publication day."""
    if data.empty:
        return data.copy()
    result = data.sort_values('Fecha',kind='stable').copy()
    result['Periodo'] = result['Fecha'].dt.strftime('%d-%m-%Y')
    result['Vista'] = view
    if 'Reseñas del día' not in result:
        result['Reseñas del día'] = result['Reseñas']
        result['Textos del día'] = result['Textos analizados']
    result['Reseñas'] = result['Reseñas del día']
    result['Textos analizados'] = result['Textos del día']
    if view == 'Diario':
        result['Porcentaje'] = result['Reseñas del día'] / result['Textos del día'].where(result['Textos del día'].gt(0))
        return result
    daily_totals = result.drop_duplicates('Fecha').set_index('Fecha')['Textos analizados'].fillna(0).cumsum()
    result['Reseñas'] = result['Reseñas'].fillna(0).groupby(result['Clase'],sort=False).cumsum()
    result['Textos analizados'] = result['Fecha'].map(daily_totals)
    classified_total = result.groupby('Fecha')['Reseñas'].transform('sum')
    result['Porcentaje'] = result['Reseñas'] / classified_total.where(classified_total.gt(0))
    result['Reseñas acumuladas'] = result['Reseñas']
    result['Total acumulado'] = result['Textos analizados']
    result['Desde'] = result['Fecha'].min().strftime('%d-%m-%Y')
    return result


def render_history_chart(data, kind, chart_builder, label):
    view = st.radio(label, ['Acumulado','Diario'], horizontal=True, key='recent_review_view_' + kind, label_visibility='collapsed')
    selected = analysis_view(data, view)
    if view == 'Acumulado' and not selected.empty:
        first = selected['Fecha'].min().strftime('%d-%m-%Y')
        last = selected['Fecha'].max().strftime('%d-%m-%Y')
        total = int(selected['Total acumulado'].iloc[-1])
        st.caption(f'Acumulado desde {first} hasta {last}: {total:,} reseñas con texto. Cada fecha incluye todos los días anteriores.')
    st.altair_chart(chart_builder(selected, kind), use_container_width=True)


def render_recent_reviews(candidates, output_dir: Path, through, chart_builder):
    st.caption("Historial de reseñas nuevas validadas hasta el día anterior. Las consultas individuales no modifican esta serie.")
    grouping = st.radio("Comparar análisis por", ["Tipo de servicio", "Categoría"], horizontal=True, key="recent_review_grouping")
    group = "tipo_servicio" if grouping == "Tipo de servicio" else "categoria"
    chosen = st.selectbox(grouping, ["Todos"] + sorted(candidates[group].dropna().astype(str).unique()), key="recent_review_group_" + group)
    filtered_candidates = candidates if chosen == "Todos" else candidates[candidates[group].eq(chosen)]
    institution_options = filtered_candidates.drop_duplicates("place_id")
    names = {str(row.place_id): str(row.nombre_institucion) + " · " + str(row.comuna) for row in institution_options.itertuples()}
    place_id = st.selectbox("Establecimiento", [""] + sorted(names, key=names.get), format_func=lambda pid: names.get(pid, "Todos"), key="recent_review_place_" + group + "_" + chosen)
    if place_id:
        filtered_candidates = filtered_candidates[filtered_candidates["place_id"].astype(str).eq(place_id)]
    path = output_dir / "review_new_analysis.csv"
    if not path.exists():
        history = pd.DataFrame()
    else:
        try:
            history = pd.read_csv(path)
        except (pd.errors.EmptyDataError, pd.errors.ParserError):
            st.error("No fue posible leer el historial de análisis.")
            return
    try:
        data = {kind: history_distribution(history, filtered_candidates, through, kind, group, chosen) for kind in ("topic", "polarity", "sentiment")}
    except ValueError as exc:
        st.error(str(exc))
        return
    st.markdown("**Temas de las reseñas nuevas**")
    if data["topic"].empty:
        st.info("Todavía no hay un corte de reseñas nuevas clasificado y validado para esta selección.")
    else:
        render_history_chart(data["topic"], "topic", chart_builder, "Vista de temas")
    st.caption("Diario: cantidad de textos por tema. Acumulado: participación de cada tema sobre las menciones clasificadas hasta esa fecha. Un texto puede mencionar varios temas.")
    columns = st.columns(2)
    for column, kind, title, note in zip(columns, ["polarity", "sentiment"],
            ["Polaridad de las reseñas", "Análisis de sentimiento"],
            ["Clases excluyentes: positivo, negativo, mixto y neutral.", "Frustración, incertidumbre y gratitud pueden coexistir. El área acumulada distribuye las clasificaciones al 100%."]):
        with column:
            st.markdown("**" + title + "**")
            if data[kind].empty:
                st.info("Sin registros validados.")
            else:
                render_history_chart(data[kind], kind, chart_builder, "Vista de " + title.lower())
            st.caption(note)
    st.caption("Sólo incluye registros recuperados. Los días sin datos no muestran columnas; en el acumulado conservan lo ya observado, sin añadir reseñas.")
