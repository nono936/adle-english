import asyncio
import os
import sys

import discord


UPDATE_CHANNEL_NAME = 'adle-updates'
UPDATE_CHANNEL_TOPIC = '📢 ADLE Utility Bot | Release notes and announcements'


async def send_notices(mode: str, guild_ids: set[int]) -> int:
    reason = {"manual": 'a manual restart', "scheduled": 'its scheduled daily restart'}[mode]
    content = f"🔄 ADLE Utility Bot has completed {reason} and is back online."
    sent = skipped = failed = 0

    async with discord.Client(intents=discord.Intents.none()) as client:
        await client.login(os.environ["DISCORD_TOKEN"].strip())
        async for guild in client.fetch_guilds(limit=None, with_counts=False):
            if guild_ids and guild.id not in guild_ids:
                continue
            try:


                channels = await client.http.get_all_guild_channels(guild.id)
                channel = next(
                    (
                        channel for channel in channels
                        if channel["type"] in (discord.ChannelType.text.value, discord.ChannelType.news.value)
                        and (
                            channel.get("name") == UPDATE_CHANNEL_NAME
                            or channel.get("topic") == UPDATE_CHANNEL_TOPIC
                        )
                    ),
                    None,
                )
                if channel is None:
                    print(f"No existing update channel in guild {guild.id}", flush=True)
                    skipped += 1
                    continue
                destination = client.get_partial_messageable(int(channel["id"]), guild_id=guild.id)
                await destination.send(content, allowed_mentions=discord.AllowedMentions.none())
                sent += 1
            except discord.HTTPException as exc:
                print(f"Notice failed in guild {guild.id}: {type(exc).__name__}", flush=True)
                failed += 1

    print(f"Restart notice: sent={sent} skipped={skipped} failed={failed}", flush=True)
    return int(failed > 0 or sent == 0)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(send_notices(sys.argv[1], set(map(int, sys.argv[2:])))))
