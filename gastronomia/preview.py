"""Dashboard de valoración con el diseño de la maqueta y el catálogo local."""

from pathlib import Path
import html
import json
import sqlite3

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from st_aggrid import AgGrid, GridOptionsBuilder, JsCode

from places_publicos.clickable_map import build_clickable_place_map
from places_publicos.commune_map import SATISFACTION_MODE, SERVICE_COUNT_MODE
from places_publicos.observed_ratings import observed_period_stats, observed_place_stats, period_bounds
from places_publicos.variations import variation_cutoffs

from . import preview_charts as charts
from .preview_data import DashboardData, load_dashboard_data
from .preview_style import DASHBOARD_STYLE


SECTIONS = ("Resumen", "Detalle", "Insights", "Agente IA", "Reporte", "Reporte por cadena")
THRESHOLD = charts.MIN_PLACE_REVIEWS
BOUNDARIES = Path(__file__).resolve().parents[1] / "data" / "geo" / "chile_comunas.geojson"
DIMENSIONS = {"Categoría": "tipo_servicio", "Subcategoría": "categoria", "Cadena": "marca"}
FORMATTED_RATINGS = {"Rating", "Rating promedio", "Rating ponderado", "Rating inicial", "Rating actual",
                     "Variación rating", "Rating nuevas", "Rating últimos 7 días", "Rating últimos 30 días"}


def number(value):
    return charts.format_number(value) if pd.notna(value) else "s/d"


def rating_label(value, decimals=2):
    return f"{value:.{decimals}f}".replace(".", ",") if pd.notna(value) else "s/d"


def heading(title, note=""):
    st.markdown(f'<div class="chart-title">{html.escape(title)}</div>', unsafe_allow_html=True)
    if note:
        st.markdown(f'<div class="chart-note">{html.escape(note)}</div>', unsafe_allow_html=True)


def filters(data):
    with st.sidebar:
        st.header("Filtros")
        selected = {}
        for column, label in (("region", "Región"), ("categoria", "Subcategoría"),
                              ("tipo_servicio", "Categoría"), ("marca", "Cadena"), ("comuna", "Comuna")):
            selected[column] = charts.selection_filter(label, sorted(data[column].unique()), f"gastro_{column}")
        names = sorted(data.nombre_institucion.unique())
        establishment = st.selectbox("Establecimiento", ["Todos", *names])
        score = st.slider("Score mínimo de matching", 0, 100, 0, 5,
                          help="En 0 se incluyen fichas y directorios sin score registrado.")
        max_count = int(max(THRESHOLD, data.calificaciones.max())) if data.calificaciones.notna().any() else THRESHOLD
        left, right = st.columns(2)
        minimum = left.number_input("Calif. mín.", 0, max_count, THRESHOLD, 10)
        maximum = right.number_input("Calif. máx.", 0, max_count, max_count, 10)
        st.caption("El rango se aplica a los conteos conocidos. Las fichas sin medición siguen identificadas como s/d.")
        if minimum > maximum:
            st.warning("El mínimo de calificaciones no puede ser mayor que el máximo.")
    mask = data.score_match.fillna(0).ge(score)
    for column, values in selected.items():
        mask &= data[column].isin(values)
    if establishment != "Todos":
        mask &= data.nombre_institucion.eq(establishment)
    scoped = data[mask]
    documented = scoped[scoped.documentado]
    missing = documented.calificaciones.isna()
    return (documented[missing | documented.calificaciones.between(minimum, maximum)],
            documented[missing | documented.calificaciones.le(maximum)], scoped)


@st.cache_data(show_spinner=False)
def boundaries():
    return json.loads(BOUNDARIES.read_text(encoding="utf-8-sig"))


