"""Gráficos y componentes visuales adaptados de dashboard.py en 1e01414."""

import html

import altair as alt
import folium
import pandas as pd
import streamlit as st
from st_aggrid import JsCode

from places_publicos.chart_palette import RATING_PALETTE
from places_publicos.clickable_map import create_base_map
from places_publicos.commune_map import SATISFACTION_MODE, enrich_commune_geojson
from places_publicos.observed_ratings import observed_trend_data
from places_publicos.satisfaction import (
    SATISFACTION_COLORS, SATISFACTION_LABELS, SATISFACTION_LEVELS, SATISFACTORY_THRESHOLD, satisfaction_level,
)

SERVICE_TYPES = ("Restaurantes", "Bares", "Cafeterías")
SERVICE_TYPE_COLORS = dict(zip(SERVICE_TYPES, ("#0F8B8D", "#E45756", "#F2A541"), strict=True))

MIN_PLACE_REVIEWS = 10
HORIZONTAL_BAR_STEP = 44
HORIZONTAL_BAR_HEIGHT = 24
SUMMARY_RATING_CHART_HEIGHT = 224
MONTH_NAMES_ES = {
    1: "enero",
    2: "febrero",
    3: "marzo",
    4: "abril",
    5: "mayo",
    6: "junio",
    7: "julio",
    8: "agosto",
    9: "septiembre",
    10: "octubre",
    11: "noviembre",
    12: "diciembre",
}
CATEGORY_CHART_COLORS = [
    "#2F6B8A",
    "#D85C4A",
    "#2A9D8F",
    "#E9A23B",
    "#735DA5",
    "#5A7D5A",
    "#C44E7A",
    "#5678A6",
    "#A76D3D",
    "#66717E",
    "#8E6C88",
    "#4F8F89",
    "#B67A3C",
    "#7D8F4E",
    "#A55B5B",
    "#4F6D9A",
]


def format_number(value: float | int) -> str:
    return f"{int(value):,}".replace(",", ".")


def weighted_rating(data: pd.DataFrame) -> float:
    weighted = data.dropna(subset=["rating"])
    total = weighted["calificaciones"].sum()
    if total == 0:
        return float("nan")
    return (weighted["rating"] * weighted["calificaciones"]).sum() / total


def star_display(rating: float) -> str:
    if pd.isna(rating):
        return "☆☆☆☆☆"
    filled = max(0, min(5, int(round(rating))))
    return "★" * filled + "☆" * (5 - filled)


def normalize_all_option(key: str, all_option: str) -> None:
    previous_key = f"{key}_previous"
    selected = list(st.session_state.get(key, []))
    previous = list(st.session_state.get(previous_key, []))

    if not selected:
        st.session_state[key] = [all_option]
        st.session_state[previous_key] = [all_option]
        return
    if all_option in selected and len(selected) > 1:
        if all_option not in previous:
            st.session_state[key] = [all_option]
        else:
            st.session_state[key] = [option for option in selected if option != all_option]
    st.session_state[previous_key] = list(st.session_state.get(key, []))


def selection_filter(label: str, options: list[str], key: str) -> list[str]:
    all_option = "Todas"
    valid_options = [all_option] + options
    previous_key = f"{key}_previous"
    if key not in st.session_state:
        st.session_state[key] = [all_option]
    else:
        st.session_state[key] = [option for option in st.session_state[key] if option in valid_options]
        if not st.session_state[key]:
            st.session_state[key] = [all_option]
    if previous_key not in st.session_state:
        st.session_state[previous_key] = list(st.session_state[key])

    selected = st.multiselect(
        label,
        valid_options,
        key=key,
        on_change=normalize_all_option,
        args=(key, all_option),
    )
    st.session_state[previous_key] = list(selected)
    if all_option in selected:
        st.caption(f"{label}: todas seleccionadas")
        return options
    if not selected:
        st.warning(f"Selecciona al menos una opción de {label}.")
        return []
    return [option for option in selected if option != all_option]


def decimal_value_formatter(decimal_places: int) -> JsCode:
    return JsCode(
        f"""
        function(params) {{
          if (params.value == null || params.value === '') return '';
          const value = Number(params.value);
          return Number.isFinite(value) ? value.toFixed({decimal_places}).replace('.', ',') : '';
        }}
        """
    )


