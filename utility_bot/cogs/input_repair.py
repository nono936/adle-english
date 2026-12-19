from __future__ import annotations

import re
from time import monotonic

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot


ZHUYIN_KEYBOARD = {
    "1": "ㄅ", "q": "ㄆ", "a": "ㄇ", "z": "ㄈ",
    "2": "ㄉ", "w": "ㄊ", "s": "ㄋ", "x": "ㄌ",
    "e": "ㄍ", "d": "ㄎ", "c": "ㄏ", "r": "ㄐ",
    "f": "ㄑ", "v": "ㄒ", "5": "ㄓ", "t": "ㄔ",
    "g": "ㄕ", "b": "ㄖ", "y": "ㄗ", "h": "ㄘ",
    "n": "ㄙ", "u": "ㄧ", "j": "ㄨ", "m": "ㄩ",
    "8": "ㄚ", "i": "ㄛ", "k": "ㄜ", ",": "ㄝ",
    "9": "ㄞ", "o": "ㄟ", "l": "ㄠ", ".": "ㄡ",
    "0": "ㄢ", "p": "ㄣ", ";": "ㄤ", "/": "ㄥ",
    "-": "ㄦ", "6": "ˊ", "3": "ˇ", "4": "ˋ", "7": "˙",
}
INITIALS = set("ㄅㄆㄇㄈㄉㄊㄋㄌㄍㄎㄏㄐㄑㄒㄓㄔㄕㄖㄗㄘㄙ")
MEDIALS = set("ㄧㄨㄩ")
FINALS = set("ㄚㄛㄜㄝㄞㄟㄠㄡㄢㄣㄤㄥㄦ")
TONES = set("ˊˇˋ˙")
SKIP_PATTERN = re.compile(r"https?://|discord\.gg/|```|<[@#:&]", re.IGNORECASE)
AUTO_COOLDOWN_SECONDS = 12.0


def repair_zhuyin_keystrokes(text: str) -> str:
    return "".join(ZHUYIN_KEYBOARD.get(character.casefold(), character) for character in text)


def _valid_syllable(symbols: list[str]) -> bool:
    if not 1 <= len(symbols) <= 3:
        return False
    categories: list[int] = []
    for symbol in symbols:
        if symbol in INITIALS:
            categories.append(0)
        elif symbol in MEDIALS:
            categories.append(1)
        elif symbol in FINALS:
            categories.append(2)
        else:
            return False
    return categories == sorted(categories) and len(categories) == len(set(categories)) and any(
        category > 0 for category in categories
    )


def should_auto_repair(text: str) -> bool:
    stripped = text.strip()
    if not 3 <= len(stripped) <= 100 or SKIP_PATTERN.search(stripped):
        return False
    non_space = [character for character in stripped if not character.isspace()]
    if not non_space:
        return False
    mapped = sum(character.casefold() in ZHUYIN_KEYBOARD for character in non_space)
    if mapped / len(non_space) < 0.9:
        return False
    converted = repair_zhuyin_keystrokes(stripped)
    if not any(tone in converted for tone in TONES):
        return False

    current: list[str] = []
    syllables = 0
    for symbol in converted:
        if symbol in TONES:
            if not _valid_syllable(current):
                return False
            syllables += 1
            current = []
        elif symbol.isspace():
            if current:
                return False
        else:
            current.append(symbol)
    if current and not _valid_syllable(current):
        return False
    return syllables >= 1 and syllables + bool(current) >= 1


class InputRepair(
    commands.GroupCog,
    group_name='input-repair',
    group_description='Recover text typed on the wrong Zhuyin keyboard layout',
):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot
        self.cooldowns: dict[tuple[int, int], float] = {}

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if (
            self.bot.settings.maintenance_mode
            or message.author.bot
            or message.guild is None
            or not message.content
            or not should_auto_repair(message.content)
        ):
            return
        if not await self.bot.database.get_input_repair_enabled(message.guild.id):
            return
        key = (message.guild.id, message.author.id)
        now = monotonic()
        if now - self.cooldowns.get(key, 0.0) < AUTO_COOLDOWN_SECONDS:
            return
        self.cooldowns[key] = now
        repaired = repair_zhuyin_keystrokes(message.content)
        embed = discord.Embed(
            title='⌨️ Possible wrong keyboard layout',
            description=f"{message.author.mention} might have meant:\n### {discord.utils.escape_markdown(repaired)}",
            color=0x3498DB,
        )
        embed.set_footer(text='Taiwanese Zhuyin keyboard | Ignore this message if the suggestion is incorrect.')
        try:
            await message.reply(
                embed=embed,
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (discord.Forbidden, discord.HTTPException):
            pass

    @app_commands.command(name='repair', description='Convert English keystrokes back to Zhuyin')
    @app_commands.describe(text='Text typed on the wrong keyboard layout, such as su3cl3')
    @app_commands.rename(text='text')
    async def repair(self, interaction: discord.Interaction, text: app_commands.Range[str, 1, 300]) -> None:
        repaired = repair_zhuyin_keystrokes(text)
        if repaired == text:
            await interaction.response.send_message('❌ No Zhuyin keystrokes were found.', ephemeral=True)
            return
        await interaction.response.send_message(
            embed=discord.Embed(
                title='⌨️ Keyboard repair result',
                description=f"Original: `{discord.utils.escape_markdown(text)}`\nRepaired:\n### {discord.utils.escape_markdown(repaired)}",
                color=0x3498DB,
            ),
            ephemeral=True,
        )

    @app_commands.command(name='enable', description='Enable automatic Zhuyin keyboard repair')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def enable(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        await self.bot.database.set_input_repair_enabled(interaction.guild_id, True)
        await interaction.response.send_message('✅ Automatic Zhuyin keyboard repair is enabled.', ephemeral=True)

    @app_commands.command(name='disable', description='Disable automatic Zhuyin keyboard repair')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def disable(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        await self.bot.database.set_input_repair_enabled(interaction.guild_id, False)
        await interaction.response.send_message('⏹️ Automatic Zhuyin keyboard repair is disabled.', ephemeral=True)

    @app_commands.command(name='status', description='Check keyboard repair settings')
    async def status(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        enabled = await self.bot.database.get_input_repair_enabled(interaction.guild_id)
        await interaction.response.send_message(
            f"⌨️ Automatic keyboard repair: **{'Enabled ✅' if enabled else 'Disabled ⏹️'}**\n"
            'Keyboard layout: standard Taiwanese Zhuyin',
            ephemeral=True,
        )


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(InputRepair(bot))
