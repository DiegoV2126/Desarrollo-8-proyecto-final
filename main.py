# Temporizador Inteligente IoT - MQTT + limite de potencia (ESP32 + MicroPython)
# Los ajustes (Wi-Fi, grupo, pines, sensor) estan en config.py.
# En Wokwi: pega main.py, config.py, red.py, rtc.py y sensor.py como pestanas del proyecto.
import json
from machine import Pin, I2C
from time import ticks_ms, ticks_diff, ticks_add, sleep_ms
from umqtt.simple import MQTTClient
import time
import config
from red import conectar_wifi
from rtc import DS3231, sincronizar_con_ntp
import sensor

BASE = "utp/ds8/" + config.GRUPO + "/temporizador"
T_TELEMETRIA = BASE + "/telemetria"
T_ESTADO = BASE + "/estado"
T_ALARMA = BASE + "/alarma"        # evento cuando se supera el limite de potencia
T_ORDENES = BASE + "/cmd/#"        # recibe cmd/rele, cmd/horario, cmd/limite y cmd/telemetria
# Un id distinto para el simulador y la placa real: si no, el broker desconecta a uno de los dos.
CLIENT_ID = "esp32-" + config.GRUPO + ("-sim" if config.SIMULADOR else "-real")

# ---- Hardware ----
i2c = I2C(0, scl=Pin(config.PIN_SCL), sda=Pin(config.PIN_SDA), freq=100000)
rtc = DS3231(i2c)
rele = Pin(config.PIN_RELE, Pin.OUT)
led_ok = Pin(config.PIN_LED, Pin.OUT)       # encendido = conectado al broker
boton = Pin(config.PIN_BOTON, Pin.IN, Pin.PULL_UP)

# ---- Estado del temporizador ----
modo = "AUTO"                      # AUTO | ON | OFF
hora_on = config.HORA_ON_MIN       # minutos desde medianoche
hora_off = config.HORA_OFF_MIN
rele_on = False
publicar_activo = True             # permite simular un dispositivo conectado que no publica
forzar_pub = False
limite = config.LIMITE_INICIAL_W   # W: si la potencia lo supera, el rele se apaga
alarma = False                     # True mientras el rele esta bloqueado por exceso de consumo
pendiente_alarma = None            # evento por publicar cuando haya conexion
sobre = 0                          # lecturas seguidas por encima del limite

# ---- Boton: interrupcion de hardware ----
# La interrupcion solo anota "se presiono" (y descarta rebotes); el bucle principal hace el resto.
boton_pulsado = False
_ultimo_irq = ticks_ms()


def al_presionar(pin):
    global boton_pulsado, _ultimo_irq
    ahora = ticks_ms()
    if ticks_diff(ahora, _ultimo_irq) > 250:        # antirrebote: ignora pulsos a menos de 250 ms
        _ultimo_irq = ahora
        boton_pulsado = True


boton.irq(trigger=Pin.IRQ_FALLING, handler=al_presionar)


def hora_actual():
    """Hora (h, m, s) del RTC; si falla el bus I2C usa el reloj interno."""
    try:
        t = rtc.leer()
        return t[3], t[4], t[5]
    except OSError:
        t = time.localtime()
        return t[3], t[4], t[5]


def dentro_horario(minutos):
    if hora_on <= hora_off:
        return hora_on <= minutos < hora_off
    return minutos >= hora_on or minutos < hora_off     # horario que cruza la medianoche


