"""Правила планирования и учёта ветеринарных осмотров.

Здесь нет ни Flask, ни SQL — только даты, статусы и проверки.
Поэтому правила легко покрыть тестами (tests/test_rules.py).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

DT_FORMAT = "%Y-%m-%d %H:%M"

# Виды осмотров.
INSPECTION_KINDS = [
    "Плановый осмотр",
    "Диспансеризация",
    "Вакцинация",
    "Диагностика",
    "Лечение",
    "Осмотр перед отёлом",
    "Послеотёльный осмотр",
]

SPECIES = ["КРС", "МРС", "Свиньи", "Лошади"]

SEX_LABELS = {"female": "Самка", "male": "Самец"}

ROLE_LABELS = {"admin": "Администратор", "vet": "Ветеринарный врач"}

ANIMAL_STATUS_LABELS = {"active": "В хозяйстве", "archived": "Выбыло"}

STATUS_LABELS = {
    "planned": "Запланирован",
    "done": "Проведён",
    "cancelled": "Отменён",
}

ACTION_LABELS = {
    "login": "Вход в систему",
    "create": "Создание",
    "complete": "Осмотр проведён",
    "cancel": "Отмена",
    "archive": "Выбытие животного",
    "restore": "Возврат в хозяйство",
}


# --------------------------------------------------------------------- #
# Даты
# --------------------------------------------------------------------- #
def parse_dt(value: str) -> datetime:
    return datetime.strptime(value.strip(), DT_FORMAT)


def fmt_dt(value: datetime) -> str:
    return value.strftime(DT_FORMAT)


def parse_form_datetime(date_value: str, time_value: str) -> datetime:
    return datetime.strptime(f"{date_value.strip()} {time_value.strip()[:5]}", DT_FORMAT)


def same_day(a: datetime, b: datetime) -> bool:
    return a.date() == b.date()


# --------------------------------------------------------------------- #
# Планирование
# --------------------------------------------------------------------- #
def validate_planning(
    animal_status: str,
    planned_at: datetime,
    now: datetime,
    max_days: int = 180,
) -> list[str]:
    """Проверяет, можно ли запланировать осмотр. Возвращает список ошибок."""
    errors: list[str] = []

    if animal_status != "active":
        errors.append("Животное выбыло из хозяйства — планировать осмотр нельзя.")

    if planned_at < now.replace(second=0, microsecond=0):
        errors.append("Нельзя планировать осмотр на прошедшее время.")

    if planned_at > now + timedelta(days=max_days):
        errors.append(f"Слишком далёкая дата: планировать можно не дальше чем на {max_days} дней вперёд.")

    return errors


def has_same_day_conflict(existing_planned: list[datetime], planned_at: datetime) -> bool:
    """У одного животного не может быть двух запланированных осмотров в один день."""
    return any(same_day(item, planned_at) for item in existing_planned)


# --------------------------------------------------------------------- #
# Статусы и права
# --------------------------------------------------------------------- #
def is_overdue(inspection, now: datetime) -> bool:
    """Осмотр просрочен, если он запланирован, а время уже прошло."""
    return (
        inspection["status"] == "planned"
        and parse_dt(inspection["planned_at"]) < now
    )


def can_complete(inspection, user) -> bool:
    """Провести осмотр может назначенный врач или администратор."""
    if inspection["status"] != "planned":
        return False
    return user["role"] == "admin" or inspection["vet_id"] == user["id"]


def can_cancel(inspection, user) -> bool:
    """Отменить можно только запланированный осмотр (автор или администратор)."""
    if inspection["status"] != "planned":
        return False
    return user["role"] == "admin" or inspection["vet_id"] == user["id"]


# --------------------------------------------------------------------- #
# Возраст животного
# --------------------------------------------------------------------- #
def _plural(number: int, one: str, few: str, many: str) -> str:
    if number % 10 == 1 and number % 100 != 11:
        return one
    if 2 <= number % 10 <= 4 and not (12 <= number % 100 <= 14):
        return few
    return many


def animal_age(birth_date: str, today: date | None = None) -> str:
    """'2022-05-10' -> '4 года 7 мес.' (или '—', если дата не указана)."""
    if not birth_date:
        return "—"

    try:
        born = datetime.strptime(birth_date, "%Y-%m-%d").date()
    except ValueError:
        return "—"

    today = today or date.today()
    if born > today:
        return "—"

    months = (today.year - born.year) * 12 + (today.month - born.month)
    if today.day < born.day:
        months -= 1

    years, months = divmod(max(0, months), 12)
    parts = []
    if years:
        parts.append(f"{years} {_plural(years, 'год', 'года', 'лет')}")
    if months:
        parts.append(f"{months} {_plural(months, 'месяц', 'месяца', 'месяцев')}")
    return " ".join(parts) if parts else "меньше месяца"
