from __future__ import annotations

import random
from datetime import UTC, datetime

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot


EIGHT_BALL = (
    'Of course you can!', 'It is possible.', 'It looks fine.', "I'm going to take a closer look at this.",
    "It's not right now.", 'I would choose not to.', 'There is no chance.', 'No, it is not.',
)


GIF_ACTIONS = {
    "hug": ('Hug', "🤗", 'gave {target} a warm hug!'),
    "pat": ('Pat', "🫳", 'gently patted {target} on the head!'),
    "highfive": ('High five', "🙌", 'gave {target} a high five!'),
    "wave": ('Wave', "👋", 'waved to {target}!'),
    "dance": ('Dance', "💃", 'danced with {target}!'),
    "laugh": ('Laugh', "🤣", 'cracked up with {target}!'),
    "thumbsup": ('Thumbs up', "👍", 'gave {target} a big thumbs-up!'),
    "slap": ('Playful slap', "🖐️", 'gave {target} a playful slap! 💥'),
}

COLD_JOKES = (
    ("Why was the computer cold?", "It left too many Windows open. 🪟"),
    ("Why was the math book sad?", "It had too many problems. ➗"),
    ("What kind of dog never barks?", "A hot dog. 🌭"),
    ("Which letter asks the most questions?", "Y. ❓"),
    ("What has a head and a tail but no body?", "A coin. 🪙"),
    ("Who works one night a year?", "Santa Claus. 🎅"),
    ("What belongs to you but others use it more often?", "Your name. 🏷️"),
    ("What makes people cheer when it breaks?", "A world record. 🏆"),
    ("Why does the moon never work days?", "It always takes the night shift. 🌙"),
    ("Why did the phone put on glasses?", "It couldn't find its contacts. 📱"),
    ("What gets dirtier while it cleans?", "A mop. 🫧"),
    ("Why couldn't the bicycle stand up?", "It was two-tired. 🚲"),
    ("What kind of music do balloons hate?", "Pop. 🎈"),
    ("Why did the scarecrow win an award?", "It was outstanding in its field. 🌾"),
    ("How does a penguin build a house?", "Igloos it together. 🐧"),
    ("Why can't a nose be twelve inches long?", "Then it would be a foot. 👃"),
    ("Why was the keyboard quiet?", "Its space bar was closed. ⌨️"),
    ("What do you call an alligator in a vest?", "An investigator. 🐊"),
    ("Why did the cookie go to the doctor?", "It felt crummy. 🍪"),
    ("What do you call a bear with no teeth?", "A gummy bear. 🐻"),
    ("What does a clock do when it's hungry?", "It goes back four seconds. ⏰"),
    ("Why are elevator jokes so good?", "They work on many levels. 🛗"),
    ("What did the ocean say to the beach?", "Nothing. It just waved. 🌊"),
    ("How does a tree get online?", "It logs in. 🌳"),
    ("Why did the orange stop rolling?", "It ran out of juice. 🍊"),
    ("What do you call a pile of cats?", "A meowtain. 🐈"),
    ("What does a ghost eat for dessert?", "I-scream. 👻"),
    ("What did the grape say when it got stepped on?", "Nothing. It just let out a little wine. 🍇"),
    ("What do you call a sleeping dinosaur?", "A dino-snore. 🦕"),
    ("What did the zero say to the eight?", "Nice belt. 8️⃣"),
    ("Why did the picture go to jail?", "It was framed. 🖼️"),
    ("What do you call a fake noodle?", "An impasta. 🍝"),
    ("What did one wall say to the other?", "I'll meet you at the corner. 🧱"),
    ("How do you organize a party in space?", "You planet. 🪐"),
    ("Why don't fish use keyboards?", "They prefer the net. 🐟"),
    ("Why was the broom late?", "It overswept. 🧹"),
)

DILEMMAS = (
    ("Never use air conditioning again", "Never drink a cold beverage again"),
    ("Sleep only 4 hours a day", "Run 10 km every day"),
    ("Know when you'll die", "Know how you'll die"),
    ("Always tell the truth", "Never say how you really feel"),
    ("Read minds", "See the future"),
    ("Travel back 10 years once", "Travel forward 10 years once"),
)



