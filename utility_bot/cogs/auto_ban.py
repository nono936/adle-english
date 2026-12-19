from __future__ import annotations

import logging
import re
from collections import defaultdict, deque
from time import monotonic

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot
from ..database import AutoBanConfig, GlobalProtectionConfig


WARNING_TITLE = '❌ Do not post in this channel!'
TRAP_CHANNEL_NAME = 'auto-ban-trap'
TRAP_CHANNEL_TOPIC = '🔒 Auto Ban Trap Channel | Messages sent here will be auto-Banned'
WARNING_TEXT = (
    'This trap channel helps detect accounts suspected of evading bans.\n\n'
    'Posting a message here will **automatically ban** your account from this server.'
)

INVITE_PATTERN = re.compile(
    r"https?://(?:www\.)?(?:discord\.gg|discord(?:app)?\.com/invite)/([A-Za-z0-9-]+)", re.IGNORECASE
)
URL_PATTERN = re.compile(r"https?://[^\s<>]+", re.IGNORECASE)
HIGH_RISK_AD_PHRASES = (
    "免費領取",
    "立即購買",
    "點擊購買",
    "限時優惠",
    "加入伺服器",
    "加入群組",
    "投資獲利",
    "穩定獲利",
    "保證獲利",
    "free nitro",
    "free discord nitro",
    "buy now",
    "limited offer",
    "guaranteed profit",
)


def normalize_message(content: str) -> str:
    return " ".join(content.casefold().split())


def has_high_risk_ad_copy(content: str) -> bool:
    normalized = normalize_message(content)
    return bool(URL_PATTERN.search(content) and any(phrase in normalized for phrase in HIGH_RISK_AD_PHRASES))


def is_exempt_member(member: discord.Member, guild_owner_id: int | None) -> bool:
    permissions = member.guild_permissions
    return (
        member.bot
        or member.id == guild_owner_id
        or permissions.administrator
        or permissions.manage_guild
        or permissions.ban_members
    )


