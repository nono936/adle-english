from __future__ import annotations

import random
import re
from datetime import UTC, datetime, timedelta

import discord
from discord import app_commands
from discord.ext import commands

from ..bot import UtilityBot


CURRENCY = '🪙 ADLE Coins'
DEFAULT_SHOP_ITEMS = [
    ("lucky_charm", 'Lucky Charm', "🍀", 500, 'A collectible for a little good luck', 'Your Lucky Charm glows. Good luck today! 🍀✨'),
    ("lottery_ticket", 'Lottery Ticket', "🎟️", 800, 'A shiny virtual lottery ticket', 'You scratched your Lottery Ticket! 🎊'),
    ("vip_badge", 'VIP Badge', "🏅", 3_000, 'A badge for seasoned members', 'Everyone noticed your new VIP Badge! 🏅✨'),
    ("royal_crown", 'Royal Crown', "👑", 10_000, "The shop's most prestigious collectible", 'You put on your Royal Crown and look positively regal! 👑'),
]
ITEM_ID_PATTERN = re.compile(r"^[a-z0-9_-]{2,32}$")


def format_coins(amount: int) -> str:
    return f"**{amount:,}** {CURRENCY}"


class RegistrationCaptchaModal(discord.ui.Modal, title='🤖 Account verification'):
    def __init__(self, bot: UtilityBot, guild_id: int, user_id: int) -> None:
        super().__init__(timeout=120)
        self.bot = bot
        self.guild_id = guild_id
        self.user_id = user_id
        generator = random.SystemRandom()
        self.left = generator.randint(2, 20)
        self.right = generator.randint(2, 20)
        self.answer = self.left + self.right
        self.response_input = discord.ui.TextInput(
            label=f"What is {self.left} + {self.right}?",
            placeholder='Enter the answer',
            min_length=1,
            max_length=3,
            required=True,
        )
        self.add_item(self.response_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message('❌ This verification is for another member.', ephemeral=True)
            return
        try:
            submitted_answer = int(self.response_input.value.strip())
        except ValueError:
            submitted_answer = -1
        if submitted_answer != self.answer:
            await interaction.response.send_message(
                '❌ The answer was incorrect. Run `/economy register` to try again.',
                ephemeral=True,
            )
            return

        created, balance = await self.bot.database.create_economy_account(
            self.guild_id, self.user_id, starting_balance=300
        )
        if not created:
            await interaction.response.send_message(
                f"✅ You already have an account. Balance: {format_coins(balance)}", ephemeral=True
            )
            return
        embed = discord.Embed(
            title='✅ Verification passed. Your account is ready!',
            description=(
                f"Welcome {interaction.user.mention} to the ADLE economy!\n"
                f"🎁 Starting balance: {format_coins(balance)}\n\n"
                'Use `/economy daily` or `/economy work` to earn more coins.'
            ),
            color=0x57F287,
        )
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        await interaction.response.send_message(embed=embed, ephemeral=True)


class RegistrationCaptchaView(discord.ui.View):
    def __init__(self, bot: UtilityBot, guild_id: int, user_id: int) -> None:
        super().__init__(timeout=120)
        self.bot = bot
        self.guild_id = guild_id
        self.user_id = user_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.user_id:
            return True
        await interaction.response.send_message('🔐 This registration is for another member.', ephemeral=True)
        return False

    @discord.ui.button(label='Start verification', emoji="🤖", style=discord.ButtonStyle.success)
    async def verify(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if await self.bot.database.has_economy_account(self.guild_id, self.user_id):
            balance = await self.bot.database.get_economy_balance(self.guild_id, self.user_id)
            await interaction.response.send_message(
                f"✅ You already have an account. Balance: {format_coins(balance)}", ephemeral=True
            )
            return
        await interaction.response.send_modal(
            RegistrationCaptchaModal(self.bot, self.guild_id, self.user_id)
        )


class Economy(commands.GroupCog, group_name='economy', group_description='Earn, transfer, and spend ADLE Coins'):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot

    async def ensure_default_shop(self, guild_id: int) -> None:
        await self.bot.database.seed_shop_items(guild_id, DEFAULT_SHOP_ITEMS)
        await self.bot.database.set_item_action(
            guild_id=guild_id,
            item_id="lucky_charm",
            action_type="coins",
            minimum=50,
            maximum=150,
            only_if_missing=True,
        )
        await self.bot.database.set_item_action(
            guild_id=guild_id,
            item_id="lottery_ticket",
            action_type="coins",
            minimum=0,
            maximum=1_500,
            only_if_missing=True,
        )

    @staticmethod
    async def require_guild(interaction: discord.Interaction) -> discord.Guild | None:
        if interaction.guild is None:
            await interaction.response.send_message('🏠 This instruction can only be used on servers.', ephemeral=True)
            return None
        return interaction.guild

    async def require_account(
        self, interaction: discord.Interaction, guild: discord.Guild, user_id: int | None = None
    ) -> bool:
        account_user_id = user_id or interaction.user.id
        if await self.bot.database.has_economy_account(guild.id, account_user_id):
            return True
        await interaction.response.send_message(
            '📝 Run `/economy register` to create an economy account first.',
            ephemeral=True,
        )
        return False

    @app_commands.command(name='register', description='Register your economy account')
    async def register(self, interaction: discord.Interaction) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        if await self.bot.database.has_economy_account(guild.id, interaction.user.id):
            balance = await self.bot.database.get_economy_balance(guild.id, interaction.user.id)
            await interaction.response.send_message(
                f"✅ You already have an account. Balance: {format_coins(balance)}", ephemeral=True
            )
            return
        embed = discord.Embed(
            title='🤖 Verify your ADLE account',
            description=(
                f"Hi {interaction.user.mention}! Complete this short verification to open an account.\n\n"
                '1️⃣ Select **Start verification** below.\n'
                '2️⃣ Answer the math question in the pop-up.\n'
                '3️⃣ After you pass, your account opens with **300 coins**.\n\n'
                '⏳ The verification button expires in two minutes.'
            ),
            color=0x5865F2,
        )
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        await interaction.response.send_message(
            embed=embed,
            view=RegistrationCaptchaView(self.bot, guild.id, interaction.user.id),
            ephemeral=True,
        )

    @app_commands.command(name='balance', description="Check a member's ADLE Coin balance")
    @app_commands.describe(member='Members to see; leave a void for themselves')
    @app_commands.rename(member='member')
    async def balance(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        target = member or interaction.user
        if not await self.require_account(interaction, guild, target.id):
            return
        balance = await self.bot.database.get_economy_balance(guild.id, target.id)
        embed = discord.Embed(
            title='💰 The balance of the wallet',
            description=f"{target.mention} Currently owned {format_coins(balance)}",
            color=0xF1C40F,
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='daily', description='Claim your reward once every 24 hours')
    async def daily(self, interaction: discord.Interaction) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        if not await self.require_account(interaction, guild):
            return
        claim = await self.bot.database.claim_economy_reward(
            guild_id=guild.id,
            user_id=interaction.user.id,
            reward_type="daily",
            cooldown=timedelta(hours=24),
            minimum=200,
            maximum=500,
        )
        if not claim.claimed:
            available_at = datetime.now(UTC) + timedelta(seconds=claim.retry_after)
            await interaction.response.send_message(
                f"The next time you get time:{discord.utils.format_dt(available_at, 'R')}",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            f"🎁✨ Every day is a success! {format_coins(claim.amount)}\n"
            f"💳 The current balance:{format_coins(claim.balance)}"
        )

    @app_commands.command(name='work', description='Work for coins once every 30 minutes')
    async def work(self, interaction: discord.Interaction) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        if not await self.require_account(interaction, guild):
            return
        claim = await self.bot.database.claim_economy_reward(
            guild_id=guild.id,
            user_id=interaction.user.id,
            reward_type="work",
            cooldown=timedelta(minutes=30),
            minimum=50,
            maximum=180,
        )
        if not claim.claimed:
            available_at = datetime.now(UTC) + timedelta(seconds=claim.retry_after)
            await interaction.response.send_message(
                f"😮‍💨 The next time you can work:{discord.utils.format_dt(available_at, 'R')}",
                ephemeral=True,
            )
            return
        jobs = ('Servers are being scanned 🧹', 'A box of myths 📦', "For all of us, we're going to make some cheese. 🧋", 'Repaired robot screws 🔧')
        job = jobs[(interaction.user.id + claim.balance) % len(jobs)]
        await interaction.response.send_message(
            f"💼 {interaction.user.mention} {job}It\'s a lot of money. {format_coins(claim.amount)}!\n"
            f"💳 The current balance:{format_coins(claim.balance)}"
        )

    @app_commands.command(name='transfer', description='Send coins to another member')
    @app_commands.describe(member='Members of the Revenue', amount='Number of accounts transferred')
    @app_commands.rename(member='member', amount='amount')
    async def transfer(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        amount: app_commands.Range[int, 1, 1_000_000],
    ) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        if not await self.require_account(interaction, guild):
            return
        if member.id == interaction.user.id:
            await interaction.response.send_message('🤔 Cannot transfer to yourself.', ephemeral=True)
            return
        if member.bot:
            await interaction.response.send_message('🤖 The robots do not accept ADLE coins.', ephemeral=True)
            return
        if not await self.bot.database.has_economy_account(guild.id, member.id):
            await interaction.response.send_message(
                f"📝 {member.mention} If you don\'t have an account, please use it first. `/economy register`.",
                ephemeral=True,
            )
            return
        transferred, balance = await self.bot.database.transfer_coins(
            guild.id, interaction.user.id, member.id, amount
        )
        if not transferred:
            await interaction.response.send_message(
                f"❌ Your wallet is just your wallet. {format_coins(balance)}.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"💸✨ {interaction.user.mention} It has been transferred to {member.mention} {format_coins(amount)}!\n"
            f"The rest of your money:{format_coins(balance)}"
        )

    @app_commands.command(name='leaderboard', description='See the richest members in the server')
    async def leaderboard(self, interaction: discord.Interaction) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        if not await self.require_account(interaction, guild):
            return
        entries = await self.bot.database.economy_leaderboard(guild.id)
        if not entries:
            await interaction.response.send_message('🏜️ The list is currently empty, so go get a daily reward!')
            return
        medals = ("🥇", "🥈", "🥉")
        lines = []
        for index, (user_id, balance) in enumerate(entries, start=1):
            member = guild.get_member(user_id)
            name = member.mention if member else f"<@{user_id}>"
            rank = medals[index - 1] if index <= 3 else f"`#{index}`"
            lines.append(f"{rank} {name} — {format_coins(balance)}")
        embed = discord.Embed(
            title='🏆 ADLE Rich List',
            description="\n".join(lines),
            color=0xF1C40F,
        )
        embed.set_footer(text=f"{guild.name}|The rankings are sorted by balance sheet")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='shop', description='Browse items available for purchase')
    async def shop(self, interaction: discord.Interaction) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        if not await self.require_account(interaction, guild):
            return
        await self.ensure_default_shop(guild.id)
        products = await self.bot.database.list_shop_items(guild.id)
        embed = discord.Embed(
            title="🛍️✨ ADLE's collection shop",
            description=(
                "It's a great way to get started. `/economy buy` Enter the product code and take your favorite tools with you!\n"
                "Available after purchase `/economy use-item`It's a virtual tool that has no cash value."
            ),
            color=0x9B59B6,
        )
        if not products:
            embed.description = '🏜️ There are currently no products available in the store.'
        for product in products[:25]:
            embed.add_field(
                name=f"{product.emoji} {product.name}|{product.price:,} coins",
                value=f"{product.description}\nThe product code is:`{product.item_id}`",
                inline=False,
            )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='buy', description='Buy an item from the shop')
    @app_commands.describe(item='Goods to Buy')
    @app_commands.rename(item='item')
    async def buy(self, interaction: discord.Interaction, item: str) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        if not await self.require_account(interaction, guild):
            return
        await self.ensure_default_shop(guild.id)
        item = item.strip().lower()
        product = await self.bot.database.get_shop_item(guild.id, item)
        if product is None:
            await interaction.response.send_message('❌ The product was not found and may have been dropped off.', ephemeral=True)
            return
        purchased, balance, quantity = await self.bot.database.purchase_item(
            guild.id, interaction.user.id, item
        )
        if not purchased:
            await interaction.response.send_message(
                f"💸 There\'s not enough money left! {product.emoji} {product.name} What is needed? **{product.price:,}** It\'s the currency."
                f"You already have. {format_coins(balance)}.",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            f"🎉 Buy successfully! **{product.emoji} {product.name}** ×1 (Currently have **{quantity}** What do you think?\n"
            f"💳 The remainder:{format_coins(balance)}"
        )

    @buy.autocomplete("item")
    async def buy_item_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if interaction.guild is None:
            return []
        await self.ensure_default_shop(interaction.guild.id)
        products = await self.bot.database.list_shop_items(interaction.guild.id)
        query = current.casefold()
        return [
            app_commands.Choice(
                name=f"{product.emoji} {product.name}|{product.price:,} coins"[:100],
                value=product.item_id,
            )
            for product in products
            if query in product.item_id.casefold() or query in product.name.casefold()
        ][:25]

    @app_commands.command(name='use-item', description='Use an item from your inventory')
    @app_commands.describe(item='Product codes to be used')
    @app_commands.rename(item='item')
    async def use_item(self, interaction: discord.Interaction, item: str) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        if not await self.require_account(interaction, guild):
            return
        item = item.strip().lower()
        product = await self.bot.database.get_shop_item(guild.id, item, include_inactive=True)
        if product is None:
            await interaction.response.send_message("❌ I can't find this tool.", ephemeral=True)
            return
        action = await self.bot.database.get_item_action(guild.id, item)
        inventory = dict(await self.bot.database.get_inventory(guild.id, interaction.user.id))
        if inventory.get(item, 0) <= 0:
            await interaction.response.send_message(
                f"🎒 There\'s nothing in your backpack {product.emoji} **{product.name}**.", ephemeral=True
            )
            return

        role: discord.Role | None = None
        if action.action_type in {"give_role", "remove_role"}:
            role = guild.get_role(action.role_id or 0)
            member = interaction.user
            bot_member = guild.me
            if role is None:
                await interaction.response.send_message(
                    '❌ The persona group bound to this item no longer exists. Please notify an administrator.', ephemeral=True
                )
                return
            if not isinstance(member, discord.Member) or bot_member is None:
                await interaction.response.send_message("❌ I can't get the membership information.", ephemeral=True)
                return
            if role.is_default() or role.managed or role >= bot_member.top_role:
                await interaction.response.send_message(
                    "❌ Bot can't manage the identity attached to this tool, so please notify the administrator to adjust the identity order.",
                    ephemeral=True,
                )
                return
            if action.action_type == "give_role" and role in member.roles:
                await interaction.response.send_message(
                    f"I️ You already have {role.mention}It\'s not a waste of equipment.", ephemeral=True
                )
                return
            if action.action_type == "remove_role" and role not in member.roles:
                await interaction.response.send_message(
                    f"I️ You didn\'t {role.mention}It\'s not a waste of equipment.", ephemeral=True
                )
                return

        used, quantity = await self.bot.database.use_inventory_item(
            guild.id, interaction.user.id, item
        )
        if not used:
            await interaction.response.send_message(
                f"🎒 There\'s nothing in your backpack {product.emoji} **{product.name}**.", ephemeral=True
            )
            return
        effect_text = product.use_message
        if action.action_type == "coins":
            reward = random.SystemRandom().randint(action.minimum, action.maximum)
            balance = await self.bot.database.adjust_economy_balance(
                guild.id, interaction.user.id, reward
            )
            effect_text = (
                f"{product.use_message}\n🪙 Received {format_coins(reward)}The current balance:{format_coins(balance)}"
            )
        elif action.action_type == "give_role" and role is not None:
            try:
                await interaction.user.add_roles(role, reason=f"Use of economic tools:{product.name}")
            except discord.Forbidden:
                await self.bot.database.adjust_inventory_quantity(guild.id, interaction.user.id, item, 1)
                await interaction.response.send_message(
                    '❌ However, it is not enough for Bot to give her identity, and the tools have been returned to her backpack.', ephemeral=True
                )
                return
            effect_text = f"{product.use_message}\n🎭 I\'ve been identified {role.mention}!"
        elif action.action_type == "remove_role" and role is not None:
            try:
                await interaction.user.remove_roles(role, reason=f"Use of economic tools:{product.name}")
            except discord.Forbidden:
                await self.bot.database.adjust_inventory_quantity(guild.id, interaction.user.id, item, 1)
                await interaction.response.send_message(
                    '❌ Bot lacks sufficient permissions to remove the persona group. Item returned to backpack.', ephemeral=True
                )
                return
            effect_text = f"{product.use_message}\n🎭 The group has been removed. {role.mention}."
        embed = discord.Embed(
            title=f"{product.emoji} It was used. {product.name}!",
            description=f"{interaction.user.mention} {effect_text}",
            color=0x57F287,
        )
        embed.set_footer(text=f"The remaining numbers:{quantity}")
        await interaction.response.send_message(embed=embed)

    @use_item.autocomplete("item")
    async def use_item_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if interaction.guild is None:
            return []
        inventory = await self.bot.database.get_inventory(interaction.guild.id, interaction.user.id)
        query = current.casefold()
        choices: list[app_commands.Choice[str]] = []
        for item_id, quantity in inventory:
            product = await self.bot.database.get_shop_item(
                interaction.guild.id, item_id, include_inactive=True
            )
            if product is None or (query not in item_id.casefold() and query not in product.name.casefold()):
                continue
            choices.append(
                app_commands.Choice(
                    name=f"{product.emoji} {product.name} | Owned: {quantity}"[:100], value=item_id
                )
            )
        return choices[:25]

    @app_commands.command(name='inventory', description="View a member's inventory")
    @app_commands.describe(member='Members to see; leave a void for themselves')
    @app_commands.rename(member='member')
    async def inventory(self, interaction: discord.Interaction, member: discord.Member | None = None) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        target = member or interaction.user
        if not await self.require_account(interaction, guild, target.id):
            return
        items = await self.bot.database.get_inventory(guild.id, target.id)
        if not items:
            await interaction.response.send_message(f"🎒 {target.mention} The backpack is currently empty.")
            return
        lines = []
        for item_id, quantity in items:
            product = await self.bot.database.get_shop_item(guild.id, item_id, include_inactive=True)
            display_name = f"{product.emoji} {product.name}" if product else item_id
            status = "It's been a long time." if product and not product.active else ""
            lines.append(f"{display_name} × **{quantity}** {status}")
        embed = discord.Embed(
            title=f"🎒 {target.display_name} The backpack",
            description="\n".join(lines),
            color=0x3498DB,
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name='add-product', description='Add or update an item in the shop')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(
        item_id='The only product code that can only be written in small English, The numbers, The bottom line or the decline',
        name='Product name displayed',
        emoji='Commodity symbols',
        price='The price of goods',
        description='Product presentation in the store',
        use_message='Players use text to show the effect when using props',
    )
    @app_commands.rename(
        item_id='item-id',
        name='name',
        emoji='emoji',
        price='price',
        description='description',
        use_message='use-message',
    )
    async def add_product(
        self,
        interaction: discord.Interaction,
        item_id: str,
        name: app_commands.Range[str, 1, 40],
        emoji: app_commands.Range[str, 1, 20],
        price: app_commands.Range[int, 1, 1_000_000],
        description: app_commands.Range[str, 1, 200],
        use_message: app_commands.Range[str, 1, 300],
    ) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        item_id = item_id.strip().lower()
        if not ITEM_ID_PATTERN.fullmatch(item_id):
            await interaction.response.send_message(
                '❌ The product code is 2x32 characters and can only be written in English.,The numbers,`_` What do you think about it? `-`.',
                ephemeral=True,
            )
            return
        await self.ensure_default_shop(guild.id)
        added = await self.bot.database.add_shop_item(
            guild_id=guild.id,
            item_id=item_id,
            name=name.strip(),
            emoji=emoji.strip(),
            price=price,
            description=description.strip(),
            use_message=use_message.strip(),
        )
        if not added:
            await interaction.response.send_message(
                '❌ This product code has been updated; please remove it and renew it.', ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"✅ It\'s up. {emoji} **{name}**|The price is:{format_coins(price)}|The code is:`{item_id}`",
            ephemeral=True,
        )

    @app_commands.command(name='remove-product', description='Remove an item from the shop')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(item='The code for the item to be dropped; the items purchased by the player will remain in the backpack and can be used')
    @app_commands.rename(item='item')
    async def remove_product(self, interaction: discord.Interaction, item: str) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        await self.ensure_default_shop(guild.id)
        item = item.strip().lower()
        product = await self.bot.database.get_shop_item(guild.id, item)
        if product is None or not await self.bot.database.remove_shop_item(guild.id, item):
            await interaction.response.send_message("❌ I can't find the merchandise on this shelf.", ephemeral=True)
            return
        await interaction.response.send_message(
            f"🗑️ It\'s off. {product.emoji} **{product.name}**The player\'s tools are unaffected.",
            ephemeral=True,
        )

    @remove_product.autocomplete("item")
    async def remove_product_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if interaction.guild is None:
            return []
        await self.ensure_default_shop(interaction.guild.id)
        products = await self.bot.database.list_shop_items(interaction.guild.id)
        query = current.casefold()
        return [
            app_commands.Choice(name=f"{product.emoji} {product.name}"[:100], value=product.item_id)
            for product in products
            if query in product.item_id.casefold() or query in product.name.casefold()
        ][:25]

    @app_commands.command(name='configure-product-action', description='Set what happens when an item is used')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(
        item='Commodity code',
        action='Security features to be enforced when used',
        minimum='Minimum value of random gold coins',
        maximum='The maximum value of random gold',
        role='Giving or removing identity',
    )
    @app_commands.rename(
        item='item',
        action='action',
        minimum='minimum',
        maximum='maximum',
        role='role',
    )
    @app_commands.choices(
        action=[
            app_commands.Choice(name='💬 Showing the Effects of Using Goods', value="message"),
            app_commands.Choice(name='🪙 Random coin issuance', value="coins"),
            app_commands.Choice(name='➕ Give me your identity', value="give_role"),
            app_commands.Choice(name='➖ Removing their identity', value="remove_role"),
        ]
    )
    async def configure_product_action(
        self,
        interaction: discord.Interaction,
        item: str,
        action: str,
        minimum: app_commands.Range[int, 0, 1_000_000] | None = None,
        maximum: app_commands.Range[int, 0, 1_000_000] | None = None,
        role: discord.Role | None = None,
    ) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        await self.ensure_default_shop(guild.id)
        item = item.strip().lower()
        product = await self.bot.database.get_shop_item(guild.id, item, include_inactive=True)
        if product is None:
            await interaction.response.send_message("❌ I can't find this product.", ephemeral=True)
            return
        if action == "coins":
            if minimum is None or maximum is None or maximum < minimum:
                await interaction.response.send_message(
                    '❌ The random coin function must fill in the minimum and maximum amount that is valid.', ephemeral=True
                )
                return
        elif action in {"give_role", "remove_role"}:
            bot_member = guild.me
            if role is None:
                await interaction.response.send_message("❌ It's important that you choose your identity.", ephemeral=True)
                return
            if role.is_default() or role.managed or bot_member is None or role >= bot_member.top_role:
                await interaction.response.send_message(
                    '❌ It is not possible to use a system-administered role, and the target identity must be below the highest Bot role.',
                    ephemeral=True,
                )
                return
        await self.bot.database.set_item_action(
            guild_id=guild.id,
            item_id=item,
            action_type=action,
            minimum=minimum or 0,
            maximum=maximum or 0,
            role_id=role.id if role else None,
        )
        if action == "coins":
            action_name = f"🪙 Random release {minimum or 0:,}~{maximum or 0:,} coins"
        elif action == "give_role":
            action_name = f"➕ What is it? {role.mention if role else ''}"
        elif action == "remove_role":
            action_name = f"➖ It was removed. {role.mention if role else ''}"
        else:
            action_name = '💬 Showing the effects of use'
        await interaction.response.send_message(
            f"✅ It\'s been a while {product.emoji} **{product.name}** The function is set to:{action_name}",
            ephemeral=True,
        )

    @configure_product_action.autocomplete("item")
    async def configure_product_action_autocomplete(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        if interaction.guild is None:
            return []
        await self.ensure_default_shop(interaction.guild.id)
        products = await self.bot.database.list_shop_items(interaction.guild.id, active_only=False)
        query = current.casefold()
        return [
            app_commands.Choice(name=f"{product.emoji} {product.name}"[:100], value=product.item_id)
            for product in products
            if query in product.item_id.casefold() or query in product.name.casefold()
        ][:25]

    @app_commands.command(name='admin-adjust', description="Adjust a member's coin balance")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(member='Members to be adjusted', amount='The positive number increases and the negative number decreases')
    @app_commands.rename(member='member', amount='amount')
    async def admin_adjust(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        amount: app_commands.Range[int, -1_000_000, 1_000_000],
    ) -> None:
        guild = await self.require_guild(interaction)
        if guild is None:
            return
        if not await self.bot.database.has_economy_account(guild.id, member.id):
            await interaction.response.send_message(
                f"📝 {member.mention} Economic account not registered yet.", ephemeral=True
            )
            return
        if amount == 0:
            await interaction.response.send_message("The number can't be zero.", ephemeral=True)
            return
        balance = await self.bot.database.adjust_economy_balance(guild.id, member.id, amount)
        action = 'Published' if amount > 0 else "It's been a long time."
        await interaction.response.send_message(
            f"🛡️ It\'s been a while {member.mention} {action} {format_coins(abs(amount))}.\n"
            f"After adjusting the balance:{format_coins(balance)}",
            ephemeral=True,
        )


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(Economy(bot))
