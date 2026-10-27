"""Работа с базой данных (SQLite): пользователи, животные, осмотры, отчёты."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta

import config
from .rules import fmt_dt, parse_dt


def now_dt() -> datetime:
    return datetime.now().replace(second=0, microsecond=0)


def now_str() -> str:
    return now_dt().strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def connect():
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    schema = config.SCHEMA_PATH.read_text(encoding="utf-8")
    with connect() as conn:
        conn.executescript(schema)


# --------------------------------------------------------------------- #
# Пользователи
# --------------------------------------------------------------------- #
def get_user_by_username(username: str):
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE username = ?", (username.strip(),)
        ).fetchone()


def get_user(user_id: int):
    with connect() as conn:
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def create_user(username: str, password_hash: str, full_name: str, role: str = "vet") -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, full_name, role) VALUES (?, ?, ?, ?)",
            (username.strip(), password_hash, full_name.strip(), role),
        )
        return int(cur.lastrowid)


def count_users() -> int:
    with connect() as conn:
        return int(conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"])


def list_users():
    with connect() as conn:
        return conn.execute("SELECT * FROM users ORDER BY full_name").fetchall()


# --------------------------------------------------------------------- #
# Животные
# --------------------------------------------------------------------- #
def create_animal(tag_number: str, species: str, breed: str = "", nickname: str = "",
                  sex: str = "female", birth_date: str = "", location: str = "",
                  notes: str = "") -> int:
    with connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO animals (tag_number, species, breed, nickname, sex, birth_date, location, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tag_number.strip(), species.strip(), breed.strip(), nickname.strip(),
                sex, birth_date.strip(), location.strip(), notes.strip(),
            ),
        )
        return int(cur.lastrowid)


def get_animal(animal_id: int):
    with connect() as conn:
        return conn.execute("SELECT * FROM animals WHERE id = ?", (animal_id,)).fetchone()


def set_animal_status(animal_id: int, status: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE animals SET status = ? WHERE id = ?", (status, animal_id))


def list_animals(status: str | None = None, q: str | None = None) -> list[dict]:
    """Животные с вычисленными полями: последний проведённый и ближайший плановый осмотр."""
    now_text = fmt_dt(now_dt())
    where = ["1 = 1"]
    params: list = [now_text, now_text]

    if status:
        where.append("a.status = ?")
        params.append(status)
    if q:
        where.append("(a.tag_number LIKE ? OR a.nickname LIKE ? OR a.breed LIKE ? OR a.location LIKE ?)")
        like = f"%{q.strip()}%"
        params.extend([like, like, like, like])

    clause = " AND ".join(where)
    with connect() as conn:
        rows = conn.execute(
            f"""
            SELECT a.*,
                (SELECT MAX(i.planned_at) FROM inspections i
                  WHERE i.animal_id = a.id AND i.status = 'done') AS last_done,
                (SELECT MIN(i.planned_at) FROM inspections i
                  WHERE i.animal_id = a.id AND i.status = 'planned' AND i.planned_at >= ?) AS next_planned,
                EXISTS (SELECT 1 FROM inspections i
                  WHERE i.animal_id = a.id AND i.status = 'planned' AND i.planned_at < ?) AS has_overdue
            FROM animals a
            WHERE {clause}
            ORDER BY a.tag_number
            """,
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def count_animals(active_only: bool = True) -> int:
    query = "SELECT COUNT(*) AS n FROM animals"
    if active_only:
        query += " WHERE status = 'active'"
    with connect() as conn:
        return int(conn.execute(query).fetchone()["n"])


# --------------------------------------------------------------------- #
# Осмотры
# --------------------------------------------------------------------- #
def planned_datetimes_for_animal(animal_id: int) -> list[datetime]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT planned_at FROM inspections WHERE animal_id = ? AND status = 'planned'",
            (animal_id,),
        ).fetchall()
    return [parse_dt(row["planned_at"]) for row in rows]


def create_inspection(animal_id: int, vet_id: int, kind: str, planned_at: str,
                      comment: str = "") -> int:
    """Создаёт запланированный осмотр.

    Проверка «одно животное — один запланированный осмотр в день» повторяется
    внутри транзакции, чтобы не было гонок при одновременных запросах.
    """
    planned_day = planned_at[:10]
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conflict = conn.execute(
            """
            SELECT 1 FROM inspections
            WHERE animal_id = ? AND status = 'planned' AND date(planned_at) = date(?)
            LIMIT 1
            """,
            (animal_id, planned_day),
        ).fetchone()
        if conflict:
            raise ValueError("У этого животного уже есть запланированный осмотр на этот день")

        cur = conn.execute(
            """
            INSERT INTO inspections (animal_id, vet_id, kind, planned_at, comment, status)
            VALUES (?, ?, ?, ?, ?, 'planned')
            """,
            (animal_id, vet_id, kind.strip(), planned_at, comment.strip()),
        )
        return int(cur.lastrowid)


def get_inspection(inspection_id: int):
    with connect() as conn:
        return conn.execute(
            """
            SELECT i.*, a.tag_number, a.nickname, a.species, a.breed, a.location AS animal_location,
                   a.status AS animal_status, u.full_name AS vet_name
            FROM inspections i
            JOIN animals a ON a.id = i.animal_id
            LEFT JOIN users u ON u.id = i.vet_id
            WHERE i.id = ?
            """,
            (inspection_id,),
        ).fetchone()


def list_inspections(status: str | None = None, kind: str | None = None,
                     animal_id: int | None = None, date_from: str | None = None,
                     date_to: str | None = None, limit: int = 300) -> list[sqlite3.Row]:
    where = ["1 = 1"]
    params: list = []

    if status:
        where.append("i.status = ?")
        params.append(status)
    if kind:
        where.append("i.kind = ?")
        params.append(kind)
    if animal_id:
        where.append("i.animal_id = ?")
        params.append(animal_id)
    if date_from:
        where.append("date(i.planned_at) >= date(?)")
        params.append(date_from)
    if date_to:
        where.append("date(i.planned_at) <= date(?)")
        params.append(date_to)

    clause = " AND ".join(where)
    with connect() as conn:
        return conn.execute(
            f"""
            SELECT i.*, a.tag_number, a.nickname, a.species, u.full_name AS vet_name
            FROM inspections i
            JOIN animals a ON a.id = i.animal_id
            LEFT JOIN users u ON u.id = i.vet_id
            WHERE {clause}
            ORDER BY i.planned_at DESC
            LIMIT ?
            """,
            [*params, limit],
        ).fetchall()


def complete_inspection(inspection_id: int, result: str, prescription: str) -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE inspections
            SET status = 'done', result = ?, prescription = ?, done_at = ?
            WHERE id = ? AND status = 'planned'
            """,
            (result.strip(), prescription.strip(), now_str(), inspection_id),
        )