def commune_choropleth(
    data: pd.DataFrame, boundaries: dict, mode: str, carto_api_key: str = ""
) -> tuple[folium.Map, int]:
    if "codigo_region" in data and not data.empty:
        region_codes = {str(int(float(x))).zfill(2) for x in data["codigo_region"].dropna()}
        boundaries = {**boundaries, "features": [f for f in boundaries.get("features", []) if str(f["properties"].get("CUT_REG", "13")).zfill(2) in region_codes]}
    geojson, maximum = enrich_commune_geojson(boundaries, data, mode)
    for feature in geojson["features"]:
        values = feature["properties"]
        values["ratings_label"] = format_number(values["total_ratings"]) if values["rated_count"] else "s/d"
        values["unknown_count"] = values["service_count"] - values["above_ten_count"] - values["below_minimum_count"]
    commune_map = create_base_map([-33.62, -70.78], 8, carto_api_key)
    folium.GeoJson(
        geojson,
        name="Comunas de Chile",
        style_function=lambda feature: {
            "fillColor": "#{:02x}{:02x}{:02x}".format(
                *feature["properties"]["fill_color"][:3]
            ),
            "fillOpacity": 0.75,
            "color": "#ffffff",
            "weight": 1,
        },
        highlight_function=lambda _: {
            "weight": 1.2, "color": "#ffffff", "fillOpacity": 0.82
        },
        tooltip=folium.GeoJsonTooltip(
            fields=[
                "commune_label",
                "ratings_label",
                "rating_label",
                "satisfaction_label",
                "service_count",
                "above_ten_count",
                "below_minimum_count",
                "unknown_count",
            ],
            aliases=[
                "Comuna:",
                "Calificaciones:",
                "Promedio ponderado:",
                "Nivel:",
                "Establecimientos:",
                "Con al menos 10 calificaciones:",
                "Con menos de 10 calificaciones:",
                "Sin conteo disponible:",
            ],
            sticky=True,
            labels=True,
            style=(
                "background-color: rgba(45, 49, 54, 0.95); color: #ffffff; "
                "font-family: Arial, sans-serif; font-size: 13px; line-height: 1.5; "
                "border: 0; border-radius: 4px; padding: 10px 12px; "
                "box-shadow: 0 2px 8px rgba(0, 0, 0, 0.18);"
            ),
        ),
    ).add_to(commune_map)
    covered = [feature for feature in geojson["features"] if feature["properties"]["service_count"]]
    if covered:
        extent = folium.GeoJson({"type": "FeatureCollection", "features": covered}).get_bounds()
        commune_map.fit_bounds(extent, padding=(42, 42), max_zoom=11)
    return commune_map, maximum


def commune_map_legend(mode: str, maximum: int) -> str:
    if mode == SATISFACTION_MODE:
        return """
        <div class="map-legend">
          <span><i style="background:#D64B4B"></i>Crítico 1,0–2,9</span>
          <span><i style="background:#E67E22"></i>Regular 3,0–3,9</span>
          <span><i style="background:#D6B52C"></i>Bueno 4,0–4,4</span>
          <span><i style="background:#2E8B57"></i>Excelente 4,5–5,0</span>
          <span><i style="background:#CFD6DD"></i>Sin rating</span>
        </div>
        """
    return f"""
    <div class="map-count-legend">
      <span>0 locales</span>
      <div></div>
      <span>{maximum} locales</span>
    </div>
    """


def scatter_chart(data: pd.DataFrame) -> alt.Chart:
    scatter_data = data[["nombre_institucion", "rating", "calificaciones", "categoria", "tipo_servicio"]].dropna(
        subset=["rating"]
    )
    return (
        alt.Chart(scatter_data)
        .mark_circle(opacity=0.75)
        .encode(
            x=alt.X("calificaciones:Q", title="Calificaciones"),
            y=alt.Y("rating:Q", title="Rating", scale=alt.Scale(domain=[0, 5])),
            color=alt.Color("tipo_servicio:N", title="Categoría", scale=alt.Scale(range=RATING_PALETTE)),
            size=alt.Size("calificaciones:Q", title="Calificaciones", legend=None),
            tooltip=[
                alt.Tooltip("nombre_institucion:N", title="Establecimiento"),
                alt.Tooltip("categoria:N", title="Subcategoría"),
                alt.Tooltip("tipo_servicio:N", title="Categoría"),
                alt.Tooltip("rating:Q", title="Rating", format=".1f"),
                alt.Tooltip("calificaciones:Q", title="Calificaciones"),
            ],
        )
    )


