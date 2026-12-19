from __future__ import annotations

import logging

import aiohttp


class GifClient:


    BASE_URL = "https://nekos.best/api/v2"

    def __init__(self, contact_url: str) -> None:
        self._contact_url = contact_url
        self._app_name = "ADLEUtilityBot"
        self._session: aiohttp.ClientSession | None = None

    def set_identity(self, app_name: str, contact_url: str) -> None:

        self._app_name = app_name
        self._contact_url = contact_url

    async def fetch(self, category: str) -> str | None:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=5),
                headers={"User-Agent": f"{self._app_name} ({self._contact_url})"},
            )
        try:
            async with self._session.get(f"{self.BASE_URL}/{category}") as response:
                response.raise_for_status()
                payload = await response.json()
                return str(payload["results"][0]["url"])
        except aiohttp.ClientResponseError as exc:
            logging.warning('GIF service returned HTTP %s (Category: %s), switched to emoji response', exc.status, category)
            return None
        except (aiohttp.ClientError, KeyError, IndexError, TypeError) as exc:
            logging.warning('Failed to get GIF (Category: %s, Reason: %s), switched to emoji reply.', category, type(exc).__name__)
            return None

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()
