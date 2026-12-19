from __future__ import annotations

import ast
import operator
import random
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot


MAX_CALCULATION_ABS = 10**100
CALCULATION_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def calculate(expression: str) -> int | float:
    if len(expression) > 100:
        raise ValueError('Calculator maximum of 100 characters')
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError('Calculated format error') from exc

    def evaluate(node: ast.AST, depth: int = 0) -> int | float:
        if depth > 20:
            raise ValueError('Calculation is too complicated')
        if isinstance(node, ast.Expression):
            return evaluate(node.body, depth + 1)
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool)
        ):
            value = node.value
        elif isinstance(node, ast.UnaryOp) and type(node.op) in CALCULATION_OPERATORS:
            value = CALCULATION_OPERATORS[type(node.op)](evaluate(node.operand, depth + 1))
        elif isinstance(node, ast.BinOp) and type(node.op) in CALCULATION_OPERATORS:
            left = evaluate(node.left, depth + 1)
            right = evaluate(node.right, depth + 1)
            if isinstance(node.op, ast.Pow) and abs(right) > 12:
                raise ValueError('The index cannot exceed 12.')
            value = CALCULATION_OPERATORS[type(node.op)](left, right)
        else:
            raise ValueError('Supported only by numbers, This is a list of countries in the world. **')
        if isinstance(value, complex) or abs(value) > MAX_CALCULATION_ABS:
            raise ValueError('The calculations are too big')
        return value

    try:
        return evaluate(tree)
    except ZeroDivisionError as exc:
        raise ValueError("Can't divide by zero") from exc
    except OverflowError as exc:
        raise ValueError('The calculations are too big') from exc


