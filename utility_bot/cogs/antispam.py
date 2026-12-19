from __future__ import annotations

import asyncio
import hashlib
import re
from collections import defaultdict, deque
from time import monotonic

import discord
from discord.ext import commands


REPEAT_LIMIT = 10
WINDOW_SECONDS = 60
_REPEATED_CHARACTER = re.compile(r"(.)\1{9,}", re.DOTALL)
_REPEATED_WORD = re.compile(r"(?:^|\s)(\S+)(?:\s+\1){9,}(?:\s|$)", re.IGNORECASE)


def normalize_content(content: str) -> str:

    return " ".join(content.casefold().split())


def contains_inline_flood(content: str) -> bool:

    normalized = normalize_content(content)
    return bool(_REPEATED_CHARACTER.search(normalized) or _REPEATED_WORD.search(normalized))


class AntiSpam(commands.Cog):


    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._messages: dict[tuple[int, int, int, str], deque[tuple[float, discord.Message]]] = defaultdict(deque)
        self._lock = asyncio.Lock()
        self._events_seen = 0

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if self.bot.settings.maintenance_mode:
            return
        if message.author.bot or message.guild is None or not message.content:
            return

        normalized = normalize_content(message.content)
        if not normalized:
            return

        if contains_inline_flood(normalized):
            await self._rollback(message, [message])
            return

        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        key = (message.guild.id, message.channel.id, message.author.id, digest)
        now = monotonic()

        async with self._lock:
            bucket = self._messages[key]
            while bucket and now - bucket[0][0] > WINDOW_SECONDS:
                bucket.popleft()
            bucket.append((now, message))
            self._events_seen += 1

            if self._events_seen % 100 == 0:
                self._discard_expired(now)

            if len(bucket) < REPEAT_LIMIT:
                return

            repeated_messages = [entry[1] for entry in bucket]
            del self._messages[key]

        await self._rollback(message, repeated_messages)

    def _discard_expired(self, now: float) -> None:
        expired_keys: list[tuple[int, int, int, str]] = []
        for key, bucket in self._messages.items():
            while bucket and now - bucket[0][0] > WINDOW_SECONDS:
                bucket.popleft()
            if not bucket:
                expired_keys.append(key)
        for key in expired_keys:
            del self._messages[key]

    async def _rollback(self, trigger: discord.Message, messages: list[discord.Message]) -> None:
        try:
            delete_messages = getattr(trigger.channel, "delete_messages", None)
            if delete_messages is not None and len(messages) > 1:
                await delete_messages(messages)
            else:
                await asyncio.gather(*(message.delete() for message in messages))
        except discord.Forbidden:
            await self._send_permission_warning(trigger)
            return
        except (discord.NotFound, discord.HTTPException):

            pass

        try:
            await trigger.channel.send(
                f"🛡️ **[ADLE Anti-spam]** Immediately rollback <@ mentioned spam messages.{trigger.author.id}> "
                f"(USER_ID: `{trigger.author.id}⚠️ **[ADLE Anti-spam]** Spam detected, but the Bot lacks \'Manage Messages\' permission to rollback."
            )
        except (discord.Forbidden, discord.HTTPException):
            pass

    @staticmethod
    async def _send_permission_warning(trigger: discord.Message) -> None:
        try:
            await trigger.channel.send(
                "❌ Do not type here!']"
            )
        except (discord.Forbidden, discord.HTTPException):
            pass


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AntiSpam(bot))
