"""Демонстрационные данные хозяйства.

Используется и скриптом scripts/seed_demo.py, и приложением при первом запуске
на хостинге (переменная окружения AUTO_SEED=1), чтобы сайт не был пустым.
"""
from __future__ import annotations

import random
from datetime import timedelta

from werkzeug.security import generate_password_hash

from . import db
from .rules import INSPECTION_KINDS, fmt_dt

# (биржа, вид, порода, кличка, пол, дата рождения, секция, примечание, статус)
ANIMALS = [
    ("0001", "КРС", "Голштинская", "Зорька", "female", "2021-03-12", "Коровник №1", "", "active"),
    ("0002", "КРС", "Голштинская", "Милка", "female", "2020-11-02", "Коровник №1", "", "active"),
    ("0003", "КРС", "Симментальская", "Бурёнка", "female", "2022-05-20", "Коровник №1", "", "active"),
    ("0004", "КРС", "Симментальская", "Ночка", "female", "2019-08-15", "Коровник №2", "стельная", "active"),
    ("0005", "КРС", "Голштинская", "Ласточка", "female", "2022-01-30", "Коровник №2", "", "active"),
    ("0006", "КРС", "Айрширская", "Рябинка", "female", "2021-07-07", "Коровник №2", "", "active"),
    ("0007", "КРС", "Голштинская", "Снежинка", "female", "2023-02-14", "Коровник №2", "", "active"),
    ("0008", "КРС", "Симментальская", "Гроза", "female", "2020-04-25", "Коровник №1", "", "active"),
    ("0009", "КРС", "Голштинская", "Барс", "male", "2022-06-01", "Откормочная площадка", "бычок", "active"),
    ("0010", "КРС", "Голштинская", "Ветер", "male", "2023-03-19", "Откормочная площадка", "бычок", "active"),
    ("0011", "КРС", "Симментальская", "Пчёлка", "female", "2023-09-05", "Тёлочник", "тёлка", "active"),
    ("0012", "КРС", "Симментальская", "Ромашка", "female", "2024-01-22", "Тёлочник", "тёлка", "active"),
    ("К-01", "КРС", "Голштинская", "Стрелка", "female", "2018-05-10", "Коровник №1", "", "active"),
    ("М-01", "МРС", "Романовская", "Кукла", "female", "2023-04-02", "Кошара", "", "active"),
    ("М-02", "МРС", "Романовская", "Тучка", "female", "2023-04-02", "Кошара", "", "active"),
    ("0031", "КРС", "Голштинская", "Луна", "female", "2017-02-11", "Коровник №2", "выбыла (продана)", "archived"),
    ("0032", "КРС", "Симментальская", "Марта", "female", "2016-10-03", "Коровник №1", "выбыла", "archived"),
]

RESULTS = [
    "Клинически здорова. Температура 38,5 °C, пульс и дыхание в норме.",
    "Здорова, аппетит и жвачка в норме, следов травм нет.",
    "Признаков заболеваний не выявлено.",
    "Незначительное воспаление, назначено лечение.",
    "Состояние удовлетворительное, рекомендуется наблюдение.",
]

PRESCRIPTIONS = [
    "",
    "Витаминно-минеральный комплекс 10 дней.",
    "Повторный осмотр через 14 дней.",
    "Обработка от паразитов.",
    "Соблюдать режим кормления.",
]

COMMENTS = [
    "Плановая вакцинация",
    "Проверка после отёла",
    "Ежемесячный осмотр",
    "Повторный осмотр",
    "",
]


def ensure_users() -> None:
    """Создаёт пользователей по умолчанию, если их ещё нет."""
    if not db.get_user_by_username("admin"):
        db.create_user("admin", generate_password_hash("admin123"), "Администратор хозяйства", "admin")
    if not db.get_user_by_username("vet"):
        db.create_user("vet", generate_password_hash("vet123"), "Смирнова Ольга (ветврач)", "vet")
    if not db.get_user_by_username("vet2"):
        db.create_user("vet2", generate_password_hash("vet123"), "Кузнецов Пётр (ветврач)", "vet")


