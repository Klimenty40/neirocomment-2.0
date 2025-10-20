"""Command line interface for the Neurocommenter MVP."""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
from collections import Counter
from datetime import datetime, timedelta

from sqlmodel import select

from .generate import generate_variants
from .profile import build_and_store_profile, collect_top_comments, load_channel_profile
from .store import (
    Channel,
    Comment,
    Outbox,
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
from .watch import watch_channel


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Neurocommenter CLI")
    subparsers = parser.add_subparsers(dest="command")

    fetch_parser = subparsers.add_parser("fetch", help="Fetch posts and comments")
    fetch_parser.add_argument("--channel", required=True)
    fetch_parser.add_argument("--limit", type=int, default=None)

    profile_parser = subparsers.add_parser("profile", help="Build channel profile")
    profile_parser.add_argument("--channel", required=True)

    watch_parser = subparsers.add_parser("watch", help="Watch channel for new posts")
    watch_parser.add_argument("--channel", required=True)
    watch_parser.add_argument("--poll", type=int, default=None)

    post_parser = subparsers.add_parser("post", help="Post queued comments")
    post_parser.add_argument("--channel", required=True)

    stats_parser = subparsers.add_parser("stats", help="Show recent stats")
    stats_parser.add_argument("--hours", type=int, default=24)

    dryrun_parser = subparsers.add_parser(
        "dryrun", help="Generate comments without posting"
    )
    dryrun_parser.add_argument("--channel", required=True)
    dryrun_parser.add_argument("--post-id", type=int, required=True)

    return parser.parse_args(argv)


async def cmd_fetch(args: argparse.Namespace) -> None:
    config = load_config()
    limit = args.limit or config["limits"].get("posts", 100)
    create_db_and_tables()
    async with TelegramClientWrapper() as client:
        channel_info = await client.get_channel(args.channel)
        discussion = await client.get_linked_discussion(channel_info)
        posts = await client.get_recent_posts(channel_info, limit=limit)
        bundled = []
        total_comments = 0
        if discussion is not None:
            for post in posts:
                comments = []
                async for comment in client.iter_post_comments(discussion, post.msg_id):
                    comments.append(comment)
                total_comments += len(comments)
                bundled.append((post, comments))
        else:
            bundled = [(post, []) for post in posts]
            print(
                "[fetch] Нет обсуждения для этого канала — комментарии не загружаются."
            )
        with session_scope() as session:
            channel = upsert_channel(session, channel_info)
            if channel.id is None:
                raise ValueError("Channel must have persisted id")
            stored_posts = upsert_posts(
                session, channel.id, [post for post, _ in bundled]
            )
            for (_post_info, comments), stored_post in zip(
                bundled, stored_posts, strict=False
            ):
                if stored_post.id is None:
                    raise ValueError("Post must have persisted id")
                replace_comments(
                    session,
                    stored_post,
                    comments,
                    top_limit=config["limits"].get("top_comments_per_post", 3),
                )
            log_run(
                session,
                action="fetch",
                ok=True,
                meta={
                    "posts": len(posts),
                    "comments": total_comments,
                    "channel": channel.username,
                },
            )
        print(f"Загружено постов: {len(posts)}, комментариев: {total_comments}")


def cmd_profile(args: argparse.Namespace) -> None:
    create_db_and_tables()
    with session_scope() as session:
        channel = session.exec(
            select(Channel).where(Channel.username == args.channel)
        ).first()
        if not channel:
            print("Канал не найден в базе. Сначала выполните fetch.")
            return
        if channel.id is None:
            raise ValueError("Channel must have persisted id")
        comments = collect_top_comments(session, channel.id)
        profile = build_and_store_profile(session, channel, comments)
    print(json.dumps(profile, ensure_ascii=False, indent=2))


async def cmd_dryrun(args: argparse.Namespace) -> None:
    config = load_config()
    create_db_and_tables()
    async with TelegramClientWrapper() as client:
        channel_info = await client.get_channel(args.channel)
        discussion = await client.get_linked_discussion(channel_info)
        with session_scope() as session:
            channel = upsert_channel(session, channel_info)
            if channel.id is None:
                raise ValueError("Channel must have persisted id")
            post = session.exec(
                select(Post).where(
                    Post.channel_id == channel.id, Post.msg_id == args.post_id
                )
            ).first()
            if post and post.id is not None:
                comments = list(
                    session.exec(
                        select(Comment).where(Comment.post_id == post.id)
                    ).all()
                )
            else:
                comments = []
            profile = load_channel_profile(session, channel.id)
        post_text = post.text if post else ""
        if not post or not comments:
            post_info = await client.get_post(channel_info.username, args.post_id)
            if not post_info:
                print("Не удалось получить пост из Telegram.")
                return
            post_text = post_info.text
            comment_objs = []
            if discussion is not None:
                async for comment in client.iter_post_comments(
                    discussion, args.post_id
                ):
                    comment_objs.append(comment)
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
                    comment_objs,
                    top_limit=config["limits"].get("top_comments_per_post", 3),
                )
                comments = list(
                    session.exec(
                        select(Comment).where(Comment.post_id == stored_post.id)
                    ).all()
                )
                comments.sort(key=lambda item: item.reactions_total, reverse=True)
                profile = load_channel_profile(session, channel.id)
        context = [comment.text for comment in comments[:3]]
        patterns = profile.get("samples", []) if profile else []
        variants = generate_variants(post_text, profile or {}, context, patterns)
        for idx, variant in enumerate(variants, 1):
            print(f"[{idx}] {variant.text} (score={variant.score})")