def show_map(data):
    st.markdown('<div class="section-kicker">Territorio</div>', unsafe_allow_html=True)
    heading("Resultados por comuna")
    count_mode = "Cantidad de establecimientos"
    mode = st.radio("Variable territorial", [SATISFACTION_MODE, count_mode, "Detalle"],
                    horizontal=True, label_visibility="collapsed", key="gastro_territory")
    notes = {
        SATISFACTION_MODE: "Promedio ponderado de fichas medidas por comuna. El gris indica falta de datos.",
        count_mode: "Sucursales documentadas por comuna, incluidas las que aún no tienen ficha o medición.",
        "Detalle": "Marcadores de sucursales con coordenadas verificadas. Color: calificación. Tamaño: volumen.",
    }
    st.markdown(
        f'<div class="chart-note">{notes[mode]}</div>',
        unsafe_allow_html=True,
    )
    if mode == "Detalle":
        critical = st.checkbox("Mostrar solo nivel Crítico (<3,0)")
        points = data.dropna(subset=["lat", "lng"])
        if critical:
            points = points[points.rating.lt(3)]
        if points.empty:
            st.info("Faltan coordenadas verificadas para mostrar marcadores en esta selección.")
            return
        place_map = build_clickable_place_map(points.assign(categoria=points.tipo_servicio, tipo_servicio=points.categoria))
    else:
        if data.empty:
            st.info("No hay establecimientos para esta selección.")
            return
        if not BOUNDARIES.is_file():
            st.warning("No está disponible la capa de límites comunales de Chile.")
            return
        map_mode = SERVICE_COUNT_MODE if mode == count_mode else SATISFACTION_MODE
        place_map, maximum = charts.commune_choropleth(data, boundaries(), map_mode)
        st.markdown(charts.commune_map_legend(map_mode, maximum), unsafe_allow_html=True)
    components.html(place_map.get_root().render(), height=560, scrolling=False)


