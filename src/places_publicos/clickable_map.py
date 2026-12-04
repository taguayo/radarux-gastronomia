import html
import json
import math
from urllib.parse import quote

import folium
import pandas as pd
from branca.element import MacroElement
from jinja2 import Template
from folium.elements import EventHandler
from folium.utilities import JsCode


def _point_radius(rating_count: float) -> float:
    count = max(0.0, float(rating_count or 0))
    return max(4.0, min(18.0, 3.0 + math.sqrt(count) * 0.09))


def _point_color(value: object) -> str:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return "#{:02x}{:02x}{:02x}".format(*(int(channel) for channel in value[:3]))
    return "#7d7d7d"


def _place_card(row: pd.Series, maps_url: str) -> str:
    def safe(column: str, fallback: str = "s/d") -> str:
        value = row.get(column)
        if value is None or pd.isna(value) or str(value).strip() == "":
            return fallback
        return html.escape(str(value))

    rating = row.get("rating")
    rating_label = f"{float(rating):.1f}" if pd.notna(rating) else "s/d"
    return (
        '<div class="place-info-card">'
        f'<div class="place-info-name">{safe("nombre_institucion")}</div>'
        f'<div>Categoría: {safe("categoria")}</div>'
        f'<div>Tipo: {safe("tipo_servicio")}</div>'
        f'<div>Comuna: {safe("comuna")}</div>'
        f'<div>Rating: {rating_label}</div>'
        f'<div>Nivel: {safe("nivel_satisfaccion")}</div>'
        f'<div>Calificaciones: {safe("calificaciones", "0")}</div>'
        '<div class="place-info-action">'
        f'<a href="{html.escape(maps_url, quote=True)}" target="_blank" '
        'onclick="window.open(this.href, \'_blank\', \'noopener,noreferrer\'); return false;" '
        'class="place-info-link">Abrir en Google Maps</a>'
        "</div></div>"
    )


def _popup(card: str) -> folium.Popup:
    return folium.Popup(card, max_width=320, class_name="place-card-popup")


def _basemap(carto_api_key: str) -> tuple[str, str, str]:
    key = carto_api_key.strip()
    if key:
        return (
            "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png"
            f"?key={quote(key, safe='')}&v=2",
            (
                '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> '
                'contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
            ),
            "CARTO Positron claro",
        )
    return (
        "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        "OpenStreetMap",
    )


def create_base_map(center: list[float], zoom: float, carto_api_key: str = "") -> folium.Map:
    place_map = folium.Map(
        location=center,
        zoom_start=zoom,
        tiles=None,
        control_scale=True,
        prefer_canvas=True,
    )
    tiles, attribution, layer_name = _basemap(carto_api_key)
    folium.TileLayer(
        tiles=tiles,
        attr=attribution,
        name=layer_name,
        max_zoom=19,
    ).add_to(place_map)
    return place_map



class _NationalPlaceLayer(MacroElement):
    """Create many Leaflet markers with one template and preserve each card."""
    _template = Template("""
        {% macro script(this, kwargs) %}
        var {{ this.get_name() }} = L.featureGroup().addTo({{ this._parent.get_name() }});
        {{ this.points_json | safe }}.forEach(function(point) {
            L.circleMarker(point.location, {
                radius: point.radius, color: '#ffffff', weight: 1,
                fill: true, fillColor: point.color, fillOpacity: 0.82
            }).bindTooltip(point.card, {
                sticky: true, interactive: true, className: 'place-card-tooltip'
            }).bindPopup(point.card, {
                maxWidth: 320, className: 'place-card-popup'
            }).on('click', function(event) {
                event.target.closeTooltip();
            }).addTo({{ this.get_name() }});
        });
        {% endmacro %}
    """)
    def __init__(self, points):
        super().__init__()
        self._name = 'NationalPlaceLayer'
        self.points_json = json.dumps(points, ensure_ascii=True).replace('<', '\\u003c').replace('>', '\\u003e')


