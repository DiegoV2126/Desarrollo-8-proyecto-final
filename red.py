import network
from time import sleep
import config


def conectar_wifi(ssid=None, clave=None, segundos=30):
    ssid = config.WIFI_SSID if ssid is None else ssid
    clave = config.WIFI_CLAVE if clave is None else clave
    if not ssid:
        print("Falta WIFI_SSID en config.py")
        return False
    wlan = network.WLAN(network.STA_IF)
    if wlan.isconnected():
        return True            # ya hay Wi-Fi: no hace nada
    wlan.active(True)
    # Si ya hay un intento en curso no se vuelve a llamar connect(): eso lo reiniciaria.
    if wlan.status() != network.STAT_CONNECTING:
        print("Conectando a Wi-Fi", ssid, "...")
        wlan.connect(ssid, clave)
    for _ in range(segundos * 2):
        if wlan.isconnected():
            print("Wi-Fi OK. IP:", wlan.ifconfig()[0])
            return True
        sleep(0.5)
    print("Sin Wi-Fi (revisa nombre, clave y que la red sea de 2.4 GHz)")
    return False