def cancel_inspection(inspection_id: int) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE inspections SET status = 'cancelled' WHERE id = ? AND status = 'planned'",
            (inspection_id,),
        )


def animal_inspections(animal_id: int) -> list[sqlite3.Row]:
    with connect() as conn:
        return conn.execute(
            """
            SELECT i.*, u.full_name AS vet_name
            FROM inspections i
            LEFT JOIN users u ON u.id = i.vet_id
            WHERE i.animal_id = ?
            ORDER BY i.planned_at DESC
            """,
            (animal_id,),
        ).fetchall()


# --------------------------------------------------------------------- #
# Сводки для главной страницы
# --------------------------------------------------------------------- #
def dashboard(now: datetime | None = None) -> dict:
    now = now or now_dt()
    today = now.strftime("%Y-%m-%d")
    month_start = now.replace(day=1).strftime("%Y-%m-%d")
    week_end = (now + timedelta(days=7)).strftime("%Y-%m-%d")
    now_text = fmt_dt(now)

    with connect() as conn:
        today_count = conn.execute(
            """
            SELECT COUNT(*) AS n FROM inspections
            WHERE status = 'planned' AND date(planned_at) = date(?)
            """,
            (today,),
        ).fetchone()["n"]

        overdue_count = conn.execute(
            "SELECT COUNT(*) AS n FROM inspections WHERE status = 'planned' AND planned_at < ?",
            (now_text,),
        ).fetchone()["n"]

        week_count = conn.execute(
            """
            SELECT COUNT(*) AS n FROM inspections
            WHERE status = 'planned' AND date(planned_at) BETWEEN date(?) AND date(?)
            """,
            (today, week_end),
        ).fetchone()["n"]

        done_month = conn.execute(
            """
            SELECT COUNT(*) AS n FROM inspections
            WHERE status = 'done' AND date(done_at) BETWEEN date(?) AND date(?)
            """,
            (month_start, today),
        ).fetchone()["n"]

        overdue = conn.execute(
            """
            SELECT i.*, a.tag_number, a.nickname, u.full_name AS vet_name
            FROM inspections i
            JOIN animals a ON a.id = i.animal_id
            LEFT JOIN users u ON u.id = i.vet_id
            WHERE i.status = 'planned' AND i.planned_at < ?
            ORDER BY i.planned_at
            LIMIT 20
            """,
            (now_text,),
        ).fetchall()

        upcoming = conn.execute(
            """
            SELECT i.*, a.tag_number, a.nickname, u.full_name AS vet_name
            FROM inspections i
            JOIN animals a ON a.id = i.animal_id
            LEFT JOIN users u ON u.id = i.vet_id
            WHERE i.status = 'planned' AND i.planned_at >= ?
            ORDER BY i.planned_at
            LIMIT 12
            """,
            (now_text,),
        ).fetchall()

    return {
        "today": int(today_count or 0),
        "overdue_count": int(overdue_count or 0),
        "week": int(week_count or 0),
        "done_month": int(done_month or 0),
        "overdue": overdue,
        "upcoming": upcoming,
    }


