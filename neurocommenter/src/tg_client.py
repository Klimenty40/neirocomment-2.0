"""Thin wrapper around Telethon to simplify usage in CLI flows."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from datetime import datetime

from telethon import TelegramClient, functions, types
from tenacity import retry, stop_after_attempt, wait_random_exponential

from .util import get_env


@dataclass
class ChannelInfo:
    id: int
    username: str
    title: str | None
    discussion_id: int | None


@dataclass
class PostInfo:
    msg_id: int
    date: datetime
    text: str
    views: int | None
    reactions: dict[str, int] | None


@dataclass
class CommentInfo:
    msg_id: int
    user_is_bot: bool
    date: datetime
    text: str
    reply_to_id: int | None
    reactions: dict[str, int] | None
    reactions_total: int


class TelegramClientWrapper:
    def __init__(self, session_name: str = "neurocommenter") -> None:
        api_id = get_env("API_ID")
        api_hash = get_env("API_HASH")
        if not api_id or not api_hash:
            raise RuntimeError("API_ID/API_HASH не заданы в .env")
        self.client = TelegramClient(session_name, int(api_id), api_hash)
        self.phone = get_env("TG_PHONE")

    async def __aenter__(self) -> TelegramClientWrapper:
        await self.ensure_connected()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.client.disconnect()

    async def ensure_connected(self) -> None:
        await self.client.connect()
        if not await self.client.is_user_authorized():
            if not self.phone:
                raise RuntimeError("TG_PHONE не задан — требуется user-сессия")
            print("[Telethon] Требуется код из Telegram. Проверьте приложение.")
            await self.client.send_code_request(self.phone)
            code = input("Введите код из Telegram: ")
            await self.client.sign_in(self.phone, code)

    @retry(
        wait=wait_random_exponential(multiplier=1, max=10), stop=stop_after_attempt(5)
    )
    async def get_channel(self, username: str) -> ChannelInfo:
        entity = await self.client.get_entity(username)
        if not isinstance(entity, types.Channel | types.Chat):
            raise RuntimeError("Не найден канал")
        discussion_id = None
        if isinstance(entity, types.Channel):
            full = await self.client(
                functions.channels.GetFullChannelRequest(channel=entity)
            )
            linked = (
                full.full_chat.linked_chat_id
                if getattr(full.full_chat, "linked_chat_id", None)
                else None
            )
            discussion_id = linked
        return ChannelInfo(
            id=entity.id,
            username=getattr(entity, "username", username),
            title=getattr(entity, "title", None),
            discussion_id=discussion_id,
        )

    async def get_linked_discussion(self, channel: ChannelInfo) -> object | None:
        if channel.discussion_id is None:
            return None
        return await self.client.get_entity(channel.discussion_id)

    async def get_recent_posts(
        self, channel: ChannelInfo, limit: int = 100
    ) -> list[PostInfo]:
        messages: list[PostInfo] = []
        async for message in self.client.iter_messages(channel.username, limit=limit):
            if not isinstance(message, types.Message) or message.message is None:
                continue
            reactions = None
            if message.reactions:
                reactions = {
                    getattr(reaction.reaction, "emoticon", "?"): reaction.count
                    for reaction in message.reactions.results
                }
            messages.append(
                PostInfo(
                    msg_id=message.id,
                    date=message.date,
                    text=message.message,
                    views=message.views,
                    reactions=reactions,
                )
            )
        return list(reversed(messages))

    async def get_post(self, channel_username: str, msg_id: int) -> PostInfo | None:
        message = await self.client.get_messages(channel_username, ids=msg_id)
        if (
            not message
            or not isinstance(message, types.Message)
            or message.message is None
        ):
            return None
        reactions = None
        if message.reactions:
            reactions = {
                getattr(reaction.reaction, "emoticon", "?"): reaction.count
                for reaction in message.reactions.results
            }
        return PostInfo(
            msg_id=message.id,
            date=message.date,
            text=message.message,
            views=message.views,
            reactions=reactions,
        )

    async def iter_post_comments(
        self, discussion_peer, post_msg_id: int
    ) -> AsyncGenerator[CommentInfo, None]:
        async for comment in self.client.iter_messages(
            entity=discussion_peer,
            reply_to=post_msg_id,
        ):
            if not isinstance(comment, types.Message) or comment.message is None:
                continue
            reactions = None
            total = 0
            if comment.reactions:
                reactions = {
                    getattr(reaction.reaction, "emoticon", "?"): reaction.count
                    for reaction in comment.reactions.results
                }
                total = sum(reactions.values())
            yield CommentInfo(
                msg_id=comment.id,
                user_is_bot=bool(getattr(comment.sender, "bot", False)),
                date=comment.date,
                text=comment.message,
                reply_to_id=getattr(comment, "reply_to_msg_id", None),
                reactions=reactions,
                reactions_total=total,
            )

    @retry(
        wait=wait_random_exponential(multiplier=1, max=8), stop=stop_after_attempt(5)
    )
    async def post_comment(self, discussion_peer, post_msg_id: int, text: str) -> int:
        message = await self.client.send_message(
            entity=discussion_peer, message=text, reply_to=post_msg_id
        )
        return int(message.id)

    async def edit_comment(self, discussion_peer, msg_id: int, text: str) -> None:
        await self.client.edit_message(
            entity=discussion_peer, message=msg_id, text=text
        )


async def get_channel(username: str) -> ChannelInfo:
    async with TelegramClientWrapper() as client:
        return await client.get_channel(username)


__all__ = [
    "TelegramClientWrapper",
    "ChannelInfo",
    "PostInfo",
    "CommentInfo",
    "get_channel",
]