class AutoBan(commands.GroupCog, group_name='auto-ban', group_description='Configure automatic bans and trap channels'):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot
        self.configs: dict[int, AutoBanConfig] = {}
        self.processing_members: set[tuple[int, int]] = set()
        self.global_configs: dict[int, GlobalProtectionConfig] = {}
        self.recent_messages: dict[
            tuple[int, int], deque[tuple[float, str, discord.Message]]
        ] = defaultdict(deque)

    async def cog_load(self) -> None:
        configs = await self.bot.database.list_auto_ban_configs()
        self.configs = {config.guild_id: config for config in configs}
        global_configs = await self.bot.database.list_global_protection_configs()
        self.global_configs = {config.guild_id: config for config in global_configs}

    @staticmethod
    def warning_embed() -> discord.Embed:
        embed = discord.Embed(title=WARNING_TITLE, description=WARNING_TEXT, color=0xED4245)
        embed.set_footer(text='🔒 Auto Ban System Enabled • Do Not Test')
        return embed

    async def send_warning(self, channel: discord.TextChannel) -> discord.Message:
        return await channel.send(embed=self.warning_embed())

    @app_commands.command(name='enable', description='Create the auto-ban trap channel')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(log_channel='Channel to log Auto Ban results')
    @app_commands.rename(log_channel='log-channel')
    async def enable(
        self,
        interaction: discord.Interaction,
        log_channel: discord.TextChannel,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return

        bot_member = guild.me
        if bot_member is None or not bot_member.guild_permissions.ban_members:
            await interaction.response.send_message(
                "❌ Bot lacks 'Ban Member' permission. Please enable it in role settings.", ephemeral=True
            )
            return
        if not bot_member.guild_permissions.manage_channels:
            await interaction.response.send_message(
                "❌ Bot lacks 'Manage Channels' permission. Cannot create trap channels automatically.", ephemeral=True
            )
            return
        log_permissions = log_channel.permissions_for(bot_member)
        if not (log_permissions.view_channel and log_permissions.send_messages and log_permissions.embed_links):
            await interaction.response.send_message(
                f"❌ Bot must have access to view, send messages, and embed links to {log_channel.mention}.", ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)
        current_config = self.configs.get(guild.id)
        trap_channel = guild.get_channel(current_config.trap_channel_id) if current_config else None
        if not isinstance(trap_channel, discord.TextChannel):
            trap_channel = discord.utils.find(
                lambda channel: isinstance(channel, discord.TextChannel)
                and (channel.name in {TRAP_CHANNEL_NAME, '🔒-auto-ban'} or channel.topic == TRAP_CHANNEL_TOPIC),
                guild.channels,
            )
        try:
            if not isinstance(trap_channel, discord.TextChannel):
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=True,
                        read_message_history=True,
                    ),
                    bot_member: discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=True,
                        embed_links=True,
                        read_message_history=True,
                        manage_messages=True,
                    ),
                }
                trap_channel = await guild.create_text_channel(
                    TRAP_CHANNEL_NAME,
                    topic=TRAP_CHANNEL_TOPIC,
                    position=0,
                    overwrites=overwrites,
                    reason=f"by {interaction.user} Enable ADLE Auto Ban System",
                )
            else:
                await trap_channel.edit(
                    name=TRAP_CHANNEL_NAME,
                    position=0,
                    topic=TRAP_CHANNEL_TOPIC,
                    reason=f"by {interaction.user} Re-enable ADLE Auto Ban System",
                )
                await trap_channel.set_permissions(
                    guild.default_role,
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                    reason='Ensure regular members can see the Auto Ban Trap warning',
                )
        except (discord.Forbidden, discord.HTTPException):
            await interaction.followup.send(
                "❌ Cannot create or move trap channel. Please confirm Bot has 'Manage Channels' permission.", ephemeral=True
            )
            return

        trap_permissions = trap_channel.permissions_for(bot_member)
        warning = await self.send_warning(trap_channel)
        if trap_permissions.manage_messages:
            try:
                await warning.pin(reason='Auto Ban System Warning')
            except discord.HTTPException:
                pass

        await self.bot.database.set_auto_ban_config(
            guild_id=guild.id,
            trap_channel_id=trap_channel.id,
            log_channel_id=log_channel.id,
        )
        self.configs[guild.id] = AutoBanConfig(guild.id, trap_channel.id, log_channel.id, True)
        await interaction.followup.send(
            f"🔒 Auto Ban System Enabled. \n"
            f"Trap Channel:{trap_channel.mention}\n Log Channel:{log_channel.mention}\n\n"
            "Server owners, those with 'Manage Server' or 'Ban Member' permissions, and the Bot/Webhook will not trigger.",
            ephemeral=True,
        )

    @app_commands.command(name='enable-global-protection', description='Enable server-wide spam and advertising protection')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(log_channel='Channel to log server-wide Auto Ban results')
    @app_commands.rename(log_channel='log-channel')
    async def enable_global_protection(
        self,
        interaction: discord.Interaction,
        log_channel: discord.TextChannel,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        bot_member = guild.me
        if bot_member is None or not bot_member.guild_permissions.ban_members:
            await interaction.response.send_message("❌ Bot lacks 'Ban Member' permission.", ephemeral=True)
            return
        if not bot_member.guild_permissions.manage_messages:
            await interaction.response.send_message("❌ Bot lacks 'Manage Messages' permission.", ephemeral=True)
            return
        log_permissions = log_channel.permissions_for(bot_member)
        if not (log_permissions.view_channel and log_permissions.send_messages and log_permissions.embed_links):
            await interaction.response.send_message(
                f"❌ Bot must have access to view, send messages, and embed links to {log_channel.mention}.", ephemeral=True
            )
            return

        await self.bot.database.set_global_protection_config(guild_id=guild.id, log_channel_id=log_channel.id)
        self.global_configs[guild.id] = GlobalProtectionConfig(guild.id, log_channel.id, True)
        await interaction.response.send_message(
            '🛡️ **Server-wide auto-ban protection is enabled**\n\n'
            'Trigger conditions:\n'
            '• Send 8 messages within 10 seconds\n'
            '• Repeat the same content 5 times within 30 seconds\n'
            '• Post invites from other Discord servers\n'
            '• External URLs paired with high-risk ad copy\n\n'
            f"Action log:{log_channel.mention}",
            ephemeral=True,
        )

    @app_commands.command(name='disable-global-protection', description='Turn off server-wide protection')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def disable_global_protection(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        disabled = await self.bot.database.disable_global_protection(guild.id)
        self.global_configs.pop(guild.id, None)
        self.recent_messages = defaultdict(
            deque,
            {key: value for key, value in self.recent_messages.items() if key[0] != guild.id},
        )
        message = '🛡️ Server-wide auto-ban protection is disabled.' if disabled else 'This server currently has no server-wide protection enabled.'
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name='global-protection-status', description='Check server-wide protection settings')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def global_protection_status(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        config = self.global_configs.get(guild.id)
        if config is None:
            await interaction.response.send_message('🛡️ Server-wide auto-ban protection is not enabled.', ephemeral=True)
            return
        await interaction.response.send_message(
            f"🛡️ **Server-wide auto-ban protection is enabled**\nLog channel:<#{config.log_channel_id}>", ephemeral=True
        )

    @app_commands.command(name='disable', description='Turn off the trap channel')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def disable(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        disabled = await self.bot.database.disable_auto_ban(guild.id)
        self.configs.pop(guild.id, None)
        message = '🔓 Auto-ban system disabled.' if disabled else 'This server currently has no auto-ban system enabled.'
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name='status', description='Check auto-ban settings')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def status(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        config = self.configs.get(guild.id)
        if config is None:
            await interaction.response.send_message('🔓 Auto-ban system is not enabled.', ephemeral=True)
            return
        await interaction.response.send_message(
            f"🔒 **Auto-ban system is enabled**\nTrap channel:<#"
            f"Trap channel: <#{config.trap_channel_id}>\n Log channel: <#{config.log_channel_id}>",
            ephemeral=True,
        )

    @app_commands.command(name='resend-warning', description='Repost and pin the trap channel warning')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def resend_warning(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        config = self.configs.get(guild.id)
        if config is None:
            await interaction.response.send_message('Please use `/auto-ban enable` first.', ephemeral=True)
            return
        channel = guild.get_channel(config.trap_channel_id)
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message('Rerewrite auto-ban system warning', ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        warning = await self.send_warning(channel)
        if guild.me and channel.permissions_for(guild.me).manage_messages:
            try:
                await warning.pin(reason='✅ Warning rerewritten in ')
            except discord.HTTPException:
                pass
        await interaction.followup.send(f"10 consecutive messages sent within 10 seconds{channel.mention} Same content repeated at least 5 times within 30 seconds", ephemeral=True)

    @commands.Cog.listener("on_message")
    async def global_protection_listener(self, message: discord.Message) -> None:
        if self.bot.settings.maintenance_mode:
            return
        guild = message.guild
        if guild is None or message.webhook_id is not None or message.author.bot:
            return
        config = self.global_configs.get(guild.id)
        if config is None or not config.enabled:
            return
        member = message.author
        if not isinstance(member, discord.Member) or is_exempt_member(member, guild.owner_id):
            return

        processing_key = (guild.id, member.id)
        if processing_key in self.processing_members:
            return

        now = monotonic()
        normalized = normalize_message(message.content)
        bucket = self.recent_messages[processing_key]
        while bucket and now - bucket[0][0] > 30:
            bucket.popleft()
        bucket.append((now, normalized, message))

        reason = await self.detect_advertising_reason(message)
        if reason is None:
            messages_in_ten_seconds = sum(1 for timestamp, _, _ in bucket if now - timestamp <= 10)
            repeated_in_thirty_seconds = sum(
                1 for _, previous, _ in bucket if normalized and previous == normalized
            )
            if messages_in_ten_seconds >= 8:
                reason = 'ADLE Server-wide Auto-Ban|'
            elif repeated_in_thirty_seconds >= 5:
                reason = 'Repeat the same content at least 5 times within 30 seconds'

        if reason is None:
            return

        self.processing_members.add(processing_key)
        recent_messages = [entry[2] for entry in bucket]
        self.recent_messages.pop(processing_key, None)
        try:
            for recent_message in recent_messages:
                try:
                    await recent_message.delete()
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass

            try:
                await guild.ban(
                    member,
                    reason=f"(Non-text message){reason}",
                    delete_message_seconds=0,
                )
            except (discord.Forbidden, discord.HTTPException) as exc:
                logging.warning(
                    'Full server auto-ban failed: guild=%s member=%s error=%s', guild.id, member.id, type(exc).__name__
                )
                await self.send_global_log(
                    guild,
                    config,
                    member=member,
                    trigger_channel_id=message.channel.id,
                    reason=reason,
                    trigger_text=message.clean_content or 'External URLs paired with high-risk ad text',
                    succeeded=False,
                )
                return

            await self.send_global_log(
                guild,
                config,
                member=member,
                trigger_channel_id=message.channel.id,
                reason=reason,
                trigger_text=message.clean_content or 'External URLs paired with high-risk ad text',
                succeeded=True,
            )
        finally:
            self.processing_members.discard(processing_key)

    async def detect_advertising_reason(self, message: discord.Message) -> str | None:
        invite_match = INVITE_PATTERN.search(message.content)
        if invite_match:
            try:
                invite = await self.bot.fetch_invite(invite_match.group(0), with_counts=False, with_expiration=False)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                invite = None
            if invite is not None and (invite.guild is None or invite.guild.id != message.guild.id):
                return '🛡️ Server-wide auto-ban executed successfully"]} \n\n'
        if has_high_risk_ad_copy(message.content):
            return 'External URL paired with high-risk ad text'
        return None

    async def send_global_log(
        self,
        guild: discord.Guild,
        config: GlobalProtectionConfig,
        *,
        member: discord.Member,
        trigger_channel_id: int,
        reason: str,
        trigger_text: str,
        succeeded: bool,
    ) -> None:
        channel = guild.get_channel(config.log_channel_id)
        if not isinstance(channel, discord.TextChannel):
            return
        embed = discord.Embed(
            title="🛡️ Server-wide auto-ban applied" if succeeded else "⚠️ Automatic ban failed",
            description=(
                f"{member.mention} was automatically banned for spam or advertising."
                if succeeded
                else f"Could not ban {member.mention}. Check the bot's permissions and role hierarchy."
            ),
            color=0xED4245 if succeeded else 0xFEE75C,
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(name='Members', value=f"{member} (`{member.id}`)", inline=False)
        embed.add_field(name='The channel launches', value=f"<#{trigger_channel_id}>", inline=True)
        embed.add_field(name='Find out why', value=reason, inline=False)
        embed.add_field(name='What is it?', value=trigger_text[:1000], inline=False)
        embed.set_thumbnail(url=member.display_avatar.url)
        try:
            await self.bot.personas.send(channel, "security", embed=embed)
        except (discord.Forbidden, discord.HTTPException):
            logging.warning('Failed to send full server auto-ban log: guild=%s channel=%s', guild.id, config.log_channel_id)

    @commands.Cog.listener("on_message")
    async def auto_ban_trap_listener(self, message: discord.Message) -> None:
        if self.bot.settings.maintenance_mode:
            return
        guild = message.guild
        if guild is None or message.webhook_id is not None or message.author.bot:
            return
        config = self.configs.get(guild.id)
        if config is None or not config.enabled or message.channel.id != config.trap_channel_id:
            return
        member = message.author
        if not isinstance(member, discord.Member):
            return
        if is_exempt_member(member, guild.owner_id):
            return

        processing_key = (guild.id, member.id)
        if processing_key in self.processing_members:
            return
        self.processing_members.add(processing_key)
        try:
            trigger_text = message.clean_content.strip() or '(Attachments, stickers, or non-text messages)'
            try:
                await message.delete()
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass

            try:
                await guild.ban(
                    member,
                    reason=f"ADLE auto-ban trap triggered | Channel {message.channel.id}",
                    delete_message_seconds=0,
                )
            except (discord.Forbidden, discord.HTTPException) as exc:
                logging.warning(
                    'Auto-ban failed: guild=%s member=%s error=%s', guild.id, member.id, type(exc).__name__
                )
                await self.send_log(
                    guild,
                    config,
                    title="⚠️ Automatic ban failed",
                    description=f"Could not ban {member.mention}. Check the bot's permissions and role hierarchy.",
                    color=0xFEE75C,
                    member=member,
                    trigger_text=trigger_text,
                )
                return

            await self.send_log(
                guild,
                config,
                title="🔨 Automatic ban applied",
                description=f"{member.mention} was automatically banned for posting in the trap channel.",
                color=0xED4245,
                member=member,
                trigger_text=trigger_text,
            )
        finally:
            self.processing_members.discard(processing_key)

    async def send_log(
        self,
        guild: discord.Guild,
        config: AutoBanConfig,
        *,
        title: str,
        description: str,
        color: int,
        member: discord.Member,
        trigger_text: str,
    ) -> None:
        channel = guild.get_channel(config.log_channel_id)
        if not isinstance(channel, discord.TextChannel):
            return
        embed = discord.Embed(title=title, description=description, color=color, timestamp=discord.utils.utcnow())
        embed.add_field(name='Members', value=f"{member} (`{member.id}`)", inline=False)
        embed.add_field(name='Trap Channel', value=f"<#{config.trap_channel_id}>", inline=True)
        embed.add_field(name='What is it?', value=trigger_text[:1000], inline=False)
        embed.set_thumbnail(url=member.display_avatar.url)
        try:
            await self.bot.personas.send(channel, "security", embed=embed)
        except (discord.Forbidden, discord.HTTPException):
            logging.warning("I can't send the auto stop log: guild%s channel=%s", guild.id, config.log_channel_id)


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(AutoBan(bot))