def build_clickable_place_map(data: pd.DataFrame, carto_api_key: str = "") -> folium.Map:
    map_data = data.dropna(subset=["lat", "lng"]).copy()
    center = (
        [float(map_data["lat"].mean()), float(map_data["lng"].mean())]
        if not map_data.empty
        else [-33.45, -70.66]
    )
    place_map = create_base_map(center, 9, carto_api_key)
    place_map.get_root().header.add_child(
        folium.Element(
            """
            <style>
            .place-info-card {
                box-sizing: border-box;
                width: 250px;
                padding: 12px 28px 12px 14px;
                background: #ffffff;
                color: #202124;
                font-family: Arial, sans-serif;
                font-size: 13px;
                line-height: 1.45;
                white-space: normal;
            }
            .place-info-name { font-weight: 700; margin-bottom: 2px; }
            .place-info-action { margin-top: 10px; }
            .place-info-link {
                display: inline-block;
                padding: 7px 10px;
                border-radius: 4px;
                background: #2f6f9f;
                color: #ffffff !important;
                font-weight: 700;
                text-decoration: none !important;
            }
            .leaflet-tooltip.place-card-tooltip {
                padding: 0;
                border: 0;
                border-radius: 6px;
                background: #ffffff;
                box-shadow: 0 3px 14px rgba(0, 0, 0, 0.28);
            }
            .leaflet-tooltip.place-card-tooltip::before { display: none; }
            .leaflet-popup.place-card-popup .leaflet-popup-content-wrapper {
                overflow: hidden;
                border-radius: 6px;
                box-shadow: 0 3px 14px rgba(0, 0, 0, 0.28);
            }
            .leaflet-popup.place-card-popup .leaflet-popup-content { margin: 0; }
            .leaflet-popup.place-card-popup .leaflet-popup-tip { box-shadow: none; }
            .leaflet-popup.place-card-popup .leaflet-popup-close-button {
                top: 5px;
                right: 5px;
                color: #5f6368;
            }
            </style>
            """
        )
    )

    if len(map_data) > 500:
        points = []
        for _, row in map_data.iterrows():
            maps_url = str(row.get('google_maps_uri') or '').strip()
            if not maps_url:
                maps_url = 'https://www.google.com/maps/search/?api=1&query=' + str(float(row['lat'])) + ',' + str(float(row['lng']))
            points.append({'location': [float(row['lat']), float(row['lng'])],
                           'radius': _point_radius(row.get('calificaciones', 0)),
                           'color': _point_color(row.get('rating_color')),
                           'card': _place_card(row, maps_url)})
        _NationalPlaceLayer(points).add_to(place_map)
    else:
        for _, row in map_data.iterrows():
            maps_url = str(row.get("google_maps_uri") or "").strip()
            if not maps_url:
                maps_url = (
                    "https://www.google.com/maps/search/?api=1&query="
                    f'{float(row["lat"])},{float(row["lng"])}'
                )
            card = _place_card(row, maps_url)
            marker = folium.CircleMarker(
                location=[float(row["lat"]), float(row["lng"])],
                radius=_point_radius(row.get("calificaciones", 0)),
                color="#ffffff",
                weight=1,
                fill=True,
                fill_color=_point_color(row.get("rating_color")),
                fill_opacity=0.82,
                tooltip=folium.Tooltip(
                    card,
                    sticky=True,
                    interactive=True,
                    class_name="place-card-tooltip",
                ),
                popup=_popup(card),
            ).add_to(place_map)
            marker.add_child(
                EventHandler(
                    "click",
                    JsCode("function (event) { event.target.closeTooltip(); }"),
                )
            )


    if len(map_data) > 1:
        place_map.fit_bounds([[float(map_data.lat.min()), float(map_data.lng.min())],
                              [float(map_data.lat.max()), float(map_data.lng.max())]],
                             padding=(20, 20), max_zoom=12)
    return place_map