def render_summary(data, map_data, sample: DashboardData):
    summary_rated = data[data.tiene_rating_suficiente]
    score = charts.weighted_rating(summary_rated)
    recent = observed_period_stats(sample.observations, set(summary_rated.place_id), "Últimos 7 días", sample.review_date)
    recent_note = "Sin calificaciones de muestra para el período"
    if recent["observed_count"]:
        start, end = period_bounds(sample.review_date, "Últimos 7 días")
        recent_note = f'{number(recent["observed_count"])} observadas en la muestra · {start:%d-%m} al {end:%d-%m-%Y}'
    critical = int(summary_rated.rating.lt(3).sum())
    coverage = len(summary_rated) / len(data) if len(data) else 0
    critical_share = critical / len(summary_rated) if len(summary_rated) else 0
    cards = [
        ("Calificación ponderada", rating_label(score) + " / 5" if pd.notna(score) else "s/d",
         "Fichas con al menos 10 calificaciones", f'<div class="kpi-stars">{charts.star_display(score)}</div>', ""),
        ("Calificación observada últimos 7 días", rating_label(recent["average"]) + " / 5" if recent["observed_count"] else "s/d",
         recent_note, "", ""),
        ("Fichas con métricas", number(len(summary_rated)), f"{coverage:.0%} de las sucursales mostradas", "", ""),
        ("Calificaciones", number(summary_rated.calificaciones.sum(min_count=1)), "Total de las fichas medidas", "", ""),
        ("Nivel crítico", number(critical) if len(summary_rated) else "s/d",
         f"{critical_share:.1%} de las fichas medidas" if len(summary_rated) else "Sin fichas medidas", "", " kpi-critical"),
        ("Total de establecimientos", number(len(data)), "Sucursales documentadas del catálogo", "", ""),
    ]
    st.markdown('<div class="section-kicker">Panorama general</div>', unsafe_allow_html=True)
    card_markup = "".join(
        f'<div class="kpi-card"><div class="kpi-label">{label}</div>'
        f'<div class="kpi-value{style}">{value}</div><div class="kpi-footer">{stars}'
        f'<div class="kpi-note">{note}</div></div></div>'
        for label, value, note, stars, style in cards
    )
    st.markdown(f'<div class="kpi-grid">{card_markup}</div>', unsafe_allow_html=True)
    heading("Composición por categoría", "Sucursales documentadas y calificaciones donde hay medición.")
    composition = charts.service_composition_data(data)
    if composition.empty:
        st.info("Sin establecimientos para esta selección.")
    else:
        st.markdown(charts.service_composition_legend(composition), unsafe_allow_html=True)
        with st.container(key="service_composition"):
            for column, metric, label in zip(st.columns(2, gap="medium"), ("Instituciones", "Calificaciones"),
                                             ("Establecimientos", "Calificaciones"), strict=True):
                with column:
                    heading(label)
                    if composition[metric].isna().all():
                        st.info("Sin datos de calificaciones para esta selección.")
                    else:
                        st.altair_chart(charts.service_composition_chart(composition, metric, show_legend=False),
                                        use_container_width=True)
    distribution, current = st.columns(2, gap="large")
    with distribution:
        heading("Distribución de calificaciones", "Número y proporción de establecimientos por tramo de rating.")
        if summary_rated.empty:
            st.info("Sin establecimientos con rating válido.")
        else:
            st.altair_chart(charts.satisfaction_distribution_chart(data), use_container_width=True)
    with current:
        heading("Calificación por categoría", "Promedio ponderado por cantidad de calificaciones. Umbral: 4,0.")
        by_category = charts.current_service_type_data(data)
        if not by_category.empty:
            st.altair_chart(charts.current_service_type_chart(by_category), use_container_width=True)
        else:
            st.info("Sin fichas con métricas para comparar categorías.")
    heading("Calificación por subcategoría", "Promedio ponderado por cantidad de calificaciones. Umbral: 4,0.")
    by_subcategory = charts.current_category_data(data)
    if not by_subcategory.empty:
        st.altair_chart(charts.current_category_chart(by_subcategory), use_container_width=True)
    else:
        st.info("Sin fichas con métricas para comparar subcategorías.")

    heading("Variaciones")
    grain = st.radio("Período del resumen", ["Día", "Semana", "Mes"], horizontal=True, label_visibility="collapsed")
    selected = sample.snapshots[sample.snapshots.institution_id.isin(summary_rated.institution_id)]
    periods = charts.period_start(selected, grain)
    comparable = periods.groupby(selected.institution_id).transform("nunique").ge(2)
    history = selected[comparable]
    ids, place_ids = set(history.institution_id), set(history.place_id)
    trend = charts.trend_data(history, sample.observations, ids, place_ids, grain)
    if trend.empty:
        st.info("Faltan dos cortes comparables de las mismas fichas para calcular variaciones.")
    else:
        st.altair_chart(charts.variation_chart(trend, charts.period_axis_title(grain)).properties(height=300), use_container_width=True)
    heading("Evolución de la calificación")
    dimension = st.radio("Desagregación de la evolución", list(DIMENSIONS), horizontal=True, label_visibility="collapsed")
    st.markdown(f'<div class="chart-note">Promedio ponderado por {dimension.lower()} en cada período.</div>', unsafe_allow_html=True)
    evolution = charts.dimension_trend_data(history, ids, grain, DIMENSIONS[dimension])
    if evolution.empty:
        st.info("La evolución necesita mediciones de las mismas fichas en más de un período.")
    else:
        st.altair_chart(charts.dimension_trend_chart(evolution, charts.period_axis_title(grain), dimension)
                        .properties(height=310), use_container_width=True)
    show_map(map_data)


GRID_COLUMNS = {
    "nombre_institucion": "Establecimiento", "marca": "Cadena", "tipo_servicio": "Categoría",
    "categoria": "Subcategoría", "region": "Región", "comuna": "Comuna", "rating": "Rating",
    "calificaciones": "Calificaciones", "direccion": "Dirección", "estado_ficha": "Estado de ficha",
    "date_label": "Corte de métricas", "place_id": "Place ID", "fuente": "Fuente", "google_maps_uri": "Mapa",
}
MAP_LINK = JsCode("""
class MapLink {
  init(params) {
    if (!params.value) {
      this.element = document.createElement('span');
      this.element.textContent = 's/d';
      return;
    }
    this.element = document.createElement('a');
    this.element.textContent = 'Mapa';
    this.element.href = params.value;
    this.element.target = '_blank';
    this.element.rel = 'noopener noreferrer';
  }
  getGui() { return this.element; }
}
""")


