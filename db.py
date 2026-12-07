# Modulo de base de datos (SQLite). TODO 1 a 6 completados.
import csv
import sqlite3
from datetime import datetime, timedelta, timezone

import proyecto
from proyecto import CAMPOS, TABLA, CAMPO_PRINCIPAL

TIPOS_SQL = {"entero": "INTEGER", "real": "REAL", "texto": "TEXT"}
COLUMNAS = [c["nombre"] for c in CAMPOS]
LIMITE_MIN, LIMITE_MAX = 1, 700      # W permitidos para el limite de potencia


def literal(v):
    """Valor fijo de proyecto.py (no de un usuario) escrito en una restriccion CHECK."""
    return repr(v) if isinstance(v, str) else str(v)


def definicion_columna(c):
    """Ej.: humedad INTEGER NOT NULL CHECK (humedad BETWEEN 0 AND 100)"""
    n = c["nombre"]
    partes = [n, TIPOS_SQL[c["tipo"]]]
    if c.get("obligatorio"):
        partes.append("NOT NULL")
    condiciones = []
    mn, mx = c.get("minimo"), c.get("maximo")
    if mn is not None and mx is not None:
        condiciones.append("%s BETWEEN %s AND %s" % (n, literal(mn), literal(mx)))
    elif mn is not None:
        condiciones.append("%s >= %s" % (n, literal(mn)))
    elif mx is not None:
        condiciones.append("%s <= %s" % (n, literal(mx)))
    if c.get("permitidos") is not None:
        condiciones.append("%s IN (%s)" % (n, ", ".join(literal(v) for v in c["permitidos"])))
    if condiciones:
        partes.append("CHECK (%s)" % " AND ".join(condiciones))
    return " ".join(partes)


def esquema():
    columnas = ["id INTEGER PRIMARY KEY AUTOINCREMENT", "fecha TEXT NOT NULL"]
    columnas += [definicion_columna(c) for c in CAMPOS]
    return ("CREATE TABLE IF NOT EXISTS %s (\n    %s\n);\n"
            "CREATE INDEX IF NOT EXISTS idx_%s_fecha ON %s (fecha);\n"
            "CREATE TABLE IF NOT EXISTS eventos (\n"
            "    id INTEGER PRIMARY KEY AUTOINCREMENT,\n    fecha TEXT NOT NULL,\n"
            "    tipo TEXT NOT NULL,\n    detalle TEXT\n);\n"
            "CREATE INDEX IF NOT EXISTS idx_eventos_fecha ON eventos (fecha);\n"
            "CREATE TABLE IF NOT EXISTS limites (\n"
            "    id INTEGER PRIMARY KEY AUTOINCREMENT,\n    fecha TEXT NOT NULL,\n"
            "    limite_w REAL NOT NULL CHECK (limite_w BETWEEN %s AND %s),\n"
            "    origen TEXT NOT NULL\n);\n"
            % (TABLA, ",\n    ".join(columnas), TABLA, TABLA, LIMITE_MIN, LIMITE_MAX))


