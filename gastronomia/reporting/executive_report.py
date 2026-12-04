"""Renderer adaptado de Google Places Project, rama main, blob fce2de8c549719504821272cd0416b2bb8966496."""

from html import escape
from urllib.parse import urlencode, urlsplit

import pandas as pd

from gastronomia.reporting.chart_palette import POLARITY_COLORS, TOPIC_COLORS, RATING_PALETTE
from gastronomia.reporting.observed_ratings import parse_ratings
from gastronomia.reporting.report_pages import establishment_page, ESTABLISHMENT_CSS
from gastronomia.reporting.review_insights import CLASSIFIER_VERSION, POLARITIES, TOPICS



COLORS = POLARITY_COLORS
REPORT_LAYOUT_VERSION = 'gastronomia-mensual-20261130'
MONTHS = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio',
          'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre')


def number(value, decimals=0):
    if value is None or pd.isna(value):
        return '—'
    return f'{value:,.{decimals}f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def weighted(frame):
    valid = frame[frame.rating.between(1, 5) & frame.calificaciones.gt(0)]
    total = valid.calificaciones.sum()
    return float((valid.rating * valid.calificaciones).sum() / total) if total else None


def build_report(candidates, observed, history, through, category, *, as_of=None, month=None):
    through = pd.Timestamp(through).normalize().tz_localize(None)
    as_of = through if as_of is None else pd.Timestamp(as_of)
    current_month = as_of.to_period('M')
    selected_month = pd.Period(month, freq='M') if month is not None else current_month - 1
    if selected_month > current_month:
        raise ValueError('El mes del reporte no puede estar en el futuro')
    months = pd.period_range(end=selected_month, periods=4, freq='M')
    start = months[-1].start_time
    end = min(months[-1].end_time.normalize(), through) if selected_month == current_month else months[-1].end_time.normalize()
    provisional = selected_month == current_month
    month_label = f'{MONTHS[start.month - 1]} de {start.year}'
    scoped = candidates[candidates.categoria.eq(category)].copy()
    scoped = scoped[scoped.place_id.fillna('').astype(str).str.strip().ne('')]
    scoped = scoped[~scoped.estado_revision.isin(['place_mismatch', 'source_only'])]
    scoped = scoped[scoped.score_match.fillna(0).ge(60)]
    scoped = scoped.sort_values('calificaciones', ascending=False).drop_duplicates('place_id')
    rated = scoped[scoped.calificaciones.ge(10) & scoped.rating.between(1, 5)].copy()
    ids = set(rated.place_id)
    selected = pd.DataFrame(columns=['place_id', '_day', 'observed_ratings'])
    per_place = {}
    if not observed.empty:
        selected = observed[observed.place_id.isin(ids) & observed.status.eq('ok')].copy()
        selected['_day'] = pd.to_datetime(selected.captured_date, errors='coerce').dt.normalize()
        selected = selected[selected._day.between(months[0].start_time, end)]
        for pid, rows in selected[selected._day.between(start, end)].groupby('place_id'):
            per_place[pid] = [v for raw in rows.observed_ratings for v in parse_ratings(raw) if 1 <= v <= 5]
        per_place = {pid: values for pid, values in per_place.items() if values}
    evolution = []
    for month in months:
        begin, finish = month.start_time, min(month.end_time.normalize(), end)
        values = [v for raw in selected.loc[selected._day.between(begin, finish), 'observed_ratings']
                  for v in parse_ratings(raw) if 1 <= v <= 5]
        evolution.append(dict(start=begin, end=finish, count=len(values),
                              rating=sum(values) / len(values) if values else None))
    rated['recent_rating'] = rated.place_id.map({pid: sum(values) / len(values) for pid, values in per_place.items() if values})
    rated['recent_count'] = rated.place_id.map({pid: len(values) for pid, values in per_place.items()}).fillna(0).astype(int)
    worst = rated.sort_values(['rating', 'calificaciones'], ascending=[True, False]).head(4)
    regional = []
    for region, places in rated.groupby('region'):
        recent = [v for pid in places.place_id for v in per_place.get(pid, [])]
        regional.append(dict(region=region, offices=len(places), rating=weighted(places),
                             recent=sum(recent) / len(recent) if recent else None, new_count=len(recent)))
    regional.sort(key=lambda r: (r['rating'], r['region']))
    texts = negative_texts = 0
    polarity = {label: 0 for label in POLARITIES}
    topics = {label: 0 for label in TOPICS}
    text_places = {}
    if not history.empty:
        h = history[history.place_id.isin(ids) & history.status.eq('ok') & history.classifier_version.eq(CLASSIFIER_VERSION)].copy()
        h['_day'] = pd.to_datetime(h.published_date, errors='coerce').dt.normalize()
        h = h[h._day.between(start, end)]
        if h.duplicated(['place_id', '_day']).any():
            raise ValueError('El historial contiene análisis diarios duplicados.')
        texts = int(h.text_reviews.sum())
        negative_texts = int(h.negative_text_reviews.sum()) if 'negative_text_reviews' in h else 0
        text_places = h[h.text_reviews.gt(0)].groupby('place_id').text_reviews.sum().to_dict()
        for i, label in enumerate(POLARITIES):
            polarity[label] = int(h[f'polarity_{i}'].sum())
        for i, label in enumerate(TOPICS):
            topics[label] = int(h[f'topic_{i}'].sum())
        if sum(polarity.values()) != texts:
            raise ValueError('La suma de polaridades no coincide con los textos analizados.')
        if not 0 <= negative_texts <= texts or any(v > negative_texts or v < 0 for v in topics.values()):
            raise ValueError('Los conteos de temas no son válidos.')
    return dict(category=category, through=through, start=start, end=end, month_label=month_label,
                period_label='Mes en curso' if provisional else 'Mes cerrado',
                total=len(scoped), offices=len(rated),
                below_ten=int(scoped.calificaciones.lt(10).sum()), rating=weighted(rated),
                recent=evolution[-1]['rating'], new_count=evolution[-1]['count'], texts=texts, negative_texts=negative_texts,
                evolution=evolution,
                polarity=polarity, topics=topics, regions=regional, worst=worst,
                ids=ids, names=rated.set_index('place_id').nombre_institucion.to_dict(), text_places=text_places,
                total_ratings=int(rated.calificaciones.sum()), establishments=rated.copy())


