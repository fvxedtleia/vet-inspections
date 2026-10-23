-- Схема БД системы учёта и планирования ветеринарных осмотров.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    full_name     TEXT    NOT NULL,
    role          TEXT    NOT NULL DEFAULT 'vet' CHECK (role IN ('admin', 'vet')),
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Карточки животных.
CREATE TABLE IF NOT EXISTS animals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tag_number  TEXT    NOT NULL UNIQUE,          -- бирка / инвентарный номер
    species     TEXT    NOT NULL,                 -- КРС, МРС, свиньи
    breed       TEXT    NOT NULL DEFAULT '',
    nickname    TEXT    NOT NULL DEFAULT '',      -- кличка
    sex         TEXT    NOT NULL DEFAULT 'female' CHECK (sex IN ('female', 'male')),
    birth_date  TEXT    NOT NULL DEFAULT '',      -- 'YYYY-MM-DD' или пусто
    location    TEXT    NOT NULL DEFAULT '',      -- коровник / секция
    status      TEXT    NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'archived')),
    notes       TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Осмотры: план и факт.
--   planned   — запланирован
--   done      — проведён (есть заключение и назначения)
--   cancelled — отменён
-- Просроченный осмотр — это status = 'planned' с датой в прошлом (не хранится, а вычисляется).
CREATE TABLE IF NOT EXISTS inspections (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    animal_id    INTEGER NOT NULL REFERENCES animals(id) ON DELETE CASCADE,
    vet_id       INTEGER REFERENCES users(id) ON DELETE SET NULL,
    kind         TEXT    NOT NULL,                -- вид осмотра
    planned_at   TEXT    NOT NULL,                -- 'YYYY-MM-DD HH:MM'
    status       TEXT    NOT NULL DEFAULT 'planned'
                 CHECK (status IN ('planned', 'done', 'cancelled')),
    comment      TEXT    NOT NULL DEFAULT '',     -- комментарий при планировании
    result       TEXT    NOT NULL DEFAULT '',     -- заключение врача
    prescription TEXT    NOT NULL DEFAULT '',     -- назначения / лечение
    created_at   TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    done_at      TEXT
);

CREATE INDEX IF NOT EXISTS idx_inspections_animal ON inspections(animal_id, planned_at);
CREATE INDEX IF NOT EXISTS idx_inspections_status ON inspections(status, planned_at);
CREATE INDEX IF NOT EXISTS idx_inspections_vet    ON inspections(vet_id);

CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action     TEXT    NOT NULL,
    entity     TEXT    NOT NULL,
    entity_id  INTEGER,
    details    TEXT    NOT NULL DEFAULT '',
    created_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
