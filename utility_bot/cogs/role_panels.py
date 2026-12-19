from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot
from ..database import RolePanel


MAX_PANEL_OPTIONS = 20


def normalize_emoji(value: str) -> tuple[str, str | discord.PartialEmoji]:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError('Please enter an emoji')
    emoji = discord.PartialEmoji.from_str(cleaned)
    if emoji.id is not None:
        return str(emoji), emoji
    if emoji.name is None or len(emoji.name) > 20:
        raise ValueError('Please enter a valid Unicode or server emoji')
    return emoji.name, emoji.name


class RolePanels(
    commands.GroupCog,
    group_name='role-panels',
    group_description='Assign and remove roles using emoji reactions',
):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot

    async def build_embed(self, panel: RolePanel) -> discord.Embed:
        options = await self.bot.database.list_role_panel_options(panel.id)
        embed = discord.Embed(
            title=f"🎭 {panel.title}",
            description=panel.description,
            color=0x9B59B6,
        )
        if options:
            lines = [f"{option.emoji} → <@&{option.role_id}>" for option in options]
            embed.add_field(name='You can choose your identity', value="\n".join(lines), inline=False)
        else:
            embed.add_field(name='You can choose your identity', value='The administrator has not yet joined the selection process.', inline=False)
        embed.set_footer(text=f"The panel{panel.id}|Join the reactions to become a member, cancel the reactions remove")
        return embed

    async def fetch_panel_message(
        self, guild: discord.Guild, panel: RolePanel
    ) -> tuple[discord.TextChannel | None, discord.Message | None]:
        channel = guild.get_channel(panel.channel_id)
        if not isinstance(channel, discord.TextChannel):
            return None, None
        try:
            return channel, await channel.fetch_message(panel.message_id)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return channel, None

    async def refresh_panel(self, guild: discord.Guild, panel: RolePanel) -> bool:
        channel = guild.get_channel(panel.channel_id)
        if not isinstance(channel, discord.TextChannel):
            return False
        return await self.bot.personas.edit_message(
            channel,
            "roles",
            panel.message_id,
            embed=await self.build_embed(panel),
        )

    @commands.Cog.listener("on_raw_reaction_add")
    async def role_reaction_added(self, payload: discord.RawReactionActionEvent) -> None:
        if self.bot.settings.maintenance_mode or payload.guild_id is None:
            return
        if self.bot.user is not None and payload.user_id == self.bot.user.id:
            return
        matched = await self.bot.database.find_role_panel_option(
            payload.message_id, str(payload.emoji)
        )
        if matched is None:
            return
        panel, option = matched
        guild = self.bot.get_guild(payload.guild_id)
        if guild is None or guild.id != panel.guild_id:
            return
        member = payload.member or guild.get_member(payload.user_id)
        role = guild.get_role(option.role_id)
        bot_member = guild.me
        if member is None or member.bot or role is None or bot_member is None:
            return
        if role.managed or role >= bot_member.top_role:
            logging.warning("I can't give my identity on the panel: guild=%s role=%s", guild.id, role.id)
            return
        try:
            await member.add_roles(role, reason=f"Adle\'s identity panel{panel.id}")
        except (discord.Forbidden, discord.HTTPException):
            logging.warning('Failed to add panel role: guild=%s member=%s role=%s', guild.id, member.id, role.id)

    @commands.Cog.listener("on_raw_reaction_remove")
    async def role_reaction_removed(self, payload: discord.RawReactionActionEvent) -> None:
        if self.bot.settings.maintenance_mode or payload.guild_id is None:
            return
        if self.bot.user is not None and payload.user_id == self.bot.user.id:
            return
        matched = await self.bot.database.find_role_panel_option(
            payload.message_id, str(payload.emoji)
        )
        if matched is None:
            return
        panel, option = matched
        guild = self.bot.get_guild(payload.guild_id)
        if guild is None or guild.id != panel.guild_id:
            return
        member = guild.get_member(payload.user_id)
        role = guild.get_role(option.role_id)
        bot_member = guild.me
        if member is None or member.bot or role is None or bot_member is None:
            return
        if role.managed or role >= bot_member.top_role:
            return
        try:
            await member.remove_roles(role, reason=f"Delete the ADLE ID panel #{panel.id} Reactions")
        except (discord.Forbidden, discord.HTTPException):
            logging.warning('Failed to remove panel role: guild=%s member=%s role=%s', guild.id, member.id, role.id)

    @app_commands.command(name='create-panel', description='Create a reaction role panel')
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    @app_commands.describe(channel='The panel broadcast channels', title='Title of the panel', description='The panel explains')
    @app_commands.rename(channel='channel', title='title', description='description')
    async def create_panel(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
        title: app_commands.Range[str, 2, 100],
        description: app_commands.Range[str, 2, 1000],
    ) -> None:
        guild = interaction.guild
        if guild is None or guild.me is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        permissions = channel.permissions_for(guild.me)
        if not (
            permissions.view_channel
            and permissions.send_messages
            and permissions.embed_links
            and permissions.add_reactions
            and permissions.read_message_history
        ):
            await interaction.response.send_message(
                f"❌ I\'m going to Bot. {channel.mention} Missing permissions for sending messages, embedding, adding reactions, or reading message history.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        placeholder = discord.Embed(
            title=f"🎭 {title}", description=description, color=0x9B59B6
        )
        sent = await self.bot.personas.send(channel, "roles", embed=placeholder)
        if sent is None:
            await interaction.followup.send('❌ The panel failed.', ephemeral=True)
            return
        panel = await self.bot.database.add_role_panel(
            guild_id=guild.id,
            channel_id=channel.id,
            message_id=sent.id,
            title=title,
            description=description,
        )
        await self.refresh_panel(guild, panel)
        await interaction.followup.send(
            f"10 consecutive messages sent within 10 seconds{channel.mention} Creating an identity panel `#{panel.id}`.\n"
            'Then use `/role-panels add-option` to add emoji and roles.',
            ephemeral=True,
        )

    @app_commands.command(name='add-option', description='Assign an emoji to a role')
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    @app_commands.describe(panel_id='The number of the panel', emoji='Unicode or a server emoji', role='Role to assign')
    @app_commands.rename(panel_id='panel-id', emoji='emoji', role='role')
    async def add_option(
        self,
        interaction: discord.Interaction,
        panel_id: int,
        emoji: str,
        role: discord.Role,
    ) -> None:
        guild = interaction.guild
        if guild is None or guild.me is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        panel = await self.bot.database.get_role_panel(guild.id, panel_id)
        if panel is None:
            await interaction.response.send_message("❌ I can't find this panel.", ephemeral=True)
            return
        if role.is_default() or role.managed or role >= guild.me.top_role:
            await interaction.response.send_message(
                "❌ It's important to note that the role must be a general one and be below Bot's highest role.", ephemeral=True
            )
            return
        options = await self.bot.database.list_role_panel_options(panel.id)
        if len(options) >= MAX_PANEL_OPTIONS:
            await interaction.response.send_message('❌ There are a maximum of 20 options per panel.', ephemeral=True)
            return
        try:
            emoji_key, reaction = normalize_emoji(emoji)
        except ValueError as exc:
            await interaction.response.send_message(f"❌ {exc}", ephemeral=True)
            return
        channel, message = await self.fetch_panel_message(guild, panel)
        if channel is None or message is None:
            await interaction.response.send_message("❌ I can't find the message on the board.", ephemeral=True)
            return
        try:
            await message.add_reaction(reaction)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            await interaction.response.send_message(
                '❌ It is not possible to add the emoji; the custom emoji must come from a bot-enabled server.',
                ephemeral=True,
            )
            return
        added = await self.bot.database.add_role_panel_option(panel.id, emoji_key, role.id)
        if not added:
            await interaction.response.send_message('❌ This emoji already has an option.', ephemeral=True)
            return
        await self.refresh_panel(guild, panel)
        await interaction.response.send_message(
            f"✅ Added to {emoji_key} → {role.mention}.", ephemeral=True
        )

    @app_commands.command(name='remove-option', description='Remove an emoji and role pairing')
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    @app_commands.describe(panel_id='The number of the panel', emoji='Emoji to be removed')
    @app_commands.rename(panel_id='panel-id', emoji='emoji')
    async def remove_option(
        self, interaction: discord.Interaction, panel_id: int, emoji: str
    ) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        panel = await self.bot.database.get_role_panel(guild.id, panel_id)
        if panel is None:
            await interaction.response.send_message("❌ I can't find this panel.", ephemeral=True)
            return
        try:
            emoji_key, reaction = normalize_emoji(emoji)
        except ValueError as exc:
            await interaction.response.send_message(f"❌ {exc}", ephemeral=True)
            return
        removed = await self.bot.database.remove_role_panel_option(panel.id, emoji_key)
        if not removed:
            await interaction.response.send_message("❌ I can't find this option.", ephemeral=True)
            return
        _, message = await self.fetch_panel_message(guild, panel)
        if message is not None:
            try:
                await message.clear_reaction(reaction)
            except (discord.Forbidden, discord.HTTPException):
                pass
        await self.refresh_panel(guild, panel)
        await interaction.response.send_message(f"🗑️ It has been removed {emoji_key} It\'s an option.", ephemeral=True)

    @app_commands.command(name='view-panel', description='View the role panel settings and message link')
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    @app_commands.describe(panel_id='The number of the panel')
    @app_commands.rename(panel_id='panel-id')
    async def view_panel(self, interaction: discord.Interaction, panel_id: int) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        panel = await self.bot.database.get_role_panel(guild.id, panel_id)
        if panel is None:
            await interaction.response.send_message("❌ I can't find this panel.", ephemeral=True)
            return
        options = await self.bot.database.list_role_panel_options(panel.id)
        url = f"https://discord.com/channels/{guild.id}/{panel.channel_id}/{panel.message_id}"
        await interaction.response.send_message(
            f"🎭 **The panel{panel.id}|{panel.title}**\n"
            f"The number of options:**{len(options)}**／{MAX_PANEL_OPTIONS}\n[Go to the dashboard]{url})",
            ephemeral=True,
        )

    @app_commands.command(name='list-panels', description='List role panels in this server')
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    async def list_panels(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        panels = await self.bot.database.list_role_panels(guild.id)
        if not panels:
            await interaction.response.send_message('There is no ID card at the moment.', ephemeral=True)
            return
        lines = [f"• `#{panel.id}` **{panel.title}** — <#{panel.channel_id}>" for panel in panels]
        await interaction.response.send_message(
            embed=discord.Embed(
                title='🎭 List of ID boards',
                description="\n".join(lines[:25]),
                color=0x9B59B6,
            ),
            ephemeral=True,
        )

    @app_commands.command(name='delete-panel', description='Delete a role panel and its options')
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    @app_commands.describe(panel_id='The number of the panel')
    @app_commands.rename(panel_id='panel-id')
    async def delete_panel(self, interaction: discord.Interaction, panel_id: int) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        panel = await self.bot.database.get_role_panel(guild.id, panel_id)
        if panel is None:
            await interaction.response.send_message("❌ I can't find this panel.", ephemeral=True)
            return
        _, message = await self.fetch_panel_message(guild, panel)
        if message is not None:
            try:
                await message.delete()
            except (discord.Forbidden, discord.HTTPException):
                await interaction.response.send_message("❌ It's not possible to remove the message from the board.", ephemeral=True)
                return
        await self.bot.database.delete_role_panel(guild.id, panel.id)
        await interaction.response.send_message(f"🗑️ The board has been removed `#{panel.id}`.", ephemeral=True)


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(RolePanels(bot))
