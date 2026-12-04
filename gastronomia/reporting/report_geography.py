"""Printable geographic companion to the isolated executive report."""

from functools import lru_cache
from html import escape
import json
from pathlib import Path


REGION_ORDER = [15, 1, 2, 3, 4, 5, 13, 6, 7, 16, 8, 9, 14, 10, 11, 12]
RATING_LEVELS = [('Excelente', 4.5, '#2E8B57'), ('Bueno', 4, '#D6B52C'),
                 ('Regular', 3, '#E67E22'), ('Crítico', 1, '#D64B4B')]
MAP_ZONES = [('Norte Grande', [15, 1, 2]), ('Norte Chico', [3, 4]),
             ('Zona Central', [5, 13, 6, 7]), ('Zona Sur', [16, 8, 9, 14, 10]),
             ('Zona Austral', [11, 12])]
SHORT_NAMES = {13: 'Metropolitana', 6: 'O’Higgins', 11: 'Aysén', 12: 'Magallanes'}


def rating_color(value):
    if value is not None:
        for _, minimum, color in RATING_LEVELS:
            if value >= minimum:
                return color
    return '#CFD6DD'


@lru_cache(maxsize=1)
def mainland_shapes():
    path = Path(__file__).resolve().parents[2] / 'data' / 'geo' / 'chile_comunas.geojson'
    if not path.exists():
        return {}
    features = json.loads(path.read_text(encoding='utf-8-sig'))['features']
    shapes = {}
    for feature in features:
        code = int(feature['properties']['CUT_REG'])
        geometry = feature['geometry']
        polygons = [geometry['coordinates']] if geometry['type'] == 'Polygon' else geometry['coordinates']
        for polygon in polygons:
            ring = polygon[0]
            if not ring or not (-77 <= ring[0][0] <= -66 and -56.5 <= ring[0][1] <= -17):
                continue
            # The source has detailed commune borders; retain a light print outline.
            step = max(1, len(ring) // 90)
            points = [(round((lon + 77) * 18 + 4, 2), round((-lat - 17) * 27 + 12, 2))
                      for lon, lat, *_ in ring[::step]]
            if len(points) >= 3:
                shapes.setdefault(code, []).append(points)
    return shapes


def regional_maps(groups, number):
    shapes = mainland_shapes()
    ratings, names = {}, {}
    for (code, name), rows in groups:
        total = sum(row['ratings'] for row in rows)
        ratings[code] = sum(row['rating'] * row['ratings'] for row in rows) / total if total else None
        names[code] = name
    zones = []
    for label, codes in MAP_ZONES:
        points = [point for code in codes for ring in shapes.get(code, []) for point in ring]
        if not points:
            continue
        xs, ys = zip(*points)
        x, y = min(xs) - 3, min(ys) - 3
        width, height = max(xs) - x + 3, max(ys) - y + 3
        paths, labels = [], []
        for code in codes:
            color = rating_color(ratings.get(code))
            name = names.get(code, '')
            for ring in shapes.get(code, []):
                d = 'M' + 'L'.join(f'{px},{py}' for px, py in ring) + 'Z'
                paths.append(f'<path data-map-region="{code}" d="{d}" fill="{color}" stroke="{color}" stroke-width=".25"><title>{escape(str(name))}: {number(ratings.get(code), 2)}</title></path>')
            if name:
                labels.append(f'<div class="zone-rating"><i style="background:{color}"></i><span>{escape(SHORT_NAMES.get(code, str(name)))}</span><b>{number(ratings.get(code), 2)}</b></div>')
        svg = f'<svg viewBox="{x:.2f} {y:.2f} {width:.2f} {height:.2f}" role="img" aria-label="{escape(label)} · rating ponderado por región">{"".join(paths)}</svg>'
        zones.append(f'<section class="map-zone"><h3>{label}</h3><div class="zone-body">{svg}<div class="zone-ratings">{"".join(labels)}</div></div></section>')
    legend = ''.join(f'<span><i style="background:{color}"></i>{label}</span>' for label, _, color in reversed(RATING_LEVELS))
    return f'<div class="map-legend-report">{legend}<span><i style="background:#CFD6DD"></i>Sin datos</span></div>{"".join(zones)}<p class="map-scale">Chile continental · tramos a distintas escalas.</p>'


def geographic_page(report, number):
    communes = report.get('communes', [])
    grouped = {}
    for row in communes:
        key = (row['code'], row['region'])
        grouped.setdefault(key, []).append(row)
    groups = sorted(grouped.items(), key=lambda item: (
        REGION_ORDER.index(item[0][0]) if item[0][0] in REGION_ORDER else 99, item[0][1]))
    rm = [item for item in groups if item[0][0] == 13]
    separate_rm = bool(rm and len(rm[0][1]) > 16 and len(groups) > 1)
    regular = groups
    # Initial columns preserve geographic order; the renderer fills their height.
    weights = [len(rows) + 4 for _, rows in regular]
    split = min(range(1, len(regular)), key=lambda i: abs(sum(weights[:i]) - sum(weights[i:]))) if len(regular) > 1 else len(regular)

    def panel(item):
        (code, region), rows = item
        total = sum(row['ratings'] for row in rows)
        rating = sum(row['rating'] * row['ratings'] for row in rows) / total if total else None
        body = ''.join('<tr>' + ''.join(f'<td>{cell}</td>' for cell in [
            escape(str(row['comuna'])), number(row.get('offices', 0)), number(row['rating'], 2), number(row['ratings']),
            number(row['recent'], 2), number(row['new_count'])]) + '</tr>'
            for row in sorted(rows, key=lambda row: str(row['comuna'])))
        return f'''<section class="geo-region" data-region-code="{code}">
<h2 style="border-color:{rating_color(rating)}">{escape(str(region))}</h2><table><colgroup><col style="width:39%"><col style="width:8%"><col style="width:12%"><col style="width:15%"><col style="width:14%"><col style="width:12%"></colgroup><thead><tr><th>Comuna</th><th title="Establecimientos">Est.</th><th>Rating</th><th>Calif.<br>totales</th><th>Rating<br>nuevas</th><th>Calif.<br>nuevas</th></tr></thead><tbody>{body}</tbody></table></section>'''

    if separate_rm:
        choices = [(i, j) for i in range(1, len(regular)) for j in range(i + 1, len(regular) + 1)]
        if choices:
            i, j = min(choices, key=lambda pair: (
                max(sum(weights[:pair[0]]), sum(weights[pair[0]:pair[1]]), sum(weights[pair[1]:])),
                abs(sum(weights[:pair[0]]) - sum(weights[pair[0]:pair[1]]))))
            blocks = [regular[:i], regular[i:j], regular[j:]]
        else:
            blocks = [regular]
    else:
        blocks = [regular[:split], regular[split:]]
    columns = [''.join(panel(item) for item in block) for block in blocks]
    columns = ''.join(f'<div class="geo-column">{column}</div>' for column in columns if column)
    map_svg = regional_maps(groups, number)
    return f'''<main class="sheet geographic-sheet"><div class="color-rule" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
<header><div><p class="eyebrow">Detalle territorial · hoja 2</p><h1>{escape(str(report['category']))}</h1><p class="scope">Rating y calificaciones por comuna</p></div><div class="dateline">Datos hasta <b>{report['through']:%d-%m-%Y}</b><br>Nuevas: <b>{report['start']:%d-%m} al {report['through']:%d-%m-%Y}</b></div></header>
<div class="geo-layout {'with-rm' if separate_rm else ''}"><div class="geo-map">{map_svg}</div><div class="geo-columns">{columns or '<p class="empty">Sin comunas para los filtros seleccionados.</p>'}</div></div>
<footer><p>Est.: establecimientos. Rating ponderado por calificaciones. Nuevas: calificaciones recuperadas en las últimas 2 semanas; pueden faltar publicaciones. <b>—</b> Sin datos.</p><span class="footer-brand">Detalle territorial · 2 / 2</span></footer></main>'''


GEOGRAPHIC_CSS = '''
.geographic-sheet{margin-top:24px}.geographic-sheet h1{font-size:2em}
.geo-layout{display:grid;grid-template-columns:27% minmax(0,1fr);gap:22px;margin-top:20px;min-height:970px}
.geo-map{min-width:0;padding-right:14px;border-right:1px solid #dce5ef}.map-legend-report{display:flex;flex-wrap:wrap;gap:5px 9px;font-size:.65em;line-height:1.3;margin-bottom:14px}.map-legend-report span{display:flex;gap:4px;align-items:center}.map-legend-report i,.zone-rating i{width:7px;height:7px;display:block;flex-shrink:0;border-radius:1px}.map-zone{padding:0;margin:0 0 14px;break-inside:avoid}.map-zone h3{font-size:.85em;border-top:2px solid #dce5ef;padding-top:5px;margin:0 0 7px;color:#173c6a}.zone-body{display:grid;grid-template-columns:52% minmax(0,1fr);gap:8px;align-items:center}.zone-body svg{display:block;width:100%;height:220px}.map-zone:first-of-type .zone-body svg{height:260px}.zone-rating{display:grid;grid-template-columns:7px minmax(0,1fr);gap:3px 5px;align-items:start;margin:10px 0;font-size:.7em;line-height:1.3}.zone-rating b{grid-column:2;font-variant-numeric:tabular-nums;font-size:1.16em;font-weight:700;color:#243247}.zone-rating span{overflow-wrap:normal;hyphens:auto}.map-scale{color:#63748b;font-size:.65em;line-height:1.4;margin:0}
.geo-columns{position:relative;z-index:2;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px;align-items:start}.with-rm .geo-columns{grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.geo-region{padding-top:0;margin:0 0 8px;break-inside:avoid;background:white}.geo-region h2{font-size:.92em;border-bottom:2px solid #83c9ff;padding:2px 0 3px;margin:0 0 2px;background:white}.geo-region table{font-size:.77em}.geo-region th{font-size:.85em;padding:3px 1px;line-height:1.15;vertical-align:bottom;overflow-wrap:normal}.geo-region td{padding:1px 1px;line-height:1.2}.geo-region th:first-child,.geo-region td:first-child{width:39%}.geo-region td:nth-child(3){color:#0058ad;font-weight:650}.geo-region tr:nth-child(even){background:#f7f9fd}
.with-rm .geo-region table{font-size:.75em}.with-rm .geo-region h2{font-size:.84em}
.geo-region td:not(:first-child){white-space:nowrap;overflow-wrap:normal}
.geo-region th{font-size:.72em}.geo-region td:nth-child(2){color:#63748b}
.geo-column{min-width:0}.geo-region.continued h2 small{display:inline;font-size:.8em;font-weight:400;color:#63748b;margin:0 0 0 4px}
body[data-paper="A4"] .geo-region th{font-size:.6em;padding-inline:.5px}
body[data-paper="A4"] .geo-region td:not(:first-child){font-size:.85em;padding-inline:.5px}
@media print{.sheet.geographic-sheet{break-before:page;page-break-before:always;zoom:var(--geo-print-scale,1);margin:0!important}.geo-layout{min-height:970px}.geo-columns{grid-template-columns:repeat(2,minmax(0,1fr))}.with-rm .geo-columns{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media screen and (max-width:600px){.geo-layout{display:block;min-height:0}.geo-map{padding:0;border:0;margin-bottom:20px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.map-legend-report,.map-scale{grid-column:1/-1}.zone-body{grid-template-columns:1fr}.zone-body svg,.map-zone:first-of-type .zone-body svg{height:240px}.zone-ratings{min-height:65px}.zone-rating{font-size:.8em;margin:6px 0}.geo-columns,.with-rm .geo-columns{grid-template-columns:1fr}.geo-region table,.with-rm .geo-region table{font-size:.85em}}
'''


GEOGRAPHIC_SCRIPT = '''
const geographicRoot=document.querySelector('.geo-layout');
const geographicOriginals=geographicRoot?[...geographicRoot.querySelectorAll('.geo-region')].map(p=>p.cloneNode(true)):[];
let geographicWidth=0;
function fillGeographicColumns(printing=false){
 if(!geographicRoot||!geographicOriginals.length)return;
 const columns=[...geographicRoot.querySelectorAll('.geo-column')];
 if(!columns.length)return;
 const width=geographicRoot.clientWidth;
 if(!printing&&width===geographicWidth)return;
 geographicWidth=width;
 columns.forEach(c=>{c.replaceChildren();c.style.minHeight='';});
 const mobile=!printing&&window.matchMedia('(max-width:600px)').matches;
 if(mobile){geographicOriginals.forEach(p=>columns[0].appendChild(p.cloneNode(true)));return;}
 const capacity=geographicRoot.querySelector('.geo-map').getBoundingClientRect().height;
 let index=0;
 function fragment(source,continued){
   const panel=source.cloneNode(true);panel.querySelector('tbody').replaceChildren();
   if(continued){panel.classList.add('continued');const hint=document.createElement('small');hint.textContent='(continúa)';panel.querySelector('h2').appendChild(hint);}
   columns[index].appendChild(panel);return panel;
 }
 geographicOriginals.forEach(source=>{
   let panel=fragment(source,false),body=panel.querySelector('tbody');
   [...source.querySelectorAll('tbody tr')].forEach(row=>{
     let copy=row.cloneNode(true);body.appendChild(copy);
     if(index<columns.length-1&&columns[index].getBoundingClientRect().height>capacity+1){
       copy.remove();const continued=body.children.length>0;if(!continued)panel.remove();
       index++;panel=fragment(source,continued);body=panel.querySelector('tbody');body.appendChild(copy);
     }
   });
 });
}
requestAnimationFrame(()=>fillGeographicColumns());
window.addEventListener('resize',()=>fillGeographicColumns());
window.addEventListener('beforeprint',()=>{
 const page=document.querySelector('.geographic-sheet');if(!page)return;
 document.documentElement.style.setProperty('--geo-print-scale','1');
 fillGeographicColumns(true);
 const available=(document.body.dataset.paper==='A4'?279:402)*96/25.4;
 const scale=Math.min(1,available/page.getBoundingClientRect().height);
 document.documentElement.style.setProperty('--geo-print-scale',String(scale));
});
window.addEventListener('afterprint',()=>{document.documentElement.style.removeProperty('--geo-print-scale');geographicWidth=0;fillGeographicColumns();});
'''
