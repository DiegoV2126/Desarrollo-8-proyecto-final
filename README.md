# Temporizador Inteligente IoT - Base de datos local y límite de potencia

## Carpetas
- `backend/`  base de datos SQLite (`temporizador.db`), ingestor MQTT, API REST y panel (código del laboratorio 13-14 ampliado).
- `dispositivo/`  ESP32 (MicroPython), en Wokwi o en la placa real: MQTT + límite de potencia. Ajustes en `config.py`.

## Base de datos (SQLite, archivo `temporizador.db`)
| Tabla | Qué guarda |
|---|---|
| `registros` | Telemetría: hora, corriente, potencia, relé, modo, horario, límite activo y alarma |
| `eventos` | ESTADO (online/offline), SIN_DATOS / DATOS_RECUPERADOS, DATO_RECHAZADO y LIMITE_EXCEDIDO |
| `limites` | Historial de límites de potencia fijados (fecha, límite en W, origen) |

Archivos de la base en `backend/`:
- `temporizador.db`: base **real**, vacía y con las tablas creadas. La llena el ingestor.
- `temporizador_demo.db`: base de **prueba** con 24 h de datos simulados para ver el dashboard sin el ESP32.
- `esquema.sql`: el `CREATE TABLE` de las tres tablas (para el informe o para abrirla en DB Browser for SQLite).
- `crear_base.py`: crea o regenera las bases:
  - `python crear_base.py --esquema`: crea `temporizador.db` vacía (si ya existe, no la toca) y escribe `esquema.sql`
  - `python crear_base.py --demo --db temporizador_demo.db --borrar`: regenera la base de prueba con datos que terminan *ahora*
    (los datos simulados envejecen: si la ventana de 24 h sale vacía, vuelve a correr este comando)

Las fechas de la columna `fecha` se guardan en UTC; el dashboard las muestra en la hora local del navegador.

## Ejecutar
1. `pip install -r backend/requirements.txt`
2. En `backend/`: `python ingestor.py` (por defecto usa el grupo `1gs133-ahorro` y `broker.hivemq.com`)
   - Si el ESP32 está online pero pasa 30 s sin mandar telemetría, guarda el evento SIN_DATOS
     (se provoca publicando `OFF` en `.../cmd/telemetria`) y DATOS_RECUPERADOS cuando vuelve (`ON`).
3. En `backend/` (otra terminal): `python api.py`  y abrir http://127.0.0.1:5000/
   - El panel muestra el estado del dispositivo (ONLINE / OFFLINE / SIN DATOS), la alarma, el límite,
     los últimos registros y eventos, y tiene un formulario para enviar un nuevo límite al ESP32.
   - `POST /limite` guarda el límite y lo publica por MQTT (por defecto en `broker.hivemq.com`, grupo `1gs133-ahorro`).
   - **Dashboard:** http://127.0.0.1:5000/dashboard. Energía consumida (kWh), potencia promedio y pico,
     % del tiempo con el relé encendido, alarmas, gráfica de potencia con el límite y las alarmas, energía por hora,
     franja del estado del relé, eventos por tipo e historial de límites. Ventanas de 1 h, 6 h, 24 h y 7 días; se actualiza cada 10 s.
     Los datos salen de `GET /dashboard/datos?horas=24`.
   - Para ver el dashboard con datos de prueba (sin ESP32), en PowerShell:
     `$env:PROYECTO_DB="temporizador_demo.db"; $env:MQTT_BROKER=""; python api.py`
4. Fijar el límite desde PowerShell (o desde el formulario del panel):
   `Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/limite -Headers @{"X-API-Key"="clave-curso"} -ContentType "application/json" -Body '{"limite_w": 500}'`
5. Consultas: `python consultas.py alarmas`, `python consultas.py limites`, `python consultas.py eventos`, `python consultas.py ultimos -n 5`.
6. Wokwi: crear el proyecto desde https://wokwi.com/projects/new/micropython-esp32, pegar `main.py`, `config.py`, `red.py`, `rtc.py` y `sensor.py` y usar `diagram.json` (con `SIMULADOR = True`).
   Wokwi no tiene DS3231: el diagrama usa un DS1307 (`wokwi-ds1307`), que tiene la misma dirección I2C (0x68) y los mismos registros de hora, así que `rtc.py` funciona igual.
7. Placa real: seguir `dispositivo/LEEME_BRIAN.md` (`SIMULADOR = False`).

## Cómo funciona el límite
- El ESP32 mide la potencia cada 0.1 s. Si supera el límite 3 lecturas seguidas, apaga el relé, se bloquea
  y publica un evento en `.../alarma`; el ingestor lo guarda como LIMITE_EXCEDIDO.
- Sigue apagado hasta recibir una orden (`cmd/rele`) o pulsar el botón.
- El límite llega por `cmd/limite` (retenido), así que el dispositivo lo recupera al reconectarse.
- Rango permitido: 1 a 700 W. Límite inicial del dispositivo: 500 W.
