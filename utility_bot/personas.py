from __future__ import annotations

from typing import TYPE_CHECKING

import discord

if TYPE_CHECKING:
    from .bot import UtilityBot


PERSONAS = {
    "fun": ("🎉 ADLE Fun", "GIF interactions, games, and entertainment", 0xEB459E),
    "economy": ("🪙 ADLE Economy", "Coins, shop items, and member inventories", 0xF1C40F),
    "polls": ("📊 ADLE Polls", "Polls and voting results", 0x5865F2),
    "notifications": ("⏰ ADLE Notifications", "Reminders and scheduled announcements", 0x3498DB),
    "security": ("🛡️ ADLE Security", "Spam protection, bans, and anti-fraud logs", 0xED4245),
    "moderation": ("⚖️ ADLE Moderation", "Warnings, timeouts, kicks, and channel moderation", 0xE67E22),
    "welcome": ("🌟 ADLE Welcome", "Welcome and departure messages", 0x57F287),
    "suggestions": ("💡 ADLE Suggestions", "Suggestion submissions and community voting", 0xFEE75C),
    "roles": ("🎭 ADLE Roles", "Reaction role panels", 0x9B59B6),
    "news": ("📰 ADLE News", "Yahoo Taiwan stock market news", 0x6001D2),
    "proxy": ("🎙️ ADLE Proxy Speech", "Authorized proxy messages", 0x1ABC9C),
    "tools": ("🧰 ADLE Tools", "Server utilities", 0x57F287),
}


class PersonaManager:
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot
        self._cache: dict[tuple[int, int, str], discord.Webhook] = {}

    async def create(
        self, channel: discord.TextChannel, persona: str
    ) -> tuple[discord.Webhook, bool]:
        if persona not in PERSONAS:
            raise ValueError('Unknown identity type')
        key = (channel.guild.id, channel.id, persona)
        cached = self._cache.get(key)
        if cached is not None:
            return cached, False

        config = await self.bot.database.get_persona_webhook(*key)
        webhooks = await channel.webhooks()
        if config is not None:
            existing = discord.utils.get(webhooks, id=config.webhook_id)
            if existing is not None:
                self._cache[key] = existing
                return existing, False

        name = PERSONAS[persona][0]
        existing = discord.utils.find(
            lambda webhook: webhook.name == name and webhook.user == self.bot.user,
            webhooks,
        )
        if existing is None:
            existing = await channel.create_webhook(
                name=name,
                reason=f"Creating an ADLE {persona} The Webhook system is isolated",
            )
            created = True
        else:
            created = False
        await self.bot.database.set_persona_webhook(
            guild_id=channel.guild.id,
            channel_id=channel.id,
            persona=persona,
            webhook_id=existing.id,
        )
        self._cache[key] = existing
        return existing, created

    async def send(
        self,
        channel: discord.TextChannel,
        persona: str,
        *,
        content: str | None = None,
        embed: discord.Embed | None = None,
        fallback: bool = True,
        allowed_mentions: discord.AllowedMentions | None = None,
    ) -> discord.WebhookMessage | discord.Message | None:
        key = (channel.guild.id, channel.id, persona)
        webhook = self._cache.get(key)
        if webhook is None:
            config = await self.bot.database.get_persona_webhook(*key)
            if config is not None:
                try:
                    webhooks = await channel.webhooks()
                    webhook = discord.utils.get(webhooks, id=config.webhook_id)
                except (discord.Forbidden, discord.HTTPException):
                    webhook = None
                if webhook is not None:
                    self._cache[key] = webhook
        if webhook is not None:
            try:
                return await webhook.send(
                    content=content,
                    embed=embed,
                    wait=True,
                    allowed_mentions=allowed_mentions or discord.AllowedMentions.none(),
                )
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                self._cache.pop(key, None)
        if fallback:
            return await channel.send(
                content=content,
                embed=embed,
                allowed_mentions=allowed_mentions or discord.AllowedMentions.none(),
            )
        return None

    async def delete(self, channel: discord.TextChannel, persona: str) -> bool:
        key = (channel.guild.id, channel.id, persona)
        config = await self.bot.database.get_persona_webhook(*key)
        deleted = False
        if config is not None:
            try:
                webhooks = await channel.webhooks()
                webhook = discord.utils.get(webhooks, id=config.webhook_id)
                if webhook is not None:
                    await webhook.delete(reason=f"Remove the ADLE {persona} Webhook has separated himself.")
                    deleted = True
            except (discord.Forbidden, discord.HTTPException):
                pass
        stored = await self.bot.database.delete_persona_webhook(*key)
        self._cache.pop(key, None)
        return deleted or stored

    async def send_as(
        self,
        channel: discord.TextChannel,
        persona: str,
        *,
        username: str,
        avatar_url: str,
        embed: discord.Embed,
    ) -> discord.WebhookMessage | discord.Message | None:
        key = (channel.guild.id, channel.id, persona)
        webhook = self._cache.get(key)
        if webhook is None:
            config = await self.bot.database.get_persona_webhook(*key)
            if config is not None:
                try:
                    webhooks = await channel.webhooks()
                    webhook = discord.utils.get(webhooks, id=config.webhook_id)
                except (discord.Forbidden, discord.HTTPException):
                    webhook = None
                if webhook is not None:
                    self._cache[key] = webhook
        if webhook is not None:
            try:
                return await webhook.send(
                    embed=embed,
                    username=username[:80],
                    avatar_url=avatar_url,
                    wait=True,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                self._cache.pop(key, None)
        try:
            return await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        except (discord.Forbidden, discord.HTTPException):
            return None

    async def edit_message(
        self,
        channel: discord.TextChannel,
        persona: str,
        message_id: int,
        *,
        embed: discord.Embed,
    ) -> bool:
        key = (channel.guild.id, channel.id, persona)
        webhook = self._cache.get(key)
        if webhook is None:
            config = await self.bot.database.get_persona_webhook(*key)
            if config is not None:
                try:
                    webhooks = await channel.webhooks()
                    webhook = discord.utils.get(webhooks, id=config.webhook_id)
                except (discord.Forbidden, discord.HTTPException):
                    webhook = None
                if webhook is not None:
                    self._cache[key] = webhook
        if webhook is not None:
            try:
                await webhook.edit_message(message_id, embed=embed)
                return True
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                self._cache.pop(key, None)
        try:
            message = await channel.fetch_message(message_id)
            await message.edit(embed=embed)
            return True
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return False
