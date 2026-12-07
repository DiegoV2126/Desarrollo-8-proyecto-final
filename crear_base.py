# Crea la base de datos SQLite del proyecto (tablas registros, eventos y limites).
# Uso:
#   python crear_base.py                      crea temporizador.db vacia (si ya existe, no la toca)
#   python crear_base.py --esquema            ademas escribe esquema.sql con el CREATE TABLE de las tablas
#   python crear_base.py --demo --db temporizador_demo.db --borrar
#                                             base de PRUEBA con 24 h de datos simulados para ver el dashboard
# Los datos de --demo son simulados: no los mezcles con la base real del ingestor.
import argparse
import os
import random
from datetime import datetime, timedelta, timezone

import db
import proyecto

ap = argparse.ArgumentParser()
ap.add_argument("--db", default=None, help="archivo de la base (por defecto el de proyecto.py)")
ap.add_argument("--borrar", action="store_true", help="borra el archivo antes de crearlo")
ap.add_argument("--demo", action="store_true", help="llena la base con 24 h de datos simulados")
ap.add_argument("--horas", type=int, default=24, help="horas simuladas con --demo")
ap.add_argument("--zona", type=int, default=-5, help="diferencia de la hora local con UTC (Panama: -5)")
ap.add_argument("--esquema", action="store_true", help="escribe esquema.sql")
a = ap.parse_args()
ruta = a.db or proyecto.DB

if a.borrar and os.path.exists(ruta):
    os.remove(ruta)
con = db.conectar(ruta)          # conectar() ejecuta el CREATE TABLE IF NOT EXISTS de las tres tablas
print("Base lista:", os.path.abspath(ruta))

if a.esquema:
    with open("esquema.sql", "w", encoding="utf-8") as f:
        f.write("-- Esquema de la base %s (generado por crear_base.py desde proyecto.py)\n" % proyecto.DB)
        f.write(db.esquema())
    print("Escrito esquema.sql")


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def simular():
    """Simula al ESP32 en modo AUTO (horario 07:00-19:00 hora local) publicando cada 10 s:
    una carga variable, dos excesos del limite, un cambio de limite, una desconexion y un hueco SIN_DATOS."""
    random.seed(7)
    fin = datetime.now(timezone.utc).replace(microsecond=0)
    t = fin - timedelta(hours=a.horas)
    local = timedelta(hours=a.zona)
    limite = 500.0
    db.guardar_limite(con, limite, "api", iso(t))
    db.registrar_evento(con, "ESTADO", "online", iso(t))
    bloqueado_hasta = None          # mientras alarma: rele apagado hasta una orden
    ya_cambio_limite = False
    exceso_hecho = set()
    offline_hecho = sin_datos_hecho = rechazo_hecho = False
    n = 0
    while t <= fin:
        hl = t + local                                     # hora local del RTC
        minuto = hl.hour * 60 + hl.minute
        dia = hl.date()

        # Cambio de limite a las 15:00 hora local (desde el formulario del panel)
        if minuto >= 15 * 60 and not ya_cambio_limite and t > fin - timedelta(hours=a.horas) + timedelta(hours=1):
            limite = 400.0
            db.guardar_limite(con, limite, "api", iso(t))
            ya_cambio_limite = True

        # Desconexion de 2 min a las 03:00
        if hl.hour == 3 and hl.minute < 2:
            if not offline_hecho:
                db.registrar_evento(con, "ESTADO", "offline", iso(t))
                offline_hecho = True
            t += timedelta(seconds=db.INTERVALO_S)
            continue
        if offline_hecho is True and hl.hour == 3 and hl.minute == 2:
            db.registrar_evento(con, "ESTADO", "online", iso(t))
            offline_hecho = "listo"

        # Telemetria apagada 5 min a las 21:00 (cmd/telemetria OFF): SIN_DATOS y luego DATOS_RECUPERADOS
        if hl.hour == 21 and hl.minute < 5:
            if not sin_datos_hecho:
                sin_datos_hecho = True
                t_ev = t + timedelta(seconds=30)
                db.registrar_evento(con, "SIN_DATOS", "online pero sin telemetria hace 30 s", iso(t_ev))
            t += timedelta(seconds=db.INTERVALO_S)
            continue
        if sin_datos_hecho is True and hl.hour == 21 and hl.minute == 5:
            db.registrar_evento(con, "DATOS_RECUPERADOS", "volvio a llegar telemetria", iso(t))
            sin_datos_hecho = "listo"

        # Un mensaje mal formado a las 10:30
        if hl.hour == 10 and hl.minute == 30 and not rechazo_hecho:
            db.registrar_evento(con, "DATO_RECHAZADO", "potencia=812.0 esta por encima del maximo 700 | {...}", iso(t))
            rechazo_hecho = True

        p_exceso = None
        en_horario = 7 * 60 <= minuto < 19 * 60
        alarma = bloqueado_hasta is not None and t < bloqueado_hasta
        if bloqueado_hasta is not None and t >= bloqueado_hasta:
            bloqueado_hasta = None
        rele = 1 if (en_horario and not alarma) else 0

        if rele:
            # Carga base (ventilador + equipo) que sube al mediodia, mas un calentador en algunos tramos
            p = 140 + 60 * max(0, 1 - abs(minuto - 13 * 60) / 300) + random.gauss(0, 12)
            if 8 * 60 <= minuto < 8 * 60 + 40 or 17 * 60 + 20 <= minuto < 17 * 60 + 25:
                p += 210 if minuto < 12 * 60 else 270       # calentador encendido
            if 13 * 60 + 15 <= minuto < 13 * 60 + 16:
                p += 360                                    # arranque de un equipo grande: exceso
            p = max(0.0, min(690.0, p))
            # Exceso: 3 lecturas seguidas -> en el ESP32 son 0.3 s; aqui se marca en este registro
            clave = (dia, hl.hour)
            if p > limite and clave not in exceso_hecho:
                exceso_hecho.add(clave)
                db.registrar_evento(con, "LIMITE_EXCEDIDO",
                                    "potencia=%.1f W, limite=%.1f W, hora=%s" % (p, limite, hl.strftime("%H:%M:%S")), iso(t))
                bloqueado_hasta = t + timedelta(minutes=12)   # hasta que alguien envia cmd/rele
                rele, alarma = 0, True
                p_exceso = p                                # el registro guarda la lectura que disparo la alarma
        if p_exceso is not None:
            p, p_exceso = p_exceso, None
        elif not rele:
            p = max(0.0, random.gauss(1.5, 0.8))            # ruido del sensor con el rele abierto
        corriente = round(p / 120.0, 3)
        d = {"hora": hl.strftime("%H:%M:%S"), "corriente": corriente, "potencia": round(p, 1),
             "rele": rele, "modo": "AUTO", "horario": "07:00-19:00", "limite": limite, "alarma": int(alarma)}
        con.execute("INSERT INTO %s (fecha, %s) VALUES (%s)" % (
            proyecto.TABLA, ", ".join(db.COLUMNAS), ", ".join(["?"] * (len(db.COLUMNAS) + 1))),
            [iso(t)] + [d[c] for c in db.COLUMNAS])
        n += 1
        t += timedelta(seconds=db.INTERVALO_S)
    con.commit()
    return n


if a.demo:
    print("Registros simulados:", simular())
r = db.resumen(con)
print("registros=%s  eventos=%s  limites=%s" % (
    r["total"], con.execute("SELECT COUNT(*) FROM eventos").fetchone()[0],
    con.execute("SELECT COUNT(*) FROM limites").fetchone()[0]))
con.close()
