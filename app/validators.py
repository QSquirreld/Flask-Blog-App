"""Валидация полей формы поста и разбор строки тегов."""


def validate_post_form(title: str, content: str) -> list[str]:
    """Проверяет заголовок и текст поста на заполненность.

    Args:
        title: Заголовок поста (уже очищенный от крайних пробелов).
        content: Содержимое поста (уже очищенное от крайних пробелов).

    Returns:
        Список текстовых сообщений об ошибках.
    """
    errors: list[str] = []
    if not title:
        errors.append('Заголовок поста не может быть пустым.')
    if not content:
        errors.append('Текст поста не может быть пустым.')
    return errors


def parse_tags(tags_raw: str) -> list[str]:
    """Разбирает строку тегов через запятую в уникальный очищенный список.

    Пустые фрагменты отбрасываются. Дубликаты без учёта регистра удаляются,
    сохраняется написание первого вхождения.

    Args:
        tags_raw: Исходная строка из поля формы.

    Returns:
        Список уникальных непустых имён тегов в порядке первого появления.
    """
    parts = [part.strip() for part in tags_raw.split(',')]
    unique: list[str] = []
    seen_lower: set[str] = set()
    for part in parts:
        if not part:
            continue
        key = part.casefold()
        if key not in seen_lower:
            seen_lower.add(key)
            unique.append(part)
    return unique
