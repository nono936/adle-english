from __future__ import annotations

import random

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot
from ..utils import rps_result


class RPSView(discord.ui.View):
    def __init__(self, bot: UtilityBot, player_id: int) -> None:
        super().__init__(timeout=60)
        self.bot = bot
        self.player_id = player_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.player_id:
            await interaction.response.send_message('This game belongs to another player!', ephemeral=True)
            return False
        return True

    async def play(self, interaction: discord.Interaction, player: str) -> None:
        bot_choice = random.choice(('Rock', 'Scissors', 'Paper'))
        result = rps_result(player, bot_choice)
        text = {1: 'You win! 🎉', 0: "It's a tie! 🤝", -1: 'You lost. Try again! 💪'}[result]
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True
        await interaction.response.defer()
        gif_category = {1: "happy", 0: "thumbsup", -1: "smug"}[result]
        gif_url = await self.bot.gif_client.fetch(gif_category)
        embed = discord.Embed(
            title=f"{['😿', '🤝', '🎉'][result + 1]} {text}",
            description=f"You played **{player}**. ADLE played **{bot_choice}**",
            color={1: 0x57F287, 0: 0xFEE75C, -1: 0xED4245}[result],
        )
        if gif_url:
            embed.set_image(url=gif_url)
        await interaction.edit_original_response(content=None, embed=embed, view=self)
        self.stop()

    @discord.ui.button(label='Rock', emoji="✊", style=discord.ButtonStyle.primary)
    async def rock(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.play(interaction, 'Rock')

    @discord.ui.button(label='Scissors', emoji="✌️", style=discord.ButtonStyle.primary)
    async def scissors(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.play(interaction, 'Scissors')

    @discord.ui.button(label='Paper', emoji="🖐️", style=discord.ButtonStyle.primary)
    async def paper(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.play(interaction, 'Paper')


class GuessModal(discord.ui.Modal, title='Guess a number from 1 to 100'):
    guess = discord.ui.TextInput(label='Your answer', placeholder='Enter a whole number from 1 to 100', max_length=3)

    def __init__(self, game: "GuessView") -> None:
        super().__init__()
        self.game = game

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            number = int(self.guess.value)
            if not 1 <= number <= 100:
                raise ValueError
        except ValueError:
            await interaction.response.send_message('Enter a whole number from 1 to 100.', ephemeral=True)
            return

        self.game.attempts += 1
        if number == self.game.answer:
            for child in self.game.children:
                if isinstance(child, discord.ui.Button):
                    child.disabled = True
            await interaction.response.defer()
            gif_url = await self.game.bot.gif_client.fetch("happy")
            embed = discord.Embed(
                title='🎊✨ Correct!',
                description=f"The answer is **{number}**. You got it in **{self.game.attempts}** guesses! 🥳",
                color=0x57F287,
            )
            if gif_url:
                embed.set_image(url=gif_url)
            await interaction.edit_original_response(content=None, embed=embed, view=self.game)
            self.game.stop()
            return

        hint = 'Try higher ⬆️' if number < self.game.answer else 'Try lower ⬇️'
        await interaction.response.send_message(f"{number} is incorrect. **{hint}** (attempt {self.game.attempts} )", ephemeral=True)


class GuessView(discord.ui.View):
    def __init__(self, bot: UtilityBot, player_id: int) -> None:
        super().__init__(timeout=180)
        self.bot = bot
        self.player_id = player_id
        self.answer = random.randint(1, 100)
        self.attempts = 0

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.player_id:
            await interaction.response.send_message('This game belongs to another player!', ephemeral=True)
            return False
        return True

    @discord.ui.button(label='Enter a guess', emoji="🔢", style=discord.ButtonStyle.success)
    async def enter(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.send_modal(GuessModal(self))

    @discord.ui.button(label='Give up', style=discord.ButtonStyle.danger)
    async def give_up(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True
        await interaction.response.defer()
        gif_url = await self.bot.gif_client.fetch("cry")
        embed = discord.Embed(
            title='🏳️ Game over',
            description=f"The answer is **{self.answer}**. Better luck next time! 💪✨",
            color=0xED4245,
        )
        if gif_url:
            embed.set_image(url=gif_url)
        await interaction.edit_original_response(content=None, embed=embed, view=self)
        self.stop()


class Games(commands.GroupCog, group_name='games', group_description='Play interactive mini-games'):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot

    @app_commands.command(name='rps', description='Play rock-paper-scissors against ADLE')
    async def rps(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message('🎮⚡ **Rock-paper-scissors!** Choose your move:', view=RPSView(self.bot, interaction.user.id))

    @app_commands.command(name='guess', description='Guess a number from 1 to 100')
    async def guess(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            '🔮✨ I picked a number from **1 to 100**. You have 3 minutes to guess!',
            view=GuessView(self.bot, interaction.user.id),
        )


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(Games(bot))
