"""Наполняет базу демонстрационными данными хозяйства.

Создаёт животных, ветврачей и осмотры: проведённые за последний месяц,
просроченные, запланированные на ближайшие дни и отменённые.

Запуск:
    python scripts/seed_demo.py
    python scripts/seed_demo.py --wipe   # удалить животных, осмотры и журнал
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.seed import seed_demo  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Демо-данные для ВетЖурнала")
    parser.add_argument("--wipe", action="store_true", help="удалить животных, осмотры и журнал")
    args = parser.parse_args()

    stats = seed_demo(wipe=args.wipe)
    if args.wipe:
        print("Старые демо-данные удалены")

    if stats.get("skipped"):
        print("Животные уже есть — пропускаем наполнение.")
        print("Чтобы пересоздать: python scripts/seed_demo.py --wipe")
        return 0

    print(f"Добавлено животных: {stats['animals']} (в хозяйстве {stats['active']})")
    print(f"Осмотров: проведено {stats['done']}, запланировано {stats['planned']}, отменено {stats['cancelled']}")
    print("Демо-доступы: vet / vet123, admin / admin123, vet2 / vet123")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
