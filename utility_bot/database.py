from __future__ import annotations

import asyncio
import random
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path


MISSING_LOCK_STATE = object()


@dataclass(frozen=True, slots=True)
class Notification:
    id: int
    guild_id: int
    channel_id: int
    creator_id: int
    message: str
    due_at: datetime
    kind: str


@dataclass(frozen=True, slots=True)
class AutoBanConfig:
    guild_id: int
    trap_channel_id: int
    log_channel_id: int
    enabled: bool


@dataclass(frozen=True, slots=True)
class GlobalProtectionConfig:
    guild_id: int
    log_channel_id: int
    enabled: bool


@dataclass(frozen=True, slots=True)
class GlobalBlacklistEntry:
    user_id: int
    reason: str
    added_by: int
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RewardClaim:
    claimed: bool
    amount: int
    balance: int
    retry_after: int = 0


@dataclass(frozen=True, slots=True)
class ShopItem:
    item_id: str
    name: str
    emoji: str
    price: int
    description: str
    use_message: str
    active: bool


@dataclass(frozen=True, slots=True)
class ItemAction:
    action_type: str
    minimum: int
    maximum: int
    role_id: int | None


@dataclass(frozen=True, slots=True)
class PersonaWebhookConfig:
    guild_id: int
    channel_id: int
    persona: str
    webhook_id: int


@dataclass(frozen=True, slots=True)
class ModerationWarning:
    id: int
    guild_id: int
    user_id: int
    moderator_id: int
    reason: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class WelcomeConfig:
    guild_id: int
    welcome_channel_id: int
    leave_channel_id: int | None
    role_id: int | None
    welcome_message: str
    leave_message: str
    enabled: bool


@dataclass(frozen=True, slots=True)
class SuggestionConfig:
    guild_id: int
    channel_id: int
    enabled: bool


@dataclass(frozen=True, slots=True)
class Suggestion:
    id: int
    guild_id: int
    channel_id: int
    message_id: int
    creator_id: int
    title: str
    content: str
    anonymous: bool
    closed: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RolePanel:
    id: int
    guild_id: int
    channel_id: int
    message_id: int
    title: str
    description: str


@dataclass(frozen=True, slots=True)
class RolePanelOption:
    panel_id: int
    emoji: str
    role_id: int


@dataclass(frozen=True, slots=True)
class YahooNewsConfig:
    guild_id: int
    channel_id: int
    last_link: str
    enabled: bool


