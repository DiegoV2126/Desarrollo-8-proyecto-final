# Validacion de un mensaje segun los campos de proyecto.py. TODO 7 completado.
import math

from proyecto import CAMPOS


def validar(d):
    """Devuelve un texto con el problema, o None si el mensaje es valido."""
    if not isinstance(d, dict):
        return "no es un objeto JSON"
    for c in CAMPOS:
        n = c["nombre"]
        v = d.get(n)
        if v is None:
            if c.get("obligatorio"):
                return "falta el campo " + n
            continue                                    # opcional ausente: se omite
        tipo = c["tipo"]
        if tipo == "texto":
            if not isinstance(v, str) or v.strip() == "":
                return "el campo %s debe ser un texto no vacio" % n
        else:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                return "el campo %s debe ser %s" % (n, "un entero" if tipo == "entero" else "un numero")
            if tipo == "entero" and not isinstance(v, int):
                return "el campo %s debe ser un entero" % n
            try:
                finito = math.isfinite(v)               # json.loads acepta NaN e Infinity
            except OverflowError:                       # un entero gigantesco no cabe en un float
                finito = False
            if not finito:
                return "el campo %s no es un numero finito" % n
            if "minimo" in c and v < c["minimo"]:
                return "%s=%s esta por debajo del minimo %s" % (n, v, c["minimo"])
            if "maximo" in c and v > c["maximo"]:
                return "%s=%s esta por encima del maximo %s" % (n, v, c["maximo"])
        if "permitidos" in c and v not in c["permitidos"]:
            return "%s=%r no esta entre los valores permitidos %s" % (n, v, c["permitidos"])
    return None
