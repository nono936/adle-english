from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import discord
from discord import app_commands
from discord.ext import commands, tasks

from ..bot import UtilityBot
from ..utils import parse_duration


class Notifications(commands.GroupCog, group_name='notifications', group_description='Create reminders and schedule announcements'):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot
        try:
            self.timezone = ZoneInfo(bot.settings.timezone)
        except ZoneInfoNotFoundError:
            self.timezone = UTC
        self.dispatch_notifications.start()

    async def cog_unload(self) -> None:
        self.dispatch_notifications.cancel()

    @app_commands.command(name='remind', description='Set a personal reminder')
    @app_commands.describe(after='For example, 10m, 2h 30m, or 1d', message='Reminder message')
    @app_commands.rename(after='after', message='message')
    async def remind(self, interaction: discord.Interaction, after: str, message: str) -> None:
        if interaction.guild is None or interaction.channel is None:
            await interaction.response.send_message('Reminders are available in server channels.', ephemeral=True)
            return
        try:
            duration = parse_duration(after)
        except ValueError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        if len(message) > 1000:
            await interaction.response.send_message('Reminders can be up to 1,000 characters.', ephemeral=True)
            return

        due_at = datetime.now(UTC) + duration
        notification_id = await self.bot.database.add_notification(
            guild_id=interaction.guild.id,
            channel_id=interaction.channel.id,
            creator_id=interaction.user.id,
            message=message,
            due_at=due_at,
        )
        local_due = due_at.astimezone(self.timezone)
        await interaction.response.send_message(
            f"⏰ Reminder `#{notification_id}` is due <t:{int(due_at.timestamp())}:R>"
            f" ({local_due:%Y-%m-%d %H:%M})",
            ephemeral=True,
        )

    @app_commands.command(name='list-reminders', description='List your pending reminders')
    async def list_reminders(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        entries = await self.bot.database.list_notifications(interaction.user.id, interaction.guild.id)
        if not entries:
            await interaction.response.send_message('You have no pending reminders.', ephemeral=True)
            return
        lines = [
            f"`#{item.id}` <t:{int(item.due_at.timestamp())}:R> — {item.message[:80]}"
            for item in entries
        ]
        await interaction.response.send_message('## Your reminders\n' + "\n".join(lines), ephemeral=True)

    @app_commands.command(name='cancel', description='Cancel a pending reminder')
    @app_commands.describe(reminder_id='Find the reminder ID using /notifications list-reminders')
    @app_commands.rename(reminder_id='reminder-id')
    async def cancel(self, interaction: discord.Interaction, reminder_id: int) -> None:
        if interaction.guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        deleted = await self.bot.database.cancel_notification(reminder_id, interaction.user.id, interaction.guild.id)
        message = 'Reminder canceled.' if deleted else 'The reminder was not found or has already been sent.'
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name='announce', description='Schedule an announcement in a text channel')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(after='For example, 30m, 2h, or 1d', message='Announcement message', channel='Channel that will receive the announcement')
    @app_commands.rename(after='after', message='message', channel='channel')
    async def announce(
        self,
        interaction: discord.Interaction,
        after: str,
        message: str,
        channel: discord.TextChannel,
    ) -> None:
        if interaction.guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        try:
            duration = parse_duration(after)
        except ValueError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        if len(message) > 1500:
            await interaction.response.send_message('Announcements can be up to 1,500 characters.', ephemeral=True)
            return

        due_at = datetime.now(UTC) + duration
        notification_id = await self.bot.database.add_notification(
            guild_id=interaction.guild.id,
            channel_id=channel.id,
            creator_id=interaction.user.id,
            message=message,
            due_at=due_at,
            kind="announcement",
        )
        await interaction.response.send_message(
            f"📣 Announcement `#{notification_id}` is scheduled for <t:{int(due_at.timestamp())}:R> in {channel.mention}.",
            ephemeral=True,
        )

    @tasks.loop(seconds=10)
    async def dispatch_notifications(self) -> None:
        if self.bot.settings.maintenance_mode:
            return
        entries = await self.bot.database.due_notifications(datetime.now(UTC))
        for entry in entries:
            channel = self.bot.get_channel(entry.channel_id)
            if not isinstance(channel, discord.abc.Messageable):
                try:
                    channel = await self.bot.fetch_channel(entry.channel_id)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):

                    await self.bot.database.mark_delivered(entry.id)
                    continue
            try:
                if entry.kind == "announcement":
                    content = f"📣 **Scheduled announcement**\n{entry.message}"
                else:
                    content = f"⏰ <@{entry.creator_id}> Reminder:\n{entry.message}"
                if isinstance(channel, discord.TextChannel):
                    await self.bot.personas.send(
                        channel,
                        "notifications",
                        content=content,
                        allowed_mentions=discord.AllowedMentions(users=True),
                    )
                else:
                    await channel.send(content)
            except (discord.Forbidden, discord.HTTPException):
                continue
            await self.bot.database.mark_delivered(entry.id)

    @dispatch_notifications.before_loop
    async def before_dispatch(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(Notifications(bot))
