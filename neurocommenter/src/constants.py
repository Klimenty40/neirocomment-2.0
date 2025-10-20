"""Project-wide constants and configuration helpers."""

from __future__ import annotations

from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent
DATA_DIR = PROJECT_ROOT
DEFAULT_DB_PATH = DATA_DIR / "neurocommenter.sqlite3"
CONFIG_PATH = PROJECT_ROOT / "config.json"
DOTENV_PATH = PROJECT_ROOT / ".env"

__all__ = [
    "PACKAGE_ROOT",
    "PROJECT_ROOT",
    "DATA_DIR",
    "DEFAULT_DB_PATH",
    "CONFIG_PATH",
    "DOTENV_PATH",
]
