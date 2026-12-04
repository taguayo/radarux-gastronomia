# Reporte por cadena de RadarUX

La referencia de diseño y cálculo es la hoja **Reporte por cadena** de RadarUX Gastronomía. Usa el reporte de Tavelli para comprobar la variante con presencia en varias regiones y el de Cory para comprobar la variante de una región. [Dashboard de RadarUX en Streamlit](https://radarux-gastronomia.streamlit.app/)

## Estructura del informe

| Hoja | Orden y contenido |
| --- | --- |
| 1. Resumen ejecutivo | Identidad de RadarUX, nombre de la cadena, cobertura y fechas. Cuatro tarjetas con rating ponderado actual, rating de nuevas del mes, establecimientos con métricas y reseñas con texto analizadas. Comparaciones territoriales y con la competencia. Polaridad y temas de las reseñas negativas. Menor rating actual y evolución de reseñas nuevas en la misma fila. |
| 2. Detalle de establecimientos | Identidad de RadarUX, nombre de la cadena y período. Tabla de fichas elegibles, ejemplos de reseñas y recomendaciones por local. |

El encabezado repite el logo, la frase de marca y la franja de color en las dos hojas. La paleta, tipografía, márgenes y diagramación se toman del HTML del generador. El gráfico de evolución tiene su propio espacio en la misma fila que la tabla de menor rating. En una pantalla angosta los bloques se apilan. [Identidad visual](../gastronomia/reporting/company_layout.py) · [Generador HTML](../gastronomia/reporting/executive_report.py)

En la primera hoja, las comparaciones se adaptan al alcance de la cadena.

- **Varias regiones con métricas.** Presenta la comparación entre regiones de la cadena, seguida por la comparación con la competencia.
- **Una región con métricas.** Presenta, dentro de la comparación con la competencia, la tabla de cadenas para esa región y la comparación en centros comerciales compartidos donde se verificaron las fichas.
- La tabla de menor rating muestra hasta cuatro establecimientos, de menor a mayor rating acumulado. En un empate se prioriza la ficha con más calificaciones. Cada establecimiento enlaza a su ficha.

En la segunda hoja, la tabla se ordena por región de norte a sur, comuna y establecimiento. Las columnas son **Región**, **Comuna**, **Establecimiento**, **Rating actual**, **Notas totales**, **Rating mes** y **Notas nuevas**. El nombre del establecimiento enlaza a Google Maps. Usa un máximo de dos ejemplos correspondientes al mes, idealmente uno favorable y otro crítico, de distintas sucursales cuando sea posible. Conserva el texto de la cita, indica los recortes con `[…]` y presenta la atribución disponible, el local, la fecha y las estrellas. Las recomendaciones se ordenan en **Corregir fallas recurrentes**, **Replicar prácticas bien valoradas** y **Medir en el próximo corte**. [Detalle por establecimiento](../gastronomia/reporting/report_pages.py) · [Selección de ejemplos](../gastronomia/reporting/review_examples.py)

## Preparar el corte de una cadena

1. **Confirmar la red.** Contrasta el directorio oficial de la cadena con Google Maps. Registra nombre de sucursal, dirección, comuna, región y Place ID. Distingue las fichas verificadas, las pendientes y los cierres. Trata cada ficha verificada como una unidad de análisis y revisa posibles duplicados antes de contar locales.
2. **Guardar el corte de las fichas.** Registra la fecha de consulta, el rating acumulado y la cantidad total de calificaciones por Place ID. Para el cálculo del informe entran fichas verificadas, con rating entre 1 y 5 y al menos 10 calificaciones. El encabezado identifica cuántos locales están documentados y cuántos tienen métricas elegibles.
3. **Extraer reseñas por ficha.** Busca las más recientes y retrocede hasta cubrir la ventana de cuatro meses que alimenta el gráfico. Registra el período efectivamente observado, los locales revisados, la fuente y las limitaciones de cada ficha. Incluye las reseñas de solo estrellas para los indicadores de calificación. Un corte de Places Legacy de hasta cinco reseñas por ficha se identifica como muestra parcial, aunque haya resultados distribuidos en varios meses.
4. **Validar y deduplicar.** Conserva el identificador de reseña cuando la fuente lo entrega. Separa fechas de publicación, edición y consulta. Cuando la antigüedad relativa cruce un límite del período o impida asignar con confianza un mes, registra la exclusión. Construye una sola serie diaria por ficha y fecha de publicación. El cargador usa el agregado diario disponible del corte más reciente para esa combinación.
5. **Clasificar y comprobar cobertura.** Clasifica la polaridad de las reseñas con texto. Conserva los temas por separado, especialmente Ambiente e Instalaciones. Comprueba que la suma de las categorías de polaridad coincida con el total de textos analizados. Deja indicados los meses y sucursales con datos faltantes.
6. **Generar y validar el informe.** Usa la plantilla por cadena, conserva el HTML descargado y registra el corte, el mes analizado y la cobertura en el seguimiento del proyecto. Mantén el archivo fuente de reseñas y los informes con citas en la ubicación de trabajo autorizada. La versión pública de demostración usa calificaciones y agregados.

[Construcción de las series diarias](../gastronomia/reports.py) · [Taxonomía y clasificación](../gastronomia/reporting/review_insights.py)

## Períodos e indicadores

Streamlit selecciona el mes más reciente disponible que ya cerró en la zona horaria de Chile. El gráfico muestra ese mes y los tres meses calendario anteriores. Por ejemplo, un informe de noviembre usa agosto, septiembre, octubre y noviembre. Las tarjetas del mes, la polaridad, los temas y los ejemplos corresponden al mes del informe. La fecha de captura de las métricas se informa aparte del cierre del mes.

| Indicador | Regla |
| --- | --- |
| Rating ponderado actual | Suma del rating acumulado de cada ficha elegible multiplicado por su cantidad total de calificaciones, dividida por la suma de esas cantidades. La comparación regional y por cadena usa la misma regla en su propio grupo. |
| Rating de nuevas del mes | Promedio simple de las estrellas observadas con fecha de publicación en el mes. El tamaño de la muestra es la cantidad de observaciones incluidas. |
| Reseñas analizadas | Conteo de reseñas elegibles con texto en el mes. La polaridad usa ese conteo como denominador y distingue Positivo, Negativo, Mixto y Neutral. |
| Temas de reseñas negativas | Menciones entre las reseñas de 1 o 2 estrellas con texto, divididas por el total de reseñas de ese grupo. Una reseña puede mencionar varios temas. |
| Evolución de reseñas nuevas | Promedio simple y número de calificaciones observadas por cada uno de los cuatro meses. En los meses vacíos muestra **Sin datos** e interrumpe la línea. |
| Comparación con la competencia | Considera fichas elegibles del mismo rubro. Si la cadena tiene métricas en una región, restringe la comparación a esa región. Selecciona hasta tres competidores. Prioriza el grupo de referencia configurado y después las subcategorías en común, las comunas compartidas y la cantidad de fichas. Informa el rango de capturas cuando difieren sus fechas. |

En las tablas, **—** identifica un dato faltante. En las recomendaciones, relaciona cada acción con un local y con reseñas o temas observados. Mantén visibles las leyendas de cobertura parcial y los mensajes de disponibilidad del generador. [Cálculo de indicadores](../gastronomia/reporting/executive_report.py) · [Selección de fichas y competidores](../gastronomia/company_report_page.py)

## Reproducir y exportar

1. Abre **Reporte por cadena** en el [dashboard](https://radarux-gastronomia.streamlit.app/).
2. Selecciona la cadena y el formato **A4** o **A3**. La hoja usa toda la red documentada de la cadena, con el umbral de elegibilidad indicado en el reporte.
3. Pulsa **Descargar reporte HTML**. Abre el HTML y usa **Imprimir / Guardar PDF**. Selecciona el mismo tamaño de papel, orientación vertical y revisa el ancho y los saltos de página. El HTML usa un margen de impresión de 10 mm y oculta la barra de impresión en el PDF.
4. Comprueba los encabezados de las dos hojas, que los enlaces abran el local correcto y que el gráfico muestre cuatro posiciones mensuales con sus bases. Para Tavelli, el corte público de referencia del 29-11-2026 muestra 15 fichas con métricas y rating ponderado de 4,18.

Para repetir el ejemplo localmente, sigue [la instalación del repositorio](../README.md) y abre la misma hoja. El archivo de arranque carga el catálogo de consulta incluido. Su estructura contiene `marcas`, `locales`, `calificaciones` acumuladas y `cortes` de reseñas agregadas. Cada corte de reseñas identifica la fecha de captura, la ficha y los datos por fecha de publicación. [Archivo de arranque](../gastronomia/cloud_app.py) · [Catálogo de demostración](../gastronomia/data/dashboard_cloud.json)

Para generar el mismo HTML sin abrir Streamlit, ejecuta este ejemplo desde la raíz del repositorio, después de instalar las dependencias. Cambia la cadena, el formato y la fecha de referencia para otro corte disponible. En PowerShell, puedes guardar el bloque Python como un archivo en la raíz y ejecutarlo desde allí.

```bash
python - <<'PY'
import os
from pathlib import Path

import pandas as pd

from gastronomia.catalogo import normalize_text
from gastronomia.cloud_app import DATABASE_NAME, SEED, prepare_dashboard_data
from gastronomia.company_report_page import company_report
from gastronomia.preview_data import load_dashboard_data

cadena = "Tavelli"
formato = "A4"
fecha_de_referencia = pd.Timestamp("2026-12-04")

datos_temporales = prepare_dashboard_data(SEED.read_text(encoding="utf-8"))
os.environ["GASTRONOMIA_DB"] = str(Path(datos_temporales.name) / DATABASE_NAME)
datos = load_dashboard_data()
seleccion = datos.establishments.loc[
    datos.establishments.documentado & datos.establishments.marca.eq(cadena)
]
if not seleccion.tiene_rating_suficiente.any():
    raise SystemExit("La cadena no tiene fichas con métricas elegibles.")

informe = company_report(datos, seleccion, formato, fecha_de_referencia)
nombre = normalize_text(cadena).replace(" ", "-")
Path(f"reporte-{nombre}.html").write_text(informe, encoding="utf-8")
PY
```

Para reproducir un informe histórico, conserva el corte utilizado y su fecha de referencia junto al archivo generado. El comando anterior usa los datos incluidos en la revisión del repositorio que estés ejecutando. En una instalación privada, cuando la ruta de la base en uso contiene una subcarpeta `reportes-archivados/` con un archivo `cadena-AAAA-MM.html`, el selector ofrece **Ver informe guardado** y **Descargar informe guardado**. Por ejemplo, `tavelli-2026-11.html`. [Lógica de exportación y archivo](../gastronomia/company_report_page.py)
