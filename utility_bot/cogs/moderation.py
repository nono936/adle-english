from __future__ import annotations

import logging
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot
from ..database import MISSING_LOCK_STATE


LOG_CHANNEL_NAME = 'adle-moderation-log'
LOG_CHANNEL_TOPIC = '⚖️ ADLE multifunctional assistant|Warning, It is forbidden.,Output and channel management records'


class Moderation(
    commands.GroupCog,
    group_name='moderation',
    group_description='Warnings, timeouts, kicks, and channel controls',
):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot

    async def validate_target(
        self, interaction: discord.Interaction, member: discord.Member
    ) -> bool:
        guild = interaction.guild
        actor = interaction.user
        bot_member = guild.me if guild else None
        if guild is None or not isinstance(actor, discord.Member) or bot_member is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return False
        if member.id == actor.id:
            await interaction.response.send_message("❌ It's not possible to do this on your own.", ephemeral=True)
            return False
        if member.id == guild.owner_id:
            await interaction.response.send_message('❌ It is not possible to execute the operation on the server owner.', ephemeral=True)
            return False
        if actor.id != guild.owner_id and member.top_role >= actor.top_role:
            await interaction.response.send_message(
                '❌ You have to be at the top of your class above your target membership.', ephemeral=True
            )
            return False
        if member.top_role >= bot_member.top_role:
            await interaction.response.send_message(
                '❌ The highest profile of a bot must be higher than the target member.', ephemeral=True
            )
            return False
        return True

    async def ensure_log_channel(self, guild: discord.Guild) -> discord.TextChannel | None:
        channel = discord.utils.find(
            lambda item: isinstance(item, discord.TextChannel)
            and (item.name == LOG_CHANNEL_NAME or item.topic == LOG_CHANNEL_TOPIC),
            guild.channels,
        )
        if isinstance(channel, discord.TextChannel):
            return channel
        bot_member = guild.me
        if bot_member is None or not bot_member.guild_permissions.manage_channels:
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
            if (
                permissions.administrator
                or permissions.manage_guild
                or permissions.manage_channels
                or permissions.moderate_members
                or permissions.kick_members
            ):
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                )
        try:
            return await guild.create_text_channel(
                LOG_CHANNEL_NAME,
                topic=LOG_CHANNEL_TOPIC,
                overwrites=overwrites,
                reason='Create an ADLE management operating log',
            )
        except (discord.Forbidden, discord.HTTPException):
            return None

    async def send_log(
        self,
        interaction: discord.Interaction,
        *,
        action: str,
        reason: str,
        target: discord.Member | None = None,
        channel: discord.TextChannel | None = None,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            return
        log_channel = await self.ensure_log_channel(guild)
        if log_channel is None:
            logging.warning("I can't create or access a management journal: guild=%s", guild.id)
            return
        target_text = (
            f"{target.mention}|{target} (`{target.id}`)"
            if target is not None
            else f"{channel.mention} (`{channel.id}`)" if channel is not None else 'No, not at all.'
        )
        embed = discord.Embed(
            title=f"⚖️ {action}",
            color=0xE67E22,
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(name='The goal:', value=target_text, inline=False)
        embed.add_field(
            name='The executive',
            value=f"{interaction.user.mention} (`{interaction.user.id}`)",
            inline=False,
        )
        embed.add_field(name='Reasons/Contents', value=reason[:1000], inline=False)
        await self.bot.personas.send(log_channel, "moderation", embed=embed)

    @app_commands.command(name='warn', description='Record a warning for a member')
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    @app_commands.describe(member='Members to be warned', reason='Warning on why')
    @app_commands.rename(member='member', reason='reason')
    async def warn(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: app_commands.Range[str, 2, 500],
    ) -> None:
        if not await self.validate_target(interaction, member):
            return
        warning = await self.bot.database.add_moderation_warning(
            guild_id=interaction.guild_id,
            user_id=member.id,
            moderator_id=interaction.user.id,
            reason=reason.strip(),
        )
        await interaction.response.send_message(
            f"⚠️ Warned {member.mention}It\'s a warning number:`#{warning.id}`\nThe reason:**{warning.reason}**"
        )
        try:
            await member.send(
                f"⚠️ You are in **{interaction.guild.name}** I\'ve been warned.\n"
                f"The reason:**{warning.reason}**|The number is:`#{warning.id}`"
            )
        except (discord.Forbidden, discord.HTTPException):
            pass
        await self.send_log(interaction, action='Warning for new members', reason=warning.reason, target=member)

    @app_commands.command(name='warning-history', description="Show the member's latest warnings")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    @app_commands.describe(member='Members to be questioned')
    @app_commands.rename(member='member')
    async def warning_history(
        self, interaction: discord.Interaction, member: discord.Member
    ) -> None:
        if interaction.guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        warnings = await self.bot.database.list_moderation_warnings(
            interaction.guild.id, member.id
        )
        if not warnings:
            await interaction.response.send_message(
                f"✅ {member.mention} There are currently no warnings.", ephemeral=True
            )
            return
        lines = [
            f"`#{item.id}` {discord.utils.format_dt(item.created_at, 'd')}|{item.reason[:120]}|<@{item.moderator_id}>"
            for item in warnings
        ]
        embed = discord.Embed(
            title=f"⚠️ {member.display_name} Warning documents",
            description="\n".join(lines),
            color=0xFEE75C,
        )
        embed.set_footer(text=f"This is a great opportunity. {len(warnings)} What is it?|Member ID:{member.id}")
        await interaction.response.send_message(
            embed=embed, ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
        )

    @app_commands.command(name='remove-warning', description='Remove a warning by ID')
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    @app_commands.describe(warning_id='The warning number to be removed')
    @app_commands.rename(warning_id='warning-id')
    async def remove_warning(self, interaction: discord.Interaction, warning_id: int) -> None:
        if interaction.guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        warning = await self.bot.database.remove_moderation_warning(
            interaction.guild.id, warning_id
        )
        if warning is None:
            await interaction.response.send_message("❌ I can't find this warning.", ephemeral=True)
            return
        member = interaction.guild.get_member(warning.user_id)
        await interaction.response.send_message(
            f"✅ Warnings have been removed `#{warning.id}`.", ephemeral=True
        )
        await self.send_log(
            interaction,
            action='Removing members warned',
            reason=f"This is a warning:{warning.reason}",
            target=member,
        )

    @app_commands.command(name='timeout-member', description='Temporarily restrict a member from participating')
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    @app_commands.describe(member='Members to be banned from speaking', minutes='Minutes of silence, maximum 28 days', reason='Why is this happening?')
    @app_commands.rename(member='member', minutes='minutes', reason='reason')
    async def timeout_member(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        minutes: app_commands.Range[int, 1, 40_320],
        reason: app_commands.Range[str, 2, 500],
    ) -> None:
        if not await self.validate_target(interaction, member):
            return
        try:
            await member.timeout(
                discord.utils.utcnow() + timedelta(minutes=minutes),
                reason=f"{interaction.user}:{reason}"[:512],
            )
        except (discord.Forbidden, discord.HTTPException):
            await interaction.response.send_message(
                "❌ If you don't want to be a bot, please check the order of bot permissions and identity.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"🔇 It\'s been a while {member.mention} It is forbidden. **{minutes:,} It\'s been a while.**.\nThe reason:**{reason}**"
        )
        await self.send_log(
            interaction,
            action='Restricted speech',
            reason=f"{minutes:,} It\'s been a while.|{reason}",
            target=member,
        )

    @app_commands.command(name='remove-timeout', description="Remove a member's timeout")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    @app_commands.describe(member='Members to be released from parole', reason='Why is this happening?')
    @app_commands.rename(member='member', reason='reason')
    async def remove_timeout(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: app_commands.Range[str, 2, 500] = 'Administrators lifted the ban',
    ) -> None:
        if not await self.validate_target(interaction, member):
            return
        try:
            await member.timeout(None, reason=f"{interaction.user}:{reason}"[:512])
        except (discord.Forbidden, discord.HTTPException):
            await interaction.response.send_message('❌ This is not the end of the world.', ephemeral=True)
            return
        await interaction.response.send_message(f"🔊 It has been removed. {member.mention} It is illegal.")
        await self.send_log(interaction, action='The ban was lifted', reason=reason, target=member)

    @app_commands.command(name='kick-member', description='Kick a member from the server')
    @app_commands.default_permissions(kick_members=True)
    @app_commands.checks.has_permissions(kick_members=True)
    @app_commands.describe(member='Members to be withdrawn', reason='Why is this happening?')
    @app_commands.rename(member='member', reason='reason')
    async def kick_member(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: app_commands.Range[str, 2, 500],
    ) -> None:
        if not await self.validate_target(interaction, member):
            return
        try:
            await member.kick(reason=f"{interaction.user}:{reason}"[:512])
        except (discord.Forbidden, discord.HTTPException):
            await interaction.response.send_message(
                '❌ If the bot fails, please check the order of bot permissions and identity.', ephemeral=True
            )
            return
        await interaction.response.send_message(f"👢 It\'s been a while **{member}** Get the server out.")
        await self.send_log(interaction, action='Members are excluded', reason=reason, target=member)

    @app_commands.command(name='lock-channel', description='Prevent members from sending messages in a channel')
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    @app_commands.describe(channel='The channel needs to be locked; the current channel should be left empty', reason='Why is this happening?')
    @app_commands.rename(channel='channel', reason='reason')
    async def lock_channel(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel | None = None,
        reason: app_commands.Range[str, 2, 500] = 'Administrators shut down the channel',
    ) -> None:
        target = channel or interaction.channel
        guild = interaction.guild
        if guild is None or not isinstance(target, discord.TextChannel):
            await interaction.response.send_message('Please select a general text channel.', ephemeral=True)
            return
        overwrite = target.overwrites_for(guild.default_role)
        stored = await self.bot.database.save_channel_lock_state(
            guild.id, target.id, overwrite.send_messages
        )
        if not stored:
            await interaction.response.send_message('🔒 The channel has been blocked by the system.', ephemeral=True)
            return
        overwrite.send_messages = False
        try:
            await target.set_permissions(
                guild.default_role,
                overwrite=overwrite,
                reason=f"{interaction.user}:{reason}"[:512],
            )
        except (discord.Forbidden, discord.HTTPException):
            await self.bot.database.pop_channel_lock_state(guild.id, target.id)
            await interaction.response.send_message('❌ The channel has been shut down.', ephemeral=True)
            return
        await interaction.response.send_message(f"🔒 Closed {target.mention}.")
        await self.send_log(
            interaction, action='Closing channels', reason=reason, channel=target
        )

    @app_commands.command(name='unlock-channel', description='Restore sending permissions in a locked channel')
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    @app_commands.describe(channel='Unlocked channels to be unlocked; left empty for current channels', reason='Why is this happening?')
    @app_commands.rename(channel='channel', reason='reason')
    async def unlock_channel(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel | None = None,
        reason: app_commands.Range[str, 2, 500] = 'Administrators unlocked the channel',
    ) -> None:
        target = channel or interaction.channel
        guild = interaction.guild
        if guild is None or not isinstance(target, discord.TextChannel):
            await interaction.response.send_message('Please select a general text channel.', ephemeral=True)
            return
        previous = await self.bot.database.pop_channel_lock_state(guild.id, target.id)
        if previous is MISSING_LOCK_STATE:
            await interaction.response.send_message('🔓 This channel does not have a system for locking records.', ephemeral=True)
            return
        overwrite = target.overwrites_for(guild.default_role)
        overwrite.send_messages = previous
        try:
            await target.set_permissions(
                guild.default_role,
                overwrite=overwrite,
                reason=f"{interaction.user}:{reason}"[:512],
            )
        except (discord.Forbidden, discord.HTTPException):
            await self.bot.database.save_channel_lock_state(guild.id, target.id, previous)
            await interaction.response.send_message("❌ It's time to unlock the failures.", ephemeral=True)
            return
        await interaction.response.send_message(f"🔓 It has been removed. {target.mention} It\'s not easy.")
        await self.send_log(
            interaction, action='Unlocking the channel', reason=reason, channel=target
        )


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(Moderation(bot))