def latest_by_day(data: pd.DataFrame) -> pd.DataFrame:
    if data.empty:
        return data
    return (
        data.sort_values("captured_at")
        .groupby(["cutoff", "institution_id"], as_index=False)
        .tail(1)
    )


def period_start(data: pd.DataFrame, grain_label: str) -> pd.Series:
    if grain_label == "Día":
        return data["captured_at"].dt.floor("D")
    if grain_label == "Mes":
        return data["captured_at"].dt.to_period("M").dt.start_time
    return data["captured_at"].dt.to_period("W-SUN").dt.start_time


def period_axis_title(grain_label: str) -> str:
    if grain_label == "Día":
        return "Día"
    if grain_label == "Mes":
        return "Mes"
    return "Semana"


def period_institution_data(selected: pd.DataFrame, grain_label: str) -> pd.DataFrame:
    selected = latest_by_day(selected)
    if selected.empty:
        return selected
    selected["Periodo"] = period_start(selected, grain_label)
    return (
        selected.sort_values("captured_at")
        .groupby(["Periodo", "institution_id"], as_index=False)
        .agg(
            categoria=("categoria", "last"),
            tipo_servicio=("tipo_servicio", "last"),
            marca=("marca", "last"),
            comuna=("comuna", "last"),
            place_id=("place_id", "last"),
            rating=("rating", "last"),
            user_rating_count=("user_rating_count", "last"),
            captured_at=("captured_at", "max"),
        )
    )


def trend_data(
    snapshots: pd.DataFrame,
    observed_ratings: pd.DataFrame,
    filtered_ids: set[str],
    filtered_place_ids: set[str],
    grain_label: str,
) -> pd.DataFrame:
    selected = snapshots[snapshots["institution_id"].isin(filtered_ids)].copy()
    selected = selected[selected["user_rating_count"] >= MIN_PLACE_REVIEWS]
    selected = latest_by_day(selected)
    if selected.empty:
        return pd.DataFrame()

    period_records = period_institution_data(selected, grain_label)
    if period_records.empty:
        return pd.DataFrame()
    rows = []
    for period, group in period_records.groupby("Periodo"):
        total_reviews = group["user_rating_count"].sum()
        rows.append(
            {
                "Periodo": period,
                "Rating promedio": group["rating"].mean(),
                "Rating ponderado": (
                    (group["rating"] * group["user_rating_count"]).sum() / total_reviews
                    if total_reviews
                    else None
                ),
            }
        )
    trend = pd.DataFrame(rows).sort_values("Periodo")
    for rating_column in ["Rating promedio", "Rating ponderado"]:
        trend[rating_column] = pd.to_numeric(trend[rating_column], errors="coerce").clip(1.0, 5.0)
    observed_trend = observed_trend_data(observed_ratings, filtered_place_ids, grain_label)
    if observed_trend.empty:
        return pd.DataFrame()
    trend = trend.merge(observed_trend, on="Periodo", how="left")
    trend["Calificaciones nuevas observadas"] = trend["Calificaciones nuevas observadas"].fillna(0).astype(int)
    if grain_label == "Mes" and not trend.empty:
        trend["Periodo etiqueta"] = trend["Periodo"].dt.month.map(MONTH_NAMES_ES) + " " + trend["Periodo"].dt.year.astype(str)
    return trend


def observed_rating_domain(values: pd.Series, minimum_span: float = 0.6) -> list[float]:
    ratings = pd.to_numeric(values, errors="coerce").dropna().clip(lower=1, upper=5)
    if ratings.empty:
        return [1, 5]
    lower = float(ratings.min())
    upper = float(ratings.max())
    span = max(upper - lower, minimum_span)
    midpoint = (lower + upper) / 2
    padding = max(0.12, span * 0.12)
    domain_lower = max(1.0, midpoint - span / 2 - padding)
    domain_upper = min(5.0, midpoint + span / 2 + padding)
    return [domain_lower, domain_upper]


