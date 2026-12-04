"""Adaptador del reporte Tavelli: catálogo y métricas comunes, marca parametrizable."""
from datetime import datetime
from html import escape
import json
import pandas as pd
from zoneinfo import ZoneInfo

from .analytics import catalog, rated
from .reporting.executive_report import build_report,report_html
from .reporting.review_insights import CLASSIFIER_VERSION,POLARITIES,TOPICS
from .reporting.review_examples import select_examples


def review_frames(con, local_ids, through=None):
    """Keep one observed sample per place and publication date across automated reads."""
    cuts=[json.loads(row[0]) for row in con.execute(
        "SELECT contenido FROM cortes WHERE tipo IN ('tavelli','competidores','gastronomia') ORDER BY julianday(observed_at) DESC")]
    observations,analysis,examples=[],[],[]
    example_keys=set()
    daily_samples={}
    for cut in cuts:
        observed_day = pd.Timestamp(cut['observed_at'])
        if observed_day.tzinfo is not None:
            observed_day = observed_day.tz_convert('America/Santiago')
        if through is not None and observed_day.date() > through:
            continue
        for r in cut.get('branches',cut.get('locations',[])):
            pid=r.get('place_id')
            if pid not in local_ids: continue
            if r.get('status')!='ok': continue
            for example in r.get('examples', []):
                key = (pid, example['date'], example.get('quote') or example.get('text'))
                if key not in example_keys and example['date'] <= observed_day.date().isoformat():
                    examples.append(dict(example, place_id=pid))
                    example_keys.add(key)
            days=r.get('days')
            if days is None:
                # Competitor cut contains stars without text analysis.
                days={}
                for d in r.get('observed',[]):
                    days.setdefault(d['date'],dict(stars=[],polarities={},topics={},negative_text_reviews=0))['stars'].append(d['stars'])
            for day,values in days.items():
                if day > observed_day.date().isoformat() or not values['stars']:
                    continue
                daily_samples.setdefault((pid, day), values)
    for (pid, day), values in daily_samples.items():
        observations.append(dict(place_id=pid, status='ok', captured_date=day,
                                 observed_ratings='|'.join(map(str, values['stars']))))
        pol=values.get('polarities',{})
        n=sum(pol.values())
        if n:
            row=dict(place_id=pid,status='ok',published_date=day,text_reviews=n,
                     negative_text_reviews=values.get('negative_text_reviews',0),classifier_version=CLASSIFIER_VERSION)
            row.update({f'topic_{i}':values.get('topics',{}).get(t,0) for i,t in enumerate(TOPICS)})
            row.update({f'polarity_{i}':pol.get(t,0) for i,t in enumerate(POLARITIES)})
            row.update(topic_counts=values.get('all_topics'), sentiment_counts=values.get('sentiments'),
                       negative_counts=values.get('topics'), positive_counts=values.get('positive_topics'),
                       polarity_counts=pol)
            analysis.append(row)
    return pd.DataFrame(observations),pd.DataFrame(analysis),examples


def report_candidates(frame, category):
    verified = frame.match_estado.isin(['verificado_previo', 'verificado_manual'])
    return frame.assign(categoria=category, nombre_institucion=frame.nombre,
                        estado_revision=verified.map({True: 'verified', False: 'source_only'}),
                        score_match=verified.astype(int) * 100, google_maps_uri=frame.maps_url)


def chain_report(con,brand,paper='A4',regions=None,executive_only=False,*,as_of=None,month=None):
    row=con.execute('SELECT * FROM marcas WHERE id=? OR nombre=?',(brand,brand)).fetchone()
    if row is None: raise ValueError('Marca no encontrada')
    frame=catalog(con)
    own=frame[frame.marca_id.eq(row['id'])].copy()
    if regions is not None: own=own[own.region.isin(regions)]
    if own.empty: raise ValueError('La marca no tiene locales documentados para este filtro')
    known=rated(own)
    as_of = pd.Timestamp(as_of).date() if as_of is not None else datetime.now(ZoneInfo('America/Santiago')).date()
    observed_dates=known.observado_el.dropna()
    through=pd.to_datetime(observed_dates,utc=True).dt.tz_convert('America/Santiago').max().date() if len(observed_dates) else as_of
    peer_pool = rated(frame[frame.categoria.eq(row['categoria']) | frame.marca_id.eq(row['id'])])
    observations,history,examples=review_frames(con,set(peer_pool.place_id),as_of)
    report=build_report(report_candidates(own, row['nombre']),observations,history,through,row['nombre'],as_of=as_of,month=month)
    report['comparison']={'rows':[dict(r,category=r['region']) for r in report['regions']],
                          'title':'Comparación por región','first_column':'Región'}
    peer_rows=[]
    for _, group in peer_pool.groupby('marca_id'):
        name = group.marca.iloc[0]
        stats = build_report(report_candidates(group, name), observations, pd.DataFrame(), through, name, as_of=as_of,month=month)
        peer_rows.append({key: stats[key] for key in ('category', 'offices', 'rating', 'total_ratings', 'recent', 'new_count')})
    report['competitors']={'rows':peer_rows,'title':'Comparación con la competencia','first_column':'Cadena',
                           'note':'Incluye todos los locales elegibles de cada cadena, en todas las regiones. '
                           'Rating actual ponderado. Nuevas del mes según la muestra disponible.'}
    names=known.set_index('place_id').nombre.to_dict()
    urls=known.set_index('place_id').maps_url.to_dict()
    selected=[]
    chain_examples = [example for example in examples if example['place_id'] in names]
    for e in select_examples(chain_examples,report['start'].date(),report['end'].date()):
        selected.append(dict(e,rating=e['stars'],office=names[e['place_id']],maps=urls[e['place_id']],
                             source=f"{e['date']} · Google Maps"))
    report['api_coverage']={'branches':len(known)}
    scope=f"{len(own)} locales documentados · {len(known)} fichas con métricas · Cobertura parcial"
    items=[]
    if len(known):
        lowest=known.sort_values('rating').iloc[0]
        items.append(f"Prioridad 1 · Revisar la experiencia en {lowest['nombre']} ({lowest['rating']:.1f}/5; "
                     f"{int(lowest['calificaciones'])} calificaciones). La nota por sí sola no identifica una causa.")
    if report['negative_texts']:
        topic=max(report['topics'],key=report['topics'].get)
        items.append(f"Prioridad 2 · Validar los casos observados de {topic.lower()} con la administración de las sucursales. "
                     "La muestra accesible no representa a todos los clientes.")
    items.append('Completar fichas pendientes y repetir la medición en una fecha posterior para observar cambios reales.')
    extra='<section class="recommendations"><h2>Recomendaciones y alcance</h2><ol>'+''.join('<li>'+escape(i)+'</li>' for i in items)+'</ol>'
    extra+='<p>Hallazgos: métricas y citas observadas en las fichas incluidas. Hipótesis: las causas operativas deben confirmarse con el equipo. '
    extra+='Las reseñas accesibles son una muestra parcial, de hasta cinco por ficha en cada consulta Legacy. '
    extra+='Los temas negativos se calculan sobre reseñas de 1 o 2 estrellas con texto.</p></section>'
    document=report_html(report,selected,paper,scope,executive_only=executive_only,recommendations=extra)
    return document,report
