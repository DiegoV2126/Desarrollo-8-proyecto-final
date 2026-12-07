# Controlador minimo del RTC DS3231 (bus I2C, direccion 0x68)
import time

ADDR = 0x68
UTC_PANAMA = -5 * 3600     # Panama: UTC-5, sin horario de verano

def _bcd2dec(b):
    return (b >> 4) * 10 + (b & 0x0F)

def _dec2bcd(d):
    return ((d // 10) << 4) | (d % 10)

class DS3231:
    def __init__(self, i2c):
        self.i2c = i2c

    def leer(self):
        """Devuelve (anio, mes, dia, hora, minuto, segundo)."""
        d = self.i2c.readfrom_mem(ADDR, 0x00, 7)
        return (2000 + _bcd2dec(d[6]), _bcd2dec(d[5] & 0x1F), _bcd2dec(d[4]),
                _bcd2dec(d[2] & 0x3F), _bcd2dec(d[1]), _bcd2dec(d[0] & 0x7F))

    def escribir(self, anio, mes, dia, hora, minuto, segundo):
        dia_sem = time.localtime(
            time.mktime((anio, mes, dia, hora, minuto, segundo, 0, 0)))[6] + 1
        datos = bytes([_dec2bcd(segundo), _dec2bcd(minuto), _dec2bcd(hora),
                       dia_sem, _dec2bcd(dia), _dec2bcd(mes),
                       _dec2bcd(anio - 2000)])
        self.i2c.writeto_mem(ADDR, 0x00, datos)

def sincronizar_con_ntp(rtc):
    """Ajusta el RTC con la hora de internet (NTP). Devuelve True si pudo."""
    try:
        import ntptime
        ntptime.settime()                       # deja el reloj interno en UTC
        t = time.localtime(time.time() + UTC_PANAMA)
        rtc.escribir(t[0], t[1], t[2], t[3], t[4], t[5])
        print("RTC sincronizado por NTP")
        return True
    except Exception as e:                      # sin internet: se conserva la hora del RTC
        print("No se pudo sincronizar por NTP:", e)
        return False
