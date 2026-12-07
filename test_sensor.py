# Prueba de la matematica del sensor con un ADC simulado (senal de 60 Hz alrededor del offset)
import sys, types, time, math
import os
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "dispositivo"))
# Reloj SIMULADO: cada lectura del ADC avanza el tiempo 40 us, como en el ESP32.
# (Con el reloj real de la PC la prueba fallaba a veces: Windows pausa el programa
#  a mitad de la medicion y se pierden pedazos de la onda.)
estado = {"offset": 1.6667, "amp": 0.0, "dc": 0.0, "t_us": 0}
time.ticks_us = lambda: estado["t_us"]
time.ticks_diff = lambda a, b: a - b

class Pin:
    def __init__(self, *a, **k): pass
class ADC:
    ATTN_11DB = 3
    def __init__(self, pin): pass
    def atten(self, a): pass
    def read_uv(self):
        estado["t_us"] += 40
        t = estado["t_us"] / 1e6
        v =estado["offset"] + estado["dc"] + estado["amp"] * math.sin(2 * math.pi * 60 * t)
        return int(round(v * 1000)) * 1000          # resolucion de 1 mV, como el ESP32
    def read(self): return 2048
machine = types.ModuleType("machine"); machine.Pin = Pin; machine.ADC = ADC
sys.modules["machine"] = machine

import config
config.SIMULADOR = False
config.DIVISOR_R1, config.DIVISOR_R2 = 10000, 20000      # razon 2/3
config.ACS_SENSIBILIDAD = 0.185
config.ACS_OFFSET_PIN_V = None                             # usa el estimado 2.5 * 2/3
import sensor

fp = sensor.voltios_por_amperio()
print("voltios por amperio en el pin: %.4f (esperado 0.1233)" % fp)
assert abs(fp - 0.185 * 2 / 3) < 1e-9
assert abs(sensor.offset_pin() - 2.5 * 2 / 3) < 1e-9

def medir(): return sensor.corriente()

casos = []
# 1) sin corriente
estado.update(amp=0.0, dc=0.0); casos.append(("0 A", medir(), 0.0, 0.01))
# 2) corriente alterna de 1 A pico -> 0.707 A RMS
estado.update(amp=0.1233 * 1.0, dc=0.0); casos.append(("1 A pico AC", medir(), 0.707, 0.05))
# 3) corriente alterna de 4 A pico -> 2.83 A RMS
estado.update(amp=0.1233 * 4.0); casos.append(("4 A pico AC", medir(), 2.83, 0.08))
# 4) carga de corriente continua de 2 A
estado.update(amp=0.0, dc=0.1233 * 2.0); casos.append(("2 A DC", medir(), 2.0, 0.05))
# 5) ruido pequeno (3 mV pico) -> zona muerta -> 0
estado.update(amp=0.003, dc=0.0); casos.append(("ruido 3 mV", medir(), 0.0, 0.0))
ok = True
for nombre, got, esp, tol in casos:
    bien = abs(got - esp) <= tol
    ok &= bien
    print("%-14s medido=%.2f A  esperado=%.2f A  %s" % (nombre, got, esp, "OK" if bien else "FALLA"))

# con offset calibrado distinto (el offset real puede no ser 2.5 V exactos)
config.ACS_OFFSET_PIN_V = 1.62
estado.update(offset=1.62, amp=0.1233, dc=0.0)
got = medir(); bien = abs(got - 0.707) < 0.05; ok &= bien
print("offset calibrado 1.62 V: %.2f A (esperado 0.71) %s" % (got, "OK" if bien else "FALLA"))

# sensor alimentado a 3.3 V, sin divisor: offset 1.65 V y sensibilidad 0.185 * 3.3/5 = 0.1221 V/A
config.ACS_VCC = 3.3
config.DIVISOR_R1, config.DIVISOR_R2 = 0, 0
config.ACS_OFFSET_PIN_V = None
bien = abs(sensor.offset_pin() - 1.65) < 1e-9 and abs(sensor.voltios_por_amperio() - 0.1221) < 1e-9
estado.update(offset=1.65, amp=0.1221 * 2.0, dc=0.0)          # 2 A pico -> 1.41 A RMS
got = medir(); bien = bien and abs(got - 1.414) < 0.05; ok &= bien
print("sensor a 3.3 V: %.2f A (esperado 1.41) %s" % (got, "OK" if bien else "FALLA"))

# modo simulador: potenciometro, comportamiento original (0-5 A)
config.SIMULADOR = True
got = sensor.corriente(); bien = abs(got - round(2048 * 5 / 4095, 2)) < 1e-9; ok &= bien
print("modo Wokwi (pot a mitad): %.2f A %s" % (got, "OK" if bien else "FALLA"))
print("TODO OK" if ok else "HAY FALLAS")
sys.exit(0 if ok else 1)