# --------------------------------------------------------------------- #
# Отчёт за период
# --------------------------------------------------------------------- #
def report(date_from: str, date_to: str, now: datetime | None = None) -> dict:
    """Сводка по осмотрам, запланированным на период."""
    now = now or now_dt()
    now_text = fmt_dt(now)

    with connect() as conn:
        rows = conn.execute(
            """
            SELECT i.*, u.full_name AS vet_name
            FROM inspections i
            LEFT JOIN users u ON u.id = i.vet_id
            WHERE date(i.planned_at) BETWEEN date(?) AND date(?)
            ORDER BY i.planned_at
            """,
            (date_from, date_to),
        ).fetchall()

        kinds_total = conn.execute("SELECT DISTINCT kind FROM inspections").fetchall()

    total = len(rows)
    done = sum(1 for r in rows if r["status"] == "done")
    planned = sum(1 for r in rows if r["status"] == "planned" and r["planned_at"] >= now_text)
    overdue = sum(1 for r in rows if r["status"] == "planned" and r["planned_at"] < now_text)
    cancelled = sum(1 for r in rows if r["status"] == "cancelled")

    by_kind: dict[str, dict] = {}
    by_vet: dict[str, dict] = {}
    by_day: dict[str, dict] = {}

    for row in rows:
        kind = by_kind.setdefault(row["kind"], {"kind": row["kind"], "total": 0, "done": 0})
        kind["total"] += 1
        if row["status"] == "done":
            kind["done"] += 1

        vet_name = row["vet_name"] or "Не назначен"
        vet = by_vet.setdefault(vet_name, {"vet": vet_name, "total": 0, "done": 0})
        vet["total"] += 1
        if row["status"] == "done":
            vet["done"] += 1

        day = row["planned_at"][:10]
        bucket = by_day.setdefault(day, {"day": day, "total": 0, "done": 0})
        bucket["total"] += 1
        if row["status"] == "done":
            bucket["done"] += 1

    completed_from = done + planned + overdue  # отменённые в план не входят
    completion = round(done / completed_from * 100, 1) if completed_from else 0.0

    return {
        "total": total,
        "done": done,
        "planned": planned,
        "overdue": overdue,
        "cancelled": cancelled,
        "completion": completion,
        "kinds": sorted(by_kind.values(), key=lambda x: (-x["total"], x["kind"])),
        "vets": sorted(by_vet.values(), key=lambda x: (-x["total"], x["vet"])),
        "days": [by_day[day] for day in sorted(by_day)],
    }


# --------------------------------------------------------------------- #
# Журнал действий
# --------------------------------------------------------------------- #
def log_action(user_id: int | None, action: str, entity: str, entity_id: int | None = None,
               details: str = "") -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO audit_log (user_id, action, entity, entity_id, details, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, action, entity, entity_id, details, now_str()),
        )


def list_audit(limit: int = 200):
    with connect() as conn:
        return conn.execute(
            """
            SELECT a.*, u.full_name, u.username
            FROM audit_log a
            LEFT JOIN users u ON u.id = a.user_id
            ORDER BY a.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