def variation_chart(data: pd.DataFrame, x_title: str) -> alt.LayerChart:
    data = data.copy()
    dates = pd.to_datetime(data["Periodo"])
    if x_title == "Mes":
        data["Periodo etiqueta"] = dates.dt.month.map(MONTH_NAMES_ES) + " " + dates.dt.year.astype(str)
    elif x_title == "Semana":
        ends = dates + pd.Timedelta(days=6)
        data["Periodo etiqueta"] = dates.dt.strftime("%d-%m-%Y") + " al " + ends.dt.strftime("%d-%m-%Y")
    else:
        data["Periodo etiqueta"] = dates.dt.strftime("%d-%m-%Y")
    x_encoding = alt.X("Periodo etiqueta:N", title=x_title,
                       sort=data["Periodo etiqueta"].tolist(), axis=alt.Axis(labelAngle=-35))
    tooltip_period = alt.Tooltip("Periodo etiqueta:N", title=x_title)
    melt_id_vars = ["Periodo", "Periodo etiqueta"]

    bar_data = data.copy()
    bar_data["Serie"] = "Calificaciones nuevas observadas"
    bar_data["Etiqueta nuevas"] = bar_data["Calificaciones nuevas observadas"].apply(
        lambda value: f"{int(value):,}"
    )
    base = alt.Chart(bar_data).encode(x=x_encoding)
    bars = base.mark_bar(opacity=0.45).encode(
        y=alt.Y(
            "Calificaciones nuevas observadas:Q",
            title="Calificaciones observadas",
            axis=alt.Axis(titleColor="#6b7280"),
        ),
        color=alt.Color(
            "Serie:N",
            title=None,
            scale=alt.Scale(domain=["Calificaciones nuevas observadas"], range=["#6b7280"]),
            legend=alt.Legend(orient="top", direction="horizontal"),
        ),
        tooltip=[
            tooltip_period,
            alt.Tooltip(
                "Calificaciones nuevas observadas:Q",
                title="Calificaciones observadas",
                format=",.0f",
            ),
        ],
    )
    bar_labels = base.mark_text(
        dy=-10,
        dx=-7,
        align="right",
        color="#4b5563",
        fontSize=11,
        fontWeight=600,
        stroke="white",
        strokeWidth=2,
    ).encode(
        y=alt.Y("Calificaciones nuevas observadas:Q", axis=None),
        text=alt.Text("Etiqueta nuevas:N"),
    )
    line_data = data.melt(
        melt_id_vars,
        value_vars=[
            "Rating promedio",
            "Rating ponderado",
            "Nota nuevas observadas",
        ],
        var_name="Métrica",
        value_name="Rating",
    )
    line_data["Métrica"] = line_data["Métrica"].replace(
        {"Nota nuevas observadas": "Rating nuevas observadas"}
    )
    line_data["Rating"] = pd.to_numeric(line_data["Rating"], errors="coerce").clip(1.0, 5.0)
    rating_domain = observed_rating_domain(line_data["Rating"])
    lines = alt.Chart(line_data).mark_line(
        point=alt.OverlayMarkDef(size=72),
        strokeWidth=3,
    ).encode(
        x=x_encoding,
        y=alt.Y(
            "Rating:Q",
            title="Rating",
            scale=alt.Scale(domain=rating_domain, nice=False),
            axis=alt.Axis(titleColor="#2563eb"),
        ),
        color=alt.Color(
            "Métrica:N",
            title="Métrica",
            legend=alt.Legend(orient="top", direction="horizontal", columns=2),
        ),
        tooltip=[
            tooltip_period,
            alt.Tooltip("Métrica:N", title="Métrica"),
            alt.Tooltip("Rating:Q", title="Rating", format=".2f"),
        ],
    )
    positive_threshold = alt.Chart(pd.DataFrame({"umbral": [SATISFACTORY_THRESHOLD]})).mark_rule(
        color="#2E8B57",
        strokeDash=[5, 4],
        strokeWidth=1.5,
    ).encode(
        y=alt.Y(
            "umbral:Q",
            scale=alt.Scale(domain=rating_domain, nice=False),
            axis=None,
        )
    )
    counts_layer = alt.layer(bars, bar_labels).resolve_scale(y="shared", color="shared")
    ratings_layer = alt.layer(lines, positive_threshold).resolve_scale(y="shared", color="shared")
    return alt.layer(counts_layer, ratings_layer).resolve_scale(
        y="independent",
        color="independent",
    )


