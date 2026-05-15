"""Скрипт инициализации базы данных SQLite (схема и тестовые данные)."""

import sys

from app import create_app
from app.db import init_db, seed_db


def main() -> None:
    """Создаёт таблицы и заполняет базу тестовыми данными."""
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    app = create_app()
    with app.app_context():
        init_db()
        seed_db()
    print(
        'База данных успешно создана и заполнена тестовыми данными: '
        f"{app.config['DATABASE']}"
    )


if __name__ == '__main__':
    main()