BOOK_ANSWERS = (
    "It's the best time right now.", 'Give it a little time. The answer will come to you.', "Do it boldly and you won't regret it.",
    'Take a little more time before deciding.', 'Trust your first instinct.', "The answer lies where you don't want to face it.",
    'In other words, you will see new possibilities.', "Today isn't the day. Try asking again another time.", "It's important to remember that you're not the only one who can help you.",
    'Make room for something new.', 'The answer is yes.', 'The answer is no.',
)

BUTTON_EFFECTS = (
    ("🍀 I've been lucky to get +99 today", "happy"),
    ('🥤 Today I will remember drinking a glass of water', "thumbsup"),
    ('✨ The next lottery will double the lottery value', "happy"),
    ('🐈 Today is a lovely little thing happening.', "smile"),
    ("🧠 It's a problem that has been going on for a long time.", "think"),
    ("🌙 I'm going to sleep with a special smell tonight", "sleep"),
)


class JokeDeck:


    def __init__(self, jokes: tuple[tuple[str, str], ...] = COLD_JOKES) -> None:
        self.jokes = jokes
        self._decks: dict[int, list[tuple[str, str]]] = {}
        self._last: dict[int, tuple[str, str]] = {}

    def draw(self, scope_id: int) -> tuple[str, str]:
        deck = self._decks.get(scope_id)
        if not deck:
            deck = list(self.jokes)
            random.shuffle(deck)
            previous = self._last.get(scope_id)
            if previous is not None and len(deck) > 1 and deck[-1] == previous:
                deck[-1], deck[0] = deck[0], deck[-1]
            self._decks[scope_id] = deck

        joke = deck.pop()
        self._last[scope_id] = joke
        return joke


def daily_score(member_id: int, category: str, low: int, high: int) -> int:

    seed = f"{datetime.now(UTC):%Y-%m-%d}:{member_id}:{category}"
    return random.Random(seed).randint(low, high)


def pair_score(first_id: int, second_id: int, category: str) -> int:
    if first_id == second_id:
        return 100
    first, second = sorted((first_id, second_id))
    seed = f"{datetime.now(UTC):%Y-%m-%d}:{first}:{second}:{category}"
    return random.Random(seed).randint(0, 100)