def dimension_trend_data(
    snapshots: pd.DataFrame,
    filtered_ids: set[str],
    grain_label: str,
    dimension_column: str,
) -> pd.DataFrame:
    selected = snapshots[snapshots["institution_id"].isin(filtered_ids)].copy()
    selected = selected[selected["user_rating_count"] >= MIN_PLACE_REVIEWS]
    selected = period_institution_data(selected, grain_label)
    if selected.empty or dimension_column not in selected:
        return pd.DataFrame()

    selected[dimension_column] = selected[dimension_column].fillna("").astype(str).str.strip()
    selected = selected[selected[dimension_column].ne("")]
    rows = []
    for (period, series), group in selected.dropna(subset=["rating"]).groupby(
        ["Periodo", dimension_column]
    ):
        total_reviews = group["user_rating_count"].sum()
        rows.append(
            {
                "Periodo": period,
                "Serie": series,
                "Rating ponderado": (
                    (group["rating"] * group["user_rating_count"]).sum() / total_reviews
                    if total_reviews
                    else None
                ),
                "Instituciones": group["institution_id"].nunique(),
                "Calificaciones": total_reviews,
            }
        )
    trend = pd.DataFrame(rows)
    if trend.empty:
        return trend
    trend = trend.sort_values(["Periodo", "Serie"])
    if grain_label == "Mes":
        trend["Periodo etiqueta"] = trend["Periodo"].dt.month.map(MONTH_NAMES_ES)
    return trend


def dimension_trend_chart(
    data: pd.DataFrame,
    x_title: str,
    dimension_label: str,
) -> alt.Chart:
    if x_title == "Mes" and "Periodo etiqueta" in data:
        month_order = data.sort_values("Periodo")["Periodo etiqueta"].dropna().drop_duplicates().tolist()
        x_encoding = alt.X("Periodo etiqueta:N", title=None, sort=month_order)
        tooltip_period = alt.Tooltip("Periodo etiqueta:N", title="Mes")
    else:
        x_encoding = alt.X("Periodo:T", title=None, axis=alt.Axis(format="%d-%m"))
        tooltip_period = alt.Tooltip("Periodo:T", title=x_title)

    series = data["Serie"].dropna().drop_duplicates().tolist()
    color_scale = (
        alt.Scale(
            domain=[value for value in SERVICE_TYPES if value in set(series)],
            range=[SERVICE_TYPE_COLORS[value] for value in SERVICE_TYPES if value in set(series)],
        )
        if dimension_label == "Categoría"
        else alt.Scale(scheme="tableau20")
    )
    rating_domain = observed_rating_domain(data["Rating ponderado"], minimum_span=1.0)
    highlight = alt.selection_point(fields=["Serie"], bind="legend")
    lines = (
        alt.Chart(data)
        .mark_line(point=alt.OverlayMarkDef(size=70), strokeWidth=3)
        .encode(
            x=x_encoding,
            y=alt.Y(
                "Rating ponderado:Q",
                title=None,
                scale=alt.Scale(domain=rating_domain, nice=False),
            ),
            color=alt.Color(
                "Serie:N",
                title=dimension_label,
                scale=color_scale,
                legend=alt.Legend(
                    orient="top",
                    direction="horizontal",
                    columns=3,
                    labelLimit=260,
                    columnPadding=28,
                    symbolLimit=20,
                    labelFontSize=11,
                ),
            ),
            opacity=alt.condition(highlight, alt.value(1), alt.value(0.16)),
            tooltip=[
                tooltip_period,
                alt.Tooltip("Serie:N", title=dimension_label),
                alt.Tooltip("Rating ponderado:Q", title="Calificación", format=".2f"),
                alt.Tooltip("Instituciones:Q", title="Establecimientos", format=",.0f"),
                alt.Tooltip("Calificaciones:Q", title="Calificaciones", format=",.0f"),
            ],
        )
        .add_params(highlight)
    )
    positive_threshold = alt.Chart(pd.DataFrame({"umbral": [SATISFACTORY_THRESHOLD]})).mark_rule(
        color="#2E8B57",
        strokeDash=[5, 4],
        strokeWidth=1.5,
    ).encode(y=alt.Y("umbral:Q", scale=alt.Scale(domain=rating_domain, nice=False)))
    return alt.layer(lines, positive_threshold)


