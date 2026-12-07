# Configuracion del proyecto de tu grupo: es el UNICO archivo que cambia entre proyectos.
# Proyecto: Temporizador Inteligente IoT para el Ahorro de Energia (ESP32 + relé + RTC + ACS712)
NOMBRE = "Temporizador Inteligente IoT para el Ahorro de Energia"
TABLA = "registros"             # nombre de la tabla en la base de datos
TEMA = "temporizador"           # tema MQTT: utp/ds8/<usuario>/<TEMA>/<TEMA_DATOS>
TEMA_DATOS = "telemetria"
DB = "temporizador.db"        # base nueva: no mezclar con el proyecto.db del laboratorio

# Un diccionario por cada dato que mide o reporta tu dispositivo.
# tipo: "entero", "real" o "texto"   obligatorio: True/False
# minimo / maximo: limites opcionales (numeros)   permitidos: lista opcional de valores validos
CAMPOS = [
    {"nombre": "hora", "tipo": "texto", "obligatorio": True},                      # hora del RTC (HH:MM:SS)
    {"nombre": "corriente", "tipo": "real", "obligatorio": True, "minimo": 0, "maximo": 5.5},    # A (ACS712 de 5 A)
    {"nombre": "potencia", "tipo": "real", "obligatorio": True, "minimo": 0, "maximo": 700},     # W (5.5 A x 120 V)
    {"nombre": "rele", "tipo": "entero", "obligatorio": True, "permitidos": [0, 1]},             # 1 = conduciendo
    {"nombre": "modo", "tipo": "texto", "obligatorio": True, "permitidos": ["AUTO", "ON", "OFF"]},
    {"nombre": "horario", "tipo": "texto", "obligatorio": False},                  # "HH:MM-HH:MM"
    {"nombre": "limite", "tipo": "real", "obligatorio": False, "minimo": 1, "maximo": 700},     # W: limite activo
    {"nombre": "alarma", "tipo": "entero", "obligatorio": False, "permitidos": [0, 1]},         # 1 = bloqueado por exceso
]
CAMPO_PRINCIPAL = "potencia"    # campo numerico que se resume y se promedia por hora
EJEMPLO = {"hora": "14:30:05", "corriente": 1.2, "potencia": 144.0, "rele": 1,
           "modo": "AUTO", "horario": "07:00-19:00", "limite": 500, "alarma": 0}   # un mensaje valido

# ---- Comprobacion automatica (no modificar) ----
def _comprobar():
    import re
    if not CAMPOS:
        raise SystemExit("proyecto.py: CAMPOS esta vacio. Completa la ficha del proyecto (Parte A de la guia)")
    nombres = []
    for c in CAMPOS:
        n = c.get("nombre", "")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", n):
            raise SystemExit("proyecto.py: el nombre de campo %r no es valido (minusculas, digitos y _; empieza con letra)" % n)
        if n in ("id", "fecha") or n in nombres:
            raise SystemExit("proyecto.py: el nombre %r esta repetido o reservado" % n)
        if c.get("tipo") not in ("entero", "real", "texto"):
            raise SystemExit("proyecto.py: el campo %s tiene un tipo desconocido (use entero, real o texto)" % n)
        nombres.append(n)
    if not re.fullmatch(r"[a-z][a-z0-9_]*", TABLA):
        raise SystemExit("proyecto.py: TABLA no es un nombre valido")
    principal = [c for c in CAMPOS if c["nombre"] == CAMPO_PRINCIPAL]
    if not principal or principal[0]["tipo"] == "texto":
        raise SystemExit("proyecto.py: CAMPO_PRINCIPAL debe ser un campo numerico de CAMPOS")
    faltan = [n for n in nombres if n not in EJEMPLO and next(c for c in CAMPOS if c["nombre"] == n).get("obligatorio")]
    if faltan:
        raise SystemExit("proyecto.py: EJEMPLO no tiene los campos obligatorios " + ", ".join(faltan))
_comprobar()
