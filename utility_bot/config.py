from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True, slots=True)
class Settings:
    token: str
    database_path: Path
    timezone: str
    dev_guild_id: int | None
    bot_contact_url: str
    maintenance_mode: bool = False
    bot_profile: str = "all"
    dashboard_url: str = ""
    dashboard_sync_secret: str = ""

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        token = os.getenv("DISCORD_TOKEN", "").strip()
        if not token or token == 'YOUR_BOT_TOKEN':
            raise RuntimeError('Please copy .env.example to .env and fill in the Token.')

        guild_value = os.getenv("DEV_GUILD_ID", "").strip()
        try:
            dev_guild_id = int(guild_value) if guild_value else None
        except ValueError as exc:
            raise RuntimeError('The DEV_GUILD_ID must be a pure number.') from exc

        database_path = Path(os.getenv("DATABASE_PATH", "data/utility-bot.sqlite3"))
        return cls(
            token=token,
            database_path=database_path,
            timezone=os.getenv("TIMEZONE", "Asia/Taipei"),
            dev_guild_id=dev_guild_id,
            bot_contact_url=os.getenv("BOT_CONTACT_URL", "https://discord.com"),
            maintenance_mode=os.getenv("MAINTENANCE_MODE", "false").strip().casefold()
            in {"1", "true", "yes", "on"},
            bot_profile=os.getenv("BOT_PROFILE", "all").strip().casefold() or "all",
            dashboard_url=os.getenv("DASHBOARD_URL", "").strip().rstrip("/"),
            dashboard_sync_secret=os.getenv("DASHBOARD_SYNC_SECRET", "").strip(),
        )