def comparison_html(comparison, selected):
    if not comparison or not comparison['rows']:
        return ''
    has_recent = any(row['recent'] is not None for row in comparison['rows'])
    body = []
    for row in comparison['rows']:
        is_selected = row['category'] == selected
        name = escape(str(row['category']))
        value = row['rating']
        rating = number(value, 2)
        if value is not None:
            rating = f'<div class="peer-rating"><b>{rating}</b><span><i style="width:{value/5*100:.4f}%"></i></span></div>'
        columns = [name, rating]
        if has_recent:
            columns.extend([number(row['recent'], 2), number(row['new_count'] if row['recent'] is not None else None)])
        columns.append(number(row['offices']))
        cells = ''.join(f'<td>{cell}</td>' for cell in columns)
        body.append(f'<tr class="{"selected-category" if is_selected else ""}">{cells}</tr>')
    headers = [comparison.get('first_column', 'Región'), 'Rating']
    if has_recent:
        headers.extend(['Rating mes', 'Nuevas'])
    headers.append('Locales')
    heading = ''.join(f'<th>{escape(label)}</th>' for label in headers)
    title = escape(comparison.get('title', 'Comparación por región'))
    note = f'<p class="micro">{escape(comparison["note"])}</p>' if comparison.get('note') else ''
    return f'''<section class="peer-comparison"><h2>{title}</h2>
<table><thead><tr>{heading}</tr></thead><tbody>{''.join(body)}</tbody></table>
{note}</section>'''


