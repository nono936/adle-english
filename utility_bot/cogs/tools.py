from __future__ import annotations

import platform
import time

import discord
from discord import app_commands
from discord.ext import commands


class Tools(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name='help', description="Show the bot's available slash commands")
    async def help_command(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(
            title="🧰 ADLE Utility Bot",
            description="Type `/` in Discord to browse commands and their options.",
            color=0x5865F2,
        )
        standalone = []
        for command in self.bot.tree.get_commands():
            if isinstance(command, app_commands.Group):
                names = ", ".join(f"`{child.name}`" for child in command.commands)
                embed.add_field(
                    name=f"/{command.name}",
                    value=f"{command.description}\n{names}",
                    inline=False,
                )
            else:
                standalone.append(f"`/{command.name}`")
        if standalone:
            embed.add_field(name="Tools", value=", ".join(standalone), inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name='ping', description="Check the bot's WebSocket and API latency")
    async def ping(self, interaction: discord.Interaction) -> None:
        started = time.perf_counter()
        await interaction.response.send_message("Measuring latency…", ephemeral=True)
        api_ms = (time.perf_counter() - started) * 1000
        await interaction.edit_original_response(
            content=f"🏓 WebSocket: **{self.bot.latency * 1000:.0f} ms** | API: **{api_ms:.0f} ms**"
        )

    @app_commands.command(name='server', description='Show information about this server')
    async def server(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        embed = discord.Embed(title=guild.name, color=0x5865F2)
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        embed.add_field(name='Members', value=str(guild.member_count or 0))
        embed.add_field(name='The channel', value=str(len(guild.channels)))
        embed.add_field(name='Establish a date', value=discord.utils.format_dt(guild.created_at, "D"))
        embed.set_footer(text=f"The server ID is:{guild.id}")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='user', description='Show information about a user')
    @app_commands.rename(member='member')
    async def user(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        target = member or interaction.user
        if not isinstance(target, discord.Member):
            await interaction.response.send_message("Unable to retrieve this user's server information.", ephemeral=True)
            return
        embed = discord.Embed(title=target.display_name, color=target.color)
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name='Join Discord', value=discord.utils.format_dt(target.created_at, "D"))
        embed.add_field(
            name='Join Server',
            value=discord.utils.format_dt(target.joined_at, "D") if target.joined_at else 'Unknown',
        )
        embed.add_field(name='This is the highest ranking.', value=target.top_role.mention)
        embed.set_footer(text=f"The user ID is:{target.id}")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='purge', description='Delete recent messages in this channel')
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    @app_commands.describe(amount='The number of messages that need to be deleted')
    @app_commands.rename(amount='amount')
    async def purge(self, interaction: discord.Interaction, amount: app_commands.Range[int, 1, 100]) -> None:
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message('This instruction can only be used on general text channels.', ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        deleted = await channel.purge(limit=amount)
        await interaction.followup.send(f"🧹 Deleted **{len(deleted)}** messages.", ephemeral=True)

    @app_commands.command(name='about', description='Show runtime information and bot details')
    async def about(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            f"Python `{platform.python_version()}`|discord.py `{discord.__version__}`",
            ephemeral=True,
        )

    @app_commands.command(name='sync-commands', description='Sync slash commands')
    @app_commands.default_permissions(administrator=True)
    async def sync_commands(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        if not await self.bot.is_owner(interaction.user):
            await interaction.response.send_message(
                '🔐 Only the owner of Bot can synchronize instructions.', ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        target = discord.Object(id=guild.id)
        try:
            global_synced = await self.bot.tree.sync()
            self.bot.tree.copy_global_to(guild=target)
            guild_synced = await self.bot.tree.sync(guild=target)
        except (discord.Forbidden, discord.HTTPException):
            await interaction.followup.send(
                '❌ Sync failed. Ensure the Bot was invited with `applications.commands` scope.',
                ephemeral=True,
            )
            return
        await interaction.followup.send(
            f"🌍 It has been synchronized **{len(global_synced)}** global commands. \n"
            f"⚡ It was immediately synchronized. **{len(guild_synced)}** The order is: **{guild.name}**.",
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Tools(bot))