def texto_horario():
    return "%02d:%02d-%02d:%02d" % (hora_on // 60, hora_on % 60,
                                    hora_off // 60, hora_off % 60)


def a_minutos(txt):
    h, m = txt.split(":")
    h, m = int(h), int(m)
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError("hora fuera de rango")
    return h * 60 + m


def al_recibir(topic, mensaje):
    global modo, hora_on, hora_off, publicar_activo, forzar_pub, limite, alarma
    try:
        tema = topic.decode().split("/")[-1]       # "rele", "horario", "limite" o "telemetria"
        valor = mensaje.decode().strip().upper()
        if tema == "rele" and valor in ("AUTO", "ON", "OFF"):
            modo = valor
            alarma = False                         # una orden manual reconoce y borra la alarma
            forzar_pub = True
            print("Orden rele:", modo)
        elif tema == "horario":
            try:
                ini, fin = valor.split("-")
                nuevo_on, nuevo_off = a_minutos(ini), a_minutos(fin)
            except ValueError:
                print("Horario invalido:", valor)
                return
            if nuevo_on == nuevo_off:
                print("Horario invalido (inicio igual a fin):", valor)
                return
            hora_on, hora_off = nuevo_on, nuevo_off
            forzar_pub = True
            print("Orden horario:", texto_horario())
        elif tema == "limite":
            try:
                nuevo = float(valor)
            except ValueError:
                print("Limite invalido:", valor)
                return
            if not (config.LIMITE_MIN_W <= nuevo <= config.LIMITE_MAX_W):      # tambien descarta NaN
                print("Limite fuera de rango (%d a %d W):" % (config.LIMITE_MIN_W, config.LIMITE_MAX_W), valor)
                return
            limite = nuevo
            forzar_pub = True
            print("Orden limite:", limite, "W")
        elif tema == "telemetria" and valor in ("ON", "OFF"):
            publicar_activo = (valor == "ON")
            print("Publicacion de telemetria:", valor)
        else:
            print("Orden no reconocida:", tema, valor)
    except Exception as e:                         # un mensaje raro nunca detiene el programa
        print("Orden con formato invalido:", e)


def leer_consumo():
    """Corriente (A) y potencia (W). Con el rele abierto no circula corriente."""
    if not rele_on:
        return 0.0, 0.0
    corriente = sensor.corriente()
    return corriente, round(corriente * config.VOLTAJE_CARGA, 1)


def controlar():
    """Boton + horario + rele. Se ejecuta SIEMPRE, haya o no conexion."""
    global modo, rele_on, forzar_pub, boton_pulsado, alarma, pendiente_alarma, sobre
    h, m, _ = hora_actual()
    if boton_pulsado:                              # la interrupcion marco una presion = anulacion manual
        boton_pulsado = False
        modo = "OFF" if rele_on else "ON"
        alarma = False                             # el boton tambien reconoce la alarma
        forzar_pub = True
        print("Boton: modo manual", modo)
    if modo == "ON":
        rele_on = True
    elif modo == "OFF":
        rele_on = False
    else:
        rele_on = dentro_horario(h * 60 + m)
    # Limite de potencia: si el rele conduce y el consumo supera el limite, se apaga y se bloquea
    if rele_on:
        _, potencia = leer_consumo()
        sobre = sobre + 1 if potencia > limite else 0
        if sobre >= config.LECTURAS_SOBRE_LIMITE:
            sobre = 0
            alarma = True
            modo = "OFF"                           # queda apagado hasta una orden o el boton
            rele_on = False
            forzar_pub = True
            pendiente_alarma = {"tipo": "LIMITE_EXCEDIDO", "potencia": potencia,
                                "limite": limite, "hora": "%02d:%02d:%02d" % hora_actual()}
            print("LIMITE EXCEDIDO:", potencia, "W >", limite, "W - rele apagado")
    else:
        sobre = 0
    rele.value(config.RELE_ACTIVO if rele_on else 1 - config.RELE_ACTIVO)


def conectar_broker():
    c = MQTTClient(CLIENT_ID, config.BROKER, keepalive=30)
    c.set_last_will(T_ESTADO, b"offline", retain=True)     # testamento
    c.set_callback(al_recibir)
    c.connect()
    c.subscribe(T_ORDENES)
    c.publish(T_ESTADO, b"online", retain=True)
    return c


cliente = None
espera = 2000
proximo_intento = ticks_ms()


def intentar_conexion():
    global cliente, espera, proximo_intento
    led_ok.value(0)
    try:
        if not conectar_wifi(segundos=2):           # espera corta: el control (limite, boton) no se detiene;
            raise OSError("sin Wi-Fi")                # la conexion sigue intentandose por detras
        cliente = conectar_broker()
        espera = 2000
        led_ok.value(1)
        print("Conectado al broker", config.BROKER, "como", CLIENT_ID)
    except OSError as e:
        print("Sin broker:", e, "- reintento en", espera // 1000, "s")
        proximo_intento = ticks_add(ticks_ms(), espera)
        espera = min(espera * 2, 60000)             # 2, 4, 8 ... hasta 60 s


print("Modo:", "SIMULADOR (Wokwi)" if config.SIMULADOR else "PLACA REAL", "| grupo:", config.GRUPO)
if conectar_wifi():
    sincronizar_con_ntp(rtc)        # ajusta el RTC con la hora de internet al arrancar

ultimo_pub = ticks_ms() - config.INTERVALO_TELEMETRIA_MS
ultimo_ping = ticks_ms()
while True:
    controlar()                                     # el horario sigue funcionando sin red
    ahora = ticks_ms()
    if cliente is None:
        if ticks_diff(ahora, proximo_intento) >= 0:
            intentar_conexion()
    else:
        try:
            cliente.check_msg()
            if pendiente_alarma is not None:        # evento de alarma pendiente (se reintenta si falla)
                cliente.publish(T_ALARMA, json.dumps(pendiente_alarma))
                pendiente_alarma = None
            if publicar_activo and (forzar_pub or
                                    ticks_diff(ahora, ultimo_pub) >= config.INTERVALO_TELEMETRIA_MS):
                ultimo_pub = ahora
                forzar_pub = False
                h, m, s = hora_actual()
                corriente, potencia = leer_consumo()
                dato = {"hora": "%02d:%02d:%02d" % (h, m, s),
                        "corriente": corriente, "potencia": potencia,
                        "rele": 1 if rele_on else 0, "modo": modo,
                        "horario": texto_horario(), "limite": limite,
                        "alarma": 1 if alarma else 0}
                cliente.publish(T_TELEMETRIA, json.dumps(dato))
                print("Telemetria:", dato)
            if ticks_diff(ahora, ultimo_ping) >= 10000:
                ultimo_ping = ahora
                cliente.ping()
        except OSError as e:
            print("Conexion perdida:", e)
            cliente = None
            led_ok.value(0)
            proximo_intento = ticks_add(ticks_ms(), espera)
    sleep_ms(100)
