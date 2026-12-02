"""Shared paths and constants for Fossil Tracker."""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "Fossil Tracker"
PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parents[1]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB_PATH = DEFAULT_DATA_DIR / "fossiltracker.db"
DEFAULT_IMAGE_DIR = DEFAULT_DATA_DIR / "images"
DEFAULT_DOCUMENT_DIR = DEFAULT_DATA_DIR / "documents"
DEFAULT_EXPORT_DIR = DEFAULT_DATA_DIR / "export"
MIGRATIONS_PATH = PROJECT_ROOT / "migrations"
DEFAULT_READ_ONLY_DOMAINS = ("streamlit.app",)


def database_path() -> Path:
    """Return the configured database path.

    :return: Path from FOSSIL_TRACKER_DB or the default SQLite location.
    """
    return _configured_path("FOSSIL_TRACKER_DB", DEFAULT_DB_PATH)


def image_dir() -> Path:
    """Return the configured image storage directory.

    :return: Path from FOSSIL_TRACKER_IMAGES or the default image folder.
    """
    return _configured_path("FOSSIL_TRACKER_IMAGES", DEFAULT_IMAGE_DIR)


def document_dir() -> Path:
    """Return the configured document storage directory.

    :return: Path from FOSSIL_TRACKER_DOCUMENTS or the default document folder.
    """
    return _configured_path("FOSSIL_TRACKER_DOCUMENTS", DEFAULT_DOCUMENT_DIR)


def export_dir() -> Path:
    """Return the configured export directory.

    :return: Path from FOSSIL_TRACKER_EXPORT or the default export folder.
    """
    return _configured_path("FOSSIL_TRACKER_EXPORT", DEFAULT_EXPORT_DIR)


def read_only_domains() -> tuple[str, ...]:
    """Return domain suffixes that should run the application read-only.

    Set ``FOSSIL_TRACKER_READ_ONLY_DOMAINS`` to a comma-separated list to
    replace the defaults. A blank value retains the default list.
    """
    configured = os.environ.get("FOSSIL_TRACKER_READ_ONLY_DOMAINS", "")
    domains = configured.split(",") if configured.strip() else DEFAULT_READ_ONLY_DOMAINS
    return tuple(
        domain.strip().lower().lstrip(".") for domain in domains if domain.strip()
    )


def is_read_only_host(hostname: str | None) -> bool:
    """Return whether *hostname* matches a configured read-only domain suffix."""
    host = (hostname or "").split(":", 1)[0].strip().lower().rstrip(".")
    return any(
        host == domain or host.endswith(f".{domain}") for domain in read_only_domains()
    )


def _configured_path(environment_variable: str, default_path: Path) -> Path:
    """Resolve a path from an environment variable with a fallback.

    :param environment_variable: Environment variable name to inspect.
    :param default_path: Path to use when the variable is unset or blank.
    :return: Expanded configured path or the supplied default path.
    """
    configured_path = os.environ.get(environment_variable)
    if configured_path:
        return Path(configured_path).expanduser()

    return default_path
