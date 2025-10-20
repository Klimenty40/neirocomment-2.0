"""Polling loop for new posts that triggers generation."""

from __future__ import annotations

import asyncio

from sqlmodel import select

from .generate import generate_variants, queue_variants
from .profile import load_channel_profile
from .store import (
    Post,
    create_db_and_tables,
    log_run,
    replace_comments,
    session_scope,
    upsert_channel,
    upsert_posts,
)
from .tg_client import TelegramClientWrapper
from .util import load_config


async def watch_channel(username: str, poll_seconds: int) -> None:
    create_db_and_tables()
    config = load_config()
    async with TelegramClientWrapper() as client:
        channel_info = await client.get_channel(username)
        with session_scope() as session:
            channel = upsert_channel(session, channel_info)
            if channel.id is None:
                raise ValueError("Channel must have persisted id")
            channel_id = channel.id
            msg_ids = session.exec(
                select(Post.msg_id).where(Post.channel_id == channel_id)
            ).all()
            last_seen = max(msg_ids) if msg_ids else None
        discussion = await client.get_linked_discussion(channel_info)
        if discussion is None:
            print("[watch] Нет обсуждения, генерация ограничена.")
        while True:
            posts = await client.get_recent_posts(
                channel_info, limit=config["limits"]["posts"]
            )
            max_seen = last_seen or 0
            new_posts = [
                post for post in posts if not last_seen or post.msg_id > last_seen
            ]
            if new_posts:
                new_posts.sort(key=lambda p: p.msg_id)
                for post_info in new_posts:
                    comments = []
                    if discussion is not None:
                        async for comment in client.iter_post_comments(
                            discussion, post_info.msg_id
                        ):
                            comments.append(comment)
                    with session_scope() as session:
                        channel = upsert_channel(session, channel_info)
                        if channel.id is None:
                            raise ValueError("Channel must have persisted id")
                        stored_post = upsert_posts(session, channel.id, [post_info])[0]
                        if stored_post.id is None:
                            raise ValueError("Post must have persisted id")
                        replace_comments(
                            session,
                            stored_post,
                            comments,
                            top_limit=config["limits"].get("top_comments_per_post", 3),
                        )
                        profile = load_channel_profile(session, channel.id)
                        patterns = profile.get("samples", [])
                        context = [comment.text for comment in comments[:3]]
                        variants = generate_variants(
                            post_info.text, profile or {}, context, patterns
                        )
                        if variants:
                            queue_variants(
                                session, channel.id, stored_post.id, variants
                            )
                            log_run(
                                session,
                                action="watch",
                                ok=True,
                                meta={
                                    "channel": channel.username,
                                    "post_id": post_info.msg_id,
                                    "generated": [variant.text for variant in variants],
                                },
                            )
                    max_seen = max(max_seen, post_info.msg_id)
            last_seen = max_seen
            await asyncio.sleep(poll_seconds)


__all__ = ["watch_channel"]
