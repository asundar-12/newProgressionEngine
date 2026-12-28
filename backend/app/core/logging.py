import logging
import logging.config

from app.core.config import get_settings


def configure_logging() -> None:
    """
    Configure structured logging for the application.

    - Root logger uses the level from settings (default INFO).
    - A dedicated 'claude_api' logger captures all Claude API requests and
      responses — this can be redirected to a separate handler or file.
    - SQLAlchemy echo is controlled by settings.debug; we don't duplicate it here.
    """
    settings = get_settings()
    level = settings.log_level.upper()

    logging.config.dictConfig({
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {
                "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                "datefmt": "%Y-%m-%dT%H:%M:%S",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "standard",
                "stream": "ext://sys.stdout",
            },
        },
        "loggers": {
            # Root — catches everything not explicitly named below
            "": {
                "handlers": ["console"],
                "level": level,
                "propagate": False,
            },
            # Progression engine — useful at DEBUG for rule trace
            "app.services.progression": {
                "handlers": ["console"],
                "level": level,
                "propagate": False,
            },
            # Claude API calls logged at their own level so they can be
            # redirected independently (e.g. to a separate audit sink).
            "app.services.explanation": {
                "handlers": ["console"],
                "level": "DEBUG",
                "propagate": False,
            },
            # Suppress noisy third-party loggers in production
            "uvicorn.access": {
                "handlers": ["console"],
                "level": "WARNING" if not settings.debug else "INFO",
                "propagate": False,
            },
        },
    })