def service_composition_data(data: pd.DataFrame) -> pd.DataFrame:
    valid = data.dropna(subset=["tipo_servicio", "categoria"]).copy()
    valid["calificaciones"] = valid.calificaciones.where(valid.tiene_rating_suficiente)
    if valid.empty:
        return pd.DataFrame()
    return (
        valid.groupby(["tipo_servicio", "categoria"], as_index=False)
        .agg(
            Instituciones=("institution_id", "nunique"),
            Calificaciones=("calificaciones", lambda counts: counts.sum(min_count=1)),
        )
        .rename(
            columns={
                "tipo_servicio": "Categoría",
                "categoria": "Subcategoría",
            }
        )
    )


def service_composition_chart(
    data: pd.DataFrame,
    metric: str,
    show_legend: bool = True,
) -> alt.Chart:
    source = data[["Categoría", "Subcategoría", metric]].dropna(subset=[metric])
    categories = sorted(data["Subcategoría"].dropna().unique().tolist())
    present = set(data["Categoría"])
    service_order = [value for value in SERVICE_TYPES if value in present]
    service_order.extend(sorted(present.difference(SERVICE_TYPES)))
    color_scale = alt.Scale(
        domain=categories,
        range=[CATEGORY_CHART_COLORS[index % len(CATEGORY_CHART_COLORS)] for index in range(len(categories))],
    )
    y_encoding = alt.Y(
        "Categoría:N",
        title=None,
        scale=alt.Scale(domain=service_order, paddingInner=0.25, paddingOuter=0.15),
        axis=alt.Axis(labelLimit=120, labelFontSize=11),
    )
    metric_maximum = max(1, int(source.groupby("Categoría")[metric].sum().max()))
    return alt.Chart(alt.Data(values=source.to_dict("records"))).mark_bar(
        cornerRadiusEnd=3, height=HORIZONTAL_BAR_HEIGHT
    ).encode(
        x=alt.X(
            f"{metric}:Q",
            title=("Número de establecimientos" if metric == "Instituciones" else metric),
            stack="zero",
            axis=alt.Axis(format="~s"),
            scale=alt.Scale(domain=[0, metric_maximum * 1.16]),
        ),
        y=y_encoding,
        color=alt.Color(
            "Subcategoría:N",
            title="Subcategoría",
            scale=color_scale,
            legend=(
                alt.Legend(
                    orient="top",
                    direction="horizontal",
                    columns=5,
                    labelLimit=105,
                    symbolSize=80,
                )
                if show_legend
                else None
            ),
        ),
        order=alt.Order("Subcategoría:N", sort="ascending"),
        tooltip=[
            alt.Tooltip("Categoría:N", title="Categoría"),
            alt.Tooltip("Subcategoría:N", title="Subcategoría"),
            alt.Tooltip(
                f"{metric}:Q",
                title="Establecimientos" if metric == "Instituciones" else metric,
                format=",.0f",
            ),
        ],
    ).properties(
        width="container",
        height=max(1, len(service_order)) * HORIZONTAL_BAR_STEP,
    ).configure(autosize=alt.AutoSizeParams(type="fit-x", contains="padding"))


def service_composition_legend(data: pd.DataFrame) -> str:
    categories = sorted(data["Subcategoría"].dropna().unique().tolist())
    items = []
    for index, category in enumerate(categories):
        color = CATEGORY_CHART_COLORS[index % len(CATEGORY_CHART_COLORS)]
        items.append(
            f'<span><i style="background:{color}"></i>{html.escape(str(category))}</span>'
        )
    return '<div class="map-legend">' + "".join(items) + "</div>"