def grid(data, key, height=360):
    builder = GridOptionsBuilder.from_dataframe(data)
    builder.configure_default_column(sortable=True, resizable=True, floatingFilter=True)
    for column in data.columns:
        if column == "Mapa":
            builder.configure_column(column, filter=False, width=95, cellRenderer=MAP_LINK)
        elif pd.api.types.is_numeric_dtype(data[column]):
            options = {"filter": "agNumberColumnFilter", "type": ["numericColumn"], "width": 145}
            if column in FORMATTED_RATINGS:
                options["valueFormatter"] = charts.decimal_value_formatter(1 if column == "Rating" else 2)
            builder.configure_column(column, **options)
        else:
            builder.configure_column(column, filter="agTextColumnFilter", minWidth=150)
    if len(data.columns):
        builder.configure_column(data.columns[0], pinned="left", lockPinned=True, minWidth=210)
    builder.configure_grid_options(pagination=True, paginationPageSize=25, enableCellTextSelection=True)
    AgGrid(data, gridOptions=builder.build(), height=height, allow_unsafe_jscode=True, key=key)


def establishments_grid(data, key, height=520):
    labels = {"verificado": "Ficha verificada", "directorio_oficial": "Directorio · sin vínculo",
              "pendiente": "Pendiente de verificar"}
    rows = data.assign(estado_ficha=data.estado.map(labels).fillna(data.estado),
                       date_label=data.captured_at.dt.strftime("%d-%m-%Y").fillna("s/d"))
    grid(rows[list(GRID_COLUMNS)].rename(columns=GRID_COLUMNS), key, height)


def variation(data, sample, period):
    history = sample.snapshots[sample.snapshots.institution_id.isin(data.institution_id)]
    before, after, _, _ = variation_cutoffs(history, period, sample.metric_date)
    columns = ["institution_id", "place_id", "rating", "user_rating_count", "cutoff"]
    compared = before[columns].merge(after[columns + ["nombre_institucion", "comuna"]],
                                     on=["institution_id", "place_id"], suffixes=("_first", "_last"))
    compared = compared.dropna(subset=["rating_first", "rating_last"])
    compared = compared[compared.cutoff_first.lt(compared.cutoff_last)]
    observed = observed_place_stats(sample.observations, set(compared.place_id), period, sample.metric_date)
    return pd.DataFrame({
        "Establecimiento": compared.nombre_institucion, "Comuna": compared.comuna,
        "Rating inicial": compared.rating_first, "Rating actual": compared.rating_last,
        "Variación rating": (compared.rating_last - compared.rating_first).round(1),
        "Calificaciones iniciales": compared.user_rating_count_first,
        "Calificaciones actuales": compared.user_rating_count_last,
        "Rating nuevas": compared.place_id.map(lambda pid: observed.get(pid, {}).get("average")).astype(float),
        "Nuevas calificaciones": compared.place_id.map(lambda pid: observed.get(pid, {}).get("count", 0)),
    }).sort_values(["Variación rating", "Nuevas calificaciones"], ascending=[True, False])


def group_table(data, field, label, sample):
    rows = []
    for value, group in data.groupby(field):
        valid = group[group.tiene_rating_suficiente]
        stats = [observed_period_stats(sample.observations, set(group.place_id), period, sample.review_date)
                 for period in ("Últimos 7 días", "Últimos 30 días")]
        rows.append({label: value, "Establecimientos": len(group), "Con rating válido": len(valid),
                     "Rating promedio": valid.rating.mean(), "Rating ponderado": charts.weighted_rating(valid),
                     "Calificaciones": valid.calificaciones.sum(min_count=1), "Rating últimos 7 días": stats[0]["average"],
                     "Rating últimos 30 días": stats[1]["average"]})
    return pd.DataFrame(rows)


