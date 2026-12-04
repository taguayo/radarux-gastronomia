"""Communal maps and establishment appendix for the public executive report."""
from functools import lru_cache
from html import escape
import json
import math
from pathlib import Path
import unicodedata
import pandas as pd

from gastronomia.reporting.report_geography import REGION_ORDER, rating_color, RATING_LEVELS


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(value)).lower() if not unicodedata.combining(c) and c.isalnum())


@lru_cache(maxsize=1)
def commune_shapes():
    path = Path(__file__).resolve().parents[2] / 'data/geo/chile_comunas.geojson'
    result = {}
    if not path.exists():
        return result
    for feature in json.loads(path.read_text(encoding='utf-8-sig'))['features']:
        props, geometry = feature['properties'], feature['geometry']
        polygons = [geometry['coordinates']] if geometry['type'] == 'Polygon' else geometry['coordinates']
        rings = []
        for polygon in polygons:
            ring = [(float(p[0]), float(p[1])) for p in polygon[0]]
            if not ring or not (-77 <= ring[0][0] <= -66 and -56.5 <= ring[0][1] <= -17):
                continue
            step = max(1, len(ring) // 160)
            rings.append(ring[::step])
        if rings:
            name = {'11101': 'Coyhaique', '11201': 'Aysén'}.get(str(props['CUT_COM']), props['COMUNA'])
            result[(int(props['CUT_REG']), normalized(name))] = rings
    return result


def region_map(code, name, rows, number):
    shapes = commune_shapes()
    regional = {key: rings for key, rings in shapes.items() if key[0] == code}
    selected = {normalized(row['comuna']): row for row in rows}
    points = [p for rings in regional.values() for ring in rings for p in ring]
    height = max(180, math.ceil(len(rows) / 2) * 17 + 44)
    if not points:
        labels = ''.join(f'<div>{escape(str(r["comuna"]))} · {number(r["rating"], 2)}</div>' for r in sorted(rows, key=lambda r: str(r['comuna'])))
        return f'<section class="commune-map-panel"><h2>{escape(str(name))}</h2><p class="micro">Sin geometría disponible para este recorte.</p>{labels}</section>'
    minlon, maxlon = min(p[0] for p in points), max(p[0] for p in points)
    minlat, maxlat = min(p[1] for p in points), max(p[1] for p in points)
    cosine = math.cos(math.radians((minlat + maxlat) / 2))
    scale = min(126 / max((maxlon - minlon) * cosine, .001), (height - 36) / max(maxlat - minlat, .001))
    width, mapheight = (maxlon - minlon) * cosine * scale, (maxlat - minlat) * scale
    def project(p):
        return 180 - width / 2 + (p[0] - minlon) * cosine * scale, (height - mapheight) / 2 + (maxlat - p[1]) * scale
    paths, labels, anchors = [], [], []
    for (_, key), rings in regional.items():
        row = selected.get(key)
        color = rating_color(row['rating']) if row else '#edf1f5'
        for ring in rings:
            d = 'M' + 'L'.join(f'{x:.1f},{y:.1f}' for x, y in map(project, ring)) + 'Z'
            title = f'{row["comuna"]}: {number(row["rating"], 2)}' if row else 'Sin establecimientos en esta selección'
            paths.append(f'<path d="{d}" fill="{color}" stroke="#fff" stroke-width=".65"><title>{escape(title)}</title></path>')
        if row:
            ring = max(rings, key=lambda r: abs(sum(r[i-1][0]*r[i][1]-r[i][0]*r[i-1][1] for i in range(len(r)))))
            center = (sum(p[0] for p in ring)/len(ring), sum(p[1] for p in ring)/len(ring))
            anchor = min(ring, key=lambda p: (p[0]-center[0])**2+(p[1]-center[1])**2)
            anchors.append((*project(anchor), row))
    # Two ordered label rails keep dense regions readable without label collisions.
    anchors.sort(key=lambda a: a[0])
    split = math.ceil(len(anchors)/2)
    for side, entries in [('left', anchors[:split]), ('right', anchors[split:])]:
        entries.sort(key=lambda a: a[1])
        for i, (x, y, row) in enumerate(entries):
            ly = (height - (len(entries)-1)*17)/2 + i*17
            tx, end, align = (112, 115, 'end') if side == 'left' else (248, 245, 'start')
            text = f'{row["comuna"]} · {number(row["rating"], 2)}'
            title = f'{text}; {row.get("offices", 0)} establecimientos; {number(row["ratings"])} calificaciones; rating nuevas: {number(row.get("recent"), 2)}; {number(row["new_count"])} nuevas'
            font_size = min(10, 105 / max(1, len(text) * .52))
            labels.append(f'<g class="commune-callout" data-commune="{escape(str(row["comuna"]), quote=True)}"><title>{escape(title)}</title><path d="M{x:.1f},{y:.1f} L{end},{ly:.1f}" fill="none" stroke="#8799ac" stroke-width=".6"/><circle cx="{x:.1f}" cy="{y:.1f}" r="1.5" fill="#274764"/><text style="font-size:{font_size:.2f}px" x="{tx}" y="{ly:.1f}" text-anchor="{align}" dominant-baseline="middle">{escape(text)}</text></g>')
    missing = [row for row in rows if normalized(row['comuna']) not in {key[1] for key in regional}]
    unmatched = ''.join(f'<span>{escape(str(row["comuna"]))} · {number(row["rating"],2)} (sin geometría)</span>' for row in missing)
    return f'<section class="commune-map-panel" data-region-code="{code}"><h2>{escape(str(name))}</h2><svg viewBox="0 0 360 {height}" role="img" aria-label="{escape(str(name), quote=True)} · rating ponderado por comuna">{"".join(paths)}{"".join(labels)}</svg>{unmatched}</section>'


def geographic_page(report, number):
    grouped = {}
    for row in report.get('communes', []):
        grouped.setdefault((row['code'], row['region']), []).append(row)
    groups = sorted(grouped.items(), key=lambda item: (REGION_ORDER.index(item[0][0]) if item[0][0] in REGION_ORDER else 99, str(item[0][1])))
    maps = ''.join(region_map(code, name, rows, number) for (code, name), rows in groups)
    legend = ''.join(f'<span><i style="background:{color}"></i>{label}</span>' for label, _, color in reversed(RATING_LEVELS))
    return f'''<main class="sheet geographic-sheet"><div class="color-rule"><i></i><i></i><i></i><i></i></div>
<header><div><p class="eyebrow">Detalle territorial · hoja 2</p><h1>{escape(str(report['category']))}</h1><p class="scope">Rating ponderado por comuna</p></div><div class="dateline">Datos hasta <b>{report['through']:%d-%m-%Y}</b></div></header>
<div class="commune-map-legend">{legend}<span><i style="background:#edf1f5"></i>Sin datos</span></div><div class="commune-map-grid">{maps or '<p class="empty">Sin comunas para esta selección.</p>'}</div>
<footer><p>Etiquetas: comuna y rating ponderado por cantidad de calificaciones. Mapas continentales a escalas independientes; zonas insulares sin geometría se identifican aparte.</p><span class="footer-brand">Detalle territorial · 2 / 3</span></footer></main>'''


def establishment_page(report, number, maps_url, supporting='', *, identity=''):
    frame = report.get('establishments')
    rows = []
    if frame is not None and not frame.empty:
        frame = frame.copy()
        codes = pd.to_numeric(frame.get('codigo_region', pd.Series(0, index=frame.index)), errors='coerce')
        frame['_north'] = codes.map(lambda c: REGION_ORDER.index(int(c)) if pd.notna(c) and int(c) in REGION_ORDER else 99)
        frame = frame.sort_values(['_north','region','comuna','nombre_institucion','place_id'], kind='stable')
        for r in frame.itertuples():
            office = f'<a class="office-link" href="{escape(maps_url(r), quote=True)}" target="_blank" rel="noopener noreferrer" title="Abrir ficha en Google Maps">{escape(str(r.nombre_institucion))}</a>'
            region = 'Metropolitana' if r.region == 'Metropolitana de Santiago' else str(r.region)
            cells = [escape(region), escape(str(r.comuna)), office, number(r.rating,1), number(r.calificaciones), number(r.recent_rating,2), number(r.recent_count if pd.notna(r.recent_rating) else None)]
            rows.append(f'<tr data-place-id="{escape(str(r.place_id), quote=True)}">' + ''.join(f'<td>{c}</td>' for c in cells) + '</tr>')
    headings = ['Región','Comuna','Establecimiento','Rating actual','Notas totales','Rating mes','Notas nuevas']
    return f'''<main class="sheet establishment-sheet">{identity}<div class="color-rule"><i></i><i></i><i></i><i></i></div><header><div><p class="eyebrow">Detalle de establecimientos</p><h1>{escape(str(report['category']))}</h1></div><div class="dateline">Datos hasta <b>{report['through']:%d-%m-%Y}</b><br>{escape(report['period_label'])} · {escape(report['month_label'])}</div></header>
<div class="establishment-table-scroll">
<table class="establishment-table"><colgroup><col style="width:14%"><col style="width:13%"><col style="width:29%"><col style="width:10%"><col style="width:11%"><col style="width:12%"><col style="width:11%"></colgroup><thead><tr>{''.join(f'<th>{h}</th>' for h in headings)}</tr></thead><tbody>{''.join(rows) or '<tr><td colspan="7">Sin establecimientos para esta selección.</td></tr>'}</tbody></table>
</div>
<p class="micro">Establecimientos con al menos 10 calificaciones. Las nuevas corresponden a la muestra hasta el {report['end']:%d-%m-%Y}. — Sin datos.</p>
{supporting}
<footer><span class="footer-brand">Detalle de establecimientos · {report['through']:%d-%m-%Y}</span></footer></main>'''


ESTABLISHMENT_CSS = '''
.establishment-sheet{margin-top:24px}.establishment-sheet h1{font-size:2em}
.establishment-table{margin-top:14px}.establishment-table th{vertical-align:bottom}
.establishment-table th:first-child,.establishment-table td:first-child{width:auto}
.establishment-table th:nth-child(-n+3),.establishment-table td:nth-child(-n+3){text-align:left}
.establishment-table tbody tr:nth-child(even){background:#f7f9fd}
.establishment-table td:nth-child(6){color:#0068a8;font-weight:650}
.establishment-table thead{display:table-header-group}
@media print{.establishment-sheet{break-before:page}.establishment-table tr,footer{break-inside:avoid}}
@media screen and (max-width:600px){.establishment-table-scroll{overflow-x:auto}.establishment-table{min-width:680px}}
'''


GEOGRAPHIC_CSS = '''
.geographic-sheet,.establishment-sheet{margin-top:24px}.geographic-sheet h1,.establishment-sheet h1{font-size:2em}
.commune-map-legend{display:flex;gap:12px;flex-wrap:wrap;font-size:.75em;margin:18px 0}.commune-map-legend span{display:flex;align-items:center;gap:5px}.commune-map-legend i{width:9px;height:9px;display:inline-block}
.commune-map-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px 14px;align-items:start}.commune-map-panel{padding:7px 0 0;border-top:2px solid #dce5ef;min-width:0;break-inside:avoid}.commune-map-panel h2{font-size:.82em;margin:0 0 5px}.commune-map-panel svg{display:block;width:100%;height:auto}.commune-map-panel text{font:8px 'Segoe UI',Arial,sans-serif;fill:#243247}.commune-map-panel>span{display:block;font-size:.7em;color:#63748b}
.establishment-table{margin-top:20px;font-size:.78em}.establishment-table th{vertical-align:bottom}.establishment-table th:first-child,.establishment-table td:first-child{width:auto}.establishment-table th:nth-child(-n+3),.establishment-table td:nth-child(-n+3){text-align:left}.establishment-table tbody tr:nth-child(even){background:#f7f9fd}.establishment-table td:nth-child(6){color:#0068a8;font-weight:650}.establishment-table td,.establishment-table th{padding:6px 5px}.establishment-table thead{display:table-header-group}
@media print{.sheet.geographic-sheet,.sheet.establishment-sheet{break-before:page;page-break-before:always;margin:0!important;zoom:1;break-inside:auto;page-break-inside:auto;break-after:auto}.sheet.geographic-sheet{zoom:var(--geo-print-scale,1)}.establishment-table tr,footer{break-inside:avoid}.commune-map-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media screen and (max-width:600px){.commune-map-grid{grid-template-columns:1fr}.commune-map-panel text{font-size:9px}.establishment-sheet{overflow-x:auto}.establishment-table{min-width:680px}}
'''
GEOGRAPHIC_SCRIPT = '''
function fitGeographicPrint(){
 const sheet=document.querySelector('.geographic-sheet');
 document.documentElement.style.setProperty('--geo-print-scale','1');
 const available=(document.body.dataset.paper==='A4'?265:385)*96/25.4;
 if(sheet)document.documentElement.style.setProperty('--geo-print-scale',String(Math.min(1,available/Math.max(sheet.scrollHeight,sheet.getBoundingClientRect().height))));
}
window.addEventListener('afterprint',()=>document.documentElement.style.removeProperty('--geo-print-scale'));
'''
