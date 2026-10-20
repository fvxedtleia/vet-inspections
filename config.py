"""Настройки приложения.

Часть параметров можно переопределить переменными окружения — это нужно
для хостинга (Render, PythonAnywhere, VPS):
    PORT        — порт (хостинг задаёт сам)
    SECRET_KEY  — секретный ключ сессий (на хостинге — случайная строка)
    AUTO_SEED   — 1, чтобы наполнить пустую базу демо-данными при старте
    DB_PATH     — путь к файлу базы, если он лежит не в data/
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = Path(os.environ.get("DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = Path(os.environ.get("DB_PATH", str(DATA_DIR / "app.db")))
SCHEMA_PATH = BASE_DIR / "sql" / "schema.sql"

SECRET_KEY = os.environ.get("SECRET_KEY", "vet-inspections-demo-key-change-me")
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "5000"))

# Хостинг с непостоянным диском (например, бесплатный Render) теряет базу при перезапуске.
# AUTO_SEED=1 наполняет пустую базу демо-данными при старте, и сайт не бывает пустым.
AUTO_SEED = os.environ.get("AUTO_SEED", "0").strip().lower() in ("1", "true", "yes")

# На сколько дней вперёд можно планировать осмотр.
MAX_PLAN_DAYS = 180
