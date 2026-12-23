"""Асинхронный клиент API KumaFlow Brain 0.5.10.

Эндпоинты сверены с kumaflow-brain 0.5.10:
  GET  /api/health                     проверка связи (только {"status": "ok"})
  GET  /api/version                    версия мозга
  GET  /api/library/overview           счётчики библиотеки
  GET  /api/scan/runs                  прогресс и статусы фоновых задач
  GET  /api/now-playing                «сейчас играет» + next-N
  GET  /api/rec-metrics                метрики рекомендаций (admin)
  GET  /api/settings/heavy             статус recall/ranker/warm (admin)
  GET  /api/audiobooks/health          статус Audiobookshelf
  POST /api/scan/* /api/sonar/enroll   запуск задач (admin)
  POST /api/playlists/generate-daily   дневной плейлист
  POST /api/wave/continue /preset      волна и пилюли
  POST /api/analysis/search-by-text    CLAP/keyword-поиск

Авторизация: Bearer-токен. В мозге это либо BRAIN_API_TOKEN из окружения
(legacy env, admin), либо токен из таблицы api_tokens со скоупами
(включая admin-скоуп, созданный в Настройки → API-токены).
"""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from .const import API_TIMEOUT, LONG_TIMEOUT

_LOG = logging.getLogger(__name__)


class BrainError(Exception):
    """Ошибка обращения к мозгу."""


class BrainClient:
    """Тонкая обёртка над aiohttp без привязки к HA."""

    def __init__(self, url: str, token: str, session: aiohttp.ClientSession) -> None:
        self._base = url.rstrip("/")
        self._token = token
        self._session = session

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
        }

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        timeout: int = API_TIMEOUT,
    ) -> Any:
        url = f"{self._base}{path}"
        try:
            async with self._session.request(
                method,
                url,
                headers=self._headers(),
                json=json,
                params=params,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                body = await resp.text()
                if resp.status >= 400:
                    raise BrainError(f"{method} {path} -> HTTP {resp.status}: {body[:300]}")
                if not body:
                    return None
                try:
                    return await resp.json(content_type=None)
                except Exception:  # noqa: BLE001 — ответ может быть не JSON
                    return {"_raw": body}
        except aiohttp.ClientError as exc:
            raise BrainError(f"{method} {path} -> {exc}") from exc

    # --- служебное -------------------------------------------------------

    async def health(self) -> dict[str, Any]:
        return await self.request("GET", "/api/health")

    async def version(self) -> dict[str, Any]:
        """Версия мозга: GET /api/health больше её не отдаёт."""
        return await self.request("GET", "/api/version")

    async def overview(self) -> dict[str, Any]:
        """Счётчики библиотеки: tracks/albums/artists/analyzed_tracks."""
        return await self.request("GET", "/api/library/overview")

    async def probe_admin(self) -> bool:
        """Есть ли у токена права админа. Без побочных эффектов.

        В 0.5.10 require_admin пропускает:
          * legacy BRAIN_API_TOKEN из env;
          * DB-токен со скоупом "admin" (Настройки → API-токены).
        Проверка идёт на GET /api/settings/ — роутер settings целиком под
        require_admin и НЕ входит в OPEN_PATHS / bootstrap-пути (в отличие
        от /api/settings/tokens, который в 0.5.10 открыт для первого входа).
        """
        try:
            await self.request("GET", "/api/settings/")
        except BrainError as err:
            text = str(err)
            if "401" in text or "403" in text:
                return False
            # Другая ошибка — это не про права, а про связь
            raise
        return True

    async def scan_runs(self) -> list[dict[str, Any]]:
        """Последние запуски (мозг сам сворачивает цепочки пачек).

        Формат ответа — {runs: [...]}; параметр limit в 0.5.10 игнорируется.
        """
        data = await self.request("GET", "/api/scan/runs")
        if isinstance(data, dict):
            return data.get("runs") or []
        return data or []

    async def start_scan(self, endpoint: str) -> Any:
        return await self.request("POST", endpoint, timeout=LONG_TIMEOUT)

    async def start_library_scan(self) -> Any:
        return await self.start_scan("/api/scan/library")

    async def start_analysis(self) -> Any:
        return await self.start_scan("/api/scan/analysis")

    async def start_clap_audio(self) -> Any:
        return await self.start_scan("/api/scan/clap-audio")

    async def start_sonar(self, limit: int = 0) -> Any:
        return await self.request(
            "POST", "/api/sonar/enroll", params={"limit": limit}, timeout=LONG_TIMEOUT
        )

    async def resume_run(self) -> Any:
        return await self.start_scan("/api/scan/resume")

    async def generate_daily(self, n: int = 30) -> Any:
        """Синхронный вариант, в отличие от POST /api/cron/{id}/run.

        Cron-вариант отвечает {"queued": true} и результата не возвращает,
        а generate-daily выполняет работу в текущем запросе. Для кнопки
        в HA нужен именно он — иначе нажатие ничего не сообщит.
        """
        return await self.request(
            "POST", "/api/playlists/generate-daily", json={"n": n}, timeout=LONG_TIMEOUT
        )

    async def wave_preset(self, user_id: str, preset: str) -> Any:
        return await self.request(
            "POST", "/api/wave/preset", json={"user_id": user_id, "preset": preset}
        )

    async def wave_continue(
        self,
        user_id: str,
        *,
        count: int = 20,
        settings: dict[str, Any] | None = None,
    ) -> Any:
        return await self.request(
            "POST",
            "/api/wave/continue",
            json={
                "user_id": user_id,
                "queue": [],
                "count": count,
                "settings": settings or {},
            },
            timeout=LONG_TIMEOUT,
        )

    async def search_by_text(self, q: str, top_k: int = 20) -> Any:
        """CLAP-поиск по смыслу с fallback на keyword."""
        return await self.request(
            "POST", "/api/analysis/search-by-text", json={"q": q, "top_k": top_k}
        )

    async def now_playing(self, user_id: str | None = None) -> Any:
        params: dict[str, Any] = {}
        if user_id:
            params["user_id"] = user_id
        return await self.request("GET", "/api/now-playing/", params=params)

    async def rec_metrics(self, days: int = 30, user_id: str | None = None) -> Any:
        params: dict[str, Any] = {"days": days}
        if user_id:
            params["user_id"] = user_id
        return await self.request("GET", "/api/rec-metrics", params=params)

    async def heavy_status(self) -> Any:
        return await self.request("GET", "/api/settings/heavy")

    async def audiobooks_health(self) -> Any:
        return await self.request("GET", "/api/audiobooks/health")

    async def user_ids(self) -> list[dict[str, Any]]:
        data = await self.request("GET", "/api/users/")
        if isinstance(data, dict):
            return data.get("users") or []
        return data or []