def current_category_data(data: pd.DataFrame) -> pd.DataFrame:
    valid = data[data["tiene_rating_suficiente"]].dropna(subset=["categoria", "rating"])
    rows = []
    for category, group in valid.groupby("categoria"):
        rating = weighted_rating(group)
        rows.append(
            {
                "Subcategoría": category,
                "Calificación": rating,
                "Etiqueta": f"{rating:.2f}",
                "Instituciones": group["institution_id"].nunique(),
                "Calificaciones": group["calificaciones"].sum(),
                "Nivel": satisfaction_level(rating),
            }
        )
    return pd.DataFrame(rows).sort_values("Calificación", ascending=False) if rows else pd.DataFrame()


def current_category_chart(data: pd.DataFrame) -> alt.LayerChart:
    category_order = data.sort_values("Calificación", ascending=False)["Subcategoría"].tolist()
    x_encoding = alt.X(
        "Subcategoría:N",
        title=None,
        sort=category_order,
        axis=alt.Axis(
            labelAngle=-42,
            labelFontSize=9,
            labelLimit=190,
            labelOverlap=False,
        ),
    )
    bars = alt.Chart(alt.Data(values=data.to_dict("records"))).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        x=x_encoding,
        y=alt.Y("Calificación:Q", title="Promedio ponderado", scale=alt.Scale(domain=[0, 5])),
        color=alt.Color(
            "Nivel:N",
            title="Nivel",
            scale=alt.Scale(domain=SATISFACTION_LABELS, range=list(SATISFACTION_COLORS.values())),
            legend=alt.Legend(orient="top", direction="horizontal", columns=2),
        ),
        tooltip=[
            alt.Tooltip("Subcategoría:N", title="Subcategoría"),
            alt.Tooltip("Calificación:Q", title="Calificación", format=".2f"),
            alt.Tooltip("Nivel:N", title="Nivel"),
            alt.Tooltip("Instituciones:Q", title="Establecimientos", format=",.0f"),
            alt.Tooltip("Calificaciones:Q", title="Calificaciones", format=",.0f"),
        ],
    )
    labels = alt.Chart(alt.Data(values=data.to_dict("records"))).mark_text(
        dy=-9,
        color="#273444",
        fontSize=11,
        fontWeight=600,
    ).encode(
        x=x_encoding,
        y=alt.Y("Calificación:Q"),
        text=alt.Text("Etiqueta:N"),
    )
    target = alt.Chart(alt.Data(values=[{}])).mark_rule(
        color="#2E8B57",
        strokeDash=[6, 5],
        strokeWidth=2,
    ).encode(y=alt.datum(SATISFACTORY_THRESHOLD))
    return alt.layer(bars, target, labels).properties(height=350)


def current_service_type_data(data: pd.DataFrame) -> pd.DataFrame:
    valid = data[data["tiene_rating_suficiente"]].dropna(subset=["tipo_servicio", "rating"])
    rows = []
    for service_type, group in valid.groupby("tipo_servicio"):
        rating = weighted_rating(group)
        rows.append(
            {
                "Categoría": service_type,
                "Rating ponderado": rating,
                "Etiqueta": f"{rating:.2f} ★",
                "Instituciones": len(group),
                "Calificaciones": group["calificaciones"].sum(),
                "Nivel de calificación": satisfaction_level(rating),
            }
        )
    return pd.DataFrame(rows).sort_values("Rating ponderado", ascending=False) if rows else pd.DataFrame()


