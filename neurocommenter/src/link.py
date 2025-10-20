"""Helpers to compose redirect links for click tracking."""

from __future__ import annotations

from urllib.parse import urlencode

from .util import get_env


def build_redirect_url(
    channel_username: str, post_id: int, outbox_id: int | None = None
) -> str:
    base = get_env("REDIRECT_BASE_URL")
    if not base:
        return f"https://t.me/{channel_username}/{post_id}"
    params = {"c": channel_username, "p": post_id}
    if outbox_id is not None:
        params["v"] = outbox_id
    query = urlencode(params)
    return f"{base}?{query}"


def build_signature(
    channel_username: str, post_id: int, outbox_id: int | None = None
) -> str:
    url = build_redirect_url(channel_username, post_id, outbox_id)
    return f"подробнее здесь: {url}"


__all__ = ["build_redirect_url", "build_signature"]
