"""Build and persist channel communication profiles."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import true
from sqlmodel import Session, select

from . import analyze
from .store import Channel, Comment, Pattern, Post

PROFILE_KIND = "channel_profile"


def collect_top_comments(
    session: Session, channel_id: int, limit: int = 300
) -> list[Comment]:
    post_ids = [
        post_id
        for post_id in session.exec(
            select(Post.id).where(Post.channel_id == channel_id)
        )
        if post_id is not None
    ]
    if not post_ids:
        return []
    comments: list[Comment] = []
    for post_id in post_ids:
        comments.extend(
            session.exec(
                select(Comment).where(
                    Comment.post_id == post_id, Comment.is_top == true()
                )
            ).all()
        )
    sorted_comments = sorted(comments, key=lambda c: c.reactions_total, reverse=True)
    return sorted_comments[:limit]


def summarise_comments(texts: Sequence[str]) -> dict[str, Any]:
    df = analyze.comments_to_dataframe(texts)
    if df.empty:
        return {
            "length": {"median": 0, "q1": 0, "q3": 0},
            "emoji": {"density_mean": 0, "top": []},
            "tone_mix": {"positive": 0.0, "neutral": 0.0, "negative": 0.0},
            "constructs": [],
            "topics": {},
            "anti_patterns": ["не хватает данных"],
            "samples": [],
        }

    q1 = float(df["word_count"].quantile(0.25))
    q3 = float(df["word_count"].quantile(0.75))
    median = float(df["word_count"].median())

    emojis = analyze.emoji_frequency(texts)
    top_emojis = [
        {"emoji": emoji, "count": count} for emoji, count in emojis.most_common(5)
    ]
    tone_mix = analyze.tone_distribution(df)

    vectorizer, matrix = analyze.build_tfidf(df["clean_text"].tolist())
    constructs = analyze.top_phrases(vectorizer, matrix, top_k=15)
    labels, _ = analyze.cluster_texts(matrix)

    topics: dict[str, list[str]] = {}
    for label in sorted(set(labels)):
        mask = labels == label
        indices = np.where(mask)[0]
        if not len(indices):
            topics[str(label)] = []
            continue
        cluster_matrix = matrix[indices]
        topics[str(label)] = analyze.top_phrases(vectorizer, cluster_matrix, top_k=6)

    anti_patterns = detect_antipatterns(df)

    density_mean = float(df["emoji_density"].fillna(0).mean())

    return {
        "length": {"median": median, "q1": q1, "q3": q3},
        "emoji": {
            "density_mean": density_mean,
            "top": top_emojis,
        },
        "tone_mix": tone_mix,
        "constructs": constructs,
        "topics": topics,
        "anti_patterns": anti_patterns,
        "samples": df["text"].head(5).tolist(),
    }


def detect_antipatterns(df: pd.DataFrame) -> list[str]:
    issues: list[str] = []
    if df.empty:
        return issues
    long_ratio = float((df["word_count"] > 60).mean())
    if long_ratio > 0.2:
        issues.append("слишком длинные ответы")
    if float((df["exclamations"] > 3).mean()) > 0.1:
        issues.append("агрессивные призывы")
    if float((df["emoji_count"] == 0).mean()) > 0.7:
        issues.append("не хватает эмодзи")
    if not issues:
        issues.append("замечаний нет")
    return issues


def store_profile(session: Session, channel_id: int, profile: dict[str, Any]) -> None:
    existing = session.exec(
        select(Pattern).where(
            Pattern.channel_id == channel_id, Pattern.kind == PROFILE_KIND
        )
    ).all()
    for row in existing:
        session.delete(row)
    session.add(
        Pattern(
            channel_id=channel_id,
            kind=PROFILE_KIND,
            payload_json=json.dumps(profile, ensure_ascii=False),
            score=None,
        )
    )
    session.commit()


def build_and_store_profile(
    session: Session, channel: Channel, comments: Sequence[Comment]
) -> dict[str, Any]:
    texts = [comment.text for comment in comments if comment.text]
    profile = summarise_comments(texts)
    profile.update(
        {
            "channel": {
                "username": channel.username,
                "title": channel.title,
                "samples_used": len(texts),
            }
        }
    )
    if channel.id is None:
        raise ValueError("Channel must have persisted id")
    store_profile(session, channel.id, profile)
    return profile


def load_channel_profile(session: Session, channel_id: int) -> dict[str, Any]:
    record = session.exec(
        select(Pattern).where(
            Pattern.channel_id == channel_id, Pattern.kind == PROFILE_KIND
        )
    ).first()
    if not record:
        return {}
    return json.loads(record.payload_json)


__all__ = [
    "collect_top_comments",
    "summarise_comments",
    "store_profile",
    "build_and_store_profile",
    "load_channel_profile",
]
