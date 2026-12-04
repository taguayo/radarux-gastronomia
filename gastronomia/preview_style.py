"""Estilos de las hojas públicas en 1e01414, adaptados a la maqueta."""

DASHBOARD_STYLE = '''<style>
      header[data-testid="stHeader"] {height: 2.5rem; min-height: 2.5rem;}
      div[data-testid="stToolbar"], div[data-testid="stDecoration"] {display: none;}
      .block-container {padding-top: 2.8rem; padding-bottom: 1.25rem; max-width: 100%;}
      div[data-testid="stMetric"] {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 0.75rem 0.85rem;
        min-height: 88px;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
      }
      div[data-testid="stMetricLabel"] {color: #526171; font-size: 0.78rem;}
      div[data-testid="stMetricValue"] {font-size: 1.35rem; color: #17212b;}
      .dashboard-header {
        display: flex;
        align-items: flex-end;
        justify-content: space-between;
        gap: 1.2rem;
        margin-bottom: 0.25rem;
      }
      .dashboard-header h1 {
        color: #17212b;
        font-size: 1.55rem;
        line-height: 1.1;
        margin: 0;
      }
      .dashboard-header p {color: #64748b; font-size: 0.7rem; margin: 0.15rem 0 0 0;}
      .updated-at {
        color: #64748b;
        font-size: 0.75rem;
        white-space: nowrap;
        padding-bottom: 0.15rem;
      }
      .kpi-grid {
        display: grid;
        grid-template-columns: repeat(6, minmax(0, 1fr));
        gap: 0.55rem;
        margin: 0.3rem 0 0.35rem 0;
      }
      .kpi-card {
        display: flex;
        flex-direction: column;
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 0.55rem 0.7rem;
        min-height: 88px;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
        overflow: hidden;
      }
      .kpi-label {color: #526171; font-size: 0.68rem; margin-bottom: 0.1rem; white-space: normal;}
      .kpi-value {color: #17212b; font-size: 1.3rem; font-weight: 650; line-height: 1.1; white-space: nowrap;}
      .kpi-footer {margin-top: auto; min-height: 20px; display: flex; flex-direction: column; justify-content: flex-end;}
      .kpi-note {color: #64748b; font-size: 0.61rem; line-height: 1.15; white-space: normal;}
      .kpi-stars {
        color: #f2a541;
        font-size: 0.88rem;
        letter-spacing: 0;
        line-height: 1;
      }
      .kpi-bar {height: 6px; background: #e8edf2; border-radius: 4px; margin-bottom: 0.25rem; overflow: hidden;}
      .kpi-bar > span {display: block; height: 100%; background: #3a6ea5; border-radius: 4px;}
      .kpi-critical {color: #c74444;}
      .section-kicker {
        color: #3a6ea5;
        font-size: 0.68rem;
        font-weight: 700;
        letter-spacing: 0;
        text-transform: uppercase;
        margin-top: 0.15rem;
        margin-bottom: 0;
      }
      .chart-title {color: #17212b; font-size: 1rem; font-weight: 650; margin: 0.3rem 0 0 0;}
      .chart-note {color: #64748b; font-size: 0.7rem; line-height: 1.25; min-height: 28px; margin: 0.1rem 0 0.2rem 0;}
      .map-legend {
        display: flex;
        flex-wrap: wrap;
        gap: 0.55rem 1rem;
        color: #526171;
        font-size: 0.72rem;
        margin: 0.1rem 0 0.35rem 0;
      }
      .map-legend span {display: inline-flex; align-items: center; gap: 0.32rem;}
      .map-legend i {width: 12px; height: 12px; border-radius: 2px; display: inline-block;}
      .map-count-legend {
        display: grid;
        grid-template-columns: auto minmax(150px, 320px) auto;
        align-items: center;
        gap: 0.5rem;
        color: #526171;
        font-size: 0.72rem;
        margin: 0.1rem 0 0.35rem 0;
      }
      .map-count-legend div {
        height: 11px;
        border-radius: 2px;
        background: linear-gradient(90deg, #D3EBE9, #0F7479);
      }
      div[data-baseweb="tab-list"] {gap: 0.35rem;}
      button[data-baseweb="tab"] {padding: 0.2rem 0.8rem; font-size: 0.75rem;}
      div[data-testid="stRadio"]:has([role="radiogroup"][aria-label="Sección del dashboard"]) {
        margin: 0.15rem 0 0.7rem 0;
        border-bottom: 1px solid #d8e0e8;
      }
      div[data-testid="stRadio"]:has([role="radiogroup"][aria-label="Sección del dashboard"]) label {
        padding: 0.25rem 0.75rem 0.45rem 0.75rem;
        border-bottom: 2px solid transparent;
      }
      div[data-testid="stRadio"]:has([role="radiogroup"][aria-label="Sección del dashboard"]) label:has(input:checked) {
        color: #214f68;
        border-bottom-color: #2f6b8a;
        font-weight: 600;
      }
      div[data-testid="stRadio"] {margin-top: -0.15rem; margin-bottom: -0.3rem;}
      div[data-testid="stRadio"] label {font-size: 0.78rem;}
      @media (max-width: 800px) {
        .dashboard-header {align-items: flex-start; flex-direction: column; gap: 0.15rem;}
        .kpi-grid {grid-template-columns: repeat(2, minmax(0, 1fr));}
      }
    </style>
<style>
                .st-key-service_composition { container-type: inline-size; }
                @container (max-width: 680px) {
                    .st-key-service_composition [data-testid="stHorizontalBlock"] {
                        flex-direction: column;
                    }
                    .st-key-service_composition [data-testid="stColumn"] {
                        width: 100%;
                        flex: 0 0 auto;
                        min-width: 0;
                    }
                }
                </style>'''

AGENT_STYLE = '''<style>
        [data-testid="stAppViewContainer"] [data-testid="stChatInput"] {
            position: fixed;
            left: calc(21rem + (100vw - 21rem) / 2);
            bottom: 1rem;
            transform: translateX(-50%);
            width: min(820px, calc(100vw - 25rem));
            z-index: 1001;
            padding: 0.45rem;
            border-radius: 8px;
            background: rgba(255, 255, 255, 0.98);
            box-shadow: 0 8px 24px rgba(23, 35, 52, 0.16);
        }
        [data-testid="stAppViewContainer"]:has(
            [data-testid="stSidebar"][aria-expanded="false"]
        ) [data-testid="stChatInput"] {
            left: 50%;
            width: min(820px, calc(100vw - 4rem));
        }
        @media (max-width: 900px) {
            [data-testid="stAppViewContainer"] [data-testid="stChatInput"] {
                left: 1rem;
                right: 1rem;
                bottom: 0.65rem;
                width: auto;
                transform: none;
            }
        }
        </style>'''
