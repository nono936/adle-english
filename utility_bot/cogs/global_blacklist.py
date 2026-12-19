from __future__ import annotations

import asyncio
import logging
import re

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot
from ..database import GlobalBlacklistEntry


LOG_CHANNEL_NAME = 'adle-safety-log'
LOG_CHANNEL_TOPIC = 'ADLE is a multifunctional robot|Blacklisting of all domains and anti-fraud log automatic shutdowns'
SNOWFLAKE_PATTERN = re.compile(r"^[0-9]{17,20}$")


def parse_user_id(value: str) -> int | None:
    cleaned = value.strip()
    mention_match = re.fullmatch(r"<@!?(\d{17,20})>", cleaned)
    if mention_match:
        cleaned = mention_match.group(1)
    if not SNOWFLAKE_PATTERN.fullmatch(cleaned):
        return None
    user_id = int(cleaned)
    return user_id if 0 < user_id <= 9_223_372_036_854_775_807 else None


class GlobalBlacklist(
    commands.GroupCog,
    group_name='global-blacklist',
    group_description='Manage the shared anti-fraud blacklist',
):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot
        self.entries: dict[int, GlobalBlacklistEntry] = {}
        self.processing: set[tuple[int, int]] = set()
        self.channel_locks: dict[int, asyncio.Lock] = {}
        self.initial_scan_done = False

    async def cog_load(self) -> None:
        entries = await self.bot.database.list_global_blacklist_entries(limit=10_000)
        self.entries = {entry.user_id: entry for entry in entries}

    async def require_bot_owner(self, interaction: discord.Interaction) -> bool:
        if await self.bot.is_owner(interaction.user):
            return True
        await interaction.response.send_message(
            "🔐 The entire blacklist of domains will affect all of Bot's servers, which can only be managed by Bot owners.",
            ephemeral=True,
        )
        return False

    async def ensure_log_channel(self, guild: discord.Guild) -> discord.TextChannel | None:
        lock = self.channel_locks.setdefault(guild.id, asyncio.Lock())
        async with lock:
            configured_id = await self.bot.database.get_global_blacklist_log_channel(guild.id)
            channel = guild.get_channel(configured_id) if configured_id else None
            if not isinstance(channel, discord.TextChannel):
                channel = discord.utils.find(
                    lambda item: isinstance(item, discord.TextChannel)
                    and (item.name == LOG_CHANNEL_NAME or item.topic == LOG_CHANNEL_TOPIC),
                    guild.channels,
                )
            if isinstance(channel, discord.TextChannel):
                if configured_id != channel.id:
                    await self.bot.database.set_global_blacklist_log_channel(guild.id, channel.id)
                return channel

            bot_member = guild.me
            if bot_member is None or not bot_member.guild_permissions.manage_channels:
                logging.warning("It's not possible to create a global blacklist journal: guild.%s Lack of access to management channels", guild.id)
                return None

            overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                bot_member: discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    embed_links=True,
                    read_message_history=True,
                ),
            }
            for role in guild.roles[-90:]:
                if role == guild.default_role:
                    continue
                permissions = role.permissions
                if permissions.administrator or permissions.manage_guild or permissions.ban_members:
                    overwrites[role] = discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=True,
                        read_message_history=True,
                    )
            try:
                channel = await guild.create_text_channel(
                    LOG_CHANNEL_NAME,
                    topic=LOG_CHANNEL_TOPIC,
                    overwrites=overwrites,
                    reason='Create an ADLE-wide blacklisted anti-fraud journal',
                )
            except (discord.Forbidden, discord.HTTPException) as exc:
                logging.warning(
                    'Failed to create global blacklist log: guild=%s error=%s', guild.id, type(exc).__name__
                )
                return None
            await self.bot.database.set_global_blacklist_log_channel(guild.id, channel.id)
            try:
                await channel.send(
                    embed=discord.Embed(
                        title='🛡️ ADLE multifunctional robotics anti-fraud journal',
                        description='This channel will record the results of all domain blacklist triggers and automatic shutdowns.',
                        color=0x5865F2,
                    )
                )
            except (discord.Forbidden, discord.HTTPException):
                pass
            return channel

    async def send_log(
        self,
        guild: discord.Guild,
        member: discord.Member,
        entry: GlobalBlacklistEntry,
        status: str,
        *,
        success: bool,
    ) -> None:
        channel = await self.ensure_log_channel(guild)
        if channel is None:
            return
        embed = discord.Embed(
            title="🚨 ADLE Anti-Fraud Log",
            description=(
                f"**Target:** {member.mention} | {member} (`{member.id}`)\n"
                f"**Trigger reason:** {entry.reason}\n"
                f"**Action status:** {status}"
            ),
            color=0xED4245 if success else 0xFEE75C,
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"Blacklist entry added by user ID {entry.added_by}")
        try:
            await self.bot.personas.send(channel, "security", embed=embed)
        except (discord.Forbidden, discord.HTTPException):
            logging.warning("It's not possible to send a blacklisted journal to the entire region: guild%s channel=%s", guild.id, channel.id)

    async def process_member(self, member: discord.Member) -> bool:
        entry = self.entries.get(member.id)
        if entry is None or (self.bot.user is not None and member.id == self.bot.user.id):
            return False
        guild = member.guild
        key = (guild.id, member.id)
        if key in self.processing:
            return False
        self.processing.add(key)
        try:
            bot_member = guild.me
            if bot_member is None or not bot_member.guild_permissions.ban_members:
                await self.send_log(
                    guild,
                    member,
                    entry,
                    "⚠️ Ban failed: ADLE needs the Ban Members permission.",
                    success=False,
                )
                return False
            try:
                await guild.ban(
                    member,
                    reason=f"ADLE global blacklist | {entry.reason}"[:512],
                    delete_message_seconds=0,
                )
            except (discord.Forbidden, discord.HTTPException) as exc:
                await self.send_log(
                    guild,
                    member,
                    entry,
                    f"⚠️ Ban failed ({type(exc).__name__}). Check the bot's permissions and role hierarchy.",
                    success=False,
                )
                return False
            await self.send_log(guild, member, entry, "✅ Member banned automatically.", success=True)
            return True
        finally:
            self.processing.discard(key)

    async def scan_guild(self, guild: discord.Guild) -> int:
        await self.ensure_log_channel(guild)
        matched = [member for member in guild.members if member.id in self.entries]
        results = await asyncio.gather(*(self.process_member(member) for member in matched))
        return sum(results)

    @commands.Cog.listener("on_ready")
    async def global_blacklist_ready(self) -> None:
        if self.bot.settings.maintenance_mode:
            return
        if self.initial_scan_done:
            return
        self.initial_scan_done = True
        for guild in self.bot.guilds:
            await self.scan_guild(guild)

    @commands.Cog.listener("on_guild_join")
    async def global_blacklist_guild_join(self, guild: discord.Guild) -> None:
        if self.bot.settings.maintenance_mode:
            return
        await self.scan_guild(guild)

    @commands.Cog.listener("on_member_join")
    async def global_blacklist_member_join(self, member: discord.Member) -> None:
        if self.bot.settings.maintenance_mode:
            return
        await self.process_member(member)

    @app_commands.command(name='add-entry', description='Add or update a blacklist entry')
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(target='Target user ID or references', reason='Why blacklisted')
    @app_commands.rename(target='target', reason='reason')
    async def add_entry(
        self,
        interaction: discord.Interaction,
        target: str,
        reason: app_commands.Range[str, 3, 500],
    ) -> None:
        if not await self.require_bot_owner(interaction):
            return
        user_id = parse_user_id(target)
        if user_id is None:
            await interaction.response.send_message('❌ Please enter a valid Discord user ID.', ephemeral=True)
            return
        if self.bot.user is not None and user_id == self.bot.user.id:
            await interaction.response.send_message("❌ I can't put Bot on the blacklist myself.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        entry, created = await self.bot.database.set_global_blacklist_entry(
            user_id=user_id,
            reason=reason.strip(),
            added_by=interaction.user.id,
        )
        self.entries[user_id] = entry
        matched = [guild.get_member(user_id) for guild in self.bot.guilds]
        results = await asyncio.gather(
            *(self.process_member(member) for member in matched if isinstance(member, discord.Member))
        )
        action = "It's been a long time." if created else 'It was updated.'
        await interaction.followup.send(
            f"🚨 It\'s been a while <@{user_id}> (`{user_id}`) {action}This is a blacklist of all domains.\n"
            f"The reason:**{entry.reason}**\nIn the meantime, we\'re going to have to make a decision.**{sum(results)}** The server",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name='remove-entry', description='Remove a blacklist entry')
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(target='Target user ID or references')
    @app_commands.rename(target='target')
    async def remove_entry(self, interaction: discord.Interaction, target: str) -> None:
        if not await self.require_bot_owner(interaction):
            return
        user_id = parse_user_id(target)
        if user_id is None:
            await interaction.response.send_message('❌ Please enter a valid Discord user ID.', ephemeral=True)
            return
        removed = await self.bot.database.remove_global_blacklist_entry(user_id)
        self.entries.pop(user_id, None)
        text = (
            f"✅ It\'s been a while `{user_id}` It\'s not going to automatically lift the suspension."
            if removed
            else 'Could not find this blacklist target.'
        )
        await interaction.response.send_message(text, ephemeral=True)

    @app_commands.command(name='lookup-entry', description='Check whether a user is on the blacklist')
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(target='Target user ID or references')
    @app_commands.rename(target='target')
    async def lookup_entry(self, interaction: discord.Interaction, target: str) -> None:
        if not await self.require_bot_owner(interaction):
            return
        user_id = parse_user_id(target)
        if user_id is None:
            await interaction.response.send_message('❌ Please enter a valid Discord user ID.', ephemeral=True)
            return
        entry = self.entries.get(user_id)
        if entry is None:
            await interaction.response.send_message(f"✅ `{user_id}` It\'s not all blacklisted.", ephemeral=True)
            return
        await interaction.response.send_message(
            f"🚨 **All domains are blacklisted**\n"
            f"**The target is:** <@{user_id}> (`{user_id}`)\n"
            f"**The cause of the explosion:** {entry.reason}\n"
            f"**Additional time:** {discord.utils.format_dt(entry.created_at, 'F')}",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @app_commands.command(name='list-entries', description='List recent blacklist entries')
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def list_entries(self, interaction: discord.Interaction) -> None:
        if not await self.require_bot_owner(interaction):
            return
        entries = sorted(self.entries.values(), key=lambda item: item.created_at, reverse=True)
        if not entries:
            await interaction.response.send_message('✅ The entire blacklist of domains is currently empty.', ephemeral=True)
            return
        lines = [
            f"• `<@{entry.user_id}>` (`{entry.user_id}`) — {entry.reason[:100]}"
            for entry in entries[:20]
        ]
        embed = discord.Embed(
            title='🚨 ADLE blacklisted all domains',
            description="\n".join(lines),
            color=0xED4245,
        )
        embed.set_footer(text=f"Total {len(entries)} What is it?|Most recently, there have been 20")
        await interaction.response.send_message(
            embed=embed, ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
        )


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(GlobalBlacklist(bot))
