# API REST del proyecto. TODO 9 a 14 completados. Uso: python api.py (puerto 5000). Clave de escritura: variable de entorno API_KEY
import hmac
import math
import os
import sqlite3

import paho.mqtt.client as mqtt
from flask import Flask, g, jsonify, request, Response

import db
import proyecto
from validacion import validar

API_KEY = os.environ.get("API_KEY", "clave-curso")
CARPETA = os.path.dirname(os.path.abspath(__file__))
HTML = open(os.path.join(CARPETA, "panel.html"), encoding="utf-8").read()
DASHBOARD = open(os.path.join(CARPETA, "dashboard.html"), encoding="utf-8").read()

# Para enviar el limite al dispositivo. Por defecto: broker.hivemq.com y grupo 1gs133-ahorro.
# Se pueden cambiar con variables de entorno (MQTT_BROKER="" = solo guardar en la base, sin publicar).
MQTT_BROKER = os.environ.get("MQTT_BROKER", "broker.hivemq.com")
MQTT_PUERTO = int(os.environ.get("MQTT_PUERTO", "1883"))
MQTT_USUARIO = os.environ.get("MQTT_USUARIO")
MQTT_CLAVE = os.environ.get("MQTT_CLAVE")
GRUPO = os.environ.get("GRUPO", "1gs133-ahorro")
TEMA_LIMITE = "utp/ds8/%s/%s/cmd/limite" % (GRUPO, proyecto.TEMA)
# Base que se lee: temporizador.db (la del ingestor) salvo que PROYECTO_DB diga otra (ej. temporizador_demo.db)
DB_RUTA = os.environ.get("PROYECTO_DB") or proyecto.DB
ES_DEMO = "demo" in os.path.basename(DB_RUTA).lower()

app = Flask(__name__)


def conexion():
    """Una conexion por peticion (SQLite no se comparte entre hilos)."""
    if "con" not in g:
        g.con = db.conectar(DB_RUTA)
    return g.con


@app.teardown_appcontext
def cerrar(_exc):
    con = g.pop("con", None)
    if con is not None:
        con.close()


def fila_a_dict(f):
    return {k: f[k] for k in f.keys()}


@app.errorhandler(sqlite3.Error)
def error_de_base(_e):
    """Cualquier fallo de SQLite no atrapado antes responde 500 sin revelar detalles internos."""
    return jsonify(error="error de base de datos"), 500


def clave_valida():
    clave = request.headers.get("X-API-Key", "")
    # compare_digest compara en tiempo constante (evita adivinar la clave por tiempos de respuesta)
    return hmac.compare_digest(clave.encode("utf-8"), API_KEY.encode("utf-8"))


@app.get("/salud")
def salud():
    return jsonify(estado="ok", registros=db.resumen(conexion())["total"])


@app.get("/proyecto")
def ver_proyecto():
    return jsonify(nombre=proyecto.NOMBRE, principal=proyecto.CAMPO_PRINCIPAL,
                   campos=[c["nombre"] for c in proyecto.CAMPOS])


@app.post("/registros")
def crear_registro():
    if not clave_valida():
        return jsonify(error="clave de API invalida"), 401
    d = request.get_json(silent=True)                   # None si el cuerpo no es JSON legible
    problema = validar(d)
    if problema:
        return jsonify(error=problema), 400
    try:
        nuevo = db.insertar(conexion(), d)
    except sqlite3.Error:
        return jsonify(error="error de base de datos"), 500
    return jsonify(id=nuevo), 201


@app.get("/registros")
def listar_registros():
    try:
        n = int(request.args.get("n", "10"))
    except ValueError:
        return jsonify(error="n debe ser un entero"), 400
    if not 1 <= n <= 100:
        return jsonify(error="n debe estar entre 1 y 100"), 400
    return jsonify([fila_a_dict(f) for f in db.ultimos(conexion(), n)])


@app.get("/registros/ultimo")
def ultimo_registro():
    filas = db.ultimos(conexion(), 1)
    if not filas:
        return jsonify(error="no hay registros"), 404
    return jsonify(fila_a_dict(filas[0]))


@app.get("/resumen")
def ver_resumen():
    return jsonify(fila_a_dict(db.resumen(conexion())))


@app.get("/horas")
def ver_horas():
    return jsonify([fila_a_dict(f) for f in db.promedio_por_hora(conexion())])


