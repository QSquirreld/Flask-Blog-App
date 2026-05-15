"""Пакет приложения Flask-блога."""

import os
from typing import Any, Dict, Optional

from flask import Flask

from app.db import close_db
from app.routes import bp as main_bp


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    """Создаёт и настраивает экземпляр Flask-приложения.

    Args:
        test_config: Переопределения конфигурации (например, для тестов).

    Returns:
        Настроенное приложение Flask.
    """
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get('SECRET_KEY', 'dev-change-me'),
        DATABASE=os.path.join(app.instance_path, 'blog.db'),
    )

    if test_config is not None:
        app.config.from_mapping(test_config)

    try:
        os.makedirs(app.instance_path)
    except OSError:
        pass

    app.register_blueprint(main_bp)
    app.teardown_appcontext(close_db)

    return app
