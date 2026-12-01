"""Интеграционные тесты веб-приложения: вход, роли, планирование и проведение осмотров."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from werkzeug.security import generate_password_hash

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as app_module  # noqa: E402
import config  # noqa: E402
from core import db  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    app_module.ensure_default_users()
    if not db.get_user_by_username("vet2"):
        db.create_user("vet2", generate_password_hash("vet123"), "Кузнецов Пётр (ветврач)", "vet")
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as test_client:
        yield test_client


def login(client, username, password):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def future_date(days: int = 1) -> str:
    return (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")


def add_animal(tag="0001", status="active"):
    animal_id = db.create_animal(tag, "КРС", "Голштинская", "Зорька", "female", "2022-01-01", "Коровник №1")
    if status != "active":
        db.set_animal_status(animal_id, status)
    return animal_id


# --------------------------------------------------------------------- #
# Вход и доступ
# --------------------------------------------------------------------- #
def test_index_requires_login(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_login_wrong_password(client):
    response = login(client, "vet", "wrong")
    assert "Неверный логин или пароль".encode() in response.data


def test_login_and_dashboard(client):
    response = login(client, "vet", "vet123")
    assert response.status_code == 200
    assert "Планирование ветеринарных осмотров".encode() in response.data


# --------------------------------------------------------------------- #
# Планирование
# --------------------------------------------------------------------- #
def test_vet_plans_inspection(client):
    animal_id = add_animal()
    login(client, "vet", "vet123")

    response = client.post(
        f"/animals/{animal_id}/plan",
        data={"kind": "Плановый осмотр", "date": future_date(), "time": "10:00", "comment": "Плановый"},
        follow_redirects=True,
    )
    assert "Осмотр запланирован".encode() in response.data
    rows = db.list_inspections(animal_id=animal_id)
    assert len(rows) == 1 and rows[0]["status"] == "planned"


def test_duplicate_same_day_rejected(client):
    animal_id = add_animal()
    login(client, "vet", "vet123")
    date = future_date()

    client.post(f"/animals/{animal_id}/plan",
                data={"kind": "Плановый осмотр", "date": date, "time": "10:00"})
    response = client.post(
        f"/animals/{animal_id}/plan",
        data={"kind": "Вакцинация", "date": date, "time": "15:00"},
        follow_redirects=True,
    )
    assert "уже есть запланированный осмотр на этот день".encode() in response.data
    assert len(db.list_inspections(animal_id=animal_id)) == 1


def test_past_planning_rejected(client):
    animal_id = add_animal()
    login(client, "vet", "vet123")
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

    response = client.post(
        f"/animals/{animal_id}/plan",
        data={"kind": "Плановый осмотр", "date": yesterday, "time": "10:00"},
        follow_redirects=True,
    )
    assert "прошедшее время".encode() in response.data
    assert db.list_inspections(animal_id=animal_id) == []


def test_archived_animal_cannot_be_planned(client):
    animal_id = add_animal(status="archived")
    login(client, "vet", "vet123")

    response = client.post(
        f"/animals/{animal_id}/plan",
        data={"kind": "Плановый осмотр", "date": future_date(), "time": "10:00"},
        follow_redirects=True,
    )
    assert "выбыло".encode() in response.data
    assert db.list_inspections(animal_id=animal_id) == []


# --------------------------------------------------------------------- #
# Проведение и отмена
# --------------------------------------------------------------------- #
def _create_plan(client, animal_id, vet_username="vet", date=None):
    login(client, vet_username, "vet123")
    client.post(
        f"/animals/{animal_id}/plan",
        data={"kind": "Плановый осмотр", "date": date or future_date(), "time": "10:00"},
    )
    return db.list_inspections(animal_id=animal_id)[0]["id"]


def test_vet_completes_own_inspection(client):
    animal_id = add_animal()
    inspection_id = _create_plan(client, animal_id)

    response = client.post(
        f"/inspections/{inspection_id}/complete",
        data={"result": "Здорова", "prescription": "Витамины"},
        follow_redirects=True,
    )
    assert "Осмотр отмечен как проведённый".encode() in response.data
    row = db.get_inspection(inspection_id)
    assert row["status"] == "done"
    assert row["result"] == "Здорова"
    assert row["done_at"] is not None


def test_complete_requires_result(client):
    animal_id = add_animal()
    inspection_id = _create_plan(client, animal_id)

    response = client.post(
        f"/inspections/{inspection_id}/complete",
        data={"result": "   ", "prescription": ""},
        follow_redirects=True,
    )
    assert "Напишите заключение".encode() in response.data
    assert db.get_inspection(inspection_id)["status"] == "planned"


def test_other_vet_cannot_complete(client):
    animal_id = add_animal()
    inspection_id = _create_plan(client, animal_id, vet_username="vet")
    client.get("/logout")
    login(client, "vet2", "vet123")

    response = client.post(
        f"/inspections/{inspection_id}/complete",
        data={"result": "Здорова"},
        follow_redirects=True,
    )
    assert "только назначенный врач".encode() in response.data
    assert db.get_inspection(inspection_id)["status"] == "planned"


def test_admin_can_complete_any(client):
    animal_id = add_animal()
    inspection_id = _create_plan(client, animal_id, vet_username="vet")
    client.get("/logout")
    login(client, "admin", "admin123")

    response = client.post(
        f"/inspections/{inspection_id}/complete",
        data={"result": "Здорова"},
        follow_redirects=True,
    )
    assert db.get_inspection(inspection_id)["status"] == "done"
    assert "Осмотр отмечен как проведённый".encode() in response.data


def test_cancel_and_no_double_complete(client):
    animal_id = add_animal()
    inspection_id = _create_plan(client, animal_id)

    response = client.post(f"/inspections/{inspection_id}/cancel", follow_redirects=True)
    assert "Осмотр отменён".encode() in response.data
    assert db.get_inspection(inspection_id)["status"] == "cancelled"

    # Отменённый осмотр провести уже нельзя.
    client.post(f"/inspections/{inspection_id}/complete", data={"result": "Здорова"})
    assert db.get_inspection(inspection_id)["status"] == "cancelled"


# --------------------------------------------------------------------- #
# Роли и карточки животных
# --------------------------------------------------------------------- #
def test_vet_cannot_add_animal(client):
    login(client, "vet", "vet123")
    response = client.post(
        "/animals/new",
        data={"tag_number": "9999", "species": "КРС"},
        follow_redirects=True,
    )
    assert "только администратору".encode() in response.data
    assert db.list_animals() == []


def test_admin_adds_animal(client):
    login(client, "admin", "admin123")
    response = client.post(
        "/animals/new",
        data={"tag_number": "0042", "species": "КРС", "nickname": "Звёздочка", "sex": "female"},
        follow_redirects=True,
    )
    assert "Животное добавлено".encode() in response.data
    animals = db.list_animals()
    assert len(animals) == 1 and animals[0]["tag_number"] == "0042"


def test_duplicate_tag_rejected(client):
    add_animal(tag="0001")
    login(client, "admin", "admin123")
    response = client.post(
        "/animals/new",
        data={"tag_number": "0001", "species": "КРС"},
        follow_redirects=True,
    )
    assert "уже есть в базе".encode() in response.data


def test_archive_blocked_by_planned_inspections(client):
    animal_id = add_animal()
    _create_plan(client, animal_id)
    client.get("/logout")
    login(client, "admin", "admin123")

    response = client.post(
        f"/animals/{animal_id}/status",
        data={"status": "archived"},
        follow_redirects=True,
    )
    assert "есть запланированные осмотры".encode() in response.data
    assert db.get_animal(animal_id)["status"] == "active"


# --------------------------------------------------------------------- #
# Отчёт и журнал
# --------------------------------------------------------------------- #
def test_report_and_audit_render(client):
    animal_id = add_animal()
    _create_plan(client, animal_id)
    response = client.get("/report")
    assert response.status_code == 200
    assert "Отчёт о ветосмотрах".encode() in response.data

    client.get("/logout")
    login(client, "admin", "admin123")
    audit = client.get("/audit")
    assert audit.status_code == 200
    assert "Журнал действий".encode() in audit.data