def publicar_limite(limite_w):
    """Publica el limite RETENIDO en cmd/limite: el dispositivo lo recibe al instante o al reconectarse."""
    if not MQTT_BROKER:
        return False
    try:
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="api-" + GRUPO)
        if MQTT_USUARIO:
            c.username_pw_set(MQTT_USUARIO, MQTT_CLAVE)
        c.connect(MQTT_BROKER, MQTT_PUERTO, keepalive=10)
        c.loop_start()
        info = c.publish(TEMA_LIMITE, str(limite_w), qos=1, retain=True)
        info.wait_for_publish(timeout=5)
        publicado = info.is_published()
        c.loop_stop()
        c.disconnect()
        return publicado
    except (OSError, ValueError, RuntimeError):
        return False


@app.post("/limite")
def fijar_limite():
    if not clave_valida():
        return jsonify(error="clave de API invalida"), 401
    d = request.get_json(silent=True)
    v = d.get("limite_w") if isinstance(d, dict) else None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return jsonify(error="limite_w debe ser un numero"), 400
    try:
        finito = math.isfinite(v)
    except OverflowError:
        finito = False
    if not finito or not db.LIMITE_MIN <= v <= db.LIMITE_MAX:
        return jsonify(error="limite_w debe estar entre %d y %d W" % (db.LIMITE_MIN, db.LIMITE_MAX)), 400
    nuevo = db.guardar_limite(conexion(), v, "api")
    return jsonify(id=nuevo, limite_w=v, publicado=publicar_limite(v)), 201


@app.get("/limite")
def ver_limite():
    con = conexion()
    return jsonify(limite_w=db.limite_actual(con),
                   historial=[fila_a_dict(f) for f in db.historial_limites(con, 5)])


@app.get("/eventos")
def listar_eventos():
    try:
        n = int(request.args.get("n", "10"))
    except ValueError:
        return jsonify(error="n debe ser un entero"), 400
    if not 1 <= n <= 100:
        return jsonify(error="n debe estar entre 1 y 100"), 400
    return jsonify([fila_a_dict(f) for f in db.eventos_recientes(conexion(), request.args.get("tipo"), n)])


def estado_dispositivo():
    """Estado del dispositivo segun el evento mas reciente que lo describe:
    ESTADO offline -> OFFLINE; ESTADO online o DATOS_RECUPERADOS -> ONLINE; SIN_DATOS -> SIN_DATOS."""
    e = db.ultimo_evento(conexion(), ("ESTADO", "SIN_DATOS", "DATOS_RECUPERADOS"))
    if e is None:
        estado = "DESCONOCIDO"
    elif e["tipo"] == "SIN_DATOS":
        estado = "SIN_DATOS"
    elif e["tipo"] == "ESTADO" and e["detalle"] == "offline":
        estado = "OFFLINE"
    else:
        estado = "ONLINE"
    return {"estado": estado, "desde": e["fecha"] if e else None}


@app.get("/estado")
def ver_estado():
    return jsonify(estado_dispositivo())


@app.get("/dashboard/datos")
def datos_dashboard():
    """Todo lo que dibuja el dashboard en una sola peticion. horas: ventana de 1 a 168 (7 dias)."""
    try:
        horas = int(request.args.get("horas", "24"))
    except ValueError:
        return jsonify(error="horas debe ser un entero"), 400
    if not 1 <= horas <= 168:
        return jsonify(error="horas debe estar entre 1 y 168"), 400
    con = conexion()
    ultimo = db.ultimos(con, 1)
    return jsonify(
        horas=horas,
        base=os.path.basename(DB_RUTA),
        demo=ES_DEMO,
        estado=estado_dispositivo(),
        ultimo=fila_a_dict(ultimo[0]) if ultimo else None,
        limite_w=db.limite_actual(con),
        indicadores=db.estadisticas(con, horas),
        serie=db.serie(con, horas),
        por_hora=[fila_a_dict(f) for f in db.energia_por_hora(con, horas)],
        eventos_por_tipo=[fila_a_dict(f) for f in db.eventos_por_tipo(con, horas)],
        eventos=[fila_a_dict(f) for f in db.eventos_ventana(con, horas, 30)],
        limites=[fila_a_dict(f) for f in db.historial_limites(con, 10)],
    )


@app.get("/dashboard")
def dashboard():
    return Response(DASHBOARD, mimetype="text/html")


@app.get("/")
def panel():
    return Response(HTML, mimetype="text/html")


if __name__ == "__main__":
    print("Base de datos:", os.path.abspath(DB_RUTA))
    if ES_DEMO:
        print("*** OJO: son DATOS DE PRUEBA. Para ver los de Wokwi/ESP32 cierra esta terminal y abre una nueva ***")
    if not MQTT_BROKER:
        print("*** MQTT_BROKER vacio: el limite se guarda pero NO se envia al ESP32 ***")
    app.run(host="0.0.0.0", port=5000)