def table(headers, rows, empty='Sin establecimientos para esta comparación.'):
    if not rows:
        return f'<p class="empty">{escape(empty)}</p>'
    head = ''.join(f'<th>{escape(h)}</th>' for h in headers)
    body = ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in row) + '</tr>' for row in rows)
    return f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def office_rows(frame):
    rows = []
    for row in frame.itertuples():
        name = escape(str(row.nombre_institucion))
        commune = escape(str(row.comuna))
        url = office_maps_url(row)
        first = f'<strong><a class="office-link" href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer" title="Abrir ubicación en Google Maps">{name}</a></strong><small>{commune}</small>'
        rows.append([first, f'<b>{number(row.rating, 1)}</b>', number(row.calificaciones)])
    return rows


def office_maps_url(row):
    stored = str(getattr(row, 'google_maps_uri', '') or '')
    try:
        parsed = urlsplit(stored)
    except ValueError:
        parsed = urlsplit('')
    if parsed.scheme == 'https' and (parsed.hostname in {'google.com', 'www.google.com', 'maps.google.com', 'maps.app.goo.gl'}):
        return stored
    return 'https://www.google.com/maps/search/?' + urlencode({
        'api': 1, 'query': str(row.nombre_institucion) + ' ' + str(row.comuna),
        'query_place_id': str(row.place_id),
    })


def example_card(example):
    stars = ''
    try:
        rating = float(example.get('rating', float('nan')))
    except (ValueError, TypeError):
        rating = float('nan')
    if 1 <= rating <= 5 and rating.is_integer():
        filled = int(rating)
        stars = (f'<div class="review-stars" role="img" aria-label="{filled} de 5 estrellas" data-rating="{filled}">'
                 f'<span class="filled" aria-hidden="true">{"★" * filled}</span>'
                 f'<span class="unfilled" aria-hidden="true">{"★" * (5 - filled)}</span>'
                 f'<b aria-hidden="true">{filled}/5</b></div>')
    maps = example.get('maps')
    link = (f' · <a class="office-link" href="{escape(maps, quote=True)}" target="_blank" '
            'rel="noopener noreferrer">Ver ficha en Google Maps</a>') if maps else ''
    raw = example.get('quote')
    author = escape(example.get('author') or 'Usuario de Google')
    author_url = example.get('author_url') or ''
    profile = urlsplit(author_url)
    if profile.scheme == 'https' and profile.hostname in {'google.com', 'www.google.com', 'maps.google.com'} and profile.path.startswith('/maps/contrib/'):
        author = f'<a class="office-link" href="{escape(author_url, quote=True)}" target="_blank" rel="noopener noreferrer">{author}</a>'
    attribution = f'{author} · ' if raw else ''
    start = '[…] ' if example.get('quote_leading_truncated') else ''
    end = ' […]' if example.get('quote_truncated') else ''
    snippet = f'“{start}{escape(raw)}{end}”' if raw else escape(example['text'])
    return (f'<blockquote>{stars}<p>{snippet}</p>'
            f'<cite><strong>{escape(example["office"])}</strong><span>{attribution}{escape(example["source"])}{link}</span></cite></blockquote>')


