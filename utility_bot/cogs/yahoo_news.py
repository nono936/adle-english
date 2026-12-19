from __future__ import annotations

import asyncio
import html
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks

from ..bot import UtilityBot
from ..database import YahooNewsConfig


YAHOO_NEWS_RSS_URL = "https://tw.stock.yahoo.com/rss?category=news"
YAHOO_NEWS_PAGE_URL = "https://tw.stock.yahoo.com/news/"
POLL_MINUTES = 5
MAX_AUTOMATIC_ITEMS = 5
MAX_RSS_BYTES = 1_000_000
_HTML_TAG = re.compile(r"<[^>]+>")
_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True, slots=True)
class NewsItem:
    title: str
    link: str
    description: str
    published_at: datetime | None


def _clean_text(value: str | None, limit: int) -> str:
    cleaned = html.unescape(_HTML_TAG.sub(" ", value or ""))
    cleaned = _WHITESPACE.sub(" ", cleaned).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


def _valid_yahoo_link(link: str) -> bool:
    parsed = urlparse(link)
    hostname = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and (hostname == "yahoo.com" or hostname.endswith(".yahoo.com"))


def parse_yahoo_rss(payload: bytes) -> list[NewsItem]:
    root = ET.fromstring(payload)
    items: list[NewsItem] = []
    seen_links: set[str] = set()
    for element in root.findall("./channel/item"):
        title = _clean_text(element.findtext("title"), 256)
        link = (element.findtext("link") or "").strip()
        if not title or not _valid_yahoo_link(link) or link in seen_links:
            continue
        published_at: datetime | None = None
        raw_date = (element.findtext("pubDate") or "").strip()
        if raw_date:
            try:
                published_at = parsedate_to_datetime(raw_date)
                if published_at.tzinfo is None:
                    published_at = published_at.replace(tzinfo=UTC)
            except (TypeError, ValueError, OverflowError):
                published_at = None
        items.append(
            NewsItem(
                title=title,
                link=link,
                description=_clean_text(element.findtext("description"), 350),
                published_at=published_at,
            )
        )
        seen_links.add(link)
    return items


def news_embed(item: NewsItem) -> discord.Embed:
    embed = discord.Embed(
        title=item.title,
        url=item.link,
        description=item.description or 'Click on the title to read the full article.',
        color=0x6001D2,
        timestamp=item.published_at,
    )
    embed.set_author(name='📰 Shares of Yahoo|The latest news', url=YAHOO_NEWS_PAGE_URL)
    embed.add_field(name='Read the original', value=f"[Go to the Yahoo Stock Exchange]{item.link})", inline=False)
    embed.set_footer(text='Sources: The Yahoo stock market|Copyright owned by the original authors and Yahoo')
    return embed


