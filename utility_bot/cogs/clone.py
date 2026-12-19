from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot
from ..personas import PERSONAS


PERSONA_CHOICES = [
    app_commands.Choice(name=name, value=key)
    for key, (name, _, _) in PERSONAS.items()
]


class CloneSystem(
    commands.GroupCog,
    group_name='personas',
    group_description='Create and manage ADLE webhook personas',
):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot

    @staticmethod
    async def resolve_channel(
        interaction: discord.Interaction, channel: discord.TextChannel | None
    ) -> discord.TextChannel | None:
        target = channel or interaction.channel
        if not isinstance(target, discord.TextChannel):
            await interaction.response.send_message(
                '❌ This is the only way to identify yourself based on the usual text channels.', ephemeral=True
            )
            return None
        return target

    @app_commands.command(name='info', description='Learn how webhook personas work')
    async def info(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(
            title='🤖 ADLE Webhook Persona System',
            description=(
                'The robot is responsible for receiving commands and operating permissions, and each system uses different names and emoji to send messages.\n'
                "No extra Bot Token needed, and high permissions like banning won't be given to the Webhook."
            ),
            color=0x5865F2,
        )
        embed.add_field(
            name='Can be used separately',
            value="\n".join(f"{name} — {description}" for name, description, _ in PERSONAS.values()),
            inline=False,
        )
        embed.set_footer(text='Admin is available /personas create-persona, It was removed.,The state of affairs, Testing')
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name='create-persona', description='Create a persona webhook in a channel')
    @app_commands.default_permissions(manage_webhooks=True)
    @app_commands.checks.has_permissions(manage_webhooks=True)
    @app_commands.choices(persona=PERSONA_CHOICES)
    @app_commands.describe(persona='The system to be built separately', channel='Create channels; leave them empty for current channels')
    @app_commands.rename(persona='persona', channel='channel')
    async def create_persona(
        self,
        interaction: discord.Interaction,
        persona: str,
        channel: discord.TextChannel | None = None,
    ) -> None:
        target = await self.resolve_channel(interaction, channel)
        if target is None:
            return
        bot_member = target.guild.me
        if bot_member is None or not target.permissions_for(bot_member).manage_webhooks:
            await interaction.response.send_message(
                f"❌ I\'m going to Bot. {target.mention} Lacks \'Manage Webhook\' permission.", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        try:
            webhook, created = await self.bot.personas.create(target, persona)
        except (discord.Forbidden, discord.HTTPException):
            await interaction.followup.send('❌ Webhook persona creation failed. Please check permissions.', ephemeral=True)
            return
        name, description, color = PERSONAS[persona]
        if created:
            embed = discord.Embed(
                title=f"{name} It\'s on!",
                description=f"{description}\nAfter that, the corresponding system of the channel can be sent by me. ✨",
                color=color,
            )
            await webhook.send(embed=embed, wait=True)
        message = 'It has been established' if created else 'It already exists'
        await interaction.followup.send(
            f"✅ {name} {message}What is it? {target.mention}.", ephemeral=True
        )

    @app_commands.command(name='remove-persona', description='Remove a persona webhook from a channel')
    @app_commands.default_permissions(manage_webhooks=True)
    @app_commands.checks.has_permissions(manage_webhooks=True)
    @app_commands.choices(persona=PERSONA_CHOICES)
    @app_commands.describe(persona='The system needs to be removed', channel='The channel is available; it is free for current channels')
    @app_commands.rename(persona='persona', channel='channel')
    async def remove_persona(
        self,
        interaction: discord.Interaction,
        persona: str,
        channel: discord.TextChannel | None = None,
    ) -> None:
        target = await self.resolve_channel(interaction, channel)
        if target is None:
            return
        await interaction.response.defer(ephemeral=True)
        removed = await self.bot.personas.delete(target, persona)
        name = PERSONAS[persona][0]
        await interaction.followup.send(
            f"🗑️ It has been removed {target.mention} What is it? {name}."
            if removed
            else f"Can\'t find it {target.mention} What is it? {name}.",
            ephemeral=True,
        )

    @app_commands.command(name='status', description='List persona webhooks in this server')
    @app_commands.default_permissions(manage_webhooks=True)
    @app_commands.checks.has_permissions(manage_webhooks=True)
    async def status(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        configs = await self.bot.database.list_persona_webhooks(guild.id)
        if not configs:
            await interaction.response.send_message('There is no Webhook identity yet.', ephemeral=True)
            return
        lines = [
            f"• {PERSONAS.get(config.persona, (config.persona, '', 0))[0]} — <#{config.channel_id}>"
            for config in configs
        ]
        embed = discord.Embed(
            title='🤖 ADLE identified itself as established',
            description="\n".join(lines[:25]),
            color=0x5865F2,
        )
        embed.set_footer(text=f"Total {len(configs)} Webhook identified himself")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name='test-persona', description='Send a test message as a persona')
    @app_commands.default_permissions(manage_webhooks=True)
    @app_commands.checks.has_permissions(manage_webhooks=True)
    @app_commands.choices(persona=PERSONA_CHOICES)
    @app_commands.describe(persona='Separation to be tested', channel='Testing channels; left empty for current channels')
    @app_commands.rename(persona='persona', channel='channel')
    async def test_persona(
        self,
        interaction: discord.Interaction,
        persona: str,
        channel: discord.TextChannel | None = None,
    ) -> None:
        target = await self.resolve_channel(interaction, channel)
        if target is None:
            return
        await interaction.response.defer(ephemeral=True)
        name, description, color = PERSONAS[persona]
        embed = discord.Embed(
            title=f"{name} The test was successful! 🎊",
            description=description,
            color=color,
        )
        sent = await self.bot.personas.send(
            target,
            persona,
            embed=embed,
            fallback=False,
        )
        await interaction.followup.send(
            f"✅ The test information has been sent {target.mention}."
            if sent is not None
            else '❌ This channel has not yet been established, so please use it first. `/personas create-persona`.',
            ephemeral=True,
        )


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(CloneSystem(bot))
