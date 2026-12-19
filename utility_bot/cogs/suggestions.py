from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot
from ..database import Suggestion, SuggestionConfig


def suggestion_embed(
    suggestion_id: int | None,
    *,
    title: str,
    content: str,
    creator: discord.abc.User,
    anonymous: bool,
    closed: bool = False,
    upvotes: int | None = None,
    downvotes: int | None = None,
) -> discord.Embed:
    number = f"#{suggestion_id}" if suggestion_id is not None else 'New suggestions'
    embed = discord.Embed(
        title=f"{'🔒' if closed else '💡'} What is it? {number}|{title}",
        description=content,
        color=0x95A5A6 if closed else 0xFEE75C,
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(
        name='Submitters',
        value='Anonymous members 🕶️' if anonymous else f"{creator.mention} (`{creator.id}`)",
        inline=False,
    )
    if closed:
        embed.add_field(
            name='In the end, the votes were cast.',
            value=f"👍 **{upvotes or 0}**|👎 **{downvotes or 0}**",
            inline=False,
        )
        embed.set_footer(text='Voting is closed')
    else:
        embed.set_footer(text="It's a great way to get started. 👍 Supported,👎 It's the opposite.|Everyone can choose their own reaction")
    return embed


class SuggestionModal(discord.ui.Modal, title='💡 Submit server recommendations'):
    suggestion_title = discord.ui.TextInput(
        label='Subtitles suggested',
        placeholder='In a word, explain your advice.',
        min_length=2,
        max_length=100,
    )
    suggestion_content = discord.ui.TextInput(
        label='Details of the event',
        placeholder='Please explain your suggestions.,Causes and expected effects',
        style=discord.TextStyle.paragraph,
        min_length=5,
        max_length=1500,
    )

    def __init__(self, cog: "Suggestions", guild_id: int, user_id: int, anonymous: bool) -> None:
        super().__init__(timeout=300)
        self.cog = cog
        self.guild_id = guild_id
        self.user_id = user_id
        self.anonymous = anonymous

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message('This is not your list of recommendations.', ephemeral=True)
            return
        config = self.cog.configs.get(self.guild_id)
        guild = interaction.guild
        if config is None or guild is None:
            await interaction.response.send_message('The advisory system is not currently in place.', ephemeral=True)
            return
        channel = guild.get_channel(config.channel_id)
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("I don't see any recommended channels.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        title = str(self.suggestion_title.value).strip()
        content = str(self.suggestion_content.value).strip()
        embed = suggestion_embed(
            None,
            title=title,
            content=content,
            creator=interaction.user,
            anonymous=self.anonymous,
        )
        try:
            sent = await self.cog.bot.personas.send(
                channel,
                "suggestions",
                embed=embed,
            )
        except (discord.Forbidden, discord.HTTPException):
            await interaction.followup.send('❌ It is suggested that the publication fails, please notify the administrator to check the authorization.', ephemeral=True)
            return
        if sent is None:
            await interaction.followup.send('❌ This is not a good idea.', ephemeral=True)
            return
        suggestion = await self.cog.bot.database.add_suggestion(
            guild_id=guild.id,
            channel_id=channel.id,
            message_id=sent.id,
            creator_id=interaction.user.id,
            title=title,
            content=content,
            anonymous=self.anonymous,
        )
        final_embed = suggestion_embed(
            suggestion.id,
            title=title,
            content=content,
            creator=interaction.user,
            anonymous=self.anonymous,
        )
        try:
            await sent.edit(embed=final_embed)
            await sent.add_reaction("👍")
            await sent.add_reaction("👎")
        except (discord.Forbidden, discord.HTTPException):
            pass
        await interaction.followup.send(
            f"✅ What is it? `#{suggestion.id}` Published {channel.mention}!",
            ephemeral=True,
        )


class Suggestions(
    commands.GroupCog,
    group_name='suggestions',
    group_description='Collect suggestions and vote on them',
):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot
        self.configs: dict[int, SuggestionConfig] = {}

    async def cog_load(self) -> None:
        configs = await self.bot.database.list_suggestion_configs()
        self.configs = {config.guild_id: config for config in configs}

    @app_commands.command(name='enable', description='Set the channel for suggestions')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(channel='Recommended channels for distribution and voting')
    @app_commands.rename(channel='channel')
    async def enable(self, interaction: discord.Interaction, channel: discord.TextChannel) -> None:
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
                f"❌ Bot must be able to {channel.mention} Send embeds, add reactions, and read message history.",
                ephemeral=True,
            )
            return
        await self.bot.database.set_suggestion_config(guild.id, channel.id)
        self.configs[guild.id] = SuggestionConfig(guild.id, channel.id, True)
        await interaction.response.send_message(
            f"💡 The recommendation system has been activated! recommendations will be released {channel.mention}.", ephemeral=True
        )

    @app_commands.command(name='submit', description='Open the suggestion form')
    @app_commands.describe(anonymous='Do you hide your identity?')
    @app_commands.rename(anonymous='anonymous')
    @app_commands.checks.cooldown(1, 60, key=lambda interaction: (interaction.guild_id, interaction.user.id))
    async def submit(self, interaction: discord.Interaction, anonymous: bool = False) -> None:
        guild = interaction.guild
        if guild is None or guild.id not in self.configs:
            await interaction.response.send_message('The advisory system is not currently in place.', ephemeral=True)
            return
        await interaction.response.send_modal(
            SuggestionModal(self, guild.id, interaction.user.id, anonymous)
        )

    @app_commands.command(name='view', description='View a suggestion and its original message')
    @app_commands.describe(suggestion_id='Recommended number')
    @app_commands.rename(suggestion_id='suggestion-id')
    async def view(self, interaction: discord.Interaction, suggestion_id: int) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        suggestion = await self.bot.database.get_suggestion(guild.id, suggestion_id)
        if suggestion is None:
            await interaction.response.send_message("❌ I can't find any suggestions.", ephemeral=True)
            return
        url = (
            f"https://discord.com/channels/{guild.id}/{suggestion.channel_id}/{suggestion.message_id}"
        )
        status = '🔒 Closed' if suggestion.closed else '🟢 In the voting'
        await interaction.response.send_message(
            f"💡 **Recommended #{suggestion.id}|{suggestion.title}**\n"
            f"The state of affairs:{status}\n[To the original suggestion]{url})",
            ephemeral=True,
        )

    async def fetch_message(
        self, guild: discord.Guild, suggestion: Suggestion
    ) -> tuple[discord.TextChannel | None, discord.Message | None]:
        channel = guild.get_channel(suggestion.channel_id)
        if not isinstance(channel, discord.TextChannel):
            return None, None
        try:
            return channel, await channel.fetch_message(suggestion.message_id)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return channel, None

    @app_commands.command(name='close', description='Close a suggestion and count votes')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(suggestion_id='Recommended number')
    @app_commands.rename(suggestion_id='suggestion-id')
    async def close(self, interaction: discord.Interaction, suggestion_id: int) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        suggestion = await self.bot.database.get_suggestion(guild.id, suggestion_id)
        if suggestion is None or suggestion.closed:
            await interaction.response.send_message("I don't see any suggestions in the vote.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        _, message = await self.fetch_message(guild, suggestion)
        if message is None:
            await interaction.followup.send("❌ I don't have any suggestions.", ephemeral=True)
            return
        counts = {str(reaction.emoji): max(0, reaction.count - int(reaction.me)) for reaction in message.reactions}
        creator = guild.get_member(suggestion.creator_id) or self.bot.get_user(suggestion.creator_id)
        if creator is None:
            creator = interaction.user
        embed = suggestion_embed(
            suggestion.id,
            title=suggestion.title,
            content=suggestion.content,
            creator=creator,
            anonymous=suggestion.anonymous,
            closed=True,
            upvotes=counts.get("👍", 0),
            downvotes=counts.get("👎", 0),
        )
        try:
            await message.edit(embed=embed)
            await message.clear_reactions()
        except (discord.Forbidden, discord.HTTPException):
            await interaction.followup.send("❌ It's not possible to update the recommendations.", ephemeral=True)
            return
        await self.bot.database.close_suggestion(guild.id, suggestion.id)
        await interaction.followup.send(
            f"🔒 The Council is closed `#{suggestion.id}`|👍 {counts.get('👍', 0)}|👎 {counts.get('👎', 0)}",
            ephemeral=True,
        )

    @app_commands.command(name='delete', description='Delete a suggestion and its record')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(suggestion_id='Recommended number')
    @app_commands.rename(suggestion_id='suggestion-id')
    async def delete(self, interaction: discord.Interaction, suggestion_id: int) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        suggestion = await self.bot.database.get_suggestion(guild.id, suggestion_id)
        if suggestion is None:
            await interaction.response.send_message("❌ I can't find any suggestions.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        _, message = await self.fetch_message(guild, suggestion)
        if message is not None:
            try:
                await message.delete()
            except (discord.Forbidden, discord.HTTPException):
                await interaction.followup.send("❌ It's not possible to remove the advice.", ephemeral=True)
                return
        await self.bot.database.delete_suggestion(guild.id, suggestion.id)
        await interaction.followup.send(f"🗑️ Recommendations have been removed `#{suggestion.id}`.", ephemeral=True)

    @app_commands.command(name='status', description='View suggestion settings')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def status(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        config = self.configs.get(guild.id) if guild else None
        await interaction.response.send_message(
            f"💡 The advisory system has been activated|The channel broadcasts:<#{config.channel_id}>"
            if config
            else 'The advisory system is not currently in place.',
            ephemeral=True,
        )

    @app_commands.command(name='disable', description='Disable new suggestions')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def disable(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        disabled = await self.bot.database.disable_suggestion_config(guild.id)
        self.configs.pop(guild.id, None)
        await interaction.response.send_message(
            '🌙 The system of recommendations has been discontinued; both recommendations will remain.' if disabled else 'The advisory system is not currently in place.',
            ephemeral=True,
        )


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(Suggestions(bot))
