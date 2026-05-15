"""Подключение к SQLite, схема и тестовые данные."""

import os
import sqlite3
from typing import Optional

from flask import current_app, g


def get_db() -> sqlite3.Connection:
    """Возвращает соединение с базой для текущего контекста запроса.

    Включает режим строк sqlite3.Row и проверку внешних ключей.

    Returns:
        Открытое соединение sqlite3.
    """
    if 'db' not in g:
        g.db = sqlite3.connect(
            current_app.config['DATABASE'],
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys = ON')
    return g.db


def close_db(_: Optional[BaseException] = None) -> None:
    """Закрывает соединение с базой в конце контекста приложения.

    Args:
        _: Исключение при завершении контекста (если было); не используется.
    """
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db() -> None:
    """Создаёт таблицы в базе данных по SQL из ``schema.sql``."""
    db = get_db()
    schema_path = os.path.join(os.path.dirname(__file__), 'schema.sql')
    with open(schema_path, encoding='utf-8') as schema_file:
        db.executescript(schema_file.read())
    db.commit()


def seed_db() -> None:
    """Добавляет тестовые категории, теги, посты и связи пост–тег."""
    db = get_db()
    categories = [
        ('Технологии', 'Заметки о разработке и инструментах.'),
        ('Наука', 'Короткие материалы о науке и методах.'),
        ('Личное', 'Размышления и учебные заметки.'),
    ]
    db.executemany(
        'INSERT INTO categories (name, description) VALUES (?, ?)',
        categories,
    )
    tags = [
        ('python',),
        ('flask',),
        ('sqlite',),
        ('веб',),
        ('учёба',),
    ]
    db.executemany('INSERT INTO tags (name) VALUES (?)', tags)
    posts = [
        (
            'Первый шаг с Flask',
            'Создано учебное приложение и подключена база SQLite.',
            1,
        ),
        (
            'Схема данных блога',
            'Таблицы posts, categories, tags и post_tags описывают структуру.',
            1,
        ),
        (
            'Планы на практику',
            'Дальше — формы, фильтрация по категориям и облако тегов на главной.',
            3,
        ),
    ]
    db.executemany(
        """
        INSERT INTO posts (title, content, category_id)
        VALUES (?, ?, ?)
        """,
        posts,
    )
    post_tag_pairs = [
        (1, 1),
        (1, 2),
        (1, 4),
        (2, 2),
        (2, 3),
        (2, 5),
        (3, 4),
        (3, 5),
    ]
    db.executemany(
        'INSERT INTO post_tags (post_id, tag_id) VALUES (?, ?)',
        post_tag_pairs,
    )
    db.commit()
