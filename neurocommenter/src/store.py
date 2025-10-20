"""Persistence layer built on top of SQLModel."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from sqlalchemy import Index
from sqlmodel import Field, Session, SQLModel, create_engine, select

from .constants import DEFAULT_DB_PATH
from .util import ensure_directory


class Channel(SQLModel, table=True):  # type: ignore[call-arg]
    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    title: str | None = Field(default=None)
    discussion_id: int | None = Field(default=None, index=True)
    updated_at: datetime = Field(default_factory=datetime.utcnow, nullable=False)


class Post(SQLModel, table=True):  # type: ignore[call-arg]
    __table_args__ = (
        Index("ix_posts_channel_msg", "channel_id", "msg_id", unique=True),
    )

    id: int | None = Field(default=None, primary_key=True)
    channel_id: int = Field(foreign_key="channel.id", nullable=False, index=True)
    msg_id: int = Field(nullable=False)
    date: datetime = Field(nullable=False)
    text: str = Field(nullable=False)
    views: int | None = Field(default=None)
    reactions_json: str | None = Field(default=None)


class Comment(SQLModel, table=True):  # type: ignore[call-arg]
    __table_args__ = (
        Index("ix_comments_post", "post_id"),
        Index("ix_comments_reactions_total", "reactions_total"),
    )

    id: int | None = Field(default=None, primary_key=True)
    post_id: int = Field(foreign_key="post.id", nullable=False)
    msg_id: int = Field(nullable=False)
    user_is_bot: bool = Field(default=False, nullable=False)
    date: datetime = Field(nullable=False)
    text: str = Field(nullable=False)
    reply_to_id: int | None = Field(default=None)
    reactions_json: str | None = Field(default=None)
    reactions_total: int = Field(default=0, nullable=False)
    is_top: bool = Field(default=False, nullable=False)


class Pattern(SQLModel, table=True):  # type: ignore[call-arg]
    id: int | None = Field(default=None, primary_key=True)
    channel_id: int = Field(foreign_key="channel.id", nullable=False, index=True)
    kind: str = Field(nullable=False, index=True)
    payload_json: str = Field(nullable=False)
    score: float | None = Field(default=None)


class Run(SQLModel, table=True):  # type: ignore[call-arg]
    id: int | None = Field(default=None, primary_key=True)
    ts: datetime = Field(default_factory=datetime.utcnow, nullable=False, index=True)
    action: str = Field(nullable=False, index=True)
    ok: bool = Field(default=True, nullable=False)
    meta_json: str | None = Field(default=None)


class Outbox(SQLModel, table=True):  # type: ignore[call-arg]
    id: int | None = Field(default=None, primary_key=True)
    channel_id: int = Field(foreign_key="channel.id", nullable=False, index=True)
    post_id: int = Field(foreign_key="post.id", nullable=False, index=True)
    generated_text: str = Field(nullable=False)
    status: str = Field(nullable=False, index=True)
    link_used: str | None = Field(default=None)
    meta_json: str | None = Field(default=None)


_ENGINE = None


def get_engine(db_path: str | Path | None = None):
    """Return a cached SQLModel engine."""

    global _ENGINE
    if _ENGINE is not None:
        return _ENGINE

    target_path = Path(db_path) if db_path else DEFAULT_DB_PATH
    ensure_directory(target_path.parent)
    _ENGINE = create_engine(
        f"sqlite:///{target_path}",
        echo=False,
        connect_args={"check_same_thread": False},
    )
    return _ENGINE


def create_db_and_tables() -> None:
    """Create database tables if they do not exist."""

    engine = get_engine()
    SQLModel.metadata.create_all(engine)


@contextmanager
def session_scope() -> Iterator[Session]:
    """Provide a transactional scope around a series of operations."""

    engine = get_engine()
    with Session(engine) as session:
        yield session


__all__ = [
    "Channel",
    "Post",
    "Comment",
    "Pattern",
    "Run",
    "Outbox",
    "get_engine",
    "create_db_and_tables",
    "session_scope",
]


def get_channel_by_username(session: Session, username: str) -> Channel | None:
    return session.exec(select(Channel).where(Channel.username == username)).first()


def upsert_channel(session: Session, info) -> Channel:
    channel = get_channel_by_username(session, info.username)
    if channel is None:
        channel = Channel(
            username=info.username,
            title=info.title,
            discussion_id=info.discussion_id,
            updated_at=datetime.utcnow(),
        )
        session.add(channel)
        session.commit()
        session.refresh(channel)
    else:
        channel.title = info.title
        channel.discussion_id = info.discussion_id
        channel.updated_at = datetime.utcnow()
        session.add(channel)
        session.commit()
    return channel


def upsert_posts(session: Session, channel_id: int, posts: Sequence) -> list[Post]:
    stored: list[Post] = []
    for info in posts:
        existing = session.exec(
            select(Post).where(
                Post.channel_id == channel_id, Post.msg_id == info.msg_id
            )
        ).first()
        if existing:
            existing.date = info.date
            existing.text = info.text or ""
            existing.views = info.views
            existing.reactions_json = json_dumps(info.reactions)
            post = existing
        else:
            post = Post(
                channel_id=channel_id,
                msg_id=info.msg_id,
                date=info.date,
                text=info.text or "",
                views=info.views,
                reactions_json=json_dumps(info.reactions),
            )
            session.add(post)
        stored.append(post)
    session.commit()
    return stored


def replace_comments(
    session: Session, post: Post, comments: Sequence, top_limit: int = 3
) -> None:
    existing = session.exec(select(Comment).where(Comment.post_id == post.id)).all()
    for item in existing:
        session.delete(item)
    session.commit()
    ordered = sorted(comments, key=lambda c: c.reactions_total, reverse=True)
    top_ids = {comment.msg_id for comment in ordered[:top_limit]}
    for comment in comments:
        session.add(
            Comment(
                post_id=post.id,
                msg_id=comment.msg_id,
                user_is_bot=comment.user_is_bot,
                date=comment.date,
                text=comment.text or "",
                reply_to_id=comment.reply_to_id,
                reactions_json=json_dumps(comment.reactions),
                reactions_total=comment.reactions_total,
                is_top=comment.msg_id in top_ids,
            )
        )
    session.commit()


def log_run(session: Session, action: str, ok: bool, meta: dict | None = None) -> Run:
    run = Run(action=action, ok=ok, meta_json=json_dumps(meta))
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def json_dumps(data) -> str | None:
    import json

    if data is None:
        return None
    return json.dumps(data, ensure_ascii=False)


__all__ += [
    "get_channel_by_username",
    "upsert_channel",
    "upsert_posts",
    "replace_comments",
    "log_run",
]