class Utilities(
    commands.GroupCog,
    group_name='utilities',
    group_description='Look up Discord details and use everyday tools',
):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot
        try:
            self.timezone = ZoneInfo(bot.settings.timezone)
        except ZoneInfoNotFoundError:
            self.timezone = ZoneInfo("UTC")

    @app_commands.command(name='avatar', description="Show a member's avatar")
    @app_commands.describe(member='Members to see; leave a void for themselves')
    @app_commands.rename(member='member')
    async def avatar(
        self, interaction: discord.Interaction, member: discord.Member | None = None
    ) -> None:
        target = member or interaction.user
        avatar = target.display_avatar
        embed = discord.Embed(
            title=f"🖼️ {target.display_name} The head",
            color=getattr(target, "color", discord.Color.blurple()),
        )
        embed.set_image(url=avatar.with_size(1024).url)
        embed.add_field(
            name='Download the format',
            value=" · ".join(
                f"[{extension.upper()}]({avatar.with_size(1024).with_format(extension).url})"
                for extension in ("png", "jpg", "webp")
            ),
            inline=False,
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='server-icon', description="Show this server's icon")
    async def server_icon(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        if guild.icon is None:
            await interaction.response.send_message('🖼️ This server does not currently set up graphics.', ephemeral=True)
            return
        embed = discord.Embed(title=f"🖼️ {guild.name} Servers are shown", color=0x5865F2)
        embed.set_image(url=guild.icon.with_size(1024).url)
        embed.add_field(name='Original links', value=f"[How to open this]{guild.icon.url})")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='role-info', description='Inspect a server role')
    @app_commands.describe(role='Role to view')
    @app_commands.rename(role='role')
    async def role_info(self, interaction: discord.Interaction, role: discord.Role) -> None:
        permissions = []
        if role.permissions.administrator:
            permissions.append('The manager')
        if role.permissions.manage_guild:
            permissions.append('Manage the server')
        if role.permissions.ban_members:
            permissions.append('Members of the parliament')
        if role.permissions.manage_messages:
            permissions.append('How to manage messages')
        embed = discord.Embed(title=f"🎭 {role.name}", color=role.color)
        embed.add_field(name='Number of members', value=f"{len(role.members):,}")
        embed.add_field(name='The ranking', value=str(role.position))
        embed.add_field(name='What is color?', value=str(role.color))
        embed.add_field(name='Can be cited', value="✅" if role.mentionable else "❌")
        embed.add_field(name='Open and display', value="✅" if role.hoist else "❌")
        embed.add_field(name='System management', value="✅" if role.managed else "❌")
        embed.add_field(
            name='Important powers',
            value=','.join(permissions) if permissions else 'No, not at all.',
            inline=False,
        )
        embed.set_footer(text=f"Role ID:{role.id}|It was founded in {role.created_at:%Y-%m-%d}")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='channel-info', description='Inspect a text channel')
    @app_commands.describe(channel='Channel for viewing: Leave a comment on the current channel')
    @app_commands.rename(channel='channel')
    async def channel_info(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel | None = None,
    ) -> None:
        target = channel or interaction.channel
        if not isinstance(target, discord.TextChannel):
            await interaction.response.send_message('Please select a general text channel.', ephemeral=True)
            return
        embed = discord.Embed(title=f"#️⃣ {target.name}", color=0x3498DB)
        embed.add_field(name='Classified', value=target.category.name if target.category else 'No, not at all.')
        embed.add_field(name='The ranking', value=str(target.position))
        embed.add_field(name='Slow speed mode', value=f"{target.slowmode_delay} Seconds")
        embed.add_field(
            name='Age restrictions',
            value="🔞 It's not easy." if target.is_nsfw() else '✅ No, not at all.',
        )
        embed.add_field(name='Subjects', value=target.topic or 'Not set up', inline=False)
        embed.set_footer(text=f"The channel ID:{target.id}|It was founded in {target.created_at:%Y-%m-%d %H:%M}")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='calculator', description='Evaluate a basic mathematical expression')
    @app_commands.describe(expression='For example: 25 + 5) * 3 / 2')
    @app_commands.rename(expression='expression')
    async def calculator(self, interaction: discord.Interaction, expression: str) -> None:
        try:
            result = calculate(expression.strip())
        except ValueError as exc:
            await interaction.response.send_message(f"❌ {exc}", ephemeral=True)
            return
        if isinstance(result, float):
            result_text = f"{result:,.10g}"
        else:
            result_text = f"{result:,}"
        embed = discord.Embed(
            title='🧮 The results of the calculations',
            description=f"```text\n{expression}\n= {result_text}\n```",
            color=0x57F287,
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='random-number', description='Pick a random integer in a range')
    @app_commands.describe(minimum='The lowest value', maximum='Maximum value')
    @app_commands.rename(minimum='minimum', maximum='maximum')
    async def random_number(
        self,
        interaction: discord.Interaction,
        minimum: app_commands.Range[int, -1_000_000_000, 1_000_000_000],
        maximum: app_commands.Range[int, -1_000_000_000, 1_000_000_000],
    ) -> None:
        if minimum > maximum:
            await interaction.response.send_message('❌ The minimum value cannot exceed the maximum value.', ephemeral=True)
            return
        number = random.SystemRandom().randint(minimum, maximum)
        await interaction.response.send_message(
            f"🎲 The scope **{minimum:,}~{maximum:,}**\n# Drawing from:`{number:,}`"
        )

    @app_commands.command(name='text-stats', description='Count characters, words, and lines')
    @app_commands.describe(text='What is statistics?')
    @app_commands.rename(text='text')
    async def text_stats(self, interaction: discord.Interaction, text: str) -> None:
        characters = len(text)
        characters_without_spaces = sum(not character.isspace() for character in text)
        words = len(text.split())
        lines = text.count("\n") + 1
        embed = discord.Embed(title='📝 Text statistics', color=0x9B59B6)
        embed.add_field(name='All the characters', value=f"**{characters:,}**")
        embed.add_field(name="It's not empty.", value=f"**{characters_without_spaces:,}**")
        embed.add_field(name='The number of words', value=f"**{words:,}**")
        embed.add_field(name='The number of rows', value=f"**{lines:,}**")
        embed.add_field(name='Discord maximum occupancy', value=f"{characters / 2000:.1%}", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name='timestamp', description='Create a Discord timestamp from a date and time')
    @app_commands.describe(value='Date, time and format: 26-12-31 20:30', style='This is a sample.')
    @app_commands.rename(value='value', style='style')
    @app_commands.choices(
        style=[
            app_commands.Choice(name='Full day time', value="F"),
            app_commands.Choice(name="It's time for the next two hours.", value="R"),
            app_commands.Choice(name='The date is short.', value="f"),
            app_commands.Choice(name='Just the date', value="D"),
            app_commands.Choice(name='We have only time.', value="t"),
        ]
    )
    async def timestamp(
        self,
        interaction: discord.Interaction,
        value: str,
        style: str = "F",
    ) -> None:
        try:
            local_time = datetime.strptime(value.strip(), "%Y-%m-%d %H:%M").replace(
                tzinfo=self.timezone
            )
        except ValueError:
            await interaction.response.send_message(
                '❌ Format error, please use `Year-month-day time: divided`For example: `2026-12-31 20:30`.',
                ephemeral=True,
            )
            return
        unix_time = int(local_time.timestamp())
        tag = f"<t:{unix_time}:{style}>"
        embed = discord.Embed(
            title='🕒 Discord Time is running out',
            description=f"The results are shown below:{tag}\n\nThe code can be copied:\n```text\n{tag}\n```",
            color=0x5865F2,
        )
        embed.set_footer(text=f"Enter the time zone:{self.timezone.key}")
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(Utilities(bot))