@dataclass(frozen=True, slots=True)
class ProxyMessageRecord:
    lookup_key: str
    guild_id: int
    channel_id: int
    message_id: int
    requester_id: int
    represented_user_id: int
    content_hash: str
    created_at: datetime


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._connection: sqlite3.Connection | None = None
        self._lock = asyncio.Lock()

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path)
        self._connection.row_factory = sqlite3.Row
        await self._execute_script(
            """
            PRAGMA journal_mode=WAL;
            PRAGMA foreign_keys=ON;
            PRAGMA busy_timeout=5000;
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                creator_id INTEGER NOT NULL,
                message TEXT NOT NULL,
                due_at TEXT NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN ('reminder', 'announcement')),
                delivered INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_notifications_due
                ON notifications(delivered, due_at);
            CREATE TABLE IF NOT EXISTS polls (
                message_id INTEGER PRIMARY KEY,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                creator_id INTEGER NOT NULL,
                question TEXT NOT NULL,
                options TEXT NOT NULL,
                closed INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS auto_ban_configs (
                guild_id INTEGER PRIMARY KEY,
                trap_channel_id INTEGER NOT NULL,
                log_channel_id INTEGER NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS global_protection_configs (
                guild_id INTEGER PRIMARY KEY,
                log_channel_id INTEGER NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS global_blacklist (
                user_id INTEGER PRIMARY KEY,
                reason TEXT NOT NULL,
                added_by INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS global_blacklist_log_configs (
                guild_id INTEGER PRIMARY KEY,
                channel_id INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS persona_webhooks (
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                persona TEXT NOT NULL,
                webhook_id INTEGER NOT NULL UNIQUE,
                PRIMARY KEY(guild_id, channel_id, persona)
            );
            CREATE TABLE IF NOT EXISTS update_announcements (
                guild_id INTEGER NOT NULL,
                release_id TEXT NOT NULL,
                channel_id INTEGER NOT NULL,
                published_at TEXT NOT NULL,
                PRIMARY KEY(guild_id, release_id)
            );
            CREATE TABLE IF NOT EXISTS moderation_warnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                moderator_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_moderation_warnings_member
                ON moderation_warnings(guild_id, user_id, created_at DESC);
            CREATE TABLE IF NOT EXISTS channel_lock_states (
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                previous_send_messages INTEGER,
                PRIMARY KEY(guild_id, channel_id)
            );
            CREATE TABLE IF NOT EXISTS welcome_configs (
                guild_id INTEGER PRIMARY KEY,
                welcome_channel_id INTEGER NOT NULL,
                leave_channel_id INTEGER,
                role_id INTEGER,
                welcome_message TEXT NOT NULL,
                leave_message TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS suggestion_configs (
                guild_id INTEGER PRIMARY KEY,
                channel_id INTEGER NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS suggestions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL UNIQUE,
                creator_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                anonymous INTEGER NOT NULL DEFAULT 0,
                closed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_suggestions_guild
                ON suggestions(guild_id, closed, created_at DESC);
            CREATE TABLE IF NOT EXISTS role_panels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL UNIQUE,
                title TEXT NOT NULL,
                description TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS role_panel_options (
                panel_id INTEGER NOT NULL,
                emoji TEXT NOT NULL,
                role_id INTEGER NOT NULL,
                PRIMARY KEY(panel_id, emoji),
                FOREIGN KEY(panel_id) REFERENCES role_panels(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_role_panels_guild
                ON role_panels(guild_id, id);
            CREATE TABLE IF NOT EXISTS input_repair_configs (
                guild_id INTEGER PRIMARY KEY,
                enabled INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS guild_feature_flags (
                guild_id INTEGER NOT NULL,
                feature TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY(guild_id, feature)
            );
            CREATE TABLE IF NOT EXISTS yahoo_news_configs (
                guild_id INTEGER PRIMARY KEY,
                channel_id INTEGER NOT NULL,
                last_link TEXT NOT NULL DEFAULT '',
                enabled INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS proxy_speech_permissions (
                guild_id INTEGER NOT NULL,
                represented_user_id INTEGER NOT NULL,
                delegate_user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY(guild_id, represented_user_id, delegate_user_id)
            );
            CREATE TABLE IF NOT EXISTS proxy_message_records (
                lookup_key TEXT PRIMARY KEY,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL UNIQUE,
                requester_id INTEGER NOT NULL,
                represented_user_id INTEGER NOT NULL,
                content_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_proxy_messages_guild
                ON proxy_message_records(guild_id, created_at DESC);
            CREATE TABLE IF NOT EXISTS economy_accounts (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                wallet INTEGER NOT NULL DEFAULT 0 CHECK(wallet >= 0),
                last_daily TEXT,
                last_work TEXT,
                PRIMARY KEY(guild_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS economy_inventory (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                item_id TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
                PRIMARY KEY(guild_id, user_id, item_id)
            );
            CREATE TABLE IF NOT EXISTS economy_shop_items (
                guild_id INTEGER NOT NULL,
                item_id TEXT NOT NULL,
                name TEXT NOT NULL,
                emoji TEXT NOT NULL,
                price INTEGER NOT NULL CHECK(price > 0),
                description TEXT NOT NULL,
                use_message TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY(guild_id, item_id)
            );
            CREATE TABLE IF NOT EXISTS economy_item_actions (
                guild_id INTEGER NOT NULL,
                item_id TEXT NOT NULL,
                action_type TEXT NOT NULL CHECK(action_type IN ('message', 'coins', 'give_role', 'remove_role')),
                minimum INTEGER NOT NULL DEFAULT 0,
                maximum INTEGER NOT NULL DEFAULT 0,
                role_id INTEGER,
                PRIMARY KEY(guild_id, item_id),
                FOREIGN KEY(guild_id, item_id)
                    REFERENCES economy_shop_items(guild_id, item_id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_economy_wallet
                ON economy_accounts(guild_id, wallet DESC);
            """
        )

    async def close(self) -> None:
        if self._connection is not None:
            async with self._lock:
                self._connection.close()
                self._connection = None

    async def add_notification(
        self,
        *,
        guild_id: int,
        channel_id: int,
        creator_id: int,
        message: str,
        due_at: datetime,
        kind: str = "reminder",
    ) -> int:
        cursor = await self._execute(
            "INSERT INTO notifications(guild_id, channel_id, creator_id, message, due_at, kind) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (guild_id, channel_id, creator_id, message, due_at.astimezone(UTC).isoformat(), kind),
        )
        return int(cursor.lastrowid)

    async def due_notifications(self, now: datetime) -> list[Notification]:
        rows = await self._fetchall(
            "SELECT id, guild_id, channel_id, creator_id, message, due_at, kind "
            "FROM notifications WHERE delivered = 0 AND due_at <= ? ORDER BY due_at LIMIT 50",
            (now.astimezone(UTC).isoformat(),),
        )
        return [self._notification_from_row(row) for row in rows]

    async def list_notifications(self, creator_id: int, guild_id: int) -> list[Notification]:
        rows = await self._fetchall(
            "SELECT id, guild_id, channel_id, creator_id, message, due_at, kind FROM notifications "
            "WHERE delivered = 0 AND creator_id = ? AND guild_id = ? ORDER BY due_at LIMIT 20",
            (creator_id, guild_id),
        )
        return [self._notification_from_row(row) for row in rows]

    async def mark_delivered(self, notification_id: int) -> None:
        await self._execute("UPDATE notifications SET delivered = 1 WHERE id = ?", (notification_id,))

    async def cancel_notification(self, notification_id: int, creator_id: int, guild_id: int) -> bool:
        cursor = await self._execute(
            "DELETE FROM notifications WHERE id = ? AND creator_id = ? AND guild_id = ? AND delivered = 0",
            (notification_id, creator_id, guild_id),
        )
        return cursor.rowcount > 0

    async def add_poll(
        self,
        *,
        message_id: int,
        guild_id: int,
        channel_id: int,
        creator_id: int,
        question: str,
        options: str,
    ) -> None:
        await self._execute(
            "INSERT INTO polls(message_id, guild_id, channel_id, creator_id, question, options) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (message_id, guild_id, channel_id, creator_id, question, options),
        )

    async def get_poll(self, message_id: int) -> sqlite3.Row | None:
        return await self._fetchone("SELECT * FROM polls WHERE message_id = ?", (message_id,))

    async def close_poll(self, message_id: int) -> None:
        await self._execute("UPDATE polls SET closed = 1 WHERE message_id = ?", (message_id,))

    async def set_auto_ban_config(
        self,
        *,
        guild_id: int,
        trap_channel_id: int,
        log_channel_id: int,
    ) -> None:
        await self._execute(
            "INSERT INTO auto_ban_configs(guild_id, trap_channel_id, log_channel_id, enabled) "
            "VALUES (?, ?, ?, 1) ON CONFLICT(guild_id) DO UPDATE SET "
            "trap_channel_id = excluded.trap_channel_id, "
            "log_channel_id = excluded.log_channel_id, enabled = 1",
            (guild_id, trap_channel_id, log_channel_id),
        )

    async def get_auto_ban_config(self, guild_id: int) -> AutoBanConfig | None:
        row = await self._fetchone(
            "SELECT guild_id, trap_channel_id, log_channel_id, enabled "
            "FROM auto_ban_configs WHERE guild_id = ?",
            (guild_id,),
        )
        return self._auto_ban_from_row(row) if row is not None else None

    async def list_auto_ban_configs(self) -> list[AutoBanConfig]:
        rows = await self._fetchall(
            "SELECT guild_id, trap_channel_id, log_channel_id, enabled "
            "FROM auto_ban_configs WHERE enabled = 1"
        )
        return [self._auto_ban_from_row(row) for row in rows]

    async def disable_auto_ban(self, guild_id: int) -> bool:
        cursor = await self._execute(
            "UPDATE auto_ban_configs SET enabled = 0 WHERE guild_id = ? AND enabled = 1",
            (guild_id,),
        )
        return cursor.rowcount > 0

    async def set_global_protection_config(self, *, guild_id: int, log_channel_id: int) -> None:
        await self._execute(
            "INSERT INTO global_protection_configs(guild_id, log_channel_id, enabled) VALUES (?, ?, 1) "
            "ON CONFLICT(guild_id) DO UPDATE SET log_channel_id = excluded.log_channel_id, enabled = 1",
            (guild_id, log_channel_id),
        )

    async def get_global_protection_config(self, guild_id: int) -> GlobalProtectionConfig | None:
        row = await self._fetchone(
            "SELECT guild_id, log_channel_id, enabled FROM global_protection_configs WHERE guild_id = ?",
            (guild_id,),
        )
        return self._global_protection_from_row(row) if row is not None else None

    async def list_global_protection_configs(self) -> list[GlobalProtectionConfig]:
        rows = await self._fetchall(
            "SELECT guild_id, log_channel_id, enabled FROM global_protection_configs WHERE enabled = 1"
        )
        return [self._global_protection_from_row(row) for row in rows]

    async def disable_global_protection(self, guild_id: int) -> bool:
        cursor = await self._execute(
            "UPDATE global_protection_configs SET enabled = 0 WHERE guild_id = ? AND enabled = 1",
            (guild_id,),
        )
        return cursor.rowcount > 0

    async def set_global_blacklist_entry(
        self, *, user_id: int, reason: str, added_by: int, created_at: datetime | None = None
    ) -> tuple[GlobalBlacklistEntry, bool]:
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        async with self._lock:
            connection = self._require_connection()
            existing = connection.execute(
                "SELECT 1 FROM global_blacklist WHERE user_id = ?", (user_id,)
            ).fetchone()
            connection.execute(
                "INSERT INTO global_blacklist(user_id, reason, added_by, created_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET reason = excluded.reason, "
                "added_by = excluded.added_by, created_at = excluded.created_at",
                (user_id, reason, added_by, timestamp.isoformat()),
            )
            connection.commit()
        return GlobalBlacklistEntry(user_id, reason, added_by, timestamp), existing is None

    async def get_global_blacklist_entry(self, user_id: int) -> GlobalBlacklistEntry | None:
        row = await self._fetchone(
            "SELECT user_id, reason, added_by, created_at FROM global_blacklist WHERE user_id = ?",
            (user_id,),
        )
        return self._global_blacklist_from_row(row) if row is not None else None

    async def list_global_blacklist_entries(self, limit: int = 100) -> list[GlobalBlacklistEntry]:
        rows = await self._fetchall(
            "SELECT user_id, reason, added_by, created_at FROM global_blacklist "
            "ORDER BY created_at DESC LIMIT ?",
            (limit,),
        )
        return [self._global_blacklist_from_row(row) for row in rows]

    async def remove_global_blacklist_entry(self, user_id: int) -> bool:
        cursor = await self._execute("DELETE FROM global_blacklist WHERE user_id = ?", (user_id,))
        return cursor.rowcount > 0

    async def set_global_blacklist_log_channel(self, guild_id: int, channel_id: int) -> None:
        await self._execute(
            "INSERT INTO global_blacklist_log_configs(guild_id, channel_id) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET channel_id = excluded.channel_id",
            (guild_id, channel_id),
        )

    async def get_global_blacklist_log_channel(self, guild_id: int) -> int | None:
        row = await self._fetchone(
            "SELECT channel_id FROM global_blacklist_log_configs WHERE guild_id = ?", (guild_id,)
        )
        return int(row["channel_id"]) if row is not None else None

    async def set_persona_webhook(
        self, *, guild_id: int, channel_id: int, persona: str, webhook_id: int
    ) -> None:
        await self._execute(
            "INSERT INTO persona_webhooks(guild_id, channel_id, persona, webhook_id) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(guild_id, channel_id, persona) "
            "DO UPDATE SET webhook_id = excluded.webhook_id",
            (guild_id, channel_id, persona, webhook_id),
        )

    async def get_persona_webhook(
        self, guild_id: int, channel_id: int, persona: str
    ) -> PersonaWebhookConfig | None:
        row = await self._fetchone(
            "SELECT guild_id, channel_id, persona, webhook_id FROM persona_webhooks "
            "WHERE guild_id = ? AND channel_id = ? AND persona = ?",
            (guild_id, channel_id, persona),
        )
        return self._persona_webhook_from_row(row) if row is not None else None

    async def list_persona_webhooks(
        self, guild_id: int, channel_id: int | None = None
    ) -> list[PersonaWebhookConfig]:
        if channel_id is None:
            rows = await self._fetchall(
                "SELECT guild_id, channel_id, persona, webhook_id FROM persona_webhooks "
                "WHERE guild_id = ? ORDER BY channel_id, persona",
                (guild_id,),
            )
        else:
            rows = await self._fetchall(
                "SELECT guild_id, channel_id, persona, webhook_id FROM persona_webhooks "
                "WHERE guild_id = ? AND channel_id = ? ORDER BY persona",
                (guild_id, channel_id),
            )
        return [self._persona_webhook_from_row(row) for row in rows]

    async def delete_persona_webhook(self, guild_id: int, channel_id: int, persona: str) -> bool:
        cursor = await self._execute(
            "DELETE FROM persona_webhooks WHERE guild_id = ? AND channel_id = ? AND persona = ?",
            (guild_id, channel_id, persona),
        )
        return cursor.rowcount > 0

    async def has_update_announcement(self, guild_id: int, release_id: str) -> bool:
        row = await self._fetchone(
            "SELECT 1 FROM update_announcements WHERE guild_id = ? AND release_id = ?",
            (guild_id, release_id),
        )
        return row is not None

    async def mark_update_announced(
        self,
        *,
        guild_id: int,
        release_id: str,
        channel_id: int,
        published_at: datetime | None = None,
    ) -> None:
        timestamp = (published_at or datetime.now(UTC)).astimezone(UTC).isoformat()
        await self._execute(
            "INSERT OR REPLACE INTO update_announcements"
            "(guild_id, release_id, channel_id, published_at) VALUES (?, ?, ?, ?)",
            (guild_id, release_id, channel_id, timestamp),
        )

    async def add_moderation_warning(
        self,
        *,
        guild_id: int,
        user_id: int,
        moderator_id: int,
        reason: str,
        created_at: datetime | None = None,
    ) -> ModerationWarning:
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        cursor = await self._execute(
            "INSERT INTO moderation_warnings"
            "(guild_id, user_id, moderator_id, reason, created_at) VALUES (?, ?, ?, ?, ?)",
            (guild_id, user_id, moderator_id, reason, timestamp.isoformat()),
        )
        return ModerationWarning(
            id=int(cursor.lastrowid),
            guild_id=guild_id,
            user_id=user_id,
            moderator_id=moderator_id,
            reason=reason,
            created_at=timestamp,
        )

    async def list_moderation_warnings(
        self, guild_id: int, user_id: int, limit: int = 20
    ) -> list[ModerationWarning]:
        rows = await self._fetchall(
            "SELECT id, guild_id, user_id, moderator_id, reason, created_at "
            "FROM moderation_warnings WHERE guild_id = ? AND user_id = ? "
            "ORDER BY created_at DESC LIMIT ?",
            (guild_id, user_id, limit),
        )
        return [self._moderation_warning_from_row(row) for row in rows]

    async def remove_moderation_warning(
        self, guild_id: int, warning_id: int
    ) -> ModerationWarning | None:
        async with self._lock:
            connection = self._require_connection()
            row = connection.execute(
                "SELECT id, guild_id, user_id, moderator_id, reason, created_at "
                "FROM moderation_warnings WHERE guild_id = ? AND id = ?",
                (guild_id, warning_id),
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                "DELETE FROM moderation_warnings WHERE guild_id = ? AND id = ?",
                (guild_id, warning_id),
            )
            connection.commit()
            return self._moderation_warning_from_row(row)

    async def save_channel_lock_state(
        self, guild_id: int, channel_id: int, previous_send_messages: bool | None
    ) -> bool:
        encoded = None if previous_send_messages is None else int(previous_send_messages)
        cursor = await self._execute(
            "INSERT OR IGNORE INTO channel_lock_states"
            "(guild_id, channel_id, previous_send_messages) VALUES (?, ?, ?)",
            (guild_id, channel_id, encoded),
        )
        return cursor.rowcount > 0

    async def pop_channel_lock_state(self, guild_id: int, channel_id: int) -> bool | None | object:
        async with self._lock:
            connection = self._require_connection()
            row = connection.execute(
                "SELECT previous_send_messages FROM channel_lock_states "
                "WHERE guild_id = ? AND channel_id = ?",
                (guild_id, channel_id),
            ).fetchone()
            if row is None:
                return MISSING_LOCK_STATE
            connection.execute(
                "DELETE FROM channel_lock_states WHERE guild_id = ? AND channel_id = ?",
                (guild_id, channel_id),
            )
            connection.commit()
            value = row["previous_send_messages"]
            return None if value is None else bool(value)

    async def set_welcome_config(
        self,
        *,
        guild_id: int,
        welcome_channel_id: int,
        leave_channel_id: int | None,
        role_id: int | None,
        welcome_message: str,
        leave_message: str,
    ) -> None:
        await self._execute(
            "INSERT INTO welcome_configs"
            "(guild_id, welcome_channel_id, leave_channel_id, role_id, "
            "welcome_message, leave_message, enabled) VALUES (?, ?, ?, ?, ?, ?, 1) "
            "ON CONFLICT(guild_id) DO UPDATE SET "
            "welcome_channel_id = excluded.welcome_channel_id, "
            "leave_channel_id = excluded.leave_channel_id, role_id = excluded.role_id, "
            "welcome_message = excluded.welcome_message, leave_message = excluded.leave_message, enabled = 1",
            (
                guild_id,
                welcome_channel_id,
                leave_channel_id,
                role_id,
                welcome_message,
                leave_message,
            ),
        )

    async def get_welcome_config(self, guild_id: int) -> WelcomeConfig | None:
        row = await self._fetchone(
            "SELECT guild_id, welcome_channel_id, leave_channel_id, role_id, "
            "welcome_message, leave_message, enabled FROM welcome_configs WHERE guild_id = ?",
            (guild_id,),
        )
        return self._welcome_config_from_row(row) if row is not None else None

    async def list_welcome_configs(self) -> list[WelcomeConfig]:
        rows = await self._fetchall(
            "SELECT guild_id, welcome_channel_id, leave_channel_id, role_id, "
            "welcome_message, leave_message, enabled FROM welcome_configs WHERE enabled = 1"
        )
        return [self._welcome_config_from_row(row) for row in rows]

    async def update_welcome_messages(
        self,
        guild_id: int,
        *,
        welcome_message: str | None = None,
        leave_message: str | None = None,
    ) -> bool:
        if welcome_message is None and leave_message is None:
            return False
        assignments: list[str] = []
        parameters: list[object] = []
        if welcome_message is not None:
            assignments.append("welcome_message = ?")
            parameters.append(welcome_message)
        if leave_message is not None:
            assignments.append("leave_message = ?")
            parameters.append(leave_message)
        parameters.append(guild_id)
        cursor = await self._execute(
            f"UPDATE welcome_configs SET {', '.join(assignments)} WHERE guild_id = ? AND enabled = 1",
            tuple(parameters),
        )
        return cursor.rowcount > 0

    async def disable_welcome_config(self, guild_id: int) -> bool:
        cursor = await self._execute(
            "UPDATE welcome_configs SET enabled = 0 WHERE guild_id = ? AND enabled = 1",
            (guild_id,),
        )
        return cursor.rowcount > 0

    async def set_suggestion_config(self, guild_id: int, channel_id: int) -> None:
        await self._execute(
            "INSERT INTO suggestion_configs(guild_id, channel_id, enabled) VALUES (?, ?, 1) "
            "ON CONFLICT(guild_id) DO UPDATE SET channel_id = excluded.channel_id, enabled = 1",
            (guild_id, channel_id),
        )

    async def get_suggestion_config(self, guild_id: int) -> SuggestionConfig | None:
        row = await self._fetchone(
            "SELECT guild_id, channel_id, enabled FROM suggestion_configs WHERE guild_id = ?",
            (guild_id,),
        )
        return self._suggestion_config_from_row(row) if row is not None else None

    async def list_suggestion_configs(self) -> list[SuggestionConfig]:
        rows = await self._fetchall(
            "SELECT guild_id, channel_id, enabled FROM suggestion_configs WHERE enabled = 1"
        )
        return [self._suggestion_config_from_row(row) for row in rows]

    async def disable_suggestion_config(self, guild_id: int) -> bool:
        cursor = await self._execute(
            "UPDATE suggestion_configs SET enabled = 0 WHERE guild_id = ? AND enabled = 1",
            (guild_id,),
        )
        return cursor.rowcount > 0

    async def add_suggestion(
        self,
        *,
        guild_id: int,
        channel_id: int,
        message_id: int,
        creator_id: int,
        title: str,
        content: str,
        anonymous: bool,
        created_at: datetime | None = None,
    ) -> Suggestion:
        timestamp = (created_at or datetime.now(UTC)).astimezone(UTC)
        cursor = await self._execute(
            "INSERT INTO suggestions"
            "(guild_id, channel_id, message_id, creator_id, title, content, anonymous, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                guild_id,
                channel_id,
                message_id,
                creator_id,
                title,
                content,
                int(anonymous),
                timestamp.isoformat(),
            ),
        )
        return Suggestion(
            int(cursor.lastrowid),
            guild_id,
            channel_id,
            message_id,
            creator_id,
            title,
            content,
            anonymous,
            False,
            timestamp,
        )

    async def get_suggestion(self, guild_id: int, suggestion_id: int) -> Suggestion | None:
        row = await self._fetchone(
            "SELECT id, guild_id, channel_id, message_id, creator_id, title, content, "
            "anonymous, closed, created_at FROM suggestions WHERE guild_id = ? AND id = ?",
            (guild_id, suggestion_id),
        )
        return self._suggestion_from_row(row) if row is not None else None

    async def close_suggestion(self, guild_id: int, suggestion_id: int) -> bool:
        cursor = await self._execute(
            "UPDATE suggestions SET closed = 1 WHERE guild_id = ? AND id = ? AND closed = 0",
            (guild_id, suggestion_id),
        )
        return cursor.rowcount > 0

    async def close_suggestion(self, guild_id: int, suggestion_id: int) -> bool:
        cursor = await self._execute(
            "UPDATE suggestions SET closed = 1 WHERE guild_id = ? AND id = ? AND closed = 0",
            (guild_id, suggestion_id),
        )
        return cursor.rowcount > 0

    async def delete_suggestion(self, guild_id: int, suggestion_id: int) -> Suggestion | None:
        async with self._lock:
            connection = self._require_connection()
            row = connection.execute(
                "SELECT id, guild_id, channel_id, message_id, creator_id, title, content, "
                "anonymous, closed, created_at FROM suggestions WHERE guild_id = ? AND id = ?",
                (guild_id, suggestion_id),
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                "DELETE FROM suggestions WHERE guild_id = ? AND id = ?",
                (guild_id, suggestion_id),
            )
            connection.commit()
            return self._suggestion_from_row(row)

    async def add_role_panel(
        self,
        *,
        guild_id: int,
        channel_id: int,
        message_id: int,
        title: str,
        description: str,
    ) -> RolePanel:
        cursor = await self._execute(
            "INSERT INTO role_panels(guild_id, channel_id, message_id, title, description) "
            "VALUES (?, ?, ?, ?, ?)",
            (guild_id, channel_id, message_id, title, description),
        )
        return RolePanel(int(cursor.lastrowid), guild_id, channel_id, message_id, title, description)

    async def get_role_panel(self, guild_id: int, panel_id: int) -> RolePanel | None:
        row = await self._fetchone(
            "SELECT id, guild_id, channel_id, message_id, title, description "
            "FROM role_panels WHERE guild_id = ? AND id = ?",
            (guild_id, panel_id),
        )
        return self._role_panel_from_row(row) if row is not None else None

    async def list_role_panels(self, guild_id: int) -> list[RolePanel]:
        rows = await self._fetchall(
            "SELECT id, guild_id, channel_id, message_id, title, description "
            "FROM role_panels WHERE guild_id = ? ORDER BY id",
            (guild_id,),
        )
        return [self._role_panel_from_row(row) for row in rows]

    async def delete_role_panel(self, guild_id: int, panel_id: int) -> RolePanel | None:
        async with self._lock:
            connection = self._require_connection()
            row = connection.execute(
                "SELECT id, guild_id, channel_id, message_id, title, description "
                "FROM role_panels WHERE guild_id = ? AND id = ?",
                (guild_id, panel_id),
            ).fetchone()
            if row is None:
                return None
            connection.execute(
                "DELETE FROM role_panels WHERE guild_id = ? AND id = ?",
                (guild_id, panel_id),
            )
            connection.commit()
            return self._role_panel_from_row(row)

    async def add_role_panel_option(self, panel_id: int, emoji: str, role_id: int) -> bool:
        cursor = await self._execute(
            "INSERT OR IGNORE INTO role_panel_options(panel_id, emoji, role_id) VALUES (?, ?, ?)",
            (panel_id, emoji, role_id),
        )
        return cursor.rowcount > 0

    async def remove_role_panel_option(self, panel_id: int, emoji: str) -> bool:
        cursor = await self._execute(
            "DELETE FROM role_panel_options WHERE panel_id = ? AND emoji = ?",
            (panel_id, emoji),
        )
        return cursor.rowcount > 0

    async def list_role_panel_options(self, panel_id: int) -> list[RolePanelOption]:
        rows = await self._fetchall(
            "SELECT panel_id, emoji, role_id FROM role_panel_options "
            "WHERE panel_id = ? ORDER BY rowid",
            (panel_id,),
        )
        return [self._role_panel_option_from_row(row) for row in rows]

    async def find_role_panel_option(
        self, message_id: int, emoji: str
    ) -> tuple[RolePanel, RolePanelOption] | None:
        row = await self._fetchone(
            "SELECT p.id, p.guild_id, p.channel_id, p.message_id, p.title, p.description, "
            "o.panel_id, o.emoji, o.role_id FROM role_panels p "
            "JOIN role_panel_options o ON o.panel_id = p.id "
            "WHERE p.message_id = ? AND o.emoji = ?",
            (message_id, emoji),
        )
        if row is None:
            return None
        return self._role_panel_from_row(row), self._role_panel_option_from_row(row)

    async def get_input_repair_enabled(self, guild_id: int) -> bool:
        row = await self._fetchone(
            "SELECT enabled FROM input_repair_configs WHERE guild_id = ?",
            (guild_id,),
        )
        return True if row is None else bool(row["enabled"])

    async def set_input_repair_enabled(self, guild_id: int, enabled: bool) -> None:
        await self._execute(
            "INSERT INTO input_repair_configs(guild_id, enabled) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET enabled = excluded.enabled",
            (guild_id, int(enabled)),
        )

    async def get_feature_enabled(
        self, guild_id: int, feature: str, *, default: bool = True
    ) -> bool:
        row = await self._fetchone(
            "SELECT enabled FROM guild_feature_flags WHERE guild_id = ? AND feature = ?",
            (guild_id, feature),
        )
        return default if row is None else bool(row["enabled"])

    async def set_feature_enabled(self, guild_id: int, feature: str, enabled: bool) -> None:
        await self._execute(
            "INSERT INTO guild_feature_flags(guild_id, feature, enabled) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id, feature) DO UPDATE SET enabled = excluded.enabled",
            (guild_id, feature, int(enabled)),
        )

    async def set_yahoo_news_config(
        self, *, guild_id: int, channel_id: int, last_link: str
    ) -> None:
        await self._execute(
            "INSERT INTO yahoo_news_configs(guild_id, channel_id, last_link, enabled) "
            "VALUES (?, ?, ?, 1) ON CONFLICT(guild_id) DO UPDATE SET "
            "channel_id = excluded.channel_id, last_link = excluded.last_link, enabled = 1",
            (guild_id, channel_id, last_link),
        )

    async def get_yahoo_news_config(self, guild_id: int) -> YahooNewsConfig | None:
        row = await self._fetchone(
            "SELECT guild_id, channel_id, last_link, enabled FROM yahoo_news_configs "
            "WHERE guild_id = ?",
            (guild_id,),
        )
        return self._yahoo_news_config_from_row(row) if row is not None else None

    async def list_enabled_yahoo_news_configs(self) -> list[YahooNewsConfig]:
        rows = await self._fetchall(
            "SELECT guild_id, channel_id, last_link, enabled FROM yahoo_news_configs "
            "WHERE enabled = 1 ORDER BY guild_id"
        )
        return [self._yahoo_news_config_from_row(row) for row in rows]

    async def disable_yahoo_news(self, guild_id: int) -> bool:
        cursor = await self._execute(
            "UPDATE yahoo_news_configs SET enabled = 0 WHERE guild_id = ? AND enabled = 1",
            (guild_id,),
        )
        return cursor.rowcount > 0

    async def update_yahoo_news_last_link(self, guild_id: int, last_link: str) -> None:
        await self._execute(
            "UPDATE yahoo_news_configs SET last_link = ? WHERE guild_id = ?",
            (last_link, guild_id),
        )

    async def grant_proxy_speech(
        self, guild_id: int, represented_user_id: int, delegate_user_id: int
    ) -> bool:
        cursor = await self._execute(
            "INSERT OR IGNORE INTO proxy_speech_permissions("
            "guild_id, represented_user_id, delegate_user_id, created_at) VALUES (?, ?, ?, ?)",
            (guild_id, represented_user_id, delegate_user_id, datetime.now(UTC).isoformat()),
        )
        return cursor.rowcount > 0

    async def revoke_proxy_speech(
        self, guild_id: int, represented_user_id: int, delegate_user_id: int
    ) -> bool:
        cursor = await self._execute(
            "DELETE FROM proxy_speech_permissions WHERE guild_id = ? "
            "AND represented_user_id = ? AND delegate_user_id = ?",
            (guild_id, represented_user_id, delegate_user_id),
        )
        return cursor.rowcount > 0

    async def has_proxy_speech_permission(
        self, guild_id: int, represented_user_id: int, delegate_user_id: int
    ) -> bool:
        row = await self._fetchone(
            "SELECT 1 FROM proxy_speech_permissions WHERE guild_id = ? "
            "AND represented_user_id = ? AND delegate_user_id = ?",
            (guild_id, represented_user_id, delegate_user_id),
        )
        return row is not None

    async def list_proxy_speech_delegates(
        self, guild_id: int, represented_user_id: int
    ) -> list[int]:
        rows = await self._fetchall(
            "SELECT delegate_user_id FROM proxy_speech_permissions WHERE guild_id = ? "
            "AND represented_user_id = ? ORDER BY created_at",
            (guild_id, represented_user_id),
        )
        return [int(row["delegate_user_id"]) for row in rows]

    async def proxy_lookup_key_exists(self, lookup_key: str) -> bool:
        row = await self._fetchone(
            "SELECT 1 FROM proxy_message_records WHERE lookup_key = ?",
            (lookup_key,),
        )
        return row is not None

    async def add_proxy_message_record(
        self,
        *,
        lookup_key: str,
        guild_id: int,
        channel_id: int,
        message_id: int,
        requester_id: int,
        represented_user_id: int,
        content_hash: str,
        created_at: datetime,
    ) -> None:
        await self._execute(
            "INSERT INTO proxy_message_records(lookup_key, guild_id, channel_id, message_id, "
            "requester_id, represented_user_id, content_hash, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                lookup_key,
                guild_id,
                channel_id,
                message_id,
                requester_id,
                represented_user_id,
                content_hash,
                created_at.astimezone(UTC).isoformat(),
            ),
        )

    async def get_proxy_message_record(self, lookup_key: str) -> ProxyMessageRecord | None:
        row = await self._fetchone(
            "SELECT lookup_key, guild_id, channel_id, message_id, requester_id, "
            "represented_user_id, content_hash, created_at FROM proxy_message_records "
            "WHERE lookup_key = ?",
            (lookup_key,),
        )
        return self._proxy_message_record_from_row(row) if row is not None else None

    async def get_economy_balance(self, guild_id: int, user_id: int) -> int:
        row = await self._fetchone(
            "SELECT wallet FROM economy_accounts WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        )
        return int(row["wallet"]) if row is not None else 0

    async def has_economy_account(self, guild_id: int, user_id: int) -> bool:
        row = await self._fetchone(
            "SELECT 1 FROM economy_accounts WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        )
        return row is not None

    async def create_economy_account(
        self, guild_id: int, user_id: int, starting_balance: int = 300
    ) -> tuple[bool, int]:
        if starting_balance < 0:
            raise ValueError('The new account balance cannot be less than zero')
        cursor = await self._execute(
            "INSERT OR IGNORE INTO economy_accounts(guild_id, user_id, wallet) VALUES (?, ?, ?)",
            (guild_id, user_id, starting_balance),
        )
        balance = await self.get_economy_balance(guild_id, user_id)
        return cursor.rowcount > 0, balance

    async def claim_economy_reward(
        self,
        *,
        guild_id: int,
        user_id: int,
        reward_type: str,
        cooldown: timedelta,
        minimum: int,
        maximum: int,
        now: datetime | None = None,
    ) -> RewardClaim:
        if reward_type not in {"daily", "work"}:
            raise ValueError('Types of non-supported grants')
        if minimum < 0 or maximum < minimum:
            raise ValueError('The scope of the awards is ineffective')

        claimed_at = (now or datetime.now(UTC)).astimezone(UTC)
        column = "last_daily" if reward_type == "daily" else "last_work"
        async with self._lock:
            connection = self._require_connection()
            connection.execute("BEGIN IMMEDIATE")
            try:
                row = connection.execute(
                    f"SELECT wallet, {column} FROM economy_accounts "
                    "WHERE guild_id = ? AND user_id = ?",
                    (guild_id, user_id),
                ).fetchone()
                if row is None:
                    raise ValueError('Not yet registered as an economic account')
                last_claim = datetime.fromisoformat(row[column]) if row[column] else None
                if last_claim is not None:
                    available_at = last_claim + cooldown
                    if claimed_at < available_at:
                        retry_after = max(1, int((available_at - claimed_at).total_seconds() + 0.999))
                        connection.commit()
                        return RewardClaim(False, 0, int(row["wallet"]), retry_after)

                amount = random.SystemRandom().randint(minimum, maximum)
                connection.execute(
                    f"UPDATE economy_accounts SET wallet = wallet + ?, {column} = ? "
                    "WHERE guild_id = ? AND user_id = ?",
                    (amount, claimed_at.isoformat(), guild_id, user_id),
                )
                balance = int(row["wallet"]) + amount
                connection.commit()
                return RewardClaim(True, amount, balance)
            except Exception:
                connection.rollback()
                raise

    async def transfer_coins(
        self, guild_id: int, sender_id: int, recipient_id: int, amount: int
    ) -> tuple[bool, int]:
        if amount <= 0:
            raise ValueError('The amount transferred must be greater than zero')
        if sender_id == recipient_id:
            raise ValueError("Can't get a bill to myself")

        async with self._lock:
            connection = self._require_connection()
            connection.execute("BEGIN IMMEDIATE")
            try:
                registered = connection.execute(
                    "SELECT COUNT(*) AS total FROM economy_accounts "
                    "WHERE guild_id = ? AND user_id IN (?, ?)",
                    (guild_id, sender_id, recipient_id),
                ).fetchone()
                if registered is None or int(registered["total"]) != 2:
                    raise ValueError('Both parties must first register an economic account')
                cursor = connection.execute(
                    "UPDATE economy_accounts SET wallet = wallet - ? "
                    "WHERE guild_id = ? AND user_id = ? AND wallet >= ?",
                    (amount, guild_id, sender_id, amount),
                )
                if cursor.rowcount == 0:
                    row = connection.execute(
                        "SELECT wallet FROM economy_accounts WHERE guild_id = ? AND user_id = ?",
                        (guild_id, sender_id),
                    ).fetchone()
                    connection.commit()
                    return False, int(row["wallet"]) if row is not None else 0
                connection.execute(
                    "UPDATE economy_accounts SET wallet = wallet + ? "
                    "WHERE guild_id = ? AND user_id = ?",
                    (amount, guild_id, recipient_id),
                )
                row = connection.execute(
                    "SELECT wallet FROM economy_accounts WHERE guild_id = ? AND user_id = ?",
                    (guild_id, sender_id),
                ).fetchone()
                connection.commit()
                return True, int(row["wallet"])
            except Exception:
                connection.rollback()
                raise

    async def economy_leaderboard(self, guild_id: int, limit: int = 10) -> list[tuple[int, int]]:
        rows = await self._fetchall(
            "SELECT user_id, wallet FROM economy_accounts WHERE guild_id = ? AND wallet > 0 "
            "ORDER BY wallet DESC, user_id ASC LIMIT ?",
            (guild_id, limit),
        )
        return [(int(row["user_id"]), int(row["wallet"])) for row in rows]

    async def seed_shop_items(
        self, guild_id: int, items: list[tuple[str, str, str, int, str, str]]
    ) -> None:
        async with self._lock:
            connection = self._require_connection()
            connection.executemany(
                "INSERT OR IGNORE INTO economy_shop_items"
                "(guild_id, item_id, name, emoji, price, description, use_message) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(guild_id, *item) for item in items],
            )
            connection.commit()

    async def list_shop_items(self, guild_id: int, *, active_only: bool = True) -> list[ShopItem]:
        sql = (
            "SELECT item_id, name, emoji, price, description, use_message, active "
            "FROM economy_shop_items WHERE guild_id = ?"
        )
        if active_only:
            sql += " AND active = 1"
        sql += " ORDER BY price, item_id"
        rows = await self._fetchall(sql, (guild_id,))
        return [self._shop_item_from_row(row) for row in rows]

    async def get_shop_item(
        self, guild_id: int, item_id: str, *, include_inactive: bool = False
    ) -> ShopItem | None:
        sql = (
            "SELECT item_id, name, emoji, price, description, use_message, active "
            "FROM economy_shop_items WHERE guild_id = ? AND item_id = ?"
        )
        if not include_inactive:
            sql += " AND active = 1"
        row = await self._fetchone(sql, (guild_id, item_id))
        return self._shop_item_from_row(row) if row is not None else None

    async def add_shop_item(
        self,
        *,
        guild_id: int,
        item_id: str,
        name: str,
        emoji: str,
        price: int,
        description: str,
        use_message: str,
    ) -> bool:
        if price <= 0:
            raise ValueError('The price of goods must be greater than zero')
        async with self._lock:
            connection = self._require_connection()
            existing = connection.execute(
                "SELECT active FROM economy_shop_items WHERE guild_id = ? AND item_id = ?",
                (guild_id, item_id),
            ).fetchone()
            if existing is not None and bool(existing["active"]):
                return False
            connection.execute(
                "INSERT INTO economy_shop_items"
                "(guild_id, item_id, name, emoji, price, description, use_message, active) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 1) "
                "ON CONFLICT(guild_id, item_id) DO UPDATE SET "
                "name = excluded.name, emoji = excluded.emoji, price = excluded.price, "
                "description = excluded.description, use_message = excluded.use_message, active = 1",
                (guild_id, item_id, name, emoji, price, description, use_message),
            )
            connection.commit()
            return True

    async def remove_shop_item(self, guild_id: int, item_id: str) -> bool:
        cursor = await self._execute(
            "UPDATE economy_shop_items SET active = 0 "
            "WHERE guild_id = ? AND item_id = ? AND active = 1",
            (guild_id, item_id),
        )
        return cursor.rowcount > 0

    async def set_item_action(
        self,
        *,
        guild_id: int,
        item_id: str,
        action_type: str,
        minimum: int = 0,
        maximum: int = 0,
        role_id: int | None = None,
        only_if_missing: bool = False,
    ) -> None:
        if action_type not in {"message", "coins", "give_role", "remove_role"}:
            raise ValueError('Unsupported tool functions')
        if action_type == "coins" and (minimum < 0 or maximum < minimum):
            raise ValueError('The gold coin is not valid')
        if action_type in {"give_role", "remove_role"} and role_id is None:
            raise ValueError('The function of identity must specify the identity')
        conflict = "DO NOTHING" if only_if_missing else (
            "DO UPDATE SET action_type = excluded.action_type, minimum = excluded.minimum, "
            "maximum = excluded.maximum, role_id = excluded.role_id"
        )
        await self._execute(
            "INSERT INTO economy_item_actions"
            "(guild_id, item_id, action_type, minimum, maximum, role_id) VALUES (?, ?, ?, ?, ?, ?) "
            f"ON CONFLICT(guild_id, item_id) {conflict}",
            (guild_id, item_id, action_type, minimum, maximum, role_id),
        )

    async def get_item_action(self, guild_id: int, item_id: str) -> ItemAction:
        row = await self._fetchone(
            "SELECT action_type, minimum, maximum, role_id FROM economy_item_actions "
            "WHERE guild_id = ? AND item_id = ?",
            (guild_id, item_id),
        )
        if row is None:
            return ItemAction("message", 0, 0, None)
        return ItemAction(
            action_type=str(row["action_type"]),
            minimum=int(row["minimum"]),
            maximum=int(row["maximum"]),
            role_id=int(row["role_id"]) if row["role_id"] is not None else None,
        )

    async def purchase_item(
        self, guild_id: int, user_id: int, item_id: str
    ) -> tuple[bool, int, int]:
        async with self._lock:
            connection = self._require_connection()
            connection.execute("BEGIN IMMEDIATE")
            try:
                account = connection.execute(
                    "SELECT 1 FROM economy_accounts WHERE guild_id = ? AND user_id = ?",
                    (guild_id, user_id),
                ).fetchone()
                if account is None:
                    raise ValueError('Not yet registered as an economic account')
                product = connection.execute(
                    "SELECT price FROM economy_shop_items "
                    "WHERE guild_id = ? AND item_id = ? AND active = 1",
                    (guild_id, item_id),
                ).fetchone()
                if product is None:
                    raise ValueError('Commodities are missing or dropped off')
                price = int(product["price"])
                cursor = connection.execute(
                    "UPDATE economy_accounts SET wallet = wallet - ? "
                    "WHERE guild_id = ? AND user_id = ? AND wallet >= ?",
                    (price, guild_id, user_id, price),
                )
                if cursor.rowcount:
                    connection.execute(
                        "INSERT INTO economy_inventory(guild_id, user_id, item_id, quantity) "
                        "VALUES (?, ?, ?, 1) ON CONFLICT(guild_id, user_id, item_id) "
                        "DO UPDATE SET quantity = quantity + 1",
                        (guild_id, user_id, item_id),
                    )
                balance_row = connection.execute(
                    "SELECT wallet FROM economy_accounts WHERE guild_id = ? AND user_id = ?",
                    (guild_id, user_id),
                ).fetchone()
                quantity_row = connection.execute(
                    "SELECT quantity FROM economy_inventory "
                    "WHERE guild_id = ? AND user_id = ? AND item_id = ?",
                    (guild_id, user_id, item_id),
                ).fetchone()
                connection.commit()
                return (
                    cursor.rowcount > 0,
                    int(balance_row["wallet"]),
                    int(quantity_row["quantity"]) if quantity_row else 0,
                )
            except Exception:
                connection.rollback()
                raise

    async def use_inventory_item(self, guild_id: int, user_id: int, item_id: str) -> tuple[bool, int]:
        async with self._lock:
            connection = self._require_connection()
            cursor = connection.execute(
                "UPDATE economy_inventory SET quantity = quantity - 1 "
                "WHERE guild_id = ? AND user_id = ? AND item_id = ? AND quantity > 0",
                (guild_id, user_id, item_id),
            )
            row = connection.execute(
                "SELECT quantity FROM economy_inventory "
                "WHERE guild_id = ? AND user_id = ? AND item_id = ?",
                (guild_id, user_id, item_id),
            ).fetchone()
            connection.commit()
            return cursor.rowcount > 0, int(row["quantity"]) if row is not None else 0

    async def adjust_inventory_quantity(
        self, guild_id: int, user_id: int, item_id: str, delta: int
    ) -> int:
        async with self._lock:
            connection = self._require_connection()
            connection.execute(
                "INSERT INTO economy_inventory(guild_id, user_id, item_id, quantity) "
                "VALUES (?, ?, ?, MAX(0, ?)) ON CONFLICT(guild_id, user_id, item_id) "
                "DO UPDATE SET quantity = MAX(0, quantity + excluded.quantity)",
                (guild_id, user_id, item_id, delta),
            )
            row = connection.execute(
                "SELECT quantity FROM economy_inventory "
                "WHERE guild_id = ? AND user_id = ? AND item_id = ?",
                (guild_id, user_id, item_id),
            ).fetchone()
            connection.commit()
            return int(row["quantity"])

    async def get_inventory(self, guild_id: int, user_id: int) -> list[tuple[str, int]]:
        rows = await self._fetchall(
            "SELECT item_id, quantity FROM economy_inventory "
            "WHERE guild_id = ? AND user_id = ? AND quantity > 0 ORDER BY item_id",
            (guild_id, user_id),
        )
        return [(str(row["item_id"]), int(row["quantity"])) for row in rows]

    async def adjust_economy_balance(self, guild_id: int, user_id: int, delta: int) -> int:
        async with self._lock:
            connection = self._require_connection()
            connection.execute(
                "UPDATE economy_accounts SET wallet = MAX(0, wallet + ?) "
                "WHERE guild_id = ? AND user_id = ?",
                (delta, guild_id, user_id),
            )
            row = connection.execute(
                "SELECT wallet FROM economy_accounts WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            ).fetchone()
            if row is None:
                raise ValueError('Not yet registered as an economic account')
            connection.commit()
            return int(row["wallet"])

    @staticmethod
    def _notification_from_row(row: sqlite3.Row) -> Notification:
        return Notification(
            id=row["id"],
            guild_id=row["guild_id"],
            channel_id=row["channel_id"],
            creator_id=row["creator_id"],
            message=row["message"],
            due_at=datetime.fromisoformat(row["due_at"]),
            kind=row["kind"],
        )

    @staticmethod
    def _auto_ban_from_row(row: sqlite3.Row) -> AutoBanConfig:
        return AutoBanConfig(
            guild_id=row["guild_id"],
            trap_channel_id=row["trap_channel_id"],
            log_channel_id=row["log_channel_id"],
            enabled=bool(row["enabled"]),
        )

    @staticmethod
    def _global_protection_from_row(row: sqlite3.Row) -> GlobalProtectionConfig:
        return GlobalProtectionConfig(
            guild_id=row["guild_id"],
            log_channel_id=row["log_channel_id"],
            enabled=bool(row["enabled"]),
        )

    @staticmethod
    def _global_blacklist_from_row(row: sqlite3.Row) -> GlobalBlacklistEntry:
        return GlobalBlacklistEntry(
            user_id=int(row["user_id"]),
            reason=str(row["reason"]),
            added_by=int(row["added_by"]),
            created_at=datetime.fromisoformat(str(row["created_at"])),
        )

    @staticmethod
    def _shop_item_from_row(row: sqlite3.Row) -> ShopItem:
        return ShopItem(
            item_id=str(row["item_id"]),
            name=str(row["name"]),
            emoji=str(row["emoji"]),
            price=int(row["price"]),
            description=str(row["description"]),
            use_message=str(row["use_message"]),
            active=bool(row["active"]),
        )

    @staticmethod
    def _persona_webhook_from_row(row: sqlite3.Row) -> PersonaWebhookConfig:
        return PersonaWebhookConfig(
            guild_id=int(row["guild_id"]),
            channel_id=int(row["channel_id"]),
            persona=str(row["persona"]),
            webhook_id=int(row["webhook_id"]),
        )

    @staticmethod
    def _moderation_warning_from_row(row: sqlite3.Row) -> ModerationWarning:
        return ModerationWarning(
            id=int(row["id"]),
            guild_id=int(row["guild_id"]),
            user_id=int(row["user_id"]),
            moderator_id=int(row["moderator_id"]),
            reason=str(row["reason"]),
            created_at=datetime.fromisoformat(str(row["created_at"])),
        )

    @staticmethod
    def _welcome_config_from_row(row: sqlite3.Row) -> WelcomeConfig:
        return WelcomeConfig(
            guild_id=int(row["guild_id"]),
            welcome_channel_id=int(row["welcome_channel_id"]),
            leave_channel_id=(
                int(row["leave_channel_id"]) if row["leave_channel_id"] is not None else None
            ),
            role_id=int(row["role_id"]) if row["role_id"] is not None else None,
            welcome_message=str(row["welcome_message"]),
            leave_message=str(row["leave_message"]),
            enabled=bool(row["enabled"]),
        )

    @staticmethod
    def _suggestion_config_from_row(row: sqlite3.Row) -> SuggestionConfig:
        return SuggestionConfig(
            guild_id=int(row["guild_id"]),
            channel_id=int(row["channel_id"]),
            enabled=bool(row["enabled"]),
        )

    @staticmethod
    def _suggestion_from_row(row: sqlite3.Row) -> Suggestion:
        return Suggestion(
            id=int(row["id"]),
            guild_id=int(row["guild_id"]),
            channel_id=int(row["channel_id"]),
            message_id=int(row["message_id"]),
            creator_id=int(row["creator_id"]),
            title=str(row["title"]),
            content=str(row["content"]),
            anonymous=bool(row["anonymous"]),
            closed=bool(row["closed"]),
            created_at=datetime.fromisoformat(str(row["created_at"])),
        )

    @staticmethod
    def _role_panel_from_row(row: sqlite3.Row) -> RolePanel:
        return RolePanel(
            id=int(row["id"]),
            guild_id=int(row["guild_id"]),
            channel_id=int(row["channel_id"]),
            message_id=int(row["message_id"]),
            title=str(row["title"]),
            description=str(row["description"]),
        )

    @staticmethod
    def _role_panel_option_from_row(row: sqlite3.Row) -> RolePanelOption:
        return RolePanelOption(
            panel_id=int(row["panel_id"]),
            emoji=str(row["emoji"]),
            role_id=int(row["role_id"]),
        )

    @staticmethod
    def _yahoo_news_config_from_row(row: sqlite3.Row) -> YahooNewsConfig:
        return YahooNewsConfig(
            guild_id=int(row["guild_id"]),
            channel_id=int(row["channel_id"]),
            last_link=str(row["last_link"]),
            enabled=bool(row["enabled"]),
        )

    @staticmethod
    def _proxy_message_record_from_row(row: sqlite3.Row) -> ProxyMessageRecord:
        return ProxyMessageRecord(
            lookup_key=str(row["lookup_key"]),
            guild_id=int(row["guild_id"]),
            channel_id=int(row["channel_id"]),
            message_id=int(row["message_id"]),
            requester_id=int(row["requester_id"]),
            represented_user_id=int(row["represented_user_id"]),
            content_hash=str(row["content_hash"]),
            created_at=datetime.fromisoformat(str(row["created_at"])),
        )

    def _require_connection(self) -> sqlite3.Connection:
        if self._connection is None:
            raise RuntimeError('The database has not yet been connected')
        return self._connection

    async def _execute(self, sql: str, parameters: tuple[object, ...] = ()) -> sqlite3.Cursor:
        async with self._lock:
            connection = self._require_connection()
            cursor = connection.execute(sql, parameters)
            connection.commit()
            return cursor

    async def _fetchall(self, sql: str, parameters: tuple[object, ...] = ()) -> list[sqlite3.Row]:
        async with self._lock:
            return list(self._require_connection().execute(sql, parameters).fetchall())

    async def _fetchone(self, sql: str, parameters: tuple[object, ...] = ()) -> sqlite3.Row | None:
        async with self._lock:
            return self._require_connection().execute(sql, parameters).fetchone()

    async def _execute_script(self, sql: str) -> None:
        async with self._lock:
            connection = self._require_connection()
            connection.executescript(sql)
            connection.commit()