class EffectButtonView(discord.ui.View):
    def __init__(self, bot: UtilityBot, player_id: int) -> None:
        super().__init__(timeout=90)
        self.bot = bot
        self.player_id = player_id
        self.effects = random.sample(BUTTON_EFFECTS, 2)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.player_id:
            await interaction.response.send_message('🔐 Both of these mysterious buttons are only effective for the initiator!', ephemeral=True)
            return False
        return True

    async def activate(self, interaction: discord.Interaction, index: int) -> None:
        effect, gif_category = self.effects[index]
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True
        await interaction.response.defer()
        gif_url = await self.bot.gif_client.fetch(gif_category)
        embed = discord.Embed(
            title='🔮 Press to activate!',
            description=f"{interaction.user.mention} The results:\n## {effect}\n* (Entertainment effect, no actual power)*",
            color=0xA78BFA,
        )
        if gif_url:
            embed.set_image(url=gif_url)
        await interaction.edit_original_response(content=None, embed=embed, view=self)
        self.stop()

    @discord.ui.button(label='Mystery button A', emoji="🟦", style=discord.ButtonStyle.primary)
    async def first(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.activate(interaction, 0)

    @discord.ui.button(label='Mystery button B', emoji="🟥", style=discord.ButtonStyle.danger)
    async def second(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.activate(interaction, 1)


class DilemmaView(discord.ui.View):
    def __init__(self, bot: UtilityBot, player_id: int, left: str, right: str) -> None:
        super().__init__(timeout=90)
        self.bot = bot
        self.player_id = player_id
        self.left.label = f"🅰️ {left[:70]}"
        self.right.label = f"🅱️ {right[:70]}"

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.player_id:
            await interaction.response.send_message('🙈 This topic should be left to the developers to choose for themselves!', ephemeral=True)
            return False
        return True

    async def choose(self, interaction: discord.Interaction, answer: str) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True
        await interaction.response.defer()
        gif_url = await self.bot.gif_client.fetch("shocked")
        embed = discord.Embed(
            title='😱 Did you really choose?!',
            description=f"{interaction.user.mention} The answer is:\n## {answer}",
            color=0xFEE75C,
        )
        if gif_url:
            embed.set_image(url=gif_url)
        await interaction.edit_original_response(content=None, embed=embed, view=self)
        self.stop()

    @discord.ui.button(label='Option A', style=discord.ButtonStyle.primary)
    async def left(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self.choose(interaction, button.label.removeprefix("🅰️ "))

    @discord.ui.button(label='Option B', style=discord.ButtonStyle.danger)
    async def right(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self.choose(interaction, button.label.removeprefix("🅱️ "))


class Fun(commands.GroupCog, group_name='fun', group_description='Playful quizzes, jokes, and GIF interactions'):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot
        self.joke_deck = JokeDeck()

    async def send_action_gif(
        self,
        interaction: discord.Interaction,
        action: str,
        member: discord.Member | None,
    ) -> None:
        await interaction.response.defer()
        label, emoji, template = GIF_ACTIONS[action]
        target = member.mention if member else "It's not easy."
        gif_url = await self.bot.gif_client.fetch(action)
        embed = discord.Embed(
            title=f"{emoji} {label}!",
            description=f"**{interaction.user.mention}** {template.format(target=target)}",
            color=random.choice((0xFF73A9, 0xA78BFA, 0x60A5FA, 0x34D399)),
        )
        if gif_url:
            embed.set_image(url=gif_url)
        else:
            embed.set_footer(text="Gif is going to rest for a while, but he's going to send it!✨")
        await interaction.followup.send(embed=embed)

    async def send_score(
        self,
        interaction: discord.Interaction,
        member: discord.Member | None,
        category: str,
        emoji: str,
        suffix: str,
        low: int = 0,
        high: int = 100,
    ) -> None:
        target = member or interaction.user
        score = daily_score(target.id, category, low, high)
        filled = round((score - low) / max(high - low, 1) * 10)
        meter = "█" * filled + "░" * (10 - filled)
        embed = discord.Embed(
            title=f"{emoji} {target.display_name} What is it?{category}Testing",
            description=f"## {score}{suffix}\n`{meter}`",
            color=random.choice((0xFF73A9, 0xA78BFA, 0x60A5FA, 0x34D399)),
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.set_footer(text="🎭 • Daily results are fixed • Don't be too serious")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='chest-size', description='Generate a fictional chest-size result for fun')
    @app_commands.describe(member='Members who want to take the test can remain vacant')
    @app_commands.rename(member='member')
    async def chest_size(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        await self.send_score(interaction, member, 'Breastplate', "📏", " cm", 60, 120)

    @app_commands.command(name='eq-score', description='Get a playful EQ score')
    @app_commands.describe(member='Members who want to take the test can remain vacant')
    @app_commands.rename(member='member')
    async def eq_score(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        await self.send_score(interaction, member, 'EQ', "💗", '  Points')

    @app_commands.command(name='iq-score', description='Get a playful IQ score')
    @app_commands.describe(member='Members who want to take the test can remain vacant')
    @app_commands.rename(member='member')
    async def iq_score(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        await self.send_score(interaction, member, 'IQ', "🧠", " IQ", 60, 160)

    @app_commands.command(name='beauty-score', description='Get a playful looks rating')
    @app_commands.describe(member='Members who want to take the test can remain vacant')
    @app_commands.rename(member='member')
    async def beauty_score(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        await self.send_score(interaction, member, 'Looks', "✨", '  Points')

    @app_commands.command(name='cold-joke', description='Get a random groan-worthy joke')
    async def cold_joke(self, interaction: discord.Interaction) -> None:
        scope_id = interaction.guild_id or interaction.user.id
        question, answer = self.joke_deck.draw(scope_id)
        await interaction.response.defer()
        gif_url = await self.bot.gif_client.fetch("laugh")
        embed = discord.Embed(title="🥶 It's time for cold jokes.", description=f"## {question}\n||{answer}||", color=0x60A5FA)
        if gif_url:
            embed.set_image(url=gif_url)
        embed.set_footer(text='How to find the answer to this question in Black Zone 👀')
        await interaction.followup.send(embed=embed)

    @app_commands.command(name='dilemma', description='Choose between two ridiculous options')
    async def dilemma(self, interaction: discord.Interaction) -> None:
        left, right = random.choice(DILEMMAS)
        await interaction.response.send_message(
            f"## 🤯 The ultimate challenge is choice one.\n🅰️ **{left}**\n### VS\n🅱️ **{right}**",
            view=DilemmaView(self.bot, interaction.user.id, left, right),
        )

    @app_commands.command(name='hug-member', description='Send someone a hug GIF')
    @app_commands.describe(member='Members who want to embrace')
    @app_commands.rename(member='member')
    async def hug_member(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await self.send_action_gif(interaction, "hug", member)

    @app_commands.command(name='effect-button', description='Pick one of two mystery buttons and reveal its effect')
    async def effect_button(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            '## ⚠️ Only one secret button can be selected\nNo one knows what will happen after pressing... dare you press? 👀',
            view=EffectButtonView(self.bot, interaction.user.id),
        )

    @app_commands.command(name='be-quiet', description='Playfully hush a member with a GIF')
    @app_commands.describe(member='I want to tell him to shut up the members')
    @app_commands.rename(member='member')
    async def be_quiet(self, interaction: discord.Interaction, member: discord.Member) -> None:
        await interaction.response.defer()
        gif_url = await self.bot.gif_client.fetch("stare")
        embed = discord.Embed(
            title='🤫 Shut the fuck up!',
            description=f"{interaction.user.mention} Please. {member.mention} Calm down **3 seconds**!\n*Pure entertainment, without any real prohibitions*",
            color=0x5865F2,
        )
        if gif_url:
            embed.set_image(url=gif_url)
        await interaction.followup.send(embed=embed)

    @app_commands.command(name='success-rate', description='Get a playful success estimate for a task')
    @app_commands.describe(item='For example: Confession today, The results of the exams, This is a great book.')
    @app_commands.rename(item='item')
    async def success_rate(self, interaction: discord.Interaction, item: str) -> None:
        score = daily_score(interaction.user.id, f"The success rate:{item.strip().lower()}", 0, 100)
        filled = round(score / 10)
        meter = "█" * filled + "░" * (10 - filled)
        if score >= 80:
            comment = 'The victory is in sight, hurry!🔥'
        elif score >= 50:
            comment = "There's no shortage of opportunities, and there's hope in being prepared enough!💪"
        elif score >= 20:
            comment = 'It takes a bit of luck and effort.🍀'
        else:
            comment = "Today, let's take a look at it in a low voice...😅"
        embed = discord.Embed(
            title='📈 The results of the success test',
            description=f"**{item[:200]}**\n## {score}%\n`{meter}`\n{comment}",
            color=0x34D399 if score >= 50 else 0xF59E0B,
        )
        embed.set_footer(text='🎭 • The same project gets fixed results every day')
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='bounty', description='Create a playful wanted poster for a member')
    @app_commands.describe(member='Members of the award winning group (not available)')
    @app_commands.rename(member='member')
    async def bounty(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        target = member or interaction.user
        amount = daily_score(target.id, 'The prize money', 1000, 9_999_999)
        reasons = ('The last pizza was stolen.', 'She smiled so sweetly.', "I can't sleep at night", 'There is too much storage.', 'Suspected of having superpowers')
        reason = random.Random(f"{datetime.now(UTC):%Y-%m-%d}:{target.id}:reason").choice(reasons)
        embed = discord.Embed(
            title='📜⚠️ WANTED Prize Order',
            description=f"## {target.mention}\nThe guilty party:**{reason}**\n\nThe prize money\n# 💰 {amount:,} The ADLE currency",
            color=0xA16207,
        )
        embed.set_image(url=target.display_avatar.url)
        embed.set_footer(text='Purely entertainment • Prohibiting actual hunting of members')
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='fake-private-message', description='Post a playful public message styled as private')
    @app_commands.describe(message='Fake private information to be publicly displayed', member='Message target (leave blank)')
    @app_commands.rename(message='message', member='member')
    async def fake_private_message(
        self,
        interaction: discord.Interaction,
        message: str,
        member: discord.Member | None = None,
    ) -> None:
        target = member.mention if member else 'Mystery objects'
        embed = discord.Embed(
            title="🔓 Pretend it's a private hidden message (actually everyone can see it)",
            description=f"The sender:{interaction.user.mention}\nThe recipient:{target}\n\n||{message[:1500]}||",
            color=0x2B2D31,
        )
        embed.set_footer(text='⚠️ This is a public channel message, not a real private message.')
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='answer-book', description='Ask the Book of Answers a question')
    @app_commands.describe(question='Questions to Ask in the Book of Answers')
    @app_commands.rename(question='question')
    async def answer_book(self, interaction: discord.Interaction, question: str) -> None:
        await interaction.response.defer()
        answer = random.choice(BOOK_ANSWERS)
        gif_url = await self.bot.gif_client.fetch("think")
        embed = discord.Embed(
            title='📖 The Book of Answers',
            description=f"Your question is:**{question[:500]}**\n\nThe answer in the book:\n## {answer}",
            color=0x8B5CF6,
        )
        if gif_url:
            embed.set_image(url=gif_url)
        embed.set_footer(text='The answer is just for fun, and important decisions are up to you.')
        await interaction.followup.send(embed=embed)

    @app_commands.command(name='silly-test', description='Get a playful silliness score')
    @app_commands.describe(member='Members who want to take the test can remain vacant')
    @app_commands.rename(member='member')
    async def silly_test(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        await self.send_score(interaction, member, 'The Index of Fools', "🤪", "%")

    @app_commands.command(name='member-grave', description='Make a playful virtual tombstone')
    @app_commands.describe(member='Members of the cemetery can be left empty')
    @app_commands.rename(member='member')
    async def member_grave(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        target = member or interaction.user
        name = target.display_name.replace("`", "'")[:18]
        grave = f"```\n       .--------.\n      /  R.I.P.  \\\n     /------------\\\n    | {name:^18} |\n    |  Let\'s take a break down the line  |\n    |______________|\n       🪦  🌹\n```"
        embed = discord.Embed(
            title="🪦 Members' tombstones completed",
            description=f"{grave}\nIt\'s not easy.{target.mention} It\'s only temporarily off-line. 👻",
            color=0x4B5563,
        )
        embed.set_footer(text='Happy Birthday to you, Happy Birthday')
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='love-match', description='Check the playful compatibility of two members')
    @app_commands.describe(first='The first member', second='Second member (leave blank for yourself)')
    @app_commands.rename(first='first', second='second')
    async def love_match(
        self,
        interaction: discord.Interaction,
        first: discord.Member,
        second: discord.Member | None = None,
    ) -> None:
        other = second or interaction.user
        score = pair_score(first.id, other.id, 'Love matches')
        filled = round(score / 10)
        meter = "💗" * filled + "🖤" * (10 - filled)
        if score >= 90:
            comment = "It's a life-changing soul mate!💍"
        elif score >= 70:
            comment = "It's a great opportunity for fireworks!✨"
        elif score >= 40:
            comment = "It's time to start slowly with a good friend.🌱"
        else:
            comment = 'A friend might be more suitable.🤝'
        embed = discord.Embed(
            title='💞 Love matches',
            description=f"{first.mention} **×** {other.mention}\n# {score}%\n{meter}\n\n{comment}",
            color=0xFF73A9,
        )
        embed.set_footer(text='🎭 • Daily matching results are fixed')
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='bmi', description='Calculate BMI and show the adult reference range')
    @app_commands.describe(height_cm='Height (cm)', weight_kg='Weight (kg)')
    @app_commands.rename(height_cm='height-cm', weight_kg='weight-kg')
    async def bmi_test(
        self,
        interaction: discord.Interaction,
        height_cm: app_commands.Range[float, 80, 250],
        weight_kg: app_commands.Range[float, 20, 400],
    ) -> None:
        bmi = weight_kg / ((height_cm / 100) ** 2)
        if bmi < 18.5:
            category, emoji, color = "It's too light", "🪶", 0x60A5FA
        elif bmi < 24:
            category, emoji, color = 'General scope', "✅", 0x34D399
        elif bmi < 27:
            category, emoji, color = 'Weighing too much', "📊", 0xF59E0B
        else:
            category, emoji, color = 'The scope of obesity', "🩺", 0xEF4444
        embed = discord.Embed(
            title=f"{emoji} The results of the BMI calculations",
            description=f"Height:**{height_cm:g} cm**\nWeight:**{weight_kg:g} kg**\n\n# BMI {bmi:.1f}\n Adult reference category:**{category}**",
            color=color,
        )
        embed.set_footer(text='🔒 • This is a general adult reference, not a medical diagnosis')
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name='coin', description='Flip a coin')
    async def coin(self, interaction: discord.Interaction) -> None:
        result = random.choice(('In front of me', 'The opposite is true.'))
        await interaction.response.send_message(f"🪙✨ The result was that the coin flipped a few circles in the air... **{result}**!")

    @app_commands.command(name='dice', description='Roll a die with a custom number of sides')
    @app_commands.describe(sides='The number of rabbits: 2 tonnes 1000)')
    @app_commands.rename(sides='sides')
    async def dice(self, interaction: discord.Interaction, sides: app_commands.Range[int, 2, 1000] = 6) -> None:
        await interaction.response.send_message(f"🎲✨ d{sides} It\'s coming out. **{random.randint(1, sides)}**!")

    @app_commands.command(name='choose', description='Pick one option at random')
    @app_commands.describe(options='What is it? | Separate, for example: pizza | What is it? | The fireplace')
    @app_commands.rename(options='options')
    async def choose(self, interaction: discord.Interaction, options: str) -> None:
        choices = [item.strip() for item in options.split("|") if item.strip()]
        if len(choices) < 2:
            await interaction.response.send_message("Please provide at least two uses `|` It's the only way to do it.", ephemeral=True)
            return
        await interaction.response.send_message(f"✨ I chose:**{random.choice(choices)}**")

    @app_commands.command(name='eight-ball', description='Ask the Magic 8 Ball a question')
    @app_commands.describe(question='Questions you might want to ask')
    @app_commands.rename(question='question')
    async def eight_ball(self, interaction: discord.Interaction, question: str) -> None:
        embed = discord.Embed(title='🎱 Magic eight ball', description=random.choice(EIGHT_BALL), color=0x8B5CF6)
        embed.add_field(name='What is your problem?', value=question[:1024], inline=False)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='gif', description='Send a GIF reaction or interaction')
    @app_commands.describe(action='How to interact', member='Interactive objects can be left empty')
    @app_commands.rename(action='action', member='member')
    @app_commands.choices(
        action=[app_commands.Choice(name=f"{emoji} {label}", value=value) for value, (label, emoji, _) in GIF_ACTIONS.items()]
    )
    @app_commands.checks.cooldown(1, 3.0, key=lambda interaction: interaction.user.id)
    async def gif(
        self,
        interaction: discord.Interaction,
        action: app_commands.Choice[str],
        member: discord.Member | None = None,
    ) -> None:
        await self.send_action_gif(interaction, action.value, member)

    @app_commands.command(name='avatar', description="Show a member's avatar")
    @app_commands.rename(member='member')
    async def avatar(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        target = member or interaction.user
        embed = discord.Embed(title=f"{target.display_name} The head", color=target.color)
        embed.set_image(url=target.display_avatar.url)
        await interaction.response.send_message(embed=embed)


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(Fun(bot))
