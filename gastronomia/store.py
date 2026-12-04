"""Catálogo comercial privado. Ninguna función de lectura consulta Google."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / ".private" / "gastronomia.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS empresas (
 id TEXT PRIMARY KEY, razon_social TEXT NOT NULL, identidad_fuente TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS marcas (
 id TEXT PRIMARY KEY, nombre TEXT NOT NULL, categoria TEXT, subcategoria TEXT,
 sitio_web TEXT, grupo_empresarial TEXT DEFAULT '', estado TEXT NOT NULL,
 fuente TEXT NOT NULL, verificado_el TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS registros (
 id TEXT PRIMARY KEY, empresa_id TEXT REFERENCES empresas(id),
 marca_id TEXT REFERENCES marcas(id), nombre TEXT, direccion TEXT, comuna TEXT,
 region TEXT, categoria TEXT, fuente TEXT NOT NULL, hoja TEXT, fila INTEGER,
 vinculo TEXT NOT NULL, UNIQUE(fuente,hoja,fila)
);
CREATE TABLE IF NOT EXISTS contactos (
 id TEXT PRIMARY KEY, marca_id TEXT REFERENCES marcas(id), empresa_id TEXT,
 nombre TEXT, cargo TEXT, email TEXT NOT NULL, tipo TEXT NOT NULL,
 fuente TEXT NOT NULL, estado TEXT NOT NULL, verificado_el TEXT DEFAULT '',
 excluido INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS locales (
 id TEXT PRIMARY KEY, marca_id TEXT REFERENCES marcas(id), empresa_id TEXT,
 nombre TEXT NOT NULL, direccion TEXT NOT NULL, comuna TEXT NOT NULL, region TEXT,
 codigo_region INTEGER DEFAULT 0, categoria TEXT, subcategoria TEXT,
 estado TEXT NOT NULL, fuente TEXT NOT NULL, verificado_el TEXT,
 place_id TEXT UNIQUE, maps_url TEXT, match_estado TEXT NOT NULL,
 match_confianza REAL, match_evidencia TEXT
);
CREATE TABLE IF NOT EXISTS snapshots (
 place_id TEXT NOT NULL, captured_at TEXT NOT NULL, rating REAL,
 total INTEGER CHECK(total >= 0), estado TEXT NOT NULL, fuente TEXT NOT NULL,
 CHECK(rating IS NULL OR rating BETWEEN 1 AND 5),
 PRIMARY KEY(place_id,captured_at)
);
CREATE TABLE IF NOT EXISTS cortes (
 id TEXT PRIMARY KEY, observed_at TEXT NOT NULL, fuente TEXT NOT NULL,
 sha256 TEXT NOT NULL, tipo TEXT NOT NULL, contenido TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gestiones (
 marca_id TEXT PRIMARY KEY REFERENCES marcas(id), estado TEXT DEFAULT 'Por investigar',
 siguiente_accion TEXT DEFAULT '', actualizado_el TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS importaciones (
 hash TEXT PRIMARY KEY, nombre TEXT NOT NULL, imported_at TEXT NOT NULL, registros INTEGER
);
CREATE TABLE IF NOT EXISTS conciliaciones (
 id TEXT PRIMARY KEY, origen_id TEXT NOT NULL, canonico_id TEXT NOT NULL,
 motivo TEXT NOT NULL, fecha TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS registros_marca ON registros(marca_id);
CREATE INDEX IF NOT EXISTS locales_marca ON locales(marca_id);
CREATE INDEX IF NOT EXISTS contactos_marca ON contactos(marca_id);
"""


def uid(*parts):
    return sha256("\x1f".join(str(p) for p in parts).encode()).hexdigest()[:24]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def database(path=DEFAULT_DB, *, readonly=False):
    path = Path(path)
    if readonly:
        if not path.is_file():
            raise FileNotFoundError("Primero importa las fuentes en la base gastronómica.")
        con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=5000")
    try:
        if not readonly:
            con.executescript(SCHEMA)
        yield con
        if not readonly:
            con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def upsert(con, table, values, key="id"):
    allowed = {"empresas", "marcas", "registros", "contactos", "locales", "cortes", "gestiones"}
    if table not in allowed:
        raise ValueError("Tabla no permitida")
    cols = list(values)
    updates = ",".join(f"{c}=excluded.{c}" for c in cols if c != key)
    con.execute(
        f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)}) "
        f"ON CONFLICT({key}) DO UPDATE SET {updates}", list(values.values()),
    )


def save_cut(con, path, kind):
    raw = Path(path).read_bytes()
    payload = json.loads(raw.decode("utf-8-sig"))
    digest = sha256(raw).hexdigest()
    upsert(con, "cortes", dict(id=digest, observed_at=payload["observed_at"],
           fuente=Path(path).name, sha256=digest, tipo=kind,
           contenido=json.dumps(payload, ensure_ascii=False)))
    return payload


def add_snapshot(con, place_id, captured_at, rating, total, source, state="ok"):
    # Same observation is immutable. A conflicting re-import is a data error.
    datetime.fromisoformat(captured_at)
    if rating is not None and (isinstance(rating, bool) or not 1 <= float(rating) <= 5):
        raise ValueError("Rating fuera de rango")
    if total is not None and (isinstance(total, bool) or int(total) != float(total) or int(total) < 0):
        raise ValueError("Cantidad fuera de rango")
    row = con.execute("SELECT rating,total,estado FROM snapshots WHERE place_id=? AND captured_at=?",
                      (place_id, captured_at)).fetchone()
    if row and tuple(row) != (rating, total, state):
        raise ValueError("El snapshot existente contradice la nueva observación")
    con.execute("INSERT OR IGNORE INTO snapshots VALUES (?,?,?,?,?,?)",
                (place_id, captured_at, rating, total, state, source))
