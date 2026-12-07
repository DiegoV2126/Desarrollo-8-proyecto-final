# Prueba de hardware paso a paso. Se corre ANTES de subir main.py.
# Thonny: abre este archivo y presiona Run.  mpremote: mpremote run prueba_hardware.py
# Al final copia TODO lo que dice "RESULTADO" y mandaselo a Humberto.
from machine import Pin, I2C
from time import sleep, sleep_ms, ticks_ms, ticks_diff
import config
import sensor

print("=" * 44)
print("PRUEBA DE HARDWARE - grupo", config.GRUPO)
print("SIMULADOR =", config.SIMULADOR, "(debe ser False en la placa real)")
print("=" * 44)

# ---- 1. I2C y RTC ----
print("\n[1/6] I2C y reloj (RTC DS3231)")
try:
    i2c = I2C(0, scl=Pin(config.PIN_SCL), sda=Pin(config.PIN_SDA), freq=100000)
    dir_i2c = [hex(a) for a in i2c.scan()]
    print("RESULTADO I2C: dispositivos encontrados =", dir_i2c, "(el RTC debe ser 0x68)")
    from rtc import DS3231
    t = DS3231(i2c).leer()
    print("RESULTADO RTC: %04d-%02d-%02d %02d:%02d:%02d (si la hora esta mal, es normal: se corrige con Wi-Fi)" % t)
except Exception as e:
    print("RESULTADO RTC: ERROR ->", e)

# ---- 2. Rele ----
print("\n[2/6] Rele. Mira el LED ROJO del modulo y escucha el clic.")
rele = Pin(config.PIN_RELE, Pin.OUT)
for vuelta in (1, 2):
    rele.value(0)
    print("  >> NIVEL BAJO (GPIO%d = 0) durante 4 s ..." % config.PIN_RELE)
    sleep(4)
    rele.value(1)
    print("  >> NIVEL ALTO (GPIO%d = 1) durante 4 s ..." % config.PIN_RELE)
    sleep(4)
rele.value(1 - config.RELE_ACTIVO)       # termina con el rele apagado
print("RESULTADO RELE: anota cuando se ENCENDIO el LED rojo del rele:")
print("  - si fue en NIVEL ALTO  -> RELE_ACTIVO = 1 (como esta)")
print("  - si fue en NIVEL BAJO  -> hay que poner RELE_ACTIVO = 0 en config.py")

# ---- 3. LED verde ----
print("\n[3/6] LED verde (GPIO%d): debe parpadear 3 veces" % config.PIN_LED)
led = Pin(config.PIN_LED, Pin.OUT)
for _ in range(3):
    led.value(1)
    sleep_ms(300)
    led.value(0)
    sleep_ms(300)

# ---- 4. Boton ----
print("\n[4/6] Boton (GPIO%d): presionalo varias veces en los proximos 10 s" % config.PIN_BOTON)
presiones = 0
_ultimo = ticks_ms()


def contar(pin):
    global presiones, _ultimo
    ahora = ticks_ms()
    if ticks_diff(ahora, _ultimo) > 250:
        _ultimo = ahora
        presiones += 1


boton = Pin(config.PIN_BOTON, Pin.IN, Pin.PULL_UP)
boton.irq(trigger=Pin.IRQ_FALLING, handler=contar)
sleep(10)
boton.irq(handler=None)
print("RESULTADO BOTON: presiones detectadas =", presiones, "(si es 0, revisa el cable del boton)")

# ---- 5. Sensor de corriente ----
print("\n[5/6] Sensor de corriente SIN CARGA (rele apagado: no debe pasar corriente)")
print("  Midiendo 3 segundos ...")
n, suma, suma2 = sensor.muestrear(3000)
media = suma / n
varianza = max(suma2 / n - media * media, 0)
ruido_mv = (varianza ** 0.5) * 1000
print("RESULTADO SENSOR: muestras =", n)
print("RESULTADO SENSOR: voltaje en el pin sin corriente = %.3f V" % media)
print("RESULTADO SENSOR: ruido = %.1f mV" % ruido_mv)
print("  -> en config.py pon:  ACS_OFFSET_PIN_V = %.3f" % media)
# Sin corriente el ACS712 entrega la MITAD de su alimentacion: asi sabemos si va a 5 V o a 3.3 V
vcc = media / sensor.razon_divisor() * 2
print("RESULTADO SENSOR: alimentacion estimada del sensor = %.2f V" % vcc)
if 4.4 <= vcc <= 5.6:
    print("  -> esta a 5 V:  ACS_VCC = 5.0")
elif 2.9 <= vcc <= 3.7:
    print("  -> esta a 3.3 V:  ACS_VCC = 3.3")
else:
    print("  OJO: no parece ni 5 V ni 3.3 V. Revisa los cables del sensor (VCC, GND y OUT).")
if media > 2.45 and media <= 3.0:
    print("  Nota: %.3f V esta cerca del tope del ADC; con cargas pequenas (LEDs) no hay problema." % media)
if media > 3.0:
    print("  PELIGRO: mas de 3 V en el pin. Desconecta el sensor y revisa el divisor de voltaje.")

# ---- 6. Wi-Fi y MQTT ----
print("\n[6/6] Wi-Fi y broker MQTT")
try:
    from red import conectar_wifi
    if conectar_wifi():
        print("RESULTADO WIFI: conectado")
        try:
            from umqtt.simple import MQTTClient
            c = MQTTClient("prueba-" + config.GRUPO, config.BROKER, keepalive=30)
            c.connect()
            c.publish("utp/ds8/" + config.GRUPO + "/temporizador/prueba", b"hola desde el ESP32")
            c.disconnect()
            print("RESULTADO MQTT: OK, mensaje enviado a", config.BROKER)
        except ImportError:
            print("RESULTADO MQTT: falta la libreria umqtt.simple -> instalala (ver LEEME_BRIAN.md)")
        except Exception as e:
            print("RESULTADO MQTT: ERROR ->", e)
    else:
        print("RESULTADO WIFI: NO conecto. Revisa WIFI_SSID / WIFI_CLAVE en config.py (red de 2.4 GHz)")
except Exception as e:
    print("RESULTADO WIFI: ERROR ->", e)

print("\nFIN. Copia todo lo que dice RESULTADO y mandaselo a Humberto.")
