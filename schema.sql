-- =====================================================================
--  MedBook — медициналық жазылу жүйесінің деректер базасы (SQLite)
--  6 кесте + 1 көрініс (VIEW). Барлық байланыс FOREIGN KEY арқылы.
-- =====================================================================
PRAGMA foreign_keys = ON;

-- 1. Мамандықтар (анықтамалық). ЖИ моделінің кластарымен бірдей.
CREATE TABLE IF NOT EXISTS specialties (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    description TEXT    NOT NULL DEFAULT '',
    icon        TEXT    NOT NULL DEFAULT '🩺'
);

-- 2. Дәрігерлер. Әр дәрігердің бір мамандығы бар (specialties 1 : N doctors).
CREATE TABLE IF NOT EXISTS doctors (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name        TEXT    NOT NULL,
    specialty_id     INTEGER NOT NULL REFERENCES specialties(id) ON DELETE RESTRICT,
    experience_years INTEGER NOT NULL DEFAULT 0 CHECK (experience_years BETWEEN 0 AND 60),
    room             TEXT    NOT NULL DEFAULT '',
    bio              TEXT    NOT NULL DEFAULT '',
    is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

-- 3. Пайдаланушылар: пациенттер мен әкімшілер. Құпиясөз тек хеш түрінде сақталады.
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    phone         TEXT NOT NULL DEFAULT '',
    iin           TEXT UNIQUE CHECK (iin IS NULL OR length(iin) = 12),
    birth_date    TEXT,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'patient' CHECK (role IN ('patient', 'admin')),
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 4. Қабылдау кестесі: дәрігердің әр бос уақыты — бір жол (doctors 1 : N slots).
CREATE TABLE IF NOT EXISTS slots (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id INTEGER NOT NULL REFERENCES doctors(id) ON DELETE CASCADE,
    slot_date TEXT    NOT NULL,            -- 'YYYY-MM-DD'
    slot_time TEXT    NOT NULL,            -- 'HH:MM'
    UNIQUE (doctor_id, slot_date, slot_time)
);

-- 5. Жазылулар: пациент + уақыт (users 1 : N appointments, slots 1 : N appointments).
CREATE TABLE IF NOT EXISTS appointments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    slot_id    INTEGER NOT NULL REFERENCES slots(id) ON DELETE CASCADE,
    reason     TEXT    NOT NULL DEFAULT '',
    status     TEXT    NOT NULL DEFAULT 'booked' CHECK (status IN ('booked', 'done', 'cancelled')),
    created_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
-- Бір уақытқа тек БІР белсенді жазылу болады (екі адам бір уақытқа жазыла алмайды).
-- Болдырылмаған (cancelled) жазылулар есепке алынбайды — уақыт қайта босайды.
CREATE UNIQUE INDEX IF NOT EXISTS ux_slot_active
    ON appointments(slot_id) WHERE status <> 'cancelled';
CREATE INDEX IF NOT EXISTS ix_slots_date ON slots(slot_date, slot_time);

-- 6. ЖИ көмекшісінің журналы: сұрақ, анықталған ниет, ұсынылған маман.
CREATE TABLE IF NOT EXISTS ai_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    question   TEXT NOT NULL,
    intent     TEXT NOT NULL,
    specialty  TEXT,
    confidence REAL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Көрініс: жазылудың толық ақпараты бір жерде (5 кестені JOIN).
CREATE VIEW IF NOT EXISTS v_appointments AS
SELECT a.id, a.status, a.reason, a.created_at, a.patient_id,
       u.full_name AS patient_name, u.phone AS patient_phone, u.email AS patient_email,
       s.id AS slot_id, s.slot_date, s.slot_time,
       d.id AS doctor_id, d.full_name AS doctor_name, d.room,
       sp.name AS specialty, sp.icon AS specialty_icon
FROM appointments a
JOIN users       u  ON u.id  = a.patient_id
JOIN slots       s  ON s.id  = a.slot_id
JOIN doctors     d  ON d.id  = s.doctor_id
JOIN specialties sp ON sp.id = d.specialty_id;
