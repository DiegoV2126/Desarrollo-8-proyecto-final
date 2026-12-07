# Configuracion del dispositivo (ESP32 + MicroPython).
# Es el UNICO archivo que se edita para pasar de Wokwi a la placa real.

SIMULADOR = True        # True = Wokwi (potenciometro)  |  False = ESP32 real con ACS712

# ---- Wi-Fi ----
if SIMULADOR:
    WIFI_SSID = "Wokwi-GUEST"
    WIFI_CLAVE = ""
else:
    WIFI_SSID = ""      # <-- nombre de la red o hotspot del celular (debe ser de 2.4 GHz)
    WIFI_CLAVE = ""     # <-- contrasena

# ---- MQTT ----
BROKER = "broker.hivemq.com"
GRUPO = "1gs133-ahorro"             # debe ser el mismo que en: python ingestor.py --grupo 1gs133-ahorro
INTERVALO_TELEMETRIA_MS = 10000     # cada cuanto se publica la telemetria

# ---- Pines (segun la tabla de conexiones) ----
PIN_SDA = 21        # RTC DS3231 (bus I2C)
PIN_SCL = 22
PIN_RELE = 26
PIN_SENSOR = 34     # entrada analogica del ACS712 (o del potenciometro en Wokwi)
PIN_BOTON = 27      # pulsador a GND, con pull-up interno
PIN_LED = 5         # LED verde: encendido = conectado al broker

# ---- Rele ----
RELE_ACTIVO = 1     # 1 = el rele se activa con nivel alto. Ponlo en 0 si el modulo trabaja al reves
                    # (prueba_hardware.py te dice cual es).

# ---- Potencia y limite ----
VOLTAJE_CARGA = 120     # V de la carga. Si pruebas con LEDs de 12 V, pon 12.
LIMITE_INICIAL_W = 500
LIMITE_MIN_W, LIMITE_MAX_W = 1, 700
LECTURAS_SOBRE_LIMITE = 3   # lecturas seguidas por encima del limite antes de cortar el rele

# ---- Horario por defecto (minutos desde medianoche) ----
HORA_ON_MIN = 7 * 60        # 07:00
HORA_OFF_MIN = 19 * 60      # 19:00

# ---- Sensor de corriente ACS712 (solo se usa con SIMULADOR = False) ----
ACS_SENSIBILIDAD = 0.185    # V por amperio (a 5 V): 0.185 (modelo 5A) | 0.100 (20A) | 0.066 (30A)
ACS_VCC = 5.0               # voltios con que se alimenta el sensor: 5.0 (pin VIN) o 3.3 (pin 3V3).
                            # La sensibilidad y el voltaje sin corriente escalan con VCC/5.
DIVISOR_R1 = 0              # ohms: resistencia entre la salida del sensor y el pin. 0 = sin divisor (asi esta armado)
DIVISOR_R2 = 0              # ohms: resistencia entre el pin y GND. 0 = sin divisor
ACS_OFFSET_PIN_V = None     # voltios en el pin con 0 A. Lo mide prueba_hardware.py; None = estimado ACS_VCC / 2
ZONA_MUERTA_A = 0.05        # lecturas por debajo de esto se muestran como 0 A (ruido)
VENTANA_MS = 33             # tiempo de muestreo por lectura: 2 ciclos completos de 60 Hz (33.3 ms)
