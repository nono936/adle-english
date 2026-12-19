from __future__ import annotations

import logging

import discord
from discord.ext import commands

from ..bot import UtilityBot


UPDATE_CHANNEL_NAME = 'adle-updates'
UPDATE_CHANNEL_TOPIC = '📢 ADLE Utility Bot | Release notes and announcements'
CURRENT_RELEASE_ID = "english-edition-1"


class Updates(commands.Cog):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot
        self.initial_publish_done = False

    @staticmethod
    def release_embed() -> discord.Embed:
        embed = discord.Embed(
            title="📢 ADLE English Edition",
            description="ADLE now has an English edition with English commands, prompts, and notifications.",
            color=0x5865F2,
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(
            name="🧰 Getting started",
            value="Run `/help` to see the available commands and systems.",
            inline=False,
        )
        embed.add_field(
            name="🔑 Message lookup",
            value="Use `/proxy-speech lookup` with an ADLE key to find a message record.",
            inline=False,
        )
        embed.set_footer(text="Future updates and restart notices will appear in this channel.")
        return embed

    async def ensure_channel(self, guild: discord.Guild) -> discord.TextChannel | None:
        channel = discord.utils.find(
            lambda item: isinstance(item, discord.TextChannel)
            and (item.name == UPDATE_CHANNEL_NAME or item.topic == UPDATE_CHANNEL_TOPIC),
            guild.channels,
        )
        if isinstance(channel, discord.TextChannel):
            bot_member = guild.me
            if bot_member is not None:
                permissions = channel.permissions_for(bot_member)
                if not (
                    permissions.view_channel
                    and permissions.send_messages
                    and permissions.embed_links
                ) and bot_member.guild_permissions.manage_channels:
                    try:
                        overwrite = channel.overwrites_for(bot_member)
                        overwrite.view_channel = True
                        overwrite.send_messages = True
                        overwrite.embed_links = True
                        overwrite.read_message_history = True
                        overwrite.manage_messages = True
                        await channel.set_permissions(
                            bot_member,
                            overwrite=overwrite,
                            reason='Repaired ADLE renewed ad channel permissions',
                        )
                    except (discord.Forbidden, discord.HTTPException) as exc:
                        logging.warning(
                            'Repair of content channel updates fails: guild=%s error=%s',
                            guild.id,
                            type(exc).__name__,
                        )
            return channel
        bot_member = guild.me
        if bot_member is None or not bot_member.guild_permissions.manage_channels:
            logging.warning("I can't create an update channel: guild=%s Lack of access to management channels", guild.id)
            return None
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=False,
                read_message_history=True,
                add_reactions=True,
            ),
            bot_member: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                embed_links=True,
                read_message_history=True,
                manage_messages=True,
            ),
        }
        try:
            return await guild.create_text_channel(
                UPDATE_CHANNEL_NAME,
                topic=UPDATE_CHANNEL_TOPIC,
                overwrites=overwrites,
                reason='Create an ad channel to update the robot version of ADLE',
            )
        except (discord.Forbidden, discord.HTTPException) as exc:
            logging.warning(
                'Failed to create update channel: guild=%s error=%s', guild.id, type(exc).__name__
            )
            return None

    async def publish_to_guild(self, guild: discord.Guild) -> bool:
        if self.bot.settings.maintenance_mode:
            return False
        if await self.bot.database.has_update_announcement(guild.id, CURRENT_RELEASE_ID):
            return False
        channel = await self.ensure_channel(guild)
        if channel is None:
            return False
        bot_member = guild.me
        if bot_member is None:
            return False
        permissions = channel.permissions_for(bot_member)
        if not (permissions.view_channel and permissions.send_messages and permissions.embed_links):
            logging.warning("I can't publish the update: guild=%s channel=%s Inadequate authority", guild.id, channel.id)
            return False
        try:
            message = await channel.send(embed=self.release_embed())
            if permissions.manage_messages:
                try:
                    await message.pin(reason='Select the latest ADLE updates')
                except discord.HTTPException:
                    pass
        except (discord.Forbidden, discord.HTTPException) as exc:
            logging.warning(
                "It's a great way to get to know each other.%s error=%s", guild.id, type(exc).__name__
            )
            return False
        await self.bot.database.mark_update_announced(
            guild_id=guild.id,
            release_id=CURRENT_RELEASE_ID,
            channel_id=channel.id,
        )
        return True

    @commands.Cog.listener("on_ready")
    async def publish_current_release(self) -> None:
        if self.initial_publish_done or self.bot.settings.maintenance_mode:
            return
        self.initial_publish_done = True
        published = 0
        for guild in self.bot.guilds:
            if await self.publish_to_guild(guild):
                published += 1
        logging.info('ADLE update announcement has been posted to %d The server', published)

    @commands.Cog.listener("on_guild_join")
    async def publish_when_joining(self, guild: discord.Guild) -> None:
        await self.publish_to_guild(guild)


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(Updates(bot))
