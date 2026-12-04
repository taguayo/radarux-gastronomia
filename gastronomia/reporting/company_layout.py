"""Identidad visual de los reportes por cadena de RadarUX."""

from pathlib import Path


def company_identity():
    wordmark = Path(__file__).with_name("radarux.svg").read_text(encoding="utf-8")
    return (
        f'<div class="report-identity">{wordmark}'
        '<p class="report-slogan">Detectamos focos de insatisfacción para mejorar la experiencia</p></div>'
    )


COMPANY_CSS = """
:root {
  --radarux-azul:#0f1b4c; --radarux-violeta:#6c3dff; --radarux-lila:#b49bff;
  --radarux-verde:#20d7a4; --radarux-amarillo:#ffc83d; --radarux-rojo:#ff4b5c;
  --radarux-lavanda:#f4f2ff; --radarux-linea:#e9e2ff; --radarux-verde-claro:#e0f9f2;
}
html,body {background:var(--radarux-lavanda);color:var(--radarux-azul)}
.toolbar button {background:#5530cf}
.report-identity {display:flex;align-items:center;justify-content:space-between;gap:16px;padding-bottom:7px}
.report-wordmark {display:block;width:calc(295px * 512 / 313);height:auto;max-width:70%}
.report-slogan {max-width:202px;margin:0;padding-left:15px;border-left:2px solid var(--radarux-lila);
                font-size:1.17em;font-weight:650;line-height:1.28;text-wrap:balance}
.color-rule {height:5px;background:linear-gradient(90deg,var(--radarux-azul),var(--radarux-violeta) 67%,var(--radarux-lila))}
.color-rule i {visibility:hidden}
h1,h2,h3,header .dateline b,cite strong {color:var(--radarux-azul)}
.eyebrow,.office-link,.footer-brand {color:#5530cf}
.review-source,.recommendation-summary {margin:7px 0 0;padding:5px 8px;background:var(--radarux-lavanda);
                                        border-left:2px solid var(--radarux-violeta)}
.kpis,.peer-comparison,.recent-activity,.quotes,.recommendations-expanded,th,td,footer {border-color:var(--radarux-linea)}
.kpis .kpi {padding-inline:8px;background:var(--radarux-lavanda);border-color:var(--radarux-azul)}
.kpis .kpi:nth-child(2) {background:var(--radarux-verde-claro);border-color:var(--radarux-verde)}
.kpis .kpi:nth-child(3) {border-color:var(--radarux-lila)}
.kpis .kpi:nth-child(4) {border-color:var(--radarux-violeta)}
.kpis .kpi b,.kpis .kpi span {color:var(--radarux-azul)}
th,blockquote {background:var(--radarux-lavanda)}
.selected-category {background:var(--radarux-verde-claro)}
.selected-category td:first-child {border-color:var(--radarux-verde);color:var(--radarux-azul)}
.peer-rating i,.selected-category .peer-rating i {background:var(--radarux-violeta)}
.stack > div[title^="Positivo"],.polarity-item[data-polarity="Positivo"] i {background:var(--radarux-verde)!important}
.stack > div[title^="Negativo"],.polarity-item[data-polarity="Negativo"] i,.track i {background:var(--radarux-rojo)!important}
.stack > div[title^="Mixto"],.polarity-item[data-polarity="Mixto"] i {background:var(--radarux-amarillo)!important}
.stack > div[title^="Neutral"],.polarity-item[data-polarity="Neutral"] i {background:var(--radarux-lila)!important}
.track {background:#fff0f2}
.rating-evolution line[stroke-width="3"] {stroke:var(--radarux-violeta)}
.rating-evolution circle {fill:var(--radarux-violeta)}
.rating-evolution circle:last-of-type {fill:var(--radarux-verde);stroke:var(--radarux-azul)}
.rating-evolution .point-value {fill:var(--radarux-azul)}
blockquote {border-left-color:var(--radarux-lila)}
.review-stars .filled {color:var(--radarux-amarillo)}
.comparisons:has(>section:nth-child(2)),.market-tables,.recommendation-columns {
  display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px
}
.comparisons > .micro {grid-column:1 / -1;margin-top:0}
.recommendations-expanded {border-top:1px solid var(--radarux-linea);margin-top:10px}
.recommendations-expanded .recommendation-summary {margin:0 0 7px}
.recommendation-columns h3,.market-tables h3 {margin:0 0 4px}
.recommendation-columns p {margin:0 0 6px}
.market-tables :is(td,th):first-child {width:34%}
.market-tables > div:nth-child(2) :is(td,th):first-child {width:44%}
.market-tables :is(td,th) {padding:3px 4px}
@media print {
  html,body {background:white}
  .report-identity {padding-bottom:3px}
  .report-wordmark {width:calc(282px * 512 / 313);max-width:68%}
  .report-slogan,.review-source {font-size:9pt}
  .sheet:not(.establishment-sheet) header {padding-top:6px}
  .sheet:not(.establishment-sheet) h1 {margin-bottom:4px}
  .review-source {margin-top:4px;padding-block:3px}
  .sheet .kpis {margin-top:6px;padding-block:6px}
  .sheet .kpi {padding-top:5px}
  .sheet .peer-comparison {padding-block:6px}
  .sheet .peer-comparison :is(td,th) {padding-block:2px}
  .sheet .polarity-item,.sheet .topic-row {margin-block:3px}
  .sheet .recent-activity {margin-top:7px}
  .sheet .lowest-rating :is(td,th) {padding-block:3px}
  .sheet .rating-evolution {height:110px;flex-basis:110px}
  .establishment-sheet .establishment-table {margin-top:8px;line-height:1.2}
  .establishment-sheet .establishment-table :is(td,th) {padding-block:2.1px}
  .establishment-sheet .quotes,.recommendations-expanded {margin-top:7px;padding-top:5px}
  .establishment-sheet blockquote {line-height:1.35;padding-block:3px}
  .establishment-sheet blockquote p {margin:3px 0 4px}
  .recommendations-expanded {line-height:1.25}
  .establishment-sheet footer {margin-top:6px}
}
@media screen and (max-width:600px) {
  .report-identity {align-items:flex-start;flex-direction:column;gap:7px}
  .report-wordmark {max-width:100%}
  .report-slogan {max-width:none}
  .comparisons:has(>section:nth-child(2)),.market-tables,.recommendation-columns {grid-template-columns:1fr;gap:8px}
}
"""
