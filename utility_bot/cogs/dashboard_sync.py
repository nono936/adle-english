from __future__ import annotations

import logging
from typing import Any

import aiohttp
import discord
from discord.ext import commands, tasks

from ..bot import UtilityBot
from ..database import AutoBanConfig, GlobalProtectionConfig, SuggestionConfig
from .auto_ban import TRAP_CHANNEL_NAME, TRAP_CHANNEL_TOPIC


log = logging.getLogger(__name__)

GENERIC_FEATURES = {
    "fun",
    "games",
    "economy",
    "polls",
    "notifications",
    "moderation",
    "proxy_speech",
    "personas",
    "role_panels",
    "tools",
}


class DashboardSync(commands.Cog):


    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot
        self.session: aiohttp.ClientSession | None = None

    async def cog_load(self) -> None:
        if not self.bot.settings.dashboard_url or not self.bot.settings.dashboard_sync_secret:
            log.info('ADLE controls are not synchronized, they are a bit of a background synchronization')
            return
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=25),
            headers={
                "Authorization": f"Bearer {self.bot.settings.dashboard_sync_secret}",
                "User-Agent": "ADLEUtilityBot/DashboardSync",
            },
        )
        self.sync_dashboard.start()

    async def cog_unload(self) -> None:
        if self.sync_dashboard.is_running():
            self.sync_dashboard.cancel()
        if self.session is not None:
            await self.session.close()

    async def _request(
        self, method: str, path: str, *, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if self.session is None:
            raise RuntimeError('Controller sync has not yet been initialized')
        url = f"{self.bot.settings.dashboard_url}{path}"
        async with self.session.request(method, url, json=payload) as response:
            body = await response.json(content_type=None)
            if response.status >= 400:
                raise RuntimeError(f"Control Panel API {response.status}: {body}")
            if not isinstance(body, dict):
                raise RuntimeError('Control Panel API responds to a format error')
            return body

    def _guild_payload(self, guild: discord.Guild) -> dict[str, Any]:
        channels = [
            {
                "id": str(channel.id),
                "name": channel.name,
                "kind": "text",
                "position": channel.position,
            }
            for channel in guild.text_channels
        ]
        roles = [
            {
                "id": str(role.id),
                "name": role.name,
                "color": role.color.value,
                "position": role.position,
                "managed": role.managed,
            }
            for role in guild.roles
            if not role.is_default()
        ]
        return {
            "id": str(guild.id),
            "name": guild.name,
            "icon": str(guild.icon.url) if guild.icon else None,
            "channels": channels,
            "roles": roles,
        }

    @tasks.loop(seconds=15)
    async def sync_dashboard(self) -> None:
        try:
            await self._request(
                "POST",
                "/api/bot/sync",
                payload={"guilds": [self._guild_payload(guild) for guild in self.bot.guilds]},
            )
            response = await self._request("GET", "/api/bot/actions?limit=50")
            for action in response.get("actions", []):
                await self._handle_action(action)
        except (aiohttp.ClientError, TimeoutError, RuntimeError) as exc:
            log.warning('The ADLE controller failed to synchronize:%s', exc)

    @sync_dashboard.before_loop
    async def before_dashboard_sync(self) -> None:
        await self.bot.wait_until_ready()

    async def _handle_action(self, action: dict[str, Any]) -> None:
        action_id = int(action["id"])
        try:
            guild_id = int(action["guild_id"])
            guild = self.bot.get_guild(guild_id)
            if guild is None:
                raise ValueError('Bot is not on this server')
            kind = str(action["kind"])
            payload = action.get("payload") or {}
            await self._apply(guild, kind, payload)
        except Exception as exc:
            log.exception('Console action application failed: %s', action_id)
            await self._ack(action_id, "failed", str(exc)[:500])
        else:
            await self._ack(action_id, "succeeded", None)

    async def _ack(self, action_id: int, status: str, error: str | None) -> None:
        try:
            await self._request(
                "POST",
                f"/api/bot/actions/{action_id}",
                payload={"status": status, "error": error},
            )
        except (aiohttp.ClientError, TimeoutError, RuntimeError) as exc:
            log.warning('React to the controls %s Failure:%s', action_id, exc)

    async def _apply(
        self, guild: discord.Guild, kind: str, payload: dict[str, Any]
    ) -> None:
        enabled = bool(payload.get("enabled"))
        if kind == "feature":
            feature = str(payload.get("feature", ""))
            if feature not in GENERIC_FEATURES:
                raise ValueError('Classification of unsupported functions')
            await self.bot.database.set_feature_enabled(guild.id, feature, enabled)
            return
        if kind == "input_repair":
            await self.bot.database.set_input_repair_enabled(guild.id, enabled)
            return
        if kind == "global_protection":
            await self._set_global_protection(guild, enabled, payload)
            return
        if kind == "auto_ban_trap":
            await self._set_auto_ban_trap(guild, enabled, payload)
            return
        if kind == "yahoo_news":
            await self._set_yahoo_news(guild, enabled, payload)
            return
        if kind == "suggestions":
            await self._set_suggestions(guild, enabled, payload)
            return
        if kind == "welcome":
            await self._set_welcome(guild, enabled, payload)
            return
        raise ValueError('Set up unsupported controls')

    @staticmethod
    def _text_channel(guild: discord.Guild, value: Any) -> discord.TextChannel:
        try:
            channel = guild.get_channel(int(value))
        except (TypeError, ValueError):
            channel = None
        if not isinstance(channel, discord.TextChannel):
            raise ValueError('Please select an effective text channel')
        return channel

    async def _set_global_protection(
        self, guild: discord.Guild, enabled: bool, payload: dict[str, Any]
    ) -> None:
        cog = self.bot.get_cog("AutoBan")
        if not enabled:
            await self.bot.database.disable_global_protection(guild.id)
            if cog is not None:
                cog.global_configs.pop(guild.id, None)
            return
        channel = self._text_channel(guild, payload.get("channel_id"))
        await self.bot.database.set_global_protection_config(
            guild_id=guild.id, log_channel_id=channel.id
        )
        if cog is not None:
            cog.global_configs[guild.id] = GlobalProtectionConfig(
                guild.id, channel.id, True
            )

    async def _set_auto_ban_trap(
        self, guild: discord.Guild, enabled: bool, payload: dict[str, Any]
    ) -> None:
        cog = self.bot.get_cog("AutoBan")
        if not enabled:
            await self.bot.database.disable_auto_ban(guild.id)
            if cog is not None:
                cog.configs.pop(guild.id, None)
            return
        log_channel = self._text_channel(guild, payload.get("channel_id"))
        bot_member = guild.me
        if bot_member is None or not (
            bot_member.guild_permissions.ban_members
            and bot_member.guild_permissions.manage_channels
        ):
            raise ValueError('Bot lacks permission to suspend members or manage channels')
        current = await self.bot.database.get_auto_ban_config(guild.id)
        trap_channel = guild.get_channel(current.trap_channel_id) if current else None
        if not isinstance(trap_channel, discord.TextChannel):
            trap_channel = discord.utils.find(
                lambda item: isinstance(item, discord.TextChannel)
                and (item.name in {TRAP_CHANNEL_NAME, '🔒-auto-ban'} or item.topic == TRAP_CHANNEL_TOPIC),
                guild.channels,
            )
        if not isinstance(trap_channel, discord.TextChannel):
            trap_channel = await guild.create_text_channel(
                TRAP_CHANNEL_NAME,
                topic=TRAP_CHANNEL_TOPIC,
                position=0,
                overwrites={
                    guild.default_role: discord.PermissionOverwrite(
                        view_channel=True, send_messages=True, read_message_history=True
                    ),
                    bot_member: discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=True,
                        embed_links=True,
                        read_message_history=True,
                        manage_messages=True,
                    ),
                },
                reason="Autonomous shutdowns from ADLE's website controls",
            )
        if cog is not None:
            warning = await cog.send_warning(trap_channel)
            if trap_channel.permissions_for(bot_member).manage_messages:
                try:
                    await warning.pin(reason='Auto Ban System Warning')
                except discord.HTTPException:
                    pass
        await self.bot.database.set_auto_ban_config(
            guild_id=guild.id,
            trap_channel_id=trap_channel.id,
            log_channel_id=log_channel.id,
        )
        if cog is not None:
            cog.configs[guild.id] = AutoBanConfig(
                guild.id, trap_channel.id, log_channel.id, True
            )

    async def _set_yahoo_news(
        self, guild: discord.Guild, enabled: bool, payload: dict[str, Any]
    ) -> None:
        if not enabled:
            await self.bot.database.disable_yahoo_news(guild.id)
            return
        channel = self._text_channel(guild, payload.get("channel_id"))
        current = await self.bot.database.get_yahoo_news_config(guild.id)
        await self.bot.database.set_yahoo_news_config(
            guild_id=guild.id,
            channel_id=channel.id,
            last_link=current.last_link if current else "",
        )

    async def _set_suggestions(
        self, guild: discord.Guild, enabled: bool, payload: dict[str, Any]
    ) -> None:
        cog = self.bot.get_cog("Suggestions")
        if not enabled:
            await self.bot.database.disable_suggestion_config(guild.id)
            if cog is not None:
                cog.configs.pop(guild.id, None)
            return
        channel = self._text_channel(guild, payload.get("channel_id"))
        await self.bot.database.set_suggestion_config(guild.id, channel.id)
        if cog is not None:
            cog.configs[guild.id] = SuggestionConfig(guild.id, channel.id, True)

    async def _set_welcome(
        self, guild: discord.Guild, enabled: bool, payload: dict[str, Any]
    ) -> None:
        cog = self.bot.get_cog("WelcomeSystem")
        if not enabled:
            await self.bot.database.disable_welcome_config(guild.id)
            if cog is not None:
                cog.configs.pop(guild.id, None)
            return
        welcome_channel = self._text_channel(guild, payload.get("channel_id"))
        leave_value = payload.get("leave_channel_id")
        leave_channel = self._text_channel(guild, leave_value) if leave_value else None
        role_value = payload.get("role_id")
        role = guild.get_role(int(role_value)) if role_value else None
        welcome_message = str(
            payload.get("welcome_message") or 'Welcome to {server}, {member}! 🎉'
        )[:1000]
        leave_message = str(
            payload.get("leave_message") or '{member} left {server}.'
        )[:1000]
        await self.bot.database.set_welcome_config(
            guild_id=guild.id,
            welcome_channel_id=welcome_channel.id,
            leave_channel_id=leave_channel.id if leave_channel else None,
            role_id=role.id if role else None,
            welcome_message=welcome_message,
            leave_message=leave_message,
        )
        config = await self.bot.database.get_welcome_config(guild.id)
        if cog is not None and config is not None:
            cog.configs[guild.id] = config


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(DashboardSync(bot))