class YahooNews(
    commands.GroupCog,
    group_name='news',
    group_description='View and broadcast Yahoo Taiwan stock market news',
):
    def __init__(self, bot: UtilityBot) -> None:
        self.bot = bot
        self.session: aiohttp.ClientSession | None = None
        self.poll_news.start()

    async def cog_unload(self) -> None:
        self.poll_news.cancel()
        if self.session is not None:
            await self.session.close()
            self.session = None

    async def fetch_news(self) -> list[NewsItem]:
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=20),
                headers={
                    "User-Agent": (
                        f"ADLEUtilityBot-English/1.0 (+{self.bot.settings.bot_contact_url})"
                    ),
                    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
                },
            )
        async with self.session.get(YAHOO_NEWS_RSS_URL) as response:
            response.raise_for_status()
            payload = await response.read()
        if len(payload) > MAX_RSS_BYTES:
            raise ValueError("Yahoo's RSS response exceeded the security size limit")
        return await asyncio.to_thread(parse_yahoo_rss, payload)

    @staticmethod
    def new_items(items: list[NewsItem], last_link: str) -> list[NewsItem]:
        if not items or not last_link:
            return []
        for index, item in enumerate(items):
            if item.link == last_link:
                return items[:index]
        return items[:1]

    async def publish_config(self, config: YahooNewsConfig, items: list[NewsItem]) -> None:
        guild = self.bot.get_guild(config.guild_id)
        if guild is None:
            return
        channel = guild.get_channel(config.channel_id)
        if not isinstance(channel, discord.TextChannel):
            logging.warning('Yahoo News Channel does not exist: guild=%s channel=%s', guild.id, config.channel_id)
            return
        pending = self.new_items(items, config.last_link)[:MAX_AUTOMATIC_ITEMS]
        if not config.last_link:
            await self.bot.database.update_yahoo_news_last_link(guild.id, items[0].link)
            return
        for item in reversed(pending):
            try:
                sent = await self.bot.personas.send(channel, "news", embed=news_embed(item))
                if sent is None:
                    break
            except (discord.Forbidden, discord.HTTPException):
                logging.warning('Yahoo News has failed: guild=%s channel=%s', guild.id, channel.id)
                break
        else:
            if items:
                await self.bot.database.update_yahoo_news_last_link(guild.id, items[0].link)

    @tasks.loop(minutes=POLL_MINUTES)
    async def poll_news(self) -> None:
        if self.bot.settings.maintenance_mode:
            return
        configs = await self.bot.database.list_enabled_yahoo_news_configs()
        if not configs:
            return
        try:
            items = await self.fetch_news()
            if not items:
                raise ValueError('Yahoo RSS has no good news')
        except (aiohttp.ClientError, asyncio.TimeoutError, ET.ParseError, ValueError) as exc:
            logging.warning("I can't get to Yahoo News:%s", exc)
            return
        for config in configs:
            await self.publish_config(config, items)

    @poll_news.before_loop
    async def before_poll_news(self) -> None:
        await self.bot.wait_until_ready()

    @app_commands.command(name='latest', description='Show the latest Yahoo Taiwan stock market news')
    @app_commands.describe(count="It's a great way to get to know each other.")
    @app_commands.rename(count='count')
    async def latest(
        self, interaction: discord.Interaction, count: app_commands.Range[int, 1, 10] = 5
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        try:
            items = await self.fetch_news()
        except (aiohttp.ClientError, asyncio.TimeoutError, ET.ParseError, ValueError):
            await interaction.followup.send('❌ Yahoo RSS is not available for a while, please try again later.', ephemeral=True)
            return
        if not items:
            await interaction.followup.send('There is no Yahoo News currently available.', ephemeral=True)
            return
        await interaction.followup.send(
            embeds=[news_embed(item) for item in items[:count]], ephemeral=True
        )

    @app_commands.command(name='enable', description='Send new articles to a text channel automatically')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(channel='News channel')
    @app_commands.rename(channel='channel')
    async def enable(self, interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        guild = interaction.guild
        if guild is None or guild.me is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        permissions = channel.permissions_for(guild.me)
        if not (permissions.view_channel and permissions.send_messages and permissions.embed_links):
            await interaction.response.send_message(
                '❌ Bot lacks permissions to view messages, send messages, or embed links in this channel.', ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True)
        try:
            items = await self.fetch_news()
        except (aiohttp.ClientError, asyncio.TimeoutError, ET.ParseError, ValueError):
            await interaction.followup.send('❌ Yahoo RSS is temporarily unreadable, and the settings remain unchanged.', ephemeral=True)
            return
        last_link = items[0].link if items else ""
        await self.bot.database.set_yahoo_news_config(
            guild_id=guild.id, channel_id=channel.id, last_link=last_link
        )
        await interaction.followup.send(
            f"✅ Yahoo News has been activated:{channel.mention}\n"
            f"Every **{POLL_MINUTES} minutes** check for new articles before publishing.",
            ephemeral=True,
        )

    @app_commands.command(name='disable', description='Turn off automatic news posts')
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def disable(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        disabled = await self.bot.database.disable_yahoo_news(interaction.guild_id)
        await interaction.response.send_message(
            '⏹️ Yahoo News push disabled.' if disabled else 'There is no Yahoo News streaming currently available.',
            ephemeral=True,
        )

    @app_commands.command(name='status', description='Check news settings')
    async def status(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message('This command is available in servers only.', ephemeral=True)
            return
        config = await self.bot.database.get_yahoo_news_config(interaction.guild_id)
        if config is None or not config.enabled:
            description = '⏹️ Auto-push not enabled'
        else:
            description = f"✅ Automatic streaming is now enabled\nThe channel:<#{config.channel_id}>\nCheck the intervals:{POLL_MINUTES} It\'s been a while."
        await interaction.response.send_message(
            embed=discord.Embed(
                title='📰 Yahoo stock market news status', description=description, color=0x6001D2
            ),
            ephemeral=True,
        )


async def setup(bot: UtilityBot) -> None:
    await bot.add_cog(YahooNews(bot))