def current_service_type_chart(data: pd.DataFrame) -> alt.LayerChart:
    visible_types = [value for value in SERVICE_TYPES if value in set(data["Categoría"])]
    colors = [SERVICE_TYPE_COLORS[value] for value in visible_types]
    y_encoding = alt.Y(
        "Categoría:N",
        title=None,
        sort=alt.EncodingSortField(field="Rating ponderado", order="descending"),
        scale=alt.Scale(paddingInner=0.25, paddingOuter=0.15),
        axis=alt.Axis(labelLimit=230),
    )
    bars = alt.Chart(alt.Data(values=data.to_dict("records"))).mark_bar(cornerRadiusEnd=5, height=HORIZONTAL_BAR_HEIGHT).encode(
        x=alt.X("Rating ponderado:Q", title="Promedio ponderado", scale=alt.Scale(domain=[0, 5.5]), axis=alt.Axis(values=[0, 1, 2, 3, 4, 5])),
        y=y_encoding,
        color=alt.Color(
            "Categoría:N",
            legend=None,
            scale=alt.Scale(domain=visible_types, range=colors),
        ),
        tooltip=[
            alt.Tooltip("Categoría:N", title="Categoría"),
            alt.Tooltip("Rating ponderado:Q", title="Rating ponderado", format=".2f"),
            alt.Tooltip("Nivel de calificación:N", title="Nivel"),
            alt.Tooltip("Instituciones:Q", title="Establecimientos", format=",.0f"),
            alt.Tooltip("Calificaciones:Q", title="Calificaciones", format=",.0f"),
        ],
    )
    labels = alt.Chart(alt.Data(values=data.to_dict("records"))).mark_text(align="left", baseline="middle", dx=8, fontSize=13).encode(
        x=alt.X("Rating ponderado:Q"),
        y=y_encoding,
        text=alt.Text("Etiqueta:N"),
        color=alt.value("#273444"),
    )
    target = alt.Chart(alt.Data(values=[{}])).mark_rule(
        color="#2E8B57",
        strokeDash=[6, 5],
        strokeWidth=2,
    ).encode(x=alt.datum(SATISFACTORY_THRESHOLD))
    return alt.layer(bars, target, labels).properties(height=SUMMARY_RATING_CHART_HEIGHT)


def satisfaction_distribution_chart(data: pd.DataFrame) -> alt.Chart:
    valid = data[data["tiene_rating_suficiente"]].dropna(subset=["rating"]).copy()
    valid["Nivel"] = valid["rating"].apply(satisfaction_level)
    distribution = (
        valid.groupby("Nivel")
        .agg(Instituciones=("institution_id", "nunique"), Calificaciones=("calificaciones", "sum"))
        .reset_index()
    )
    metadata = pd.DataFrame(
        [
            {
                "Nivel": level["label"],
                "Rango": level["range"],
                "Nivel detalle": f"{level['label']} · {level['range']}",
                "Riesgo": level["risk"],
                "Acción": level["action"],
            }
            for level in SATISFACTION_LEVELS
        ]
    )
    distribution = metadata.merge(distribution, on="Nivel", how="left").fillna(
        {"Instituciones": 0, "Calificaciones": 0}
    )
    distribution["Instituciones"] = distribution["Instituciones"].astype(int)
    distribution["Calificaciones"] = distribution["Calificaciones"].astype(int)
    distribution["Porcentaje"] = distribution["Instituciones"] / distribution["Instituciones"].sum()
    distribution["Etiqueta"] = distribution.apply(
        lambda row: f"{row['Instituciones']} · {row['Porcentaje']:.0%}", axis=1
    )
    detailed_level_order = [
        f"{level['label']} · {level['range']}" for level in SATISFACTION_LEVELS
    ]
    maximum_institutions = max(1, int(distribution["Instituciones"].max()))
    y_encoding = alt.Y(
        "Nivel detalle:N",
        title=None,
        sort=detailed_level_order[::-1],
        scale=alt.Scale(paddingInner=0.25, paddingOuter=0.15),
        axis=alt.Axis(labelLimit=300),
    )
    return alt.Chart(distribution).mark_bar(cornerRadiusEnd=4, height=HORIZONTAL_BAR_HEIGHT).encode(
        x=alt.X(
            "Instituciones:Q",
            title="Número de establecimientos",
            axis=alt.Axis(tickMinStep=1),
            scale=alt.Scale(domain=[0, maximum_institutions * 1.3]),
        ),
        y=y_encoding,
        color=alt.Color(
            "Nivel:N",
            legend=None,
            scale=alt.Scale(domain=SATISFACTION_LABELS, range=list(SATISFACTION_COLORS.values())),
        ),
        tooltip=[
            alt.Tooltip("Nivel:N", title="Nivel"),
            alt.Tooltip("Rango:N", title="Rating"),
            alt.Tooltip("Riesgo:N", title="Prioridad"),
            alt.Tooltip("Instituciones:Q", title="Establecimientos", format=",.0f"),
            alt.Tooltip("Porcentaje:Q", title="Participación", format=".1%"),
            alt.Tooltip("Calificaciones:Q", title="Calificaciones", format=",.0f"),
            alt.Tooltip("Acción:N", title="Acción sugerida"),
        ],
    ).properties(height=SUMMARY_RATING_CHART_HEIGHT)
