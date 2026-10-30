"""Тесты правил планирования и учёта осмотров (без Flask и БД)."""
from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.rules import (  # noqa: E402
    animal_age,
    can_cancel,
    can_complete,
    has_same_day_conflict,
    is_overdue,
    validate_planning,
)

NOW = datetime(2026, 12, 15, 10, 0)


def dt(day: int, hour: int = 10) -> datetime:
    return datetime(2026, 12, day, hour, 0)


# --------------------------------------------------------------------- #
# Планирование
# --------------------------------------------------------------------- #
def test_validate_ok():
    assert validate_planning("active", dt(16, 10), NOW) == []


def test_validate_past():
    errors = validate_planning("active", dt(14, 10), NOW)
    assert any("прошедшее" in e for e in errors)


def test_validate_too_far():
    errors = validate_planning("active", datetime(2027, 12, 1, 10, 0), NOW, max_days=180)
    assert any("далёкая" in e for e in errors)


def test_validate_archived_animal():
    errors = validate_planning("archived", dt(16, 10), NOW)
    assert any("выбыло" in e for e in errors)


def test_same_day_conflict_true():
    assert has_same_day_conflict([datetime(2026, 12, 16, 9, 0)], dt(16, 15))


def test_same_day_conflict_false_other_day():
    assert not has_same_day_conflict([datetime(2026, 12, 16, 9, 0)], dt(17, 9))


def test_same_day_conflict_empty():
    assert not has_same_day_conflict([], dt(16, 10))


# --------------------------------------------------------------------- #
# Статусы и права
# --------------------------------------------------------------------- #
def inspection(status="planned", vet_id=2, planned_at="2026-12-15 09:00"):
    return {"status": status, "vet_id": vet_id, "planned_at": planned_at}


VET = {"id": 2, "role": "vet"}
OTHER_VET = {"id": 3, "role": "vet"}
ADMIN = {"id": 1, "role": "admin"}


def test_is_overdue():
    assert is_overdue(inspection(planned_at="2026-12-15 09:00"), NOW)
    assert not is_overdue(inspection(planned_at="2026-12-15 12:00"), NOW)
    assert not is_overdue(inspection(status="done", planned_at="2026-12-15 09:00"), NOW)


def test_vet_can_complete_own_planned():
    assert can_complete(inspection(), VET)


def test_other_vet_cannot_complete():
    assert not can_complete(inspection(), OTHER_VET)


def test_admin_can_complete_any():
    assert can_complete(inspection(vet_id=3), ADMIN)


def test_done_or_cancelled_cannot_be_completed():
    assert not can_complete(inspection(status="done"), VET)
    assert not can_complete(inspection(status="cancelled"), ADMIN)


def test_cancel_rules():
    assert can_cancel(inspection(), VET)
    assert not can_cancel(inspection(), OTHER_VET)
    assert can_cancel(inspection(vet_id=3), ADMIN)
    assert not can_cancel(inspection(status="done"), ADMIN)


# --------------------------------------------------------------------- #
# Возраст
# --------------------------------------------------------------------- #
def test_age_empty():
    assert animal_age("") == "—"
    assert animal_age("не дата") == "—"


def test_age_years_and_months():
    assert animal_age("2024-12-15", date(2026, 12, 15)) == "2 года"
    assert animal_age("2024-11-15", date(2026, 12, 15)) == "2 года 1 месяц"


def test_age_plural():
    assert animal_age("2021-12-15", date(2026, 12, 15)) == "5 лет"
    assert animal_age("2020-12-15", date(2026, 12, 15)) == "6 лет"
    assert animal_age("2023-12-15", date(2026, 12, 15)) == "3 года"
    assert animal_age("2025-12-15", date(2026, 12, 15)) == "1 год"


def test_age_less_than_month():
    assert animal_age("2026-12-10", date(2026, 12, 15)) == "меньше месяца"
