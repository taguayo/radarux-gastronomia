"""Punto de entrada de RadarUX Gastronomía en Streamlit Community Cloud."""

from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import streamlit as st

MODULE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = MODULE_ROOT.parent
sys.path[:0] = [str(REPO_ROOT), str(REPO_ROOT / "src")]

from gastronomia.preview import main
from gastronomia.store import add_snapshot, database, upsert

SEED = MODULE_ROOT / "data" / "dashboard_cloud.json"
DATABASE_NAME = "dashboard.sqlite"


@st.cache_resource(show_spinner=False)
def prepare_dashboard_data(seed_text):
    data = json.loads(seed_text)
    workspace = TemporaryDirectory(prefix="radarux-")
    with database(Path(workspace.name) / DATABASE_NAME) as conn:
        for brand in data["marcas"]:
            upsert(conn, "marcas", {**brand, "estado": "documentada", "fuente": "Catálogo RadarUX"})
        for location in data["locales"]:
            upsert(conn, "locales", location)
        for item in data["calificaciones"]:
            add_snapshot(conn, item["place_id"], item["captured_at"], item["rating"],
                         item["total"], "Google Maps")
        for cut in data["cortes"]:
            content = json.dumps(cut["payload"], ensure_ascii=False)
            digest = sha256(content.encode()).hexdigest()
            upsert(conn, "cortes", {
                "id": digest, "observed_at": cut["payload"]["observed_at"],
                "tipo": cut["tipo"], "fuente": "Google Maps", "sha256": digest,
                "contenido": content,
            })
    return workspace


if __name__ == "__main__":
    workspace = prepare_dashboard_data(SEED.read_text(encoding="utf-8"))
    os.environ["GASTRONOMIA_DB"] = str(Path(workspace.name) / DATABASE_NAME)
    main()
