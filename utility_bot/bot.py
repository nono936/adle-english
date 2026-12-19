from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from .config import Settings
from .database import Database
from .gif_client import GifClient
from .personas import PersonaManager


EXTENSIONS = (
    "utility_bot.cogs.clone",
    "utility_bot.cogs.fun",
    "utility_bot.cogs.games",
    "utility_bot.cogs.economy",
    "utility_bot.cogs.polls",
    "utility_bot.cogs.notifications",
    "utility_bot.cogs.tools",
    "utility_bot.cogs.utilities",
    "utility_bot.cogs.moderation",
    "utility_bot.cogs.welcome",
    "utility_bot.cogs.suggestions",
    "utility_bot.cogs.role_panels",
    "utility_bot.cogs.input_repair",
    "utility_bot.cogs.yahoo_news",
    "utility_bot.cogs.proxy_speech",
    "utility_bot.cogs.updates",
    "utility_bot.cogs.antispam",
    "utility_bot.cogs.global_blacklist",
    "utility_bot.cogs.auto_ban",
    "utility_bot.cogs.dashboard_sync",
)

PROFILE_EXTENSIONS: dict[str, tuple[str, ...]] = {
    "all": EXTENSIONS,
    "core": (
        "utility_bot.cogs.clone",
        "utility_bot.cogs.polls",
        "utility_bot.cogs.tools",
        "utility_bot.cogs.utilities",
    ),
    "fun": (
        "utility_bot.cogs.clone",
        "utility_bot.cogs.fun",
        "utility_bot.cogs.games",
    ),
    "economy": (
        "utility_bot.cogs.clone",
        "utility_bot.cogs.economy",
    ),
    "security": (
        "utility_bot.cogs.clone",
        "utility_bot.cogs.antispam",
        "utility_bot.cogs.global_blacklist",
        "utility_bot.cogs.auto_ban",
    ),
    "notifications": (
        "utility_bot.cogs.clone",
        "utility_bot.cogs.notifications",
    ),
}

PROFILE_PRESENCES = {
    "all": '/help | ADLE Utility Bot ✨',
    "core": '📊 Voting & Utility Tools',
    "fun": '🎉 Fun & Game Systems',
    "economy": '🪙 ADLE Economy System',
    "security": '🛡️ Anti-fraud & Security Protection',
    "notifications": '⏰ Notification & Scheduling System',
}

COMMAND_FEATURES = {
    'fun': "fun",
    'games': "games",
    'economy': "economy",
    'polls': "polls",
    'notifications': "notifications",
    'moderation': "moderation",
    'proxy-speech': "proxy_speech",
    'personas': "personas",
    'role-panels': "role_panels",
    'tools': "tools",
}


class UtilityCommandTree(app_commands.CommandTree):
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        bot = self.client
        if isinstance(bot, UtilityBot) and bot.settings.maintenance_mode:
            if not interaction.response.is_done():
                await interaction.response.send_message('⏸️ Service temporarily paused', ephemeral=True)
            return False
        if (
            isinstance(bot, UtilityBot)
            and interaction.guild_id is not None
            and interaction.command is not None
        ):
            root_name = interaction.command.qualified_name.split(" ", 1)[0]
            feature = COMMAND_FEATURES.get(root_name)
            if feature and not await bot.database.get_feature_enabled(
                interaction.guild_id, feature
            ):
                if not interaction.response.is_done():
                    await interaction.response.send_message(
                        '⏸️ This server has been disabled for this system in the ADLE console.',
                        ephemeral=True,
                    )
                return False
        return True


class UtilityBot(commands.Bot):
    def __init__(self, settings: Settings) -> None:
        if settings.bot_profile not in PROFILE_EXTENSIONS:
            profiles = ", ".join(PROFILE_EXTENSIONS)
            raise RuntimeError(f"BOT_PROFILE not supported:{settings.bot_profile}; Available values:{profiles}")
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None,
            tree_cls=UtilityCommandTree,
        )
        self.settings = settings
        self.database = Database(settings.database_path)
        self.gif_client = GifClient(settings.bot_contact_url)
        self.personas = PersonaManager(self)

    async def setup_hook(self) -> None:

        self.gif_client.set_identity(
            "ADLEUtilityBot",
            f"https://discord.com/oauth2/authorize?client_id={self.application_id}",
        )
        await self.database.connect()
        for extension in PROFILE_EXTENSIONS[self.settings.bot_profile]:
            await self.load_extension(extension)

        global_synced = await self.tree.sync()
        logging.info('Synchronized %d global commands', len(global_synced))

        if self.settings.dev_guild_id:
            guild = discord.Object(id=self.settings.dev_guild_id)
            self.tree.copy_global_to(guild=guild)
            try:
                synced = await self.tree.sync(guild=guild)
            except discord.Forbidden as exc:
                permissions = discord.Permissions(
                    view_channel=True,
                    send_messages=True,
                    embed_links=True,
                    add_reactions=True,
                    read_message_history=True,
                    manage_messages=True,
                    ban_members=True,
                    kick_members=True,
                    moderate_members=True,
                    manage_channels=True,
                    manage_webhooks=True,
                    manage_roles=True,
                )
                invite_url = discord.utils.oauth_url(
                    self.application_id,
                    permissions=permissions,
                    scopes=("bot", "applications.commands"),
                )
                raise RuntimeError(
                    'Unable to access the server specified by DEV_GUILD_ID. Please verify the ID is correct and invite the Bot using the following URL:\n'
                    f"{invite_url}After completing the \n invitation, run start.bat again."
                ) from exc
            logging.info('Synchronized %d test server commands', len(synced))

    async def close(self) -> None:
        await self.gif_client.close()
        await self.database.close()
        await super().close()

    async def on_ready(self) -> None:
        if self.user is None:
            return
        logging.info('Logged in as %s (%s)', self.user, self.user.id)
        activity = (
            '⏸️ Service temporarily paused'
            if self.settings.maintenance_mode
            else PROFILE_PRESENCES[self.settings.bot_profile]
        )
        await self.change_presence(activity=discord.Game(name=activity))

    async def on_message(self, message: discord.Message) -> None:
        if not self.settings.maintenance_mode or message.author.bot or self.user is None:
            return
        if message.guild is None or self.user.mentioned_in(message):
            try:
                await message.channel.send('⏸️ Service temporarily paused')
            except (discord.Forbidden, discord.HTTPException):
                pass


def create_bot(settings: Settings | None = None) -> UtilityBot:
    bot = UtilityBot(settings or Settings.from_env())

    @bot.tree.error
    async def on_app_command_error(
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        if bot.settings.maintenance_mode and isinstance(error, app_commands.CheckFailure):
            return
        if isinstance(error, app_commands.MissingPermissions):
            message = 'You do not have the permissions required for this command.'
        elif isinstance(error, app_commands.CommandOnCooldown):
            message = f"Please wait {error.retry_after:.1f} seconds before trying again."
        else:
            logging.error(
                'Slash command error occurred',
                exc_info=(type(error), error, error.__traceback__),
            )
            message = 'An unexpected error occurred during execution. Please try again later.'

        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)

    return bot


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    settings = Settings.from_env()
    create_bot(settings).run(settings.token, log_handler=None)


if __name__ == "__main__":
    main()