def render_detail(data, scoped, sample):
    rated = data[data.tiene_rating_suficiente]
    metrics = [("Establecimientos", len(data)), ("Con rating válido", len(rated)),
               ("Rating promedio", rating_label(rated.rating.mean())),
               ("Rating ponderado", rating_label(charts.weighted_rating(rated))),
               ("Calificaciones", number(rated.calificaciones.sum(min_count=1))),
               ("Sin métricas suficientes", len(data) - len(rated))]
    for column, (label, value) in zip(st.columns(6), metrics, strict=True):
        column.metric(label, value)

    st.subheader("Listado completo")
    st.caption("La tabla incluye dirección, evidencia y fecha del corte. Una celda vacía indica un dato faltante.")
    establishments_grid(data, "gastro_complete_list")
    st.subheader("Variaciones")
    period = st.radio("Período de variación", ["Día", "Últimos 7 días", "Últimos 30 días", "Inicial"],
                      horizontal=True, label_visibility="collapsed")
    changes = variation(rated, sample, period)
    if changes.empty:
        st.info("Aún no hay dos cortes disponibles para calcular variación.")
    else:
        recent = observed_period_stats(sample.observations, set(rated.place_id), period, sample.metric_date)
        st.caption("Rating nuevas y Calificaciones nuevas corresponden a los ejemplos individuales del período.")
        metrics = [("Establecimientos comparados", len(changes)), ("Rating nuevas observadas", rating_label(recent["average"])),
                   ("Nuevas calificaciones", number(changes["Nuevas calificaciones"].sum())),
                   ("Con nuevas calif.", int(changes["Nuevas calificaciones"].gt(0).sum())),
                   ("Promedio variación", f'{changes["Variación rating"].mean():+.1f}')]
        for column, (label, value) in zip(st.columns(5), metrics, strict=True):
            column.metric(label, value)
        grid(changes, f"gastro_changes_{period}", height=480)
    for group, label in (("marca", "Cadena"), ("tipo_servicio", "Categoría"), ("comuna", "Comuna"),
                         ("categoria", "Subcategoría")):
        st.subheader(f"Resultados por {label.lower()}")
        table = group_table(data, group, label, sample)
        if not table.empty:
            grid(table, f"gastro_results_{group}")
        else:
            st.info("Sin establecimientos para esta selección.")
    st.subheader("Establecimientos pendientes de medición o verificación")
    monitoring = scoped[~scoped.tiene_rating_suficiente].sort_values("calificaciones")
    st.caption(f"{number(len(monitoring))} registros con menos de 10 calificaciones, sin métricas o pendientes de verificar.")
    if not monitoring.empty:
        establishments_grid(monitoring, "gastro_monitoring")


def main():
    from .preview_pages import render_agent, render_insights, render_report
    from .company_report_page import render_company_report

    st.set_page_config(page_title="Valoración de Gastronomía en Google Maps", layout="wide",
                       initial_sidebar_state="expanded")
    st.markdown(DASHBOARD_STYLE, unsafe_allow_html=True)
    try:
        sample = load_dashboard_data()
    except (FileNotFoundError, sqlite3.DatabaseError):
        st.title("Valoración de Gastronomía en Google Maps")
        st.error("No se pudo abrir el catálogo privado de gastronomía. Revisa la base configurada para esta instalación.")
        return
    cut_label = f"Corte de métricas · {sample.metric_date:%d-%m-%Y}" if pd.notna(sample.metric_date) else "Sin corte de métricas"
    st.markdown(
        '<div class="dashboard-header"><div><h1>Valoración de Gastronomía en Google Maps</h1>'
        '<p>Restaurantes, bares y cafeterías en Chile</p></div>'
        f'<div class="updated-at">Datos guardados · {cut_label}</div></div>',
        unsafe_allow_html=True,
    )
    data, map_data, scoped = filters(sample.establishments)
    section = st.radio("Sección del dashboard", SECTIONS, horizontal=True, label_visibility="collapsed")
    if section == "Resumen":
        render_summary(data, map_data, sample)
    elif section == "Detalle":
        render_detail(data, scoped, sample)
    elif section == "Insights":
        render_insights(data, sample)
    elif section == "Agente IA":
        render_agent(data, sample)
    elif section == "Reporte":
        render_report(data, sample)
    else:
        render_company_report(sample)
