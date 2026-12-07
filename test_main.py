# Ejecuta main.py (modo Wokwi) con hardware simulado: horario, boton por interrupcion, limite y comandos MQTT.
import sys, types, time, json
import os
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "dispositivo"))

t0 = time.perf_counter()
adelanto = {"ms": 0}
time.ticks_ms = lambda: int((time.perf_counter() - t0) * 1000) + adelanto["ms"]
time.ticks_us = lambda: int((time.perf_counter() - t0) * 1e6)
time.ticks_diff = lambda a, b: a - b
time.ticks_add = lambda a, b: a + b
_mk = time.mktime
time.mktime = lambda t: _mk(tuple(t) + (0,) * (9 - len(t)))      # MicroPython acepta 8 valores

pines = {}
class Pin:
    IN, OUT, PULL_UP, IRQ_FALLING = 0, 1, 2, 3
    def __init__(self, n, modo=None, pull=None):
        self.n = n; self._v = 1; self.handler = None; pines[n] = self
    def value(self, v=None):
        if v is None: return self._v
        self._v = v
    def irq(self, trigger=None, handler=None): self.handler = handler
pot = {"raw": 1000}
class ADC:
    ATTN_11DB = 3
    def __init__(self, p): pass
    def atten(self, a): pass
    def read(self): return pot["raw"]
class I2C:
    hora = bytes([0x00, 0x00, 0x10, 0x07, 0x06, 0x12, 0x26])    # 10:00:00 del 06/12/2026
    def __init__(self, *a, **k): pass
    def readfrom_mem(self, a, r, n): return self.hora
    def writeto_mem(self, *a): pass
machine = types.ModuleType("machine"); machine.Pin = Pin; machine.ADC = ADC; machine.I2C = I2C
sys.modules["machine"] = machine

publicados = []; cliente_ref = {}
class MQTTClient:
    def __init__(self, *a, **k): cliente_ref["c"] = self; self.cb = None
    def set_last_will(self, *a, **k): pass
    def set_callback(self, cb): self.cb = cb
    def connect(self): pass
    def subscribe(self, t): print("  subscrito a", t)
    def publish(self, t, m, retain=False): publicados.append((t, m if isinstance(m, str) else m.decode()))
    def check_msg(self): pass
    def ping(self): pass
umqtt = types.ModuleType("umqtt"); simple = types.ModuleType("umqtt.simple"); simple.MQTTClient = MQTTClient
sys.modules["umqtt"] = umqtt; sys.modules["umqtt.simple"] = simple
class WLAN:
    def __init__(self, *a): pass
    def isconnected(self): return True
    def active(self, *a): pass
    def connect(self, *a): pass
    def ifconfig(self): return ("10.0.0.2",)
net = types.ModuleType("network"); net.WLAN = WLAN; net.STA_IF = 0; sys.modules["network"] = net
nt = types.ModuleType("ntptime"); nt.settime = lambda: None; sys.modules["ntptime"] = nt

paso = {"n": 0}
def sleep_ms(ms):
    paso["n"] += 1
    adelanto["ms"] += 100        # cada vuelta simulada equivale a 100 ms reales
    n = paso["n"]; p = pines
    c = cliente_ref.get("c")
    if n == 3:
        print("[paso 3] estado del rele (10:00, AUTO) =", p[26].value(), "(esperado 1)")
    if n == 4:
        print("[paso 4] presiono el boton")
        p[27].handler(p[27])
        p[27].handler(p[27])     # segundo pulso inmediato (rebote): debe ignorarse
    if n == 6:
        print("[paso 6] rele tras el boton =", p[26].value(), "(esperado 0: modo OFF manual)")
        c.cb(b"utp/ds8/1gs133-ahorro/temporizador/cmd/rele", b"AUTO")
    if n == 8:
        print("[paso 8] rele tras orden AUTO =", p[26].value(), "(esperado 1)")
        c.cb(b"utp/ds8/1gs133-ahorro/temporizador/cmd/limite", b"100")   # limite 100 W
        pot["raw"] = 3000      # ~3.66 A -> ~439 W > 100 W
    if n == 14:
        print("[paso 14] rele tras superar el limite =", p[26].value(), "(esperado 0, alarma activa)")
        c.cb(b"utp/ds8/1gs133-ahorro/temporizador/cmd/limite", b"9999")  # fuera de rango: debe ignorarse
        c.cb(b"utp/ds8/1gs133-ahorro/temporizador/cmd/horario", b"25:00-10:00")  # invalido
        c.cb(b"utp/ds8/1gs133-ahorro/temporizador/cmd/horario", b"22:00-06:00")  # valido, cruza medianoche
    if n == 18:
        print("[paso 18] fin de la simulacion"); raise SystemExit
time.sleep_ms = sleep_ms

import builtins
codigo = open(os.path.join(RAIZ, "dispositivo", "main.py"), encoding="utf-8").read()
try:
    exec(compile(codigo, "main.py", "exec"), {"__name__": "__main__"})
except SystemExit:
    pass

print("\nMensajes publicados:")
tele = [json.loads(m) for t, m in publicados if t.endswith("/telemetria")]
alar = [json.loads(m) for t, m in publicados if t.endswith("/alarma")]
est = [m for t, m in publicados if t.endswith("/estado")]
print(" estado:", est)
print(" telemetrias:", len(tele), "| ultima:", tele[-1])
print(" alarmas:", alar)
ok = True
ok &= est == ["online"]
ok &= len(alar) == 1 and alar[0]["tipo"] == "LIMITE_EXCEDIDO" and alar[0]["limite"] == 100.0
ok &= tele[-1]["horario"] == "22:00-06:00" and tele[-1]["limite"] == 100.0 and tele[-1]["alarma"] == 1
print("RESULTADO:", "OK" if ok else "FALLA")
sys.exit(0 if ok else 1)
