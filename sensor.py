# Lectura de corriente. En Wokwi usa el potenciometro; en la placa real calcula la corriente
# RMS del ACS712 (la corriente alterna oscila alrededor de un voltaje central, por eso se
# muestrea durante 2 ciclos y se calcula el valor RMS).
from machine import Pin, ADC
from time import ticks_us, ticks_diff
import config

_adc = ADC(Pin(config.PIN_SENSOR))
_adc.atten(ADC.ATTN_11DB)
_USA_UV = hasattr(_adc, "read_uv")      # lectura calibrada en microvoltios, si el firmware la tiene


def razon_divisor():
    """Fraccion del voltaje del sensor que llega al pin (1.0 si no hay divisor)."""
    if config.DIVISOR_R1 > 0 and config.DIVISOR_R2 > 0:
        return config.DIVISOR_R2 / (config.DIVISOR_R1 + config.DIVISOR_R2)
    return 1.0


def voltios_por_amperio():
    """Voltios que aparecen EN EL PIN por cada amperio que pasa por el sensor.
    La sensibilidad del fabricante es a 5 V; si el sensor va a 3.3 V se reduce en la misma proporcion."""
    return config.ACS_SENSIBILIDAD * (config.ACS_VCC / 5) * razon_divisor()


def offset_pin():
    """Voltios en el pin cuando no pasa corriente."""
    if config.ACS_OFFSET_PIN_V is not None:
        return config.ACS_OFFSET_PIN_V
    return config.ACS_VCC / 2 * razon_divisor()     # estimado: el ACS712 entrega VCC/2 sin corriente


def voltios_pin():
    """Una lectura del pin en voltios."""
    if _USA_UV:
        return _adc.read_uv() / 1000000
    return _adc.read() * 3.3 / 4095     # aproximado si el firmware no tiene read_uv


def muestrear(ventana_ms):
    """Lee el pin durante ventana_ms. Devuelve (n, suma, suma_de_cuadrados) de los voltios."""
    n = 0
    suma = 0.0
    suma2 = 0.0
    t0 = ticks_us()
    while ticks_diff(ticks_us(), t0) < ventana_ms * 1000:
        v = voltios_pin()
        n += 1
        suma += v
        suma2 += v * v
    return n, suma, suma2


def convertir(suma_desv2, n):
    """Pasa la suma de (v - offset)^2 de n muestras a amperios RMS, aplicando la zona muerta."""
    if n == 0:
        return 0.0
    amperios = (suma_desv2 / n) ** 0.5 / voltios_por_amperio()
    if amperios < config.ZONA_MUERTA_A:
        return 0.0
    return round(amperios, 2)


def corriente():
    """Corriente en amperios (RMS)."""
    if config.SIMULADOR:
        return round(_adc.read() * 5 / 4095, 2)     # potenciometro: 0 a 5 A
    off = offset_pin()
    n = 0
    suma2 = 0.0
    t0 = ticks_us()
    while ticks_diff(ticks_us(), t0) < config.VENTANA_MS * 1000:
        d = voltios_pin() - off
        n += 1
        suma2 += d * d
    return convertir(suma2, n)
