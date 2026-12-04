# RadarUX · Gastronomía

Dashboard de valoración en Google Maps para restaurantes, bares y cafeterías en Chile. Incluye 165 ubicaciones documentadas y 51 fichas verificadas. Las 31 fichas con métricas corresponden al corte del 29 de noviembre de 2026.

El catálogo reúne ubicaciones de directorios oficiales y fichas de Google Maps. Las reseñas se presentan mediante métricas agregadas. El mapa usa una versión simplificada de los límites comunales de Chile.

## Ejecutar

Con Python 3.12, desde la raíz del repositorio:

```sh
python -m pip install -r gastronomia/requirements.txt
python -m streamlit run gastronomia/cloud_app.py
```

En Streamlit Community Cloud, selecciona `gastronomia/cloud_app.py` como archivo de entrada. La aplicación usa el catálogo de consulta incluido en el repositorio.

## Reportes por cadena

La hoja **Reporte por cadena** es la plantilla para los informes RadarUX. Consulta la [guía de estructura, cálculo y reproducción](docs/reporte-por-cadena.md).
