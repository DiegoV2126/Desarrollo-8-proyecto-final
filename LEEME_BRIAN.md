# Guía rápida para Brian (ESP32 real)

Archivos de esta carpeta: `config.py`, `main.py`, `red.py`, `rtc.py`, `sensor.py`, `prueba_hardware.py`.

## 1. Editar `config.py` (en tu PC, antes de subir nada)
- `SIMULADOR = False`
- `WIFI_SSID` y `WIFI_CLAVE`: tu red o el hotspot del celular (tiene que ser de **2.4 GHz**).
- Sensor ACS712: mira el texto impreso en el chip (05B, 20A o 30A) y pon `ACS_SENSIBILIDAD` (0.185 si es 05B/5 A, 0.100 si es 20A, 0.066 si es 30A).
- Divisor de voltaje: no hay (OUT va directo a D34), así que `DIVISOR_R1` y `DIVISOR_R2` se quedan en 0.
- `ACS_VCC` (5.0 o 3.3) no hace falta saberlo: `prueba_hardware.py` lo detecta y te dice cuál poner.
- `VOLTAJE_CARGA`: 120 si usas bombillos de 120 V; 12 si son LEDs de 12 V.

## 2. Subir los archivos a la placa (SIN `main.py` todavía)
Con Thonny (Intérprete: MicroPython ESP32): abre cada archivo → Archivo → Guardar como → "Dispositivo MicroPython".
Suban: `config.py`, `red.py`, `rtc.py`, `sensor.py`, `prueba_hardware.py`.

O con mpremote desde la carpeta (el `+` separa los comandos):
```
mpremote fs cp config.py :config.py + fs cp red.py :red.py + fs cp rtc.py :rtc.py + fs cp sensor.py :sensor.py + fs cp prueba_hardware.py :prueba_hardware.py
```

## 3. Correr la prueba
- Thonny: abre `prueba_hardware.py` y presiona ▶ (Run). Dura ~1 minuto.
- Con el relé: mira el LED rojo y escucha el clic. Con el botón: presiónalo varias veces durante los 10 s.
- **Con el sensor: no debe haber nada conectado a la carga** (el relé queda apagado en esa etapa).
- Si dice que falta `umqtt.simple`: `mpremote mip install umqtt.simple` (la placa debe tener internet) o instálalo desde Thonny (Herramientas → Administrar paquetes).

Copia **todo lo que diga RESULTADO** y mándaselo a Humberto. Él te devuelve el `config.py` con el número de calibración.

## 4. Subir `main.py` y arrancar
Cuando Humberto confirme: sube `main.py` y el `config.py` actualizado, y reinicia la placa (botón EN). Debe:
1. Conectar al Wi-Fi y encender el LED verde cuando llegue al broker.
2. Publicar telemetría cada 10 s (se ve en la consola).
3. Apagar y encender el relé por horario (07:00 a 19:00) o con el botón.

Para probar el relé sin esperar a las 07:00, el botón alterna encendido/apagado manual.
