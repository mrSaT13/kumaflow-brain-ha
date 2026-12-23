"""Интеграция KumaFlow Brain для Home Assistant (0.5.10+).

Что даёт:
  * сенсоры прогресса всех фаз сканирования (включая CLAP-аудио, Сонар и сверку)
  * «сейчас играет», метрики рекомендаций, статус тяжёлых функций и Audiobookshelf
  * кнопки ручного запуска дневного плейлиста, волны, задач и пилюль
  * сервисы для автоматизаций YAML и голосовых ассистентов

Структура координатора сделана подклассом, а не через update_method:
  * update_method вызывается как await self.update_method(), БЕЗ
    аргументов — функция с параметром hass роняет настройку с
    "missing 1 required positional argument";
  * подкласс держит клиента у себя, поэтому первый опрос не зависит
    от порядка записи в hass.data.

Клиент лежит на координаторе, а не в hass.data[DOMAIN][entry_id] ещё и
потому, что при нескольких записях (несколько адресов мозга) каждый
координатор работает со своим адресом, а не с первым попавшимся.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import services as brain_services
from .api import BrainClient, BrainError
from .const import CONF_TOKEN, CONF_TOKEN_IS_ADMIN, CONF_URL, CONF_USER_ID, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOG = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BUTTON]


class BrainCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Опрашивает мозг и раздаёт результат платформам."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: BrainClient,
        entry: ConfigEntry,
        *,
        user_id: str | None = None,
        is_admin: bool = False,
    ) -> None:
        super().__init__(
            hass,
            _LOG,
            name=f"{DOMAIN} {entry.entry_id[:8]}",
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self._client = client
        self._entry = entry
        self._user_id = user_id
        self._is_admin = is_admin
        # /api/scan/runs в Brain 0.5.10 отдаёт только последние 1000 сырых
        # строк до свёртки цепочек — длинные пачки CLAP/Сонара могут
        # вытеснить из ответа последние запуски других фаз. Держим last-known
        # терминальный результат по каждой фазе, чтобы сенсоры не сбрасывались
        # в «Неизвестно». Активные (running/queued) запуски не кэшируем:
        # они всегда приходят только из свежего ответа.
        self._last_runs: dict[str, dict[str, Any]] = {}

    async def _optional(self, name: str, coro: Any, fallback: Any) -> Any:
        """Необязательный эндпоинт: сбой не должен ронять весь опрос."""
        try:
            return await coro
        except BrainError as err:
            _LOG.debug("Необязательный %s недоступен: %s", name, err)
            return fallback

    async def _async_update_data(self) -> dict[str, Any]:
        """Один опрос: доступность, версия, счётчики, задачи и Step 3.

        HA сам вызывает этот метод, аргументов не передаёт. Критические
        вызовы (health + runs) превращаем в UpdateFailed, остальные —
        best-effort, чтобы один отключённый блок (например, ABS) не гасил
        сенсоры прогресса.
        """
        tasks: dict[str, Any] = {
            "health": self._client.health(),
            "runs": self._client.scan_runs(),
            "version": self._client.version(),
            "overview": self._client.overview(),
        }
        if self._user_id:
            tasks["now_playing"] = self._client.now_playing(self._user_id)
        if self._is_admin:
            tasks["rec_metrics"] = self._client.rec_metrics()
            tasks["heavy"] = self._client.heavy_status()
            tasks["audiobooks"] = self._client.audiobooks_health()

        keys = list(tasks)
        try:
            results = await asyncio.gather(*tasks.values(), return_exceptions=True)
        except Exception as err:  # noqa: BLE001
            raise UpdateFailed(f"Ошибка связи с KumaFlow Brain: {err}") from err

        data: dict[str, Any] = {}
        for key, value in zip(keys, results):
            if isinstance(value, (BrainError, Exception)):
                if key in ("health", "runs"):
                    raise UpdateFailed(f"Ошибка связи с KumaFlow Brain ({key}): {value}") from value
                _LOG.debug("Необязательный %s недоступен: %s", key, value)
                data[key] = {}
            else:
                data[key] = value if value is not None else ({} if key != "runs" else [])

        if not isinstance(data.get("runs"), list):
            data["runs"] = []

        fresh = data["runs"]
        for run in fresh:
            phase = run.get("phase") if isinstance(run, dict) else None
            status = str(run.get("status") or "")
            if phase and status not in ("queued", "running"):
                self._last_runs[str(phase)] = run
        # свежие запуски побеждают кэш; для фаз, выпавших из окна 1000 строк,
        # подставляем последний известный терминальный результат
        seen_phases = {r.get("phase") for r in fresh if isinstance(r, dict)}
        merged = list(fresh) + [
            run for phase, run in self._last_runs.items() if phase not in seen_phases
        ]
        data["runs"] = merged
        return data


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    session = async_create_clientsession(hass)
    client = BrainClient(entry.data[CONF_URL], entry.data[CONF_TOKEN], session)
    user_id: str | None = entry.data.get(CONF_USER_ID)
    is_admin: bool = bool(entry.data.get(CONF_TOKEN_IS_ADMIN))

    coordinator = BrainCoordinator(hass, client, entry, user_id=user_id, is_admin=is_admin)

    # Первый опрос делаем сразу: если мозг недоступен, запись встанет в
    # ожидание и HA покажет «Не удалось настроить. Повторная попытка»
    # вместо молчаливых пустых сенсоров
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "client": client,
        "coordinator": coordinator,
        "user_id": user_id,
        "is_admin": is_admin,
    }

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    brain_services.async_register_services(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        if not hass.data.get(DOMAIN):
            brain_services.async_unregister_services(hass)
    return unloaded


def active_run(runs: list[dict], phase: str) -> dict | None:
    """Наиболее свежий незавершённый запуск указанной фазы.

    scan_runs.status принимает queued/running/done/error
    (сервер/app/db/models.py, сверено с 0.5.10).
    """
    for run in runs:
        if run.get("phase") == phase and run.get("status") in ("queued", "running"):
            return run
    return None


def latest_run(runs: list[dict], phase: str) -> dict | None:
    """Наиболее свежий запуск фазы в любом статусе — для «последнего результата»."""
    for run in runs:
        if run.get("phase") == phase:
            return run
    return None


def progress_pct(run: dict) -> float | None:
    """Процент из processed_items / total_items.

    total_items = 0 у только что созданного прогона, делить нельзя —
    возвращаем None, чтобы UI показал «нет данных», а не 0 %.
    """
    try:
        total = int(run.get("total_items") or 0)
        done = int(run.get("processed_items") or 0)
    except (TypeError, ValueError):
        return None
    if total <= 0:
        return None
    return round(min(done, total) * 100.0 / total, 1)