def seed_demo(wipe: bool = False) -> dict:
    """Наполняет базу демо-данными. Возвращает статистику."""
    db.init_db()

    if wipe:
        with db.connect() as conn:
            conn.execute("DELETE FROM audit_log")
            conn.execute("DELETE FROM inspections")
            conn.execute("DELETE FROM animals")

    if db.list_animals():
        return {"skipped": True, "animals": len(db.list_animals())}

    ensure_users()

    admin = db.get_user_by_username("admin")
    vets = [db.get_user_by_username("vet"), db.get_user_by_username("vet2")]

    active_ids: list[int] = []
    for tag, species, breed, nickname, sex, birth, location, notes, status in ANIMALS:
        animal_id = db.create_animal(tag, species, breed, nickname, sex, birth, location, notes)
        if status != "active":
            db.set_animal_status(animal_id, status)
        else:
            active_ids.append(animal_id)
        db.log_action(admin["id"], "create", "animal", animal_id, f"Бирка {tag}")

    random.seed(7)
    now = db.now_dt()
    today = now.replace(hour=0, minute=0)

    def insert(animal_id, vet, kind, planned_at, status, comment="", result="", prescription=""):
        with db.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO inspections
                    (animal_id, vet_id, kind, planned_at, status, comment, result, prescription, created_at, done_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    animal_id, vet["id"], kind, fmt_dt(planned_at), status, comment, result, prescription,
                    fmt_dt(planned_at - timedelta(days=2)),
                    fmt_dt(planned_at + timedelta(minutes=25)) if status == "done" else None,
                ),
            )
            return int(cur.lastrowid)

    tags = {index + 1: item[0] for index, item in enumerate(ANIMALS)}

    used: set[tuple[int, str]] = set()
    stats = {"done": 0, "planned": 0, "cancelled": 0}

    # 1. Проведённые осмотры за последние 30 дней.
    for animal_id in active_ids:
        for _ in range(random.randint(1, 3)):
            day = today - timedelta(days=random.randint(1, 30))
            key = (animal_id, day.strftime("%Y-%m-%d"))
            if key in used:
                continue
            used.add(key)
            vet = random.choice(vets)
            kind = random.choice(INSPECTION_KINDS[:4] + ["Плановый осмотр"])
            planned = day.replace(hour=random.choice([9, 10, 11, 14, 15]), minute=0)
            inspection_id = insert(
                animal_id, vet, kind, planned, "done",
                comment=random.choice(COMMENTS),
                result=random.choice(RESULTS),
                prescription=random.choice(PRESCRIPTIONS),
            )
            db.log_action(vet["id"], "complete", "inspection", inspection_id,
                          f"Бирка {tags[animal_id]}: {kind}")
            stats["done"] += 1

    # 2. Просроченные: запланированы на прошлые дни, но не проведены.
    for index, animal_id in enumerate(random.sample(active_ids, k=3)):
        day = today - timedelta(days=index + 1)
        key = (animal_id, day.strftime("%Y-%m-%d"))
        if key in used:
            continue
        used.add(key)
        vet = random.choice(vets)
        kind = random.choice(INSPECTION_KINDS)
        inspection_id = insert(
            animal_id, vet, kind, day.replace(hour=10), "planned",
            comment="Не проведён в срок",
        )
        db.log_action(vet["id"], "create", "inspection", inspection_id,
                      f"Бирка {tags[animal_id]}: {kind} на {fmt_dt(day.replace(hour=10))}")
        stats["planned"] += 1

    # 3. Запланированные на ближайшие 10 дней.
    planned_count = 0
    attempts = 0
    while planned_count < 12 and attempts < 200:
        attempts += 1
        animal_id = random.choice(active_ids)
        day = today + timedelta(days=random.randint(1, 10))
        key = (animal_id, day.strftime("%Y-%m-%d"))
        if key in used:
            continue
        used.add(key)
        vet = random.choice(vets)
        kind = random.choice(INSPECTION_KINDS)
        hour = random.choice([9, 10, 11, 14, 15, 16])
        inspection_id = insert(
            animal_id, vet, kind, day.replace(hour=hour), "planned",
            comment=random.choice(COMMENTS),
        )
        db.log_action(vet["id"], "create", "inspection", inspection_id,
                      f"Бирка {tags[animal_id]}: {kind} на {fmt_dt(day.replace(hour=hour))}")
        stats["planned"] += 1
        planned_count += 1

    # 4. Отменённые.
    for _ in range(3):
        animal_id = random.choice(active_ids)
        day = today + timedelta(days=random.randint(-5, 5))
        key = (animal_id, day.strftime("%Y-%m-%d"))
        if key in used:
            continue
        used.add(key)
        vet = random.choice(vets)
        kind = random.choice(INSPECTION_KINDS)
        inspection_id = insert(
            animal_id, vet, kind, day.replace(hour=12), "cancelled",
            comment="Отменён по просьбе бригадира",
        )
        db.log_action(admin["id"], "cancel", "inspection", inspection_id,
                      f"Бирка {tags[animal_id]}: {kind}")
        stats["cancelled"] += 1

    stats.update({"skipped": False, "animals": len(ANIMALS), "active": len(active_ids)})
    return stats
