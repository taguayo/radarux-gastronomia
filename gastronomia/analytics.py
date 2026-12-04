"""Lectura del catálogo de ubicaciones y métricas guardadas."""

import pandas as pd


def catalog(con):
    return pd.read_sql_query("""
      WITH latest AS (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY place_id ORDER BY julianday(captured_at) DESC) rn
        FROM snapshots
      )
      SELECT l.*, m.nombre marca, m.sitio_web, s.rating, s.total calificaciones,
             s.captured_at observado_el
      FROM locales l JOIN marcas m ON m.id=l.marca_id
      LEFT JOIN latest s ON s.place_id=l.place_id AND s.rn=1 AND s.estado='ok'
      ORDER BY m.nombre,l.comuna,l.nombre
    """, con)


def rated(frame):
    return frame[frame.estado.eq('verificado') & frame.match_estado.isin(['verificado_previo','verificado_manual'])
                 & frame.rating.between(1,5) & frame.calificaciones.ge(10)].copy()
