"""Маршруты веб-приложения."""

from collections.abc import Sequence
from datetime import date, datetime
from sqlite3 import Row
from typing import Any

from flask import (
    Blueprint,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from app.db import get_db
from app.validators import parse_tags, validate_post_form

bp = Blueprint('main', __name__)

POSTS_PER_PAGE = 5

POST_DETAIL_SQL = """
SELECT
    posts.id,
    posts.title,
    posts.content,
    posts.created_at,
    categories.name AS category_name,
    GROUP_CONCAT(tags.name, ', ') AS tags
FROM posts
LEFT JOIN categories ON posts.category_id = categories.id
LEFT JOIN post_tags ON posts.id = post_tags.post_id
LEFT JOIN tags ON post_tags.tag_id = tags.id
WHERE posts.id = ?
GROUP BY posts.id
"""

_POSTS_LIST_SELECT = """
SELECT
    posts.id,
    posts.title,
    posts.content,
    posts.created_at,
    categories.name AS category_name,
    GROUP_CONCAT(tags.name, ', ') AS tags
FROM posts
LEFT JOIN categories ON posts.category_id = categories.id
LEFT JOIN post_tags ON posts.id = post_tags.post_id
LEFT JOIN tags ON post_tags.tag_id = tags.id
"""

_POSTS_LIST_GROUP_ORDER = """
GROUP BY posts.id
ORDER BY posts.created_at DESC
"""


def _posts_index_where(
    selected_category_id: int | None,
    search_query: str | None,
    selected_tag_id: int | None,
) -> tuple[str, list[Any]]:
    """Формирует фрагмент ``WHERE`` и параметры для списка и подсчёта постов."""
    conditions: list[str] = []
    params: list[Any] = []

    if selected_category_id is not None:
        conditions.append('posts.category_id = ?')
        params.append(selected_category_id)

    if search_query:
        like_pattern = '%' + search_query + '%'
        conditions.append('(posts.title LIKE ? OR posts.content LIKE ?)')
        params.append(like_pattern)
        params.append(like_pattern)

    if selected_tag_id is not None:
        conditions.append(
            'EXISTS (\n'
            '    SELECT 1\n'
            '    FROM post_tags AS pt_filter\n'
            '    WHERE pt_filter.post_id = posts.id\n'
            '      AND pt_filter.tag_id = ?\n'
            ')'
        )
        params.append(selected_tag_id)

    where_sql = ''
    if conditions:
        where_sql = f"WHERE {' AND '.join(conditions)}\n"
    return where_sql, params


def _format_created_at(value: Any) -> str:
    """Преобразует значение даты создания поста в строку для вывода.

    Args:
        value: Значение из SQLite (строка или datetime).

    Returns:
        Строка для отображения в шаблоне.
    """
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.strftime('%d.%m.%Y %H:%M')
    if isinstance(value, date):
        return value.strftime('%d.%m.%Y')
    return str(value)


def _rows_to_posts(rows: Sequence[Row]) -> list[dict[str, Any]]:
    """Преобразует строки результата запроса в словари для шаблона.

    Args:
        rows: Список строк sqlite3.Row.

    Returns:
        Список словарей с полями поста и списком тегов.
    """
    posts: list[dict[str, Any]] = []
    for row in rows:
        tags_raw = row['tags']
        if tags_raw:
            tag_names = [t.strip() for t in tags_raw.split(', ') if t.strip()]
        else:
            tag_names = []
        posts.append(
            {
                'id': row['id'],
                'title': row['title'],
                'content': row['content'],
                'created_at': _format_created_at(row['created_at']),
                'category_name': row['category_name'],
                'tags': tag_names,
            }
        )
    return posts


def get_posts(
    selected_category_id: int | None = None,
    search_query: str | None = None,
    selected_tag_id: int | None = None,
    *,
    limit: int | None = None,
    offset: int | None = None,
) -> list[Row]:
    """Возвращает строки списка постов с учётом категории и текстового поиска.

    Поиск выполняется по подстроке в полях ``title`` и ``content`` через
    ``LIKE`` с параметрами; условия комбинируются с фильтром категории через
    ``AND``.

    Args:
        selected_category_id: Если задан, выбираются только посты этой категории.
        search_query: Непустая подстрока для поиска в заголовке и содержимом.
        selected_tag_id: Если задан, остаются только посты, у которых есть этот тег
            (через ``EXISTS`` по ``post_tags``, без сужения ``GROUP_CONCAT`` тегов).
        limit: Если задан вместе с ``offset``, к запросу добавляется
            ``LIMIT ? OFFSET ?``.
        offset: Смещение для пагинации (количество пропускаемых строк).

    Returns:
        Список строк ``sqlite3.Row`` с полями поста, именем категории и тегами.
    """
    db = get_db()
    where_sql, params = _posts_index_where(
        selected_category_id,
        search_query,
        selected_tag_id,
    )

    sql = (
        f'{_POSTS_LIST_SELECT.rstrip()}\n'
        f'{where_sql}'
        f'{_POSTS_LIST_GROUP_ORDER.lstrip()}'
    )
    if limit is not None and offset is not None:
        sql = f'{sql.rstrip()}\nLIMIT ? OFFSET ?\n'
        params = [*params, limit, offset]

    cursor = db.execute(sql, tuple(params))
    return cursor.fetchall()


def count_posts(
    selected_category_id: int | None = None,
    search_query: str | None = None,
    selected_tag_id: int | None = None,
) -> int:
    """Возвращает число постов с теми же фильтрами, что и у списка на главной.

    Учитываются необязательный фильтр по ``category_id``, поиск по подстроке
    в ``title`` и ``content`` и необязательный фильтр по тегу (``EXISTS``).

    Args:
        selected_category_id: Если задан, считаются только посты этой категории.
        search_query: Непустая подстрока для условия ``LIKE`` по заголовку и тексту.
        selected_tag_id: Если задан, считаются только посты с этим тегом.

    Returns:
        Количество подходящих строк в таблице ``posts``.
    """
    db = get_db()
    where_sql, params = _posts_index_where(
        selected_category_id,
        search_query,
        selected_tag_id,
    )
    sql = f'SELECT COUNT(*) AS cnt FROM posts\n{where_sql}'
    row = db.execute(sql, tuple(params)).fetchone()
    return int(row['cnt'])


@bp.route('/')
def index() -> str | Response:
    """Главная страница учебного блога со списком постов из базы.

    При наличии корректного ``category_id`` в строке запроса выводятся только
    посты выбранной категории; иначе — все посты. Некорректный идентификатор или
    отсутствующая категория приводят к ответу 404.

    Параметр ``tag_id`` задаёт фильтр по тегу; при некорректном значении или
    отсутствии тега в базе возвращается ответ 404.

    Параметр ``q`` задаёт поиск по заголовку и содержимому. Если ``q`` указан в
    запросе, но после ``strip()`` пустой, выполняется перенаправление на тот же
    маршрут без ``q`` (с сохранением корректных ``category_id`` и ``tag_id``).

    Параметр ``page`` задаёт номер страницы списка (по ``POSTS_PER_PAGE`` постов);
    при отсутствии используется ``1``. Некорректное значение или страница за
    пределами при непустом результате дают ответ 404.

    Returns:
        HTML-страница главной или перенаправление на канонический URL.

    Raises:
        HTTPException: Если ``category_id`` не число или категория не найдена;
            если ``tag_id`` не число или тег не найден.
    """
    db = get_db()
    category_raw = request.args.get('category_id')
    selected_category_id: int | None = None
    selected_category_name: str | None = None

    if category_raw is not None:
        try:
            parsed_category_id = int(category_raw)
        except ValueError:
            abort(404)
        row = db.execute(
            'SELECT id, name FROM categories WHERE id = ?',
            (parsed_category_id,),
        ).fetchone()
        if row is None:
            abort(404)
        selected_category_id = parsed_category_id
        selected_category_name = str(row['name'])

    tag_raw = request.args.get('tag_id')
    selected_tag_id: int | None = None
    selected_tag_name: str | None = None

    if tag_raw is not None:
        try:
            parsed_tag_id = int(tag_raw)
        except ValueError:
            abort(404)
        row_tag = db.execute(
            'SELECT id, name FROM tags WHERE id = ?',
            (parsed_tag_id,),
        ).fetchone()
        if row_tag is None:
            abort(404)
        selected_tag_id = parsed_tag_id
        selected_tag_name = str(row_tag['name'])

    search_query: str | None = None
    if 'q' in request.args:
        stripped_q = (request.args.get('q') or '').strip()
        if not stripped_q:
            return redirect(
                url_for(
                    'main.index',
                    category_id=selected_category_id,
                    tag_id=selected_tag_id,
                ),
            )
        search_query = stripped_q

    page_raw = request.args.get('page')
    if page_raw is None:
        page = 1
    else:
        try:
            page = int(page_raw)
        except ValueError:
            abort(404)
        if page < 1:
            abort(404)

    total_posts = count_posts(
        selected_category_id=selected_category_id,
        search_query=search_query,
        selected_tag_id=selected_tag_id,
    )
    total_pages = (
        (total_posts + POSTS_PER_PAGE - 1) // POSTS_PER_PAGE
        if total_posts > 0
        else 0
    )
    if total_posts > 0 and page > total_pages:
        abort(404)

    offset = (page - 1) * POSTS_PER_PAGE
    post_rows = get_posts(
        selected_category_id=selected_category_id,
        search_query=search_query,
        selected_tag_id=selected_tag_id,
        limit=POSTS_PER_PAGE,
        offset=offset,
    )
    posts = _rows_to_posts(post_rows)
    categories_with_counts = get_categories_with_counts()
    tags_with_counts = get_tags_with_counts()
    return render_template(
        'index.html',
        posts=posts,
        categories_with_counts=categories_with_counts,
        tags_with_counts=tags_with_counts,
        selected_category_id=selected_category_id,
        selected_category_name=selected_category_name,
        selected_tag_id=selected_tag_id,
        selected_tag_name=selected_tag_name,
        search_query=search_query,
        page=page,
        total_pages=total_pages,
    )


@bp.route('/posts/<int:post_id>')
def post_detail(post_id: int) -> str:
    """Страница просмотра одного поста по идентификатору.

    Args:
        post_id: Числовой идентификатор поста в таблице ``posts``.

    Returns:
        HTML-страница поста.

    Raises:
        HTTPException: Если пост с указанным id не найден (404).
    """
    db = get_db()
    cursor = db.execute(POST_DETAIL_SQL, (post_id,))
    row = cursor.fetchone()
    if row is None:
        abort(404)
    post = _rows_to_posts([row])[0]
    return render_template('post_detail.html', post=post)


def get_categories() -> list[Row]:
    """Возвращает все категории для поля выбора в форме создания поста.

    Returns:
        Строки результата с полями ``id`` и ``name``.
    """
    db = get_db()
    cursor = db.execute(
        """
        SELECT id, name
        FROM categories
        ORDER BY name
        """
    )
    return cursor.fetchall()


def get_categories_with_counts() -> list[dict[str, Any]]:
    """Возвращает категории с количеством постов для фильтра на главной.

    Returns:
        Список словарей с ключами ``id``, ``name`` и ``posts_count``,
        отсортированный по ``name``.
    """
    db = get_db()
    cursor = db.execute(
        """
        SELECT
            categories.id,
            categories.name,
            COUNT(posts.id) AS posts_count
        FROM categories
        LEFT JOIN posts ON posts.category_id = categories.id
        GROUP BY categories.id
        ORDER BY categories.name
        """
    )
    return [
        {
            'id': int(row['id']),
            'name': str(row['name']),
            'posts_count': int(row['posts_count']),
        }
        for row in cursor.fetchall()
    ]


def get_tags_with_counts() -> list[dict[str, Any]]:
    """Возвращает теги с количеством постов для облака тегов на главной.

    Returns:
        Список словарей с ключами ``id``, ``name`` и ``posts_count``,
        отсортированный по ``name``.
    """
    db = get_db()
    cursor = db.execute(
        """
        SELECT
            tags.id,
            tags.name,
            COUNT(post_tags.post_id) AS posts_count
        FROM tags
        LEFT JOIN post_tags ON tags.id = post_tags.tag_id
        GROUP BY tags.id
        ORDER BY tags.name
        """
    )
    return [
        {
            'id': int(row['id']),
            'name': str(row['name']),
            'posts_count': int(row['posts_count']),
        }
        for row in cursor.fetchall()
    ]


def category_exists(category_id: int) -> bool:
    """Проверяет наличие категории с указанным идентификатором.

    Args:
        category_id: Числовой идентификатор категории.

    Returns:
        ``True``, если запись найдена.
    """
    db = get_db()
    row = db.execute(
        'SELECT 1 FROM categories WHERE id = ? LIMIT 1',
        (category_id,),
    ).fetchone()
    return row is not None


def get_or_create_tag(tag_name: str) -> int:
    """Возвращает идентификатор тега, при необходимости создавая запись в ``tags``.

    Существующий тег ищется по ``LOWER(name)`` без учёта регистра; при совпадении
    новая строка не создаётся.

    Args:
        tag_name: Очищенное имя тега.

    Returns:
        Первичный ключ тега в таблице ``tags``.
    """
    db = get_db()
    row = db.execute(
        """
        SELECT id
        FROM tags
        WHERE LOWER(name) = LOWER(?)
        LIMIT 1
        """,
        (tag_name,),
    ).fetchone()
    if row is not None:
        return int(row['id'])
    cursor = db.execute('INSERT INTO tags (name) VALUES (?)', (tag_name,))
    return int(cursor.lastrowid)


def attach_tags_to_post(post_id: int, tag_names: list[str]) -> None:
    """Связывает пост с тегами через таблицу ``post_tags``.

    Args:
        post_id: Идентификатор поста.
        tag_names: Список имён тегов (уже очищенных и уникальных).
    """
    db = get_db()
    for name in tag_names:
        tag_id = get_or_create_tag(name)
        db.execute(
            """
            INSERT OR IGNORE INTO post_tags (post_id, tag_id)
            VALUES (?, ?)
            """,
            (post_id, tag_id),
        )


def cleanup_unused_tags() -> None:
    """Удаляет теги, не связанные ни с одним постом через ``post_tags``.

    Вызывается внутри открытой транзакции после изменения связей пост–тег
    или удаления поста.
    """
    db = get_db()
    db.execute(
        """
        DELETE FROM tags
        WHERE id NOT IN (
            SELECT DISTINCT tag_id
            FROM post_tags
        )
        """
    )


def get_post_by_id(post_id: int) -> Row | None:
    """Возвращает строку поста по идентификатору (для формы редактирования).

    Args:
        post_id: Идентификатор записи в таблице ``posts``.

    Returns:
        Строка ``sqlite3.Row`` с полями ``id``, ``title``, ``content``,
        ``category_id`` или ``None``, если пост не найден.
    """
    db = get_db()
    return db.execute(
        """
        SELECT id, title, content, category_id
        FROM posts
        WHERE id = ?
        """,
        (post_id,),
    ).fetchone()


def get_post_tag_names(post_id: int) -> list[str]:
    """Возвращает имена тегов, привязанных к посту (для поля формы).

    Args:
        post_id: Идентификатор поста.

    Returns:
        Список имён тегов, отсортированный по имени.
    """
    db = get_db()
    cursor = db.execute(
        """
        SELECT tags.name
        FROM post_tags
        JOIN tags ON post_tags.tag_id = tags.id
        WHERE post_tags.post_id = ?
        ORDER BY tags.name
        """,
        (post_id,),
    )
    return [str(row['name']) for row in cursor.fetchall()]


@bp.route('/posts/create', methods=['GET', 'POST'])
def create_post() -> str | Response:
    """Показ формы создания поста и сохранение новой записи в базе.

    Returns:
        HTML формы, редирект на страницу поста или ответ перенаправления.
    """
    categories = get_categories()

    if request.method == 'GET':
        return render_template(
            'post_form.html',
            categories=categories,
            errors=[],
            form_title='',
            form_content='',
            form_category_id='',
            form_tags='',
            page_title='Создать пост',
            form_action=url_for('main.create_post'),
            submit_label='Создать пост',
        )

    title = (request.form.get('title') or '').strip()
    content = (request.form.get('content') or '').strip()
    category_raw = (request.form.get('category_id') or '').strip()
    tags_raw = request.form.get('tags') or ''

    errors = validate_post_form(title, content)

    category_id: int | None = None
    if category_raw:
        try:
            parsed_category_id = int(category_raw)
        except ValueError:
            errors.append('Укажите корректную категорию.')
        else:
            if not category_exists(parsed_category_id):
                errors.append('Выбранная категория не найдена.')
            else:
                category_id = parsed_category_id

    tag_names = parse_tags(tags_raw)

    if errors:
        return render_template(
            'post_form.html',
            categories=categories,
            errors=errors,
            form_title=title,
            form_content=content,
            form_category_id=category_raw,
            form_tags=tags_raw,
            page_title='Создать пост',
            form_action=url_for('main.create_post'),
            submit_label='Создать пост',
        )

    db = get_db()
    try:
        cursor = db.execute(
            """
            INSERT INTO posts (title, content, category_id)
            VALUES (?, ?, ?)
            """,
            (title, content, category_id),
        )
        new_post_id = int(cursor.lastrowid)
        attach_tags_to_post(new_post_id, tag_names)
        db.commit()
    except Exception:
        db.rollback()
        raise

    flash('Пост успешно создан.', 'success')
    return redirect(url_for('main.post_detail', post_id=new_post_id))


@bp.route('/posts/<int:post_id>/edit', methods=['GET', 'POST'])
def edit_post(post_id: int) -> str | Response:
    """Показ формы редактирования поста и сохранение изменений в базе.

    Args:
        post_id: Идентификатор поста.

    Returns:
        HTML формы, редирект на страницу поста или ответ перенаправления.

    Raises:
        HTTPException: Если пост не найден (404).
    """
    post_row = get_post_by_id(post_id)
    if post_row is None:
        abort(404)

    categories = get_categories()

    if request.method == 'GET':
        category_id_val = post_row['category_id']
        form_category_id = (
            '' if category_id_val is None else str(int(category_id_val))
        )
        tag_names = get_post_tag_names(post_id)
        form_tags = ', '.join(tag_names)
        return render_template(
            'post_form.html',
            categories=categories,
            errors=[],
            form_title=post_row['title'],
            form_content=post_row['content'],
            form_category_id=form_category_id,
            form_tags=form_tags,
            page_title='Редактировать пост',
            form_action=url_for('main.edit_post', post_id=post_id),
            submit_label='Сохранить изменения',
        )

    title = (request.form.get('title') or '').strip()
    content = (request.form.get('content') or '').strip()
    category_raw = (request.form.get('category_id') or '').strip()
    tags_raw = request.form.get('tags') or ''

    errors = validate_post_form(title, content)

    category_id: int | None = None
    if category_raw:
        try:
            parsed_category_id = int(category_raw)
        except ValueError:
            errors.append('Укажите корректную категорию.')
        else:
            if not category_exists(parsed_category_id):
                errors.append('Выбранная категория не найдена.')
            else:
                category_id = parsed_category_id

    tag_names = parse_tags(tags_raw)

    if errors:
        return render_template(
            'post_form.html',
            categories=categories,
            errors=errors,
            form_title=title,
            form_content=content,
            form_category_id=category_raw,
            form_tags=tags_raw,
            page_title='Редактировать пост',
            form_action=url_for('main.edit_post', post_id=post_id),
            submit_label='Сохранить изменения',
        )

    db = get_db()
    try:
        db.execute(
            """
            UPDATE posts
            SET title = ?,
                content = ?,
                category_id = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (title, content, category_id, post_id),
        )
        db.execute('DELETE FROM post_tags WHERE post_id = ?', (post_id,))
        attach_tags_to_post(post_id, tag_names)
        cleanup_unused_tags()
        db.commit()
    except Exception:
        db.rollback()
        raise

    flash('Пост успешно обновлён.', 'success')
    return redirect(url_for('main.post_detail', post_id=post_id))


@bp.route('/posts/<int:post_id>/delete', methods=['POST'])
def delete_post(post_id: int) -> Response:
    """Удаляет пост из базы; связи ``post_tags`` снимаются через ON DELETE CASCADE.

    Args:
        post_id: Идентификатор поста в таблице ``posts``.

    Returns:
        Перенаправление на главную страницу.

    Raises:
        HTTPException: Если пост с указанным id не найден (404).
    """
    if get_post_by_id(post_id) is None:
        abort(404)

    db = get_db()
    try:
        db.execute('DELETE FROM posts WHERE id = ?', (post_id,))
        cleanup_unused_tags()
        db.commit()
    except Exception:
        db.rollback()
        raise

    flash('Пост удалён.', 'success')
    return redirect(url_for('main.index'))