def evolution_html(report, title=None):
    periods = report['evolution']
    left, right, top, bottom = 14, 88, 17, 68
    def y(value):
        return f'{bottom - (value - 1) / 4 * (bottom - top):.3f}%'
    def x(index):
        return f'{left + index * (right - left) / max(1, len(periods) - 1):.3f}%'
    parts = ['<svg class="rating-evolution" role="img" aria-label="Promedio y cantidad de calificaciones observadas por mes">']
    for value in range(1, 6):
        parts.append(f'<line x1="{left}%" x2="{right}%" y1="{y(value)}" y2="{y(value)}" stroke="#e4ebf3"/><text x="5%" y="{y(value)}" dy="4" text-anchor="end">{value}</text>')
    previous = None
    for i, period in enumerate(periods):
        value = period['rating']
        px = x(i)
        start = period['start']
        label = f'{MONTHS[start.month - 1][:3]} {start:%Y}'
        if i == len(periods) - 1 and report['period_label'] == 'Mes en curso':
            label += '*'
        parts.append(f'<text class="period-label" x="{px}" y="84%" text-anchor="middle">{label}</text>')
        if value is None:
            previous = None
            parts.append(f'<text class="period-label" x="{px}" y="96%" text-anchor="middle">Sin datos</text>')
            continue
        py = y(value)
        if previous is not None:
            parts.append(f'<line x1="{previous[0]}" y1="{previous[1]}" x2="{px}" y2="{py}" stroke="#0068c9" stroke-width="3"/>')
        detail = f'{period["start"]:%d/%m/%Y} al {period["end"]:%d/%m/%Y} · {number(value, 2)} de 5 · {number(period["count"])} observadas'
        parts.append(f'<circle cx="{px}" cy="{py}" r="5" fill="#0068c9" stroke="white" stroke-width="2" tabindex="0" aria-label="{detail}" data-count="{period["count"]}" data-rating="{value}"><title>{detail}</title></circle>')
        parts.append(f'<text class="point-value" x="{px}" y="{py}" dy="-8" text-anchor="middle">{number(value, 2)}</text><text class="period-label" x="{px}" y="96%" text-anchor="middle">n = {number(period["count"])}</text>')
        previous = (px, py)
    parts.append('</svg>')
    cutoff = f' * Hasta el {report["end"]:%d/%m}.' if report['period_label'] == 'Mes en curso' else ''
    return (f'<section class="evolution"><h2>{escape(title or "Evolución mensual de calificaciones")}</h2>'
            + ''.join(parts) + '<p class="micro">Promedio de estrellas y número de calificaciones observadas (n) '
            f'por mes de publicación. Cobertura parcial.{cutoff}</p></section>')


def recent_activity_html(report, evolution_title=None):
    ranking = table(['Establecimiento', 'Rating actual', 'Calificaciones'], office_rows(report['worst']))
    return ('<div class="recent-activity"><section class="lowest-rating"><h2>Menor rating actual</h2>'
            + ranking + '</section>' + evolution_html(report, evolution_title) + '</div>')


