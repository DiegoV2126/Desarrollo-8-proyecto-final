-- Esquema de la base temporizador.db (generado por crear_base.py desde proyecto.py)
CREATE TABLE IF NOT EXISTS registros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    hora TEXT NOT NULL,
    corriente REAL NOT NULL CHECK (corriente BETWEEN 0 AND 5.5),
    potencia REAL NOT NULL CHECK (potencia BETWEEN 0 AND 700),
    rele INTEGER NOT NULL CHECK (rele IN (0, 1)),
    modo TEXT NOT NULL CHECK (modo IN ('AUTO', 'ON', 'OFF')),
    horario TEXT,
    limite REAL CHECK (limite BETWEEN 1 AND 700),
    alarma INTEGER CHECK (alarma IN (0, 1))
);
CREATE INDEX IF NOT EXISTS idx_registros_fecha ON registros (fecha);
CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    tipo TEXT NOT NULL,
    detalle TEXT
);
CREATE INDEX IF NOT EXISTS idx_eventos_fecha ON eventos (fecha);
CREATE TABLE IF NOT EXISTS limites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    limite_w REAL NOT NULL CHECK (limite_w BETWEEN 1 AND 700),
    origen TEXT NOT NULL
);
