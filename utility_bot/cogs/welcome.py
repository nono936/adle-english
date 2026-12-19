from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot
from ..database import WelcomeConfig


DEFAULT_WELCOME_MESSAGE = "Welcome to **{server}**, {member}! You're member **#{count}**. 🎉✨"
DEFAULT_LEAVE_MESSAGE = '👋 **{member}** left **{server}**. There are **{count}** members remaining.'


def render_member_message(
    template: str,
    *,
    member: str,
    server: str,
    count: int,
) -> str:
    return (
        template.replace("{member}", member)
        .replace("{server}", server)
        .replace("{count}", f"{count:,}")
    )


class WelcomeSystem(
    commands.GroupCog,
    group_name='welcome',
    group_description='Configure welcome messages, departure messages, and automatic roles',
):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot
        self.configs: dict[int, WelcomeConfig] = {}

    async def cog_load(self) -> None:
        configs = await self.bot.database.list_welcome_configs()
        self.configs = {config.guild_id: config for config in configs}

    @staticmethod
    def welcome_embed(member: discord.Member, config: WelcomeConfig) -> discord.Embed:
        message = render_member_message(
            config.welcome_message,
            member=member.mention,
            server=member.guild.name,
            count=member.guild.member_count or len(member.guild.members),
        )
        embed = discord.Embed(
            title='🌟 Welcome!',
            description=message,
            color=0x57F287,
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"The user ID is:{member.id}")
        return embed

    @staticmethod
    def leave_embed(member: discord.Member, config: WelcomeConfig) -> discord.Embed:
        message = render_member_message(
            config.leave_message,
            member=str(member),
            server=member.guild.name,
            count=member.guild.member_count or len(member.guild.members),
        )
        embed = discord.Embed(
            title='👋 Members left',
            description=message,
            color=0x95A5A6,
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"The user ID is:{member.id}")
        return embed

    async def send_welcome(self, member: discord.Member, config: WelcomeConfig) -> bool:
        channel = member.guild.get_channel(config.welcome_channel_id)
        if not isinstance(channel, discord.TextChannel):
            return False
        await self.bot.personas.send(
            channel,
            "welcome",
            embed=self.welcome_embed(member, config),
            allowed_mentions=discord.AllowedMentions(users=True),
        )
        return True

    async def send_leave(self, member: discord.Member, config: WelcomeConfig) -> bool:
        channel_id = config.leave_channel_id or config.welcome_channel_id
        channel = member.guild.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            return False
        await self.bot.personas.send(channel, "welcome", embed=self.leave_embed(member, config))
        return True

    @commands.Cog.listener("on_member_join")
    async def member_joined(self, member: discord.Member) -> None:
        if self.bot.settings.maintenance_mode or member.bot:
            return
        config = self.configs.get(member.guild.id)
        if config is None or not config.enabled:
            return
        if config.role_id is not None:
            role = member.guild.get_role(config.role_id)
            if role is not None:
                try:
                    await member.add_roles(role, reason='ADLE introduces a new system of automatic identification')
                except (discord.Forbidden, discord.HTTPException):
                    logging.warning(
                        'Failed to add welcome role: guild=%s member=%s role=%s',
                        member.guild.id,
                        member.id,
                        role.id,
                    )
        try:
            await self.send_welcome(member, config)
        except (discord.Forbidden, discord.HTTPException):
            logging.warning('Welcome to the message of failure: guild%s member=%s', member.guild.id, member.id)

    @commands.Cog.listener("on_member_remove")
    async def member_left(self, member: discord.Member) -> None:
        if self.bot.settings.maintenance_mode or member.bot:
            return
        config = self.configs.get(member.guild.id)
        if config is None or not config.enabled:
            return
        try:
            await self.send_leave(member, config)
        except (discord.Forbidden, discord.HTTPException):
            logging.warning('Leave a message failed: guild=%s member=%s', member.guild.id, member.id)

    @app_commands.command(name='enable', description='Enable welcome messages and set optional departure messages and roles')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(
        welcome_channel='Welcome to the news channel',
        leave_channel='Leave the message channel; leave the same rules as the welcome channel',
        role='A new member automatically gives his identity when he joins; it can be left empty',
    )
    @app_commands.rename(
        welcome_channel='welcome-channel',
        leave_channel='leave-channel',
        role='role',
    )
    async def enable(
        self,
        interaction: discord.Interaction,
        welcome_channel: discord.TextChannel,
        leave_channel: discord.TextChannel | None = None,
        role: discord.Role | None = None,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        bot_member = guild.me
        if bot_member is None:
            await interaction.response.send_message("❌ I can't get access to Bot member data.", ephemeral=True)
            return
        for channel in (welcome_channel, leave_channel or welcome_channel):
            permissions = channel.permissions_for(bot_member)
            if not (permissions.view_channel and permissions.send_messages and permissions.embed_links):
                await interaction.response.send_message(
                    f"❌ Bot must be able to {channel.mention} See also:,It\'s a great way to send messages and embed connections.",
                    ephemeral=True,
                )
                return
        if role is not None:
            if not bot_member.guild_permissions.manage_roles:
                await interaction.response.send_message(
                    '❌ Bot does not have permission to "manage identity".', ephemeral=True
                )
                return
            if role.is_default() or role.managed or role >= bot_member.top_role:
                await interaction.response.send_message(
                    "❌ The automated role must be a general role that is below Bot's highest role.",
                    ephemeral=True,
                )
                return
        current = self.configs.get(guild.id)
        welcome_message = current.welcome_message if current else DEFAULT_WELCOME_MESSAGE
        leave_message = current.leave_message if current else DEFAULT_LEAVE_MESSAGE
        await self.bot.database.set_welcome_config(
            guild_id=guild.id,
            welcome_channel_id=welcome_channel.id,
            leave_channel_id=leave_channel.id if leave_channel else welcome_channel.id,
            role_id=role.id if role else None,
            welcome_message=welcome_message,
            leave_message=leave_message,
        )
        config = WelcomeConfig(
            guild.id,
            welcome_channel.id,
            leave_channel.id if leave_channel else welcome_channel.id,
            role.id if role else None,
            welcome_message,
            leave_message,
            True,
        )
        self.configs[guild.id] = config
        await interaction.response.send_message(
            '🌟 **The new system has been activated!**\n'
            f"Welcome to the channel:{welcome_channel.mention}\n"
            f"Leave the channel:{(leave_channel or welcome_channel).mention}\n"
            f"Autonomous identification:{role.mention if role else 'Not set up'}",
            ephemeral=True,
        )

    async def update_template(
        self,
        interaction: discord.Interaction,
        *,
        welcome_message: str | None = None,
        leave_message: str | None = None,
    ) -> None:
        guild = interaction.guild
        if guild is None or guild.id not in self.configs:
            await interaction.response.send_message(
                'Please use first. `/welcome enable`.', ephemeral=True
            )
            return
        changed = await self.bot.database.update_welcome_messages(
            guild.id,
            welcome_message=welcome_message,
            leave_message=leave_message,
        )
        if not changed:
            await interaction.response.send_message('Update setting failed.', ephemeral=True)
            return
        config = await self.bot.database.get_welcome_config(guild.id)
        if config is not None:
            self.configs[guild.id] = config
        await interaction.response.send_message(
            '✅ The information template has been updated.`{member}`,`{server}`,`{count}`',
            ephemeral=True,
        )

    @app_commands.command(name='set-welcome-message', description='Change the welcome message template')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(message='Can be used {member},{server},{count}')
    @app_commands.rename(message='message')
    async def set_welcome_message(
        self, interaction: discord.Interaction, message: app_commands.Range[str, 2, 1000]
    ) -> None:
        await self.update_template(interaction, welcome_message=message)

    @app_commands.command(name='set-leave-message', description='Change the departure message template')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(message='Can be used {member},{server},{count}')
    @app_commands.rename(message='message')
    async def set_leave_message(
        self, interaction: discord.Interaction, message: app_commands.Range[str, 2, 1000]
    ) -> None:
        await self.update_template(interaction, leave_message=message)

    @app_commands.command(name='test-welcome', description='Send a sample welcome message')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def test_welcome(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        config = self.configs.get(guild.id) if guild else None
        if config is None or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                'Please use first. `/welcome enable`.', ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        sent = await self.send_welcome(interaction.user, config)
        await interaction.followup.send(
            "✅ We've already sent out the test information." if sent else "❌ I can't find a welcome channel.", ephemeral=True
        )

    @app_commands.command(name='test-leave', description='Send a sample departure message')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def test_leave(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        config = self.configs.get(guild.id) if guild else None
        if config is None or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                'Please use first. `/welcome enable`.', ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        sent = await self.send_leave(interaction.user, config)
        await interaction.followup.send(
            '✅ The test message has been sent.' if sent else "❌ I can't find a way to leave the channel.", ephemeral=True
        )

    @app_commands.command(name='status', description='View welcome settings')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def status(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        config = self.configs.get(guild.id) if guild else None
        if config is None:
            await interaction.response.send_message('The new system has not yet been activated.', ephemeral=True)
            return
        embed = discord.Embed(title='🌟 The new system is up to date', color=0x57F287)
        embed.add_field(name='Welcome to the channel', value=f"<#{config.welcome_channel_id}>")
        embed.add_field(
            name='Leave the channel',
            value=f"<#{config.leave_channel_id or config.welcome_channel_id}>",
        )
        embed.add_field(
            name='Self-identified',
            value=f"<@&{config.role_id}>" if config.role_id else 'Not set up',
        )
        embed.add_field(name='Welcome to the template', value=config.welcome_message[:1000], inline=False)
        embed.add_field(name='Leave the template', value=config.leave_message[:1000], inline=False)
        await interaction.response.send_message(
            embed=embed, ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
        )

    @app_commands.command(name='disable', description='Disable the welcome system')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def disable(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        disabled = await self.bot.database.disable_welcome_config(guild.id)
        self.configs.pop(guild.id, None)
        await interaction.response.send_message(
            '🌙 The new system has been discontinued.' if disabled else 'The new system has not yet been activated.',
            ephemeral=True,
        )


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(WelcomeSystem(bot))