async def cmd_watch(args: argparse.Namespace) -> None:
    config = load_config()
    poll = args.poll or config.get("watch_poll_seconds", 90)
    await watch_channel(args.channel, poll)


async def cmd_post(args: argparse.Namespace) -> None:
    config = load_config()
    tempo = config.get("tempo", {"X": 3, "Y_seconds": [25, 60], "Z_minutes": 15})
    create_db_and_tables()
    async with TelegramClientWrapper() as client:
        channel_info = await client.get_channel(args.channel)
        discussion = await client.get_linked_discussion(channel_info)
        if discussion is None:
            print("Нет обсуждения — постинг невозможен.")
            return
        batch_count = 0
        while True:
            with session_scope() as session:
                channel = upsert_channel(session, channel_info)
                if channel.id is None:
                    raise ValueError("Channel must have persisted id")
                rows = list(
                    session.exec(
                        select(Outbox).where(
                            Outbox.channel_id == channel.id, Outbox.status == "queued"
                        )
                    ).all()
                )
                rows.sort(key=lambda item: item.id or 0)
            if not rows:
                print("Очередь пуста.")
                return
            for outbox in rows:
                with session_scope() as session:
                    post = session.get(Post, outbox.post_id)
                if post is None:
                    continue
                delay = random.uniform(*tempo.get("Y_seconds", [25, 60]))
                await asyncio.sleep(delay)
                message_id = await client.post_comment(
                    discussion, post.msg_id, outbox.generated_text
                )
                edit_applied = False
                if random.random() < 0.3:
                    await asyncio.sleep(random.uniform(10, 40))
                    tweak = random.choice(["😉", "✨", "кстати"])
                    new_text = f"{outbox.generated_text} {tweak}".strip()
                    await client.edit_comment(discussion, message_id, new_text)
                    edit_applied = True
                with session_scope() as session:
                    entry = session.get(Outbox, outbox.id)
                    if entry:
                        entry.status = "sent"
                        meta = {"message_id": message_id, "edited": edit_applied}
                        entry.meta_json = json.dumps(meta, ensure_ascii=False)
                        session.add(entry)
                        log_run(
                            session,
                            action="post",
                            ok=True,
                            meta={
                                "outbox_id": outbox.id,
                                "post_msg_id": post.msg_id,
                                "edited": edit_applied,
                            },
                        )
                        session.commit()
                batch_count += 1
                if batch_count >= tempo.get("X", 3):
                    pause = tempo.get("Z_minutes", 15)
                    jitter = random.uniform(-2, 2)
                    sleep_for = max(1, (pause + jitter) * 60)
                    print(f"Пауза после серии: {sleep_for:.0f} сек")
                    await asyncio.sleep(sleep_for)
                    batch_count = 0


def cmd_stats(args: argparse.Namespace) -> None:
    create_db_and_tables()
    config = load_config()
    horizon = datetime.utcnow() - timedelta(hours=args.hours)
    with session_scope() as session:
        posts_count = session.exec(select(Post).where(Post.date >= horizon)).all()
        generated = session.exec(select(Outbox)).all()
        sent = [item for item in generated if item.status == "sent"]
        avg_length = sum(len(item.generated_text.split()) for item in generated) / max(
            len(generated), 1
        )
        emoji_counter: Counter[str] = Counter()
        whitelist = config.get("emoji_whitelist", [])
        for item in generated:
            emoji_counter.update(ch for ch in item.generated_text if ch in whitelist)
        print(f"Постов за период: {len(posts_count)}")
        print(f"Сгенерировано комментариев: {len(generated)}")
        print(f"Отправлено комментариев: {len(sent)}")
        print(f"Средняя длина: {avg_length:.1f} слов")
        top_emoji = ", ".join(
            f"{emoji}:{count}" for emoji, count in emoji_counter.most_common(5)
        )
        print(f"Топ эмодзи: {top_emoji or 'нет данных'}")
        sample_url = "https://yourdomain.com/tg?c=<channel>&p=<post_id>&v=<outbox_id>"
        print(f"Шаблон ссылки редиректа: {sample_url}")


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv or sys.argv[1:])
    if not args.command:
        print("Используйте --help для списка команд.")
        return
    if args.command == "fetch":
        asyncio.run(cmd_fetch(args))
    elif args.command == "profile":
        cmd_profile(args)
    elif args.command == "watch":
        asyncio.run(cmd_watch(args))
    elif args.command == "post":
        asyncio.run(cmd_post(args))
    elif args.command == "stats":
        cmd_stats(args)
    elif args.command == "dryrun":
        asyncio.run(cmd_dryrun(args))
    else:
        print("Неизвестная команда")


if __name__ == "__main__":
    main()
