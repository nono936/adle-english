from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot


LOOKUP_KEY_PATTERN = re.compile(r"^ADLE-[A-F0-9]{12}$")


def generate_lookup_key() -> str:
    return f"ADLE-{secrets.token_hex(6).upper()}"


def proxy_embed(*, content: str, lookup_key: str) -> discord.Embed:
    embed = discord.Embed(
        description=content,
        color=0x1ABC9C,
    )
    embed.set_footer(text=f"🔑 {lookup_key}")
    return embed


class ProxySpeech(
    commands.GroupCog,
    group_name='proxy-speech',
    group_description='Send messages with permission and look them up by key',
):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot

    async def new_lookup_key(self) -> str:
        for _ in range(5):
            lookup_key = generate_lookup_key()
            if not await self.bot.database.proxy_lookup_key_exists(lookup_key):
                return lookup_key
        raise RuntimeError("It's not possible to generate the only message gold")

    @app_commands.command(name='grant', description='Allow a member to post on your behalf')
    @app_commands.describe(member='Authorized members')
    @app_commands.rename(member='member')
    async def grant(self, interaction: discord.Interaction, member: discord.Member) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        if member.bot or member.id == interaction.user.id:
            await interaction.response.send_message('❌ Please select other real members.', ephemeral=True)
            return
        created = await self.bot.database.grant_proxy_speech(
            interaction.guild_id, interaction.user.id, member.id
        )
        message = (
            f"✅ Licensed {member.mention} Use the transparent persona feature on your behalf."
            if created
            else f"{member.mention} I\'ve already got your permission to speak."
        )
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name='revoke', description='Revoke permission to post on your behalf')
    @app_commands.describe(member='How to recover licensed members')
    @app_commands.rename(member='member')
    async def revoke(self, interaction: discord.Interaction, member: discord.Member) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        removed = await self.bot.database.revoke_proxy_speech(
            interaction.guild_id, interaction.user.id, member.id
        )
        await interaction.response.send_message(
            f"🛑 It has been recovered {member.mention} persona authorization."
            if removed
            else 'This member does not currently have your permission to speak.',
            ephemeral=True,
        )

    @app_commands.command(name='permissions', description='List members authorized to post on your behalf')
    async def permissions(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        delegates = await self.bot.database.list_proxy_speech_delegates(
            interaction.guild_id, interaction.user.id
        )
        description = (
            "\n".join(f"• <@{user_id}> (`{user_id}`)" for user_id in delegates[:25])
            if delegates
            else 'There is no authorization for anyone at this time.'
        )
        await interaction.response.send_message(
            embed=discord.Embed(
                title='🎙️ I have permission to speak', description=description, color=0x1ABC9C
            ),
            ephemeral=True,
        )

    @app_commands.command(name='send-proxy', description='Send a message for yourself or an authorizing member')
    @app_commands.describe(
        represented='Members to speak; the other party must first authorize you',
        content='Message to post on behalf of',
        channel='Send channels; leave empty for current channels',
    )
    @app_commands.rename(represented='represented', content='content', channel='channel')
    async def send_proxy(
        self,
        interaction: discord.Interaction,
        represented: discord.Member,
        content: app_commands.Range[str, 1, 1000],
        channel: discord.TextChannel | None = None,
    ) -> None:
        guild = interaction.guild
        requester = interaction.user
        target_channel = channel or interaction.channel
        if guild is None or not isinstance(requester, discord.Member):
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        if represented.bot:
            await interaction.response.send_message("❌ It's not possible to replace Bot.", ephemeral=True)
            return
        if not isinstance(target_channel, discord.TextChannel):
            await interaction.response.send_message('❌ Please select a general text channel.', ephemeral=True)
            return
        if represented.id != requester.id and not await self.bot.database.has_proxy_speech_permission(
            guild.id, represented.id, requester.id
        ):
            await interaction.response.send_message(
                f"🔐 {represented.mention} Please use it first. `/proxy-speech grant`.",
                ephemeral=True,
            )
            return
        bot_member = guild.me
        if bot_member is None:
            await interaction.response.send_message("❌ You can't get permission from a bot.", ephemeral=True)
            return
        permissions = target_channel.permissions_for(bot_member)
        if not (permissions.view_channel and permissions.send_messages and permissions.embed_links):
            await interaction.response.send_message('❌ The channel has no message or embedded permissions.', ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        if permissions.manage_webhooks:
            try:
                await self.bot.personas.create(target_channel, "proxy")
            except (discord.Forbidden, discord.HTTPException):
                pass
        lookup_key = await self.new_lookup_key()
        created_at = discord.utils.utcnow()
        sent = await self.bot.personas.send_as(
            target_channel,
            "proxy",
            username=f"{represented.display_name}|ADLE",
            avatar_url=represented.display_avatar.url,
            embed=proxy_embed(content=content, lookup_key=lookup_key),
        )
        if sent is None:
            await interaction.followup.send('❌ Could not send the message. Check channel permissions.', ephemeral=True)
            return
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        try:
            await self.bot.database.add_proxy_message_record(
                lookup_key=lookup_key,
                guild_id=guild.id,
                channel_id=target_channel.id,
                message_id=sent.id,
                requester_id=requester.id,
                represented_user_id=represented.id,
                content_hash=content_hash,
                created_at=created_at,
            )
        except sqlite3.Error:
            try:
                await sent.delete()
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass
            await interaction.followup.send(
                '❌ The message could not be logged and was not posted.', ephemeral=True
            )
            return
        await interaction.followup.send(
            f"`{lookup_key}`",
            ephemeral=True,
        )

    @app_commands.command(name='lookup', description='Look up a message by its ADLE key')
    @app_commands.describe(lookup_key='In the message, ADLE asks Goldilocks')
    @app_commands.rename(lookup_key='lookup-key')
    async def lookup(self, interaction: discord.Interaction, lookup_key: str) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        normalized = lookup_key.strip().upper()
        if not LOOKUP_KEY_PATTERN.fullmatch(normalized):
            await interaction.response.send_message('❌ This is not the correct format.', ephemeral=True)
            return
        record = await self.bot.database.get_proxy_message_record(normalized)
        if record is None or record.guild_id != interaction.guild_id:
            await interaction.response.send_message("❌ No record found for this server's persona messages.", ephemeral=True)
            return
        channel = interaction.guild.get_channel(record.channel_id) if interaction.guild else None
        status = "❓ It's not clear."
        if isinstance(channel, discord.TextChannel):
            try:
                await channel.fetch_message(record.message_id)
                status = '✅ The message is still there'
            except discord.NotFound:
                status = '🗑️ The message has been deleted'
            except (discord.Forbidden, discord.HTTPException):
                pass
        message_url = (
            f"https://discord.com/channels/{record.guild_id}/{record.channel_id}/{record.message_id}"
        )
        embed = discord.Embed(
            title="🔎 The results of the ADLE spokesperson's questionnaire",
            description=(
                f"**Persona:** <@{record.requester_id}> (`{record.requester_id}`)\n"
                f"**A spokesperson said:** <@{record.represented_user_id}> (`{record.represented_user_id}`)\n"
                f"**It\'s time to send:** {discord.utils.format_dt(record.created_at, 'F')}\n"
                f"**The status of the message:** {status}\n"
                f"**It\'s a mess:** `{record.content_hash[:16]}…`\n"
                f"**The original message:** [Go to see]{message_url})"
            ),
            color=0x1ABC9C,
        )
        embed.set_footer(text=f"Query key:{record.lookup_key}")
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(ProxySpeech(bot))
