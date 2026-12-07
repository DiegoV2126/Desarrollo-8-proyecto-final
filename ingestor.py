# Ingestor MQTT -> SQLite. Uso: python ingestor.py   (por defecto: grupo 1gs133-ahorro en broker.hivemq.com)
# Ademas vigila la falta de datos: si el dispositivo esta "online" pero no publica telemetria
# durante SEGUNDOS_SIN_DATOS, registra el evento SIN_DATOS (y DATOS_RECUPERADOS cuando vuelven).
import argparse
import json
import math
import sqlite3
import time

import paho.mqtt.client as mqtt

import db
import proyecto
from validacion import validar

ap = argparse.ArgumentParser()
ap.add_argument("--grupo", default="1gs133-ahorro", help="grupo; los temas son utp/ds8/<grupo>/<TEMA>/...")
ap.add_argument("--broker", default="broker.hivemq.com")
ap.add_argument("--puerto", type=int, default=1883)
ap.add_argument("--usuario", default=None)
ap.add_argument("--clave", default=None)
ap.add_argument("--db", default=None)
args = ap.parse_args()

BASE = "utp/ds8/%s/%s" % (args.grupo, proyecto.TEMA)
T_DATOS = BASE + "/" + proyecto.TEMA_DATOS
T_ESTADO = BASE + "/estado"
T_ALARMA = BASE + "/alarma"
con = db.conectar(args.db)
guardados = 0

# ---- Vigilancia de falta de datos ----
SEGUNDOS_SIN_DATOS = 30        # el ESP32 publica cada 10 s: 30 s = 3 telemetrias perdidas
online = False                 # ultimo estado que reporto el dispositivo
ultimo_dato = time.monotonic() # momento del ultimo dato (o de cuando se conecto)
sin_datos = False              # True mientras dura la falta de datos (para no repetir el evento)


def al_conectar(cliente, datos, banderas, codigo, propiedades=None):
    if codigo == 0:
        cliente.subscribe([(T_DATOS, 0), (T_ESTADO, 0), (T_ALARMA, 0)])
        print("Conectado al broker; escuchando", BASE)
    else:
        print("El broker rechazo la conexion (%s): revisa --usuario y --clave" % codigo)


def al_mensaje(cliente, datos, mensaje):
    global guardados, online, ultimo_dato, sin_datos
    texto = mensaje.payload.decode(errors="replace")
    try:
        if mensaje.topic == T_ESTADO:
            db.registrar_evento(con, "ESTADO", texto)
            print("ESTADO del dispositivo:", texto)
            online = (texto == "online")
            ultimo_dato = time.monotonic()           # el plazo de 30 s empieza al conectarse
            sin_datos = False
        elif mensaje.topic == T_DATOS:
            ultimo_dato = time.monotonic()           # llego algo: el dispositivo si esta publicando
            online = True
            if sin_datos:
                sin_datos = False
                db.registrar_evento(con, "DATOS_RECUPERADOS", "volvio a llegar telemetria")
                print("DATOS_RECUPERADOS")
            try:
                d = json.loads(texto)
            except ValueError:                          # JSONDecodeError es un ValueError
                db.registrar_evento(con, "DATO_RECHAZADO", "no es JSON: " + texto[:80])
                print("DATO_RECHAZADO (no es JSON):", texto[:60])
                return
            problema = validar(d)
            if problema:
                db.registrar_evento(con, "DATO_RECHAZADO", problema + " | " + texto[:80])
                print("DATO_RECHAZADO (%s)" % problema)
                return
            nuevo = db.insertar(con, d)
            guardados += 1
            print("Guardado registro id=%s (%d en esta sesion)" % (nuevo, guardados))
        elif mensaje.topic == T_ALARMA:
            try:
                a = json.loads(texto)
                potencia, limite = float(a["potencia"]), float(a["limite"])
                if not (math.isfinite(potencia) and math.isfinite(limite)):
                    raise ValueError("numero no finito")
            except (ValueError, KeyError, TypeError):
                db.registrar_evento(con, "DATO_RECHAZADO", "alarma invalida | " + texto[:80])
                print("DATO_RECHAZADO (alarma invalida):", texto[:60])
                return
            detalle = "potencia=%s W, limite=%s W, hora=%s" % (potencia, limite, a.get("hora", "?"))
            db.registrar_evento(con, "LIMITE_EXCEDIDO", detalle)
            print("LIMITE_EXCEDIDO:", detalle)
        else:
            print("Tema ignorado:", mensaje.topic)
    except sqlite3.Error as e:                          # la base falla: el ingestor sigue vivo
        print("Error de base de datos:", e)


def revisar_sin_datos():
    """Se llama cada segundo. Registra SIN_DATOS una sola vez si el dispositivo
    esta online pero lleva SEGUNDOS_SIN_DATOS sin publicar telemetria."""
    global sin_datos
    if not online or sin_datos:
        return
    espera = time.monotonic() - ultimo_dato
    if espera >= SEGUNDOS_SIN_DATOS:
        sin_datos = True
        try:
            db.registrar_evento(con, "SIN_DATOS", "online pero sin telemetria hace %d s" % espera)
            print("SIN_DATOS: el dispositivo esta online pero no publica hace %d s" % espera)
        except sqlite3.Error as e:
            print("Error de base de datos:", e)


cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="ingestor-" + args.grupo)
if args.usuario:
    cliente.username_pw_set(args.usuario, args.clave)
cliente.on_connect = al_conectar
cliente.on_message = al_mensaje
try:
    cliente.connect(args.broker, args.puerto)
except OSError as e:
    raise SystemExit("No llego al broker %s:%d (%s)" % (args.broker, args.puerto, e))
# Bucle propio (en vez de loop_forever) para poder revisar la falta de datos cada segundo.
try:
    while True:
        if cliente.loop(timeout=1.0) != 0:              # 0 = todo bien; otro valor = se perdio la conexion
            print("Conexion con el broker perdida; reintentando ...")
            try:
                cliente.reconnect()                     # al reconectar, al_conectar vuelve a suscribirse
            except OSError:
                time.sleep(2)
        revisar_sin_datos()
except KeyboardInterrupt:
    print("Fin. Registros guardados en esta sesion:", guardados)