def ahora():
    """Fecha y hora UTC en formato ISO 8601 (ej. 2026-11-12T14:30:05Z)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def conectar(ruta=None):
    con = sqlite3.connect(ruta or proyecto.DB)
    con.row_factory = sqlite3.Row
    con.executescript(esquema())
    return con


def insertar(con, d, fecha=None):
    """Guarda un registro y devuelve su id. fecha: solo para cargar datos de prueba (por defecto, ahora)."""
    # Nombres de tabla y columnas: vienen de proyecto.py (validados). Valores: siempre con ?.
    columnas = ", ".join(["fecha"] + COLUMNAS)
    marcas = ", ".join(["?"] * (len(COLUMNAS) + 1))
    valores = [fecha or ahora()] + [d.get(n) for n in COLUMNAS]      # d.get: un campo opcional ausente queda NULL
    cursor = con.execute("INSERT INTO %s (%s) VALUES (%s)" % (TABLA, columnas, marcas), valores)
    con.commit()
    return cursor.lastrowid


def registrar_evento(con, tipo, detalle="", fecha=None):
    con.execute("INSERT INTO eventos (fecha, tipo, detalle) VALUES (?, ?, ?)", (fecha or ahora(), tipo, detalle))
    con.commit()


def ultimos(con, n=10):
    return con.execute("SELECT * FROM %s ORDER BY id DESC LIMIT ?" % TABLA, (n,)).fetchall()


def promedio_por_hora(con):
    return con.execute(
        "SELECT substr(fecha, 1, 13) AS hora, ROUND(AVG(%s), 1) AS promedio, COUNT(*) AS n "
        "FROM %s GROUP BY substr(fecha, 1, 13) ORDER BY 1" % (CAMPO_PRINCIPAL, TABLA)).fetchall()


def resumen(con):
    # Con la tabla vacia COUNT da 0 y MIN, MAX y AVG dan NULL (None en Python).
    return con.execute(
        "SELECT COUNT(*) AS total, MIN(%s) AS minimo, MAX(%s) AS maximo, ROUND(AVG(%s), 1) AS promedio "
        "FROM %s" % (CAMPO_PRINCIPAL, CAMPO_PRINCIPAL, CAMPO_PRINCIPAL, TABLA)).fetchone()


def exportar_csv(con, ruta):
    filas = con.execute("SELECT fecha, %s FROM %s ORDER BY id" % (", ".join(COLUMNAS), TABLA)).fetchall()
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["fecha"] + COLUMNAS)
        for fila in filas:
            w.writerow(list(fila))
    return len(filas)


# ---- Limite de potencia y eventos (proyecto final) ----
def guardar_limite(con, limite_w, origen="api", fecha=None):
    """Guarda un nuevo limite (el historial se conserva) y devuelve su id."""
    cursor = con.execute("INSERT INTO limites (fecha, limite_w, origen) VALUES (?, ?, ?)",
                         (fecha or ahora(), limite_w, origen))
    con.commit()
    return cursor.lastrowid


def limite_actual(con):
    """Ultimo limite guardado, o None si todavia no se ha fijado ninguno."""
    fila = con.execute("SELECT limite_w FROM limites ORDER BY id DESC LIMIT 1").fetchone()
    return fila["limite_w"] if fila else None


def historial_limites(con, n=10):
    return con.execute("SELECT * FROM limites ORDER BY id DESC LIMIT ?", (n,)).fetchall()


def ultimo_evento(con, tipos):
    """El evento mas reciente cuyo tipo esta en la tupla tipos, o None."""
    marcas = ", ".join(["?"] * len(tipos))
    return con.execute("SELECT * FROM eventos WHERE tipo IN (%s) ORDER BY id DESC LIMIT 1" % marcas,
                       tuple(tipos)).fetchone()


def eventos_recientes(con, tipo=None, n=10):
    if tipo is None:
        return con.execute("SELECT * FROM eventos ORDER BY id DESC LIMIT ?", (n,)).fetchall()
    return con.execute("SELECT * FROM eventos WHERE tipo = ? ORDER BY id DESC LIMIT ?", (tipo, n)).fetchall()


# ---- Dashboard: consultas sobre una ventana de tiempo ----
INTERVALO_S = 10        # el ESP32 publica telemetria cada 10 s: cada registro representa ~10 s


def desde(horas):
    """Fecha UTC (ISO 8601) de hace 'horas' horas: inicio de la ventana del dashboard."""
    return (datetime.now(timezone.utc) - timedelta(hours=horas)).strftime("%Y-%m-%dT%H:%M:%SZ")


def serie(con, horas=24, max_puntos=600):
    """Registros de la ventana en orden cronologico. Si son muchos, se agrupan en bloques
    (promedio de potencia y corriente, maximo de alarma) para no mandar miles de puntos al navegador."""
    filas = con.execute(
        "SELECT fecha, corriente, potencia, rele, modo, limite, alarma FROM %s "
        "WHERE fecha >= ? ORDER BY fecha" % TABLA, (desde(horas),)).fetchall()
    if len(filas) <= max_puntos:
        return [dict(f) for f in filas]
    paso = -(-len(filas) // max_puntos)            # division hacia arriba
    salida = []
    for i in range(0, len(filas), paso):
        b = filas[i:i + paso]
        limites = [f["limite"] for f in b if f["limite"] is not None]
        salida.append({
            "fecha": b[-1]["fecha"],
            "corriente": round(sum(f["corriente"] for f in b) / len(b), 2),
            "potencia": round(sum(f["potencia"] for f in b) / len(b), 1),
            "potencia_max": max(f["potencia"] for f in b),
            "rele": max(f["rele"] for f in b),
            "modo": b[-1]["modo"],
            "limite": limites[-1] if limites else None,
            "alarma": max((f["alarma"] or 0) for f in b),
        })
    return salida


def estadisticas(con, horas=24):
    """Indicadores de la ventana: energia (Wh), potencia promedio y pico, % del tiempo con el rele
    encendido y cantidad de alarmas. La energia se estima como suma(potencia) x INTERVALO_S / 3600."""
    r = con.execute(
        "SELECT COUNT(*) AS registros, ROUND(AVG(potencia), 1) AS promedio_w, MAX(potencia) AS pico_w, "
        "ROUND(SUM(potencia) * ? / 3600.0, 1) AS energia_wh, ROUND(AVG(rele) * 100, 1) AS rele_on_pct "
        "FROM %s WHERE fecha >= ?" % TABLA, (INTERVALO_S, desde(horas))).fetchone()
    d = dict(r)
    d["alarmas"] = con.execute("SELECT COUNT(*) FROM eventos WHERE tipo = 'LIMITE_EXCEDIDO' AND fecha >= ?",
                               (desde(horas),)).fetchone()[0]
    return d


def energia_por_hora(con, horas=24):
    """Energia estimada (Wh), potencia promedio y pico por hora UTC (AAAA-MM-DDTHH)."""
    return con.execute(
        "SELECT substr(fecha, 1, 13) AS hora, ROUND(SUM(potencia) * ? / 3600.0, 1) AS energia_wh, "
        "ROUND(AVG(potencia), 1) AS promedio_w, MAX(potencia) AS pico_w, COUNT(*) AS n "
        "FROM %s WHERE fecha >= ? GROUP BY substr(fecha, 1, 13) ORDER BY 1" % TABLA, (INTERVALO_S, desde(horas))).fetchall()


def eventos_por_tipo(con, horas=24):
    return con.execute("SELECT tipo, COUNT(*) AS n FROM eventos WHERE fecha >= ? GROUP BY tipo ORDER BY n DESC",
                       (desde(horas),)).fetchall()


def eventos_ventana(con, horas=24, n=50):
    return con.execute("SELECT * FROM eventos WHERE fecha >= ? ORDER BY fecha DESC, id DESC LIMIT ?",
                       (desde(horas), n)).fetchall()
