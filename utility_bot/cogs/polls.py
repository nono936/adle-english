from __future__ import annotations

import json

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot
from ..utils import split_options


EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟")


class Polls(commands.GroupCog, group_name='polls', group_description='Create polls and count votes'):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot

    @app_commands.command(name='create', description='Create a reaction poll')
    @app_commands.describe(question="Question to ask", options="Enter 2 to 10 choices separated by |")
    @app_commands.rename(question='question', options='options')
    @app_commands.checks.cooldown(1, 10.0, key=lambda interaction: interaction.user.id)
    async def create(self, interaction: discord.Interaction, question: str, options: str) -> None:
        if interaction.guild is None or interaction.channel is None:
            await interaction.response.send_message('Voting can only be used on server channels.', ephemeral=True)
            return
        try:
            parsed = split_options(options)
        except ValueError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return

        lines = [f"{EMOJIS[index]}  {option}" for index, option in enumerate(parsed)]
        embed = discord.Embed(title=f"📊 {question[:240]}", description="\n".join(lines), color=0x5865F2)
        embed.set_footer(text=f"Created by {interaction.user.display_name} • Members can choose multiple options")

        await interaction.response.send_message(embed=embed)
        message = await interaction.original_response()
        for emoji in EMOJIS[: len(parsed)]:
            await message.add_reaction(emoji)

        await self.bot.database.add_poll(
            message_id=message.id,
            guild_id=interaction.guild.id,
            channel_id=interaction.channel.id,
            creator_id=interaction.user.id,
            question=question[:240],
            options=json.dumps(parsed, ensure_ascii=False),
        )

    @app_commands.command(name='end', description='Close a poll and show the results')
    @app_commands.describe(message_id="Message ID of the poll. Enable Discord Developer Mode to copy it.")
    @app_commands.rename(message_id='message-id')
    async def end(self, interaction: discord.Interaction, message_id: str) -> None:
        if interaction.guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        try:
            numeric_id = int(message_id)
        except ValueError:
            await interaction.response.send_message('The message ID must be a pure number.', ephemeral=True)
            return

        poll = await self.bot.database.get_poll(numeric_id)
        if poll is None or poll["guild_id"] != interaction.guild.id:
            await interaction.response.send_message("I can't find the ballot.", ephemeral=True)
            return
        if poll["closed"]:
            await interaction.response.send_message('The vote is over.', ephemeral=True)
            return
        can_manage = isinstance(interaction.user, discord.Member) and interaction.user.guild_permissions.manage_messages
        if interaction.user.id != poll["creator_id"] and not can_manage:
            await interaction.response.send_message('Only the issuer or administrator can end the vote.', ephemeral=True)
            return

        channel = self.bot.get_channel(poll["channel_id"])
        if not isinstance(channel, discord.TextChannel | discord.Thread):
            await interaction.response.send_message('The original polling channel is no longer available or no longer available.', ephemeral=True)
            return
        try:
            message = await channel.fetch_message(numeric_id)
        except discord.NotFound:
            await interaction.response.send_message('The original ballot information has been removed.', ephemeral=True)
            return

        options: list[str] = json.loads(poll["options"])
        counts: list[int] = []
        reaction_map = {str(reaction.emoji): max(reaction.count - 1, 0) for reaction in message.reactions}
        for emoji in EMOJIS[: len(options)]:
            counts.append(reaction_map.get(emoji, 0))

        maximum = max(counts, default=0)
        result_lines = []
        for index, (option, count) in enumerate(zip(options, counts, strict=True)):
            winner = " 🏆" if count == maximum and maximum > 0 else ""
            result_lines.append(f"{EMOJIS[index]} **{option}** — {count} votes{winner}")

        embed = discord.Embed(title=f"📊 Poll results: {poll['question']}", description="\n".join(result_lines), color=0x57F287)
        embed.set_footer(text="Poll closed. Totals reflect reactions at closing time.")
        await self.bot.database.close_poll(numeric_id)
        await interaction.response.send_message(embed=embed)


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(Polls(bot))
