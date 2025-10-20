"""Utility helpers shared across the project."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from . import constants

load_dotenv(constants.DOTENV_PATH, override=False)


@lru_cache(maxsize=1)
def load_config(path: Path | None = None) -> dict[str, Any]:
    """Load the JSON config once and cache the result."""

    config_path = path or constants.CONFIG_PATH
    with config_path.open("r", encoding="utf-8") as fp:
        return json.load(fp)


def get_env(name: str, default: str | None = None) -> str | None:
    """Read environment variables with an optional default."""

    return os.getenv(name, default)


def ensure_directory(path: Path) -> None:
    """Create directories if missing."""

    path.mkdir(parents=True, exist_ok=True)


def clamp(value: float, min_value: float, max_value: float) -> float:
    """Clamp ``value`` into the ``[min_value, max_value]`` interval."""

    return max(min_value, min(max_value, value))


def flatten(items: Iterable[Iterable[Any]]) -> list[Any]:
    """Flatten a two-dimensional iterable into a list."""

    return [subitem for item in items for subitem in item]


__all__ = [
    "load_config",
    "get_env",
    "ensure_directory",
    "clamp",
    "flatten",
]
