PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    senha TEXT NOT NULL,
    data_criacao TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS consultas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL,
    especialidade TEXT NOT NULL,
    medico TEXT NOT NULL,
    unidade TEXT NOT NULL,
    data TEXT NOT NULL,
    horario TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'agendada',
    data_criacao TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_consultas_usuario
ON consultas (usuario_id, data, horario);

CREATE INDEX IF NOT EXISTS idx_consultas_status
ON consultas (status);

CREATE UNIQUE INDEX IF NOT EXISTS idx_consulta_slot_unico
ON consultas (medico, data, horario)
WHERE status IN ('agendada', 'reagendada');