def report_html(report, examples=(), paper='A3', scope='Chile', *, executive_only=True, recommendations='',
                company_comparison=None):
    r = report
    esc = escape
    date = r['through'].strftime('%d-%m-%Y')
    month = esc(r['month_label'])
    coverage = (' Hasta cinco reseñas por ficha en cada lectura Legacy.' if r.get('api_coverage') else '')
    polarities = ''.join(f'<div class="polarity-item" data-polarity="{esc(label)}"><i style="background:{COLORS[i]}"></i><span>{esc(label)}</span><b>{number(count/r["texts"]*100,1)}%</b></div>'
                         for i, (label, count) in enumerate(r['polarity'].items())) if r['texts'] else '<p class="empty">Sin reseñas recientes con texto verificadas.</p>'
    stack = ''.join(f'<div style="width:{count/r["texts"]*100:.6f}%;background:{COLORS[i]}" title="{esc(label)}: {count}"></div>'
                    for i, (label, count) in enumerate(r['polarity'].items())) if r['texts'] else ''
    negative_texts = r['negative_texts']
    topic_bars = ''.join(f'<div class="topic-row" data-topic="{esc(label)}"><span>{esc(label)}</span><div class="track"><i style="width:{count/negative_texts*100:.6f}%;background:{TOPIC_COLORS[i]}"></i></div><b title="{number(count)} reseñas">{number(count/negative_texts*100,1)}%</b></div>'
                         for i, (label, count) in enumerate(r['topics'].items())) if negative_texts else '<p class="empty">Sin reseñas de 1 o 2 estrellas con texto en este período.</p>'
    quotes = ''.join(example_card(e) for e in examples[:2])
    if not quotes:
        quotes = '<p class="empty">Sin reseñas ilustrativas para el filtro seleccionado.</p>'
    if r.get('api_coverage'):
        evidence = (f'<section class="quotes"><h2>Ejemplos de reseñas</h2><div class="quote-grid">{quotes}</div>'
                    '<p class="micro">Citas textuales de Google Maps. […] indica un recorte del comentario.</p></section>')
    else:
        evidence = f'<section class="quotes"><h2>Reseñas de muestra</h2><div class="quote-grid">{quotes}</div></section>'
    supporting = evidence + recommendations
    comparison = comparison_html(r.get('comparison'), r['category'])
    competition = comparison_html(r.get('competitors'), r['category'])
    width = '277mm' if paper == 'A3' else '194mm'
    size = '14px' if paper == 'A3' else '11.5px'
    identity = source = company_css = ''
    evolution_title = None
    comparisons = comparison + competition
    if company_comparison is not None:
        from gastronomia.reporting.company_layout import COMPANY_CSS, company_identity

        comparisons = company_comparison
        company_css = COMPANY_CSS
        identity = company_identity()
        source = ('<p class="review-source">Calificaciones y reseñas observadas en Google Maps para identificar '
                  'temas recurrentes y orientar mejoras por sucursal.</p>')
        evolution_title = 'Evolución reseñas nuevas'
    compact = '''.sheet{padding:14px 18px}header{padding-top:10px}h1{font-size:2.3em}
.kpis{margin-top:12px;padding:12px 0;gap:12px}.kpi span{min-height:2.1em}
section{padding-top:10px}.regional,.offices,.quotes{margin-top:10px}
td{padding-block:4px}.regional td{padding-block:3px}.topic-row{margin:6px 0}
.stack{height:20px;margin:8px 0}.polarity-item{margin:5px 0}footer{margin-top:10px}
''' if paper == 'A4' else ''
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Reporte · {esc(r['category'])} · {date}</title><style>
*{{box-sizing:border-box}}html,body{{margin:0;padding:0;background:#eaf0f6;color:#243247;font-family:"Source Sans 3","Source Sans Pro","Segoe UI",Arial,sans-serif;font-size:{size};letter-spacing:0;line-height:1.35}}
.toolbar{{display:flex;justify-content:space-between;align-items:center;padding:12px 16px;background:#fff;border-bottom:1px solid #dce5ef;gap:8px;color:#566880}}
button{{border:0;background:#0068c9;color:white;padding:10px 16px;font-weight:650;border-radius:4px;cursor:pointer;display:flex;gap:8px;align-items:center;font:inherit}}
.sheet{{width:100%;max-width:{width};margin:12px auto;background:white;padding:22px 28px;}}
.color-rule{{display:grid;grid-template-columns:5fr 3fr 1fr 1fr;height:7px}}.color-rule i:nth-child(1){{background:#0068c9}}.color-rule i:nth-child(2){{background:#29b09d}}.color-rule i:nth-child(3){{background:#6d3fc0}}.color-rule i:nth-child(4){{background:#ffd16a}}
header{{padding-top:17px;display:flex;justify-content:space-between;gap:20px;align-items:start}}
.eyebrow{{text-transform:uppercase;font-size:.76em;font-weight:700;color:#0068c9;margin:0 0 5px}}
h1{{font-size:2.65em;font-weight:750;line-height:1.1;margin:0 0 8px;color:#173c6a;overflow-wrap:anywhere}}.dateline{{text-align:right;white-space:nowrap;font-size:.85em;line-height:1.6;color:#52647b}}.dateline b{{color:#243247}}.scope{{margin:0;color:#566880;line-height:1.4;font-size:.9em}}
.kpis{{display:grid;grid-template-columns:1.1fr 1.1fr 1fr 1fr;gap:18px;margin:19px 0 0;padding:16px 0 14px;border-bottom:1px solid #dce5ef}}
.kpi{{padding-top:9px;border-top:3px solid #0068c9}}.kpi:nth-child(2){{border-color:#29b09d}}.kpi:nth-child(3){{border-color:#6d3fc0}}.kpi:nth-child(4){{border-color:#ffd16a}}
.kpi span{{display:block;font-size:.85em;font-weight:550;color:#435875;min-height:2.3em}}.kpi b{{font-size:2.35em;font-weight:750;line-height:1.15;color:#0068c9;font-variant-numeric:tabular-nums}}.kpi:nth-child(2) b{{color:#087b6d}}.kpi:nth-child(3) b{{color:#6d3fc0}}.kpi:nth-child(4) b{{color:#8a6200}}.kpi small{{display:block;color:#62738a;margin-top:5px;font-size:.77em}}
h2{{font-size:1.12em;font-weight:700;margin:0 0 10px;color:#173c6a}}h3{{font-size:1em;margin:0 0 9px}}section{{padding-top:17px;break-inside:avoid}}.two{{display:grid;grid-template-columns:1fr 1fr;gap:28px}}.three{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}}.micro{{font-size:.79em;color:#5d6e84;line-height:1.4;margin:8px 0 0}}
.stack{{display:flex;height:30px;border-radius:3px;overflow:hidden;margin:14px 0}}.polarity-item{{display:grid;grid-template-columns:10px 1fr auto;gap:8px;align-items:center;margin:7px 0;font-size:.9em}}.polarity-item i{{width:9px;height:9px;border-radius:2px}}.polarity-item b{{font-variant-numeric:tabular-nums;font-weight:650}}
.topic-row{{display:grid;grid-template-columns:1.5fr 1fr 49px;gap:9px;align-items:center;margin:9px 0;font-size:.87em}}.topic-row span{{overflow-wrap:anywhere}}.track{{background:#edf1f7;height:11px;border-radius:2px;overflow:hidden}}.track i{{display:block;height:11px;border-radius:2px}}.topic-row b{{text-align:right;font-weight:650;font-variant-numeric:tabular-nums}}
table{{width:100%;border-collapse:collapse;font-size:.85em;table-layout:fixed}}th{{text-align:left;background:#f0f5fb;color:#445d7b;font-size:.88em;font-weight:650;border-bottom:1px solid #c9d9e9;padding:7px 6px;overflow-wrap:anywhere}}td{{vertical-align:top;padding:7px 6px;border-bottom:1px solid #e4ebf3;overflow-wrap:anywhere}}td:not(:first-child),th:not(:first-child){{text-align:right;font-variant-numeric:tabular-nums}}td:first-child,th:first-child{{width:47%}}td strong{{font-weight:550;display:block;line-height:1.3}}small{{display:block;color:#63748b;font-size:.85em;margin-top:3px}}.positive{{color:#087b6d}}.negative{{color:#b4232b}}.empty{{color:#63748b;font-size:.87em;line-height:1.5;margin:10px 0}}
.office-link{{color:#0058ad;text-decoration:underline;text-decoration-color:#a9c8e9;text-underline-offset:2px}}.office-link:hover{{color:#003e7d}}.offices th:nth-child(2){{width:20%}}.offices th:nth-child(3){{width:33%}}
.offices th{{vertical-align:bottom}}.offices td{{vertical-align:top}}.offices .blank-row td{{color:transparent}}.offices .three>div>h2{{padding-bottom:7px;border-bottom:3px solid #ffabab}}.offices .three>div:nth-child(2)>h2{{border-color:#29b09d}}.offices .three>div:nth-child(3)>h2{{border-color:#ff2b2b}}
.peer-comparison{{border-bottom:1px solid #dce5ef;padding-block:14px}}.peer-comparison td:first-child,.peer-comparison th:first-child{{width:27%}}.peer-comparison td{{padding-block:6px}}.selected-category{{background:#eaf3ff}}.selected-category td:first-child{{font-weight:700;color:#0058ad;border-left:3px solid #0068c9}}.peer-rating{{display:grid;grid-template-columns:35px minmax(0,1fr);gap:8px;align-items:center}}.peer-rating>span{{display:block;height:9px;background:#e4edf7;border-radius:2px;overflow:hidden}}.peer-rating i{{display:block;height:9px;background:#83c9ff}}.selected-category .peer-rating i{{background:#0068c9}}
.regional th:first-child,.regional td:first-child{{width:39%}}.regional td{{padding-block:4px}}.regional tbody tr:nth-child(even){{background:#f7f9fd}}.regional td:nth-child(3){{color:#0058ad;font-weight:650}}.regional{{border-top:1px solid #dce5ef;margin-top:15px}}.offices{{border-top:1px solid #dce5ef;margin-top:15px}}
.region-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:22px;align-items:start}}.region-grid table{{font-size:.8em}}.region-grid th{{vertical-align:bottom}}.region-grid td,.region-grid th{{padding-inline:4px}}
.quotes{{border-top:1px solid #dce5ef;margin-top:15px}}.quote-grid{{display:grid;grid-template-columns:1fr 1fr;gap:20px}}blockquote{{margin:0;border-left:3px solid #83c9ff;padding:5px 12px;font-size:.92em;line-height:1.5}}blockquote p{{margin:8px 0 10px;overflow-wrap:anywhere}}cite{{display:block;font-style:normal;color:#526780;font-size:.85em}}cite strong{{display:block;color:#243247;font-weight:650}}cite span{{display:block;margin-top:2px}}.review-stars{{display:flex;align-items:center;font-size:1.3em;line-height:1.2;white-space:nowrap}}.review-stars .filled{{color:{RATING_PALETTE[6]}}}.review-stars .unfilled{{color:#d5dae5}}.review-stars b{{margin-left:8px;color:#445d7b;font-size:.7em;font-weight:650}}
footer{{border-top:2px solid #0068c9;margin-top:17px;padding-top:9px;font-size:.78em;color:#526780;line-height:1.5}}footer p{{margin:4px 0}}footer strong{{color:#243247}}.footer-brand{{font-weight:650;color:#0068c9;margin-top:8px;display:block}}
{compact}
.evolution{{display:flex;flex-direction:column;min-width:0}}.rating-evolution{{display:block;width:100%;height:132px;flex:1 0 132px;overflow:visible}}.rating-evolution text{{font:11px "Segoe UI",Arial,sans-serif;fill:#63748b}}.rating-evolution .period-label{{font-size:clamp(8px,1.15vw,10px)}}.rating-evolution .point-value{{font-size:12px;font-weight:700;fill:#0058ad;paint-order:stroke;stroke:white;stroke-width:3px;stroke-linejoin:round}}.evolution-legend{{display:flex;gap:22px;flex-wrap:wrap;font-size:.83em;color:#526780}}.evolution-legend span{{display:flex;gap:7px;align-items:center}}.evolution-legend i{{display:inline-block;width:22px;border-top:3px solid #0068c9}}.evolution-legend .dotted{{border-top:2px dotted #63748b}}
.recent-activity{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.25fr);gap:20px;border-top:1px solid #dce5ef;margin-top:12px;break-inside:avoid}}.lowest-rating th:first-child{{width:47%}}.lowest-rating th:last-child{{width:30%}}.lowest-rating td{{padding-block:5px}}.recommendations ol{{padding-left:1.4em;margin:0}}.recommendations li+li{{margin-top:.2em}}
{ESTABLISHMENT_CSS}
@page{{size:{paper} portrait;margin:10mm}}
@media print{{
  html,body{{background:white;font-size:11pt;print-color-adjust:exact;-webkit-print-color-adjust:exact}}
  .toolbar,.executive-footer{{display:none}}.sheet{{width:100%;max-width:none;margin:0;padding:0}}
  header{{padding-top:9px}}h2{{font-size:12pt;margin-bottom:6px}}
  table,.establishment-table{{font-size:9.5pt}}th{{font-size:9pt}}td,th{{padding:4px 5px}}
  .establishment-table{{margin-top:12px}}.establishment-table td,.establishment-table th{{padding:4px 5px}}
  .micro,small,footer,.kpi small,.dateline,.scope,cite,.rating-evolution .period-label{{font-size:9pt}}
  .kpi span{{font-size:9.5pt;min-height:0}}.kpis{{margin-top:9px;padding:8px 0;gap:10px}}
  section,.peer-comparison{{padding-top:8px}}.peer-comparison{{padding-bottom:8px}}.peer-comparison td{{padding-block:4px}}
  .comparisons:has(>section:nth-child(2)){{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:16px;break-inside:avoid}}
  .comparisons th:first-child{{width:36%}}.comparisons section+section th:first-child{{width:33%}}
  .comparisons .peer-rating{{display:block}}.comparisons .peer-rating>span{{display:none}}
  .topic-row,.polarity-item{{font-size:9.5pt;margin:4px 0}}.stack{{height:17px;margin:6px 0}}
  .rating-evolution text{{font-size:9pt}}.rating-evolution .point-value{{font-size:10pt}}
  .quote-grid{{gap:12px}}.recommendations,.quotes{{font-size:9.5pt}}.recommendations p{{margin:5px 0 0}}
  a{{color:#0058ad}}
}}
@media screen and (max-width:600px){{.recent-activity{{grid-template-columns:1fr}}}}
@media screen and (max-width:600px){{.sheet{{padding:15px 12px}}header{{flex-direction:column}}.dateline{{text-align:left}}.kpis{{grid-template-columns:1fr 1fr}}.two,.three,.region-grid{{grid-template-columns:1fr}}.quote-grid{{grid-template-columns:1fr}}.blank-row{{display:none}}h1{{font-size:1.8em}}}}
{company_css}
</style></head><body><div class="toolbar"><span>Reporte {'ejecutivo' if executive_only else 'completo'} · {esc(paper)}</span><button type="button" onclick="window.print()">Imprimir / Guardar PDF</button></div>
<main class="sheet">{identity}<div class="color-rule" aria-hidden="true"><i></i><i></i><i></i><i></i></div><header><div><p class="eyebrow">Valoración de sucursales · {'Google Maps' if r.get('api_coverage') else 'Maqueta'}</p><h1>{esc(r['category'])}</h1><p class="scope">{esc(scope)}</p></div><div class="dateline">Datos hasta <b>{date}</b><br>{esc(r['period_label'])}<br><b>{month}</b></div></header>
{source}
<div class="kpis"><div class="kpi"><span>Rating ponderado actual</span><b>{number(r['rating'],2)}<em style="font-size:.42em;font-style:normal"> / 5</em></b><small>Por cantidad de calificaciones</small></div><div class="kpi"><span>Rating de nuevas del mes</span><b>{number(r['recent'],2)}<em style="font-size:.42em;font-style:normal"> / 5</em></b><small>{number(r['new_count'])} calificaciones observadas</small></div><div class="kpi"><span>Establecimientos</span><b>{number(r['offices'])}</b><small>Con al menos 10 calificaciones · {number(r['total_ratings'])} calificaciones totales</small></div><div class="kpi"><span>Reseñas analizadas</span><b>{number(r['texts'])}</b><small>Con texto · {month}</small></div></div>
<div class="comparisons">{comparisons}</div>
<div class="two"><section><h2>Polaridad de las reseñas</h2><div class="stack">{stack}</div>{polarities}<p class="micro">{month} · {number(r['texts'])} reseñas con texto.{coverage}</p></section><section><h2>Temas de las reseñas negativas</h2>{topic_bars}<p class="micro">{month} · {number(negative_texts)} reseñas de 1 o 2 estrellas con texto. Una reseña puede mencionar varios temas.</p></section></div>
{recent_activity_html(r, evolution_title)}
{supporting if executive_only else ''}
<footer class="executive-footer"><span class="footer-brand">Reporte ejecutivo · {date}</span></footer></main>
{'' if executive_only else establishment_page(r, number, office_maps_url, supporting, identity=identity)}
</body></html>'''
