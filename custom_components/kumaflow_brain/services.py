"""Сервисы KumaFlow Brain для автоматизаций и голосовых ассистентов.

Регистрируются один раз на интеграцию (не на ConfigEntry), поэтому
описания из services.yaml реально вызываемы — в 1.0.4 они были только
объявлены, но не зарегистрированы.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError

from .api import BrainError
from .const import DOMAIN, SCAN_KIND_ENDPOINTS

_LOG = logging.getLogger(__name__)

_SERVICES: tuple[str, ...] = (
    "generate_daily",
    "my_wave",
    "start_scan",
    "wave",
    "preset",
    "clap_search",
)


def _entries(hass: HomeAssistant, *, admin_only: bool = False) -> list[dict[str, Any]]:
    items = list((hass.data.get(DOMAIN) or {}).values())
    if admin_only:
        items = [x for x in items if x.get("is_admin")]
        if not items:
            raise HomeAssistantError(
                "KumaFlow Brain: нужен админ-токен (BRAIN_API_TOKEN или токен со скоупом admin)"
            )
    if not items:
        raise HomeAssistantError("KumaFlow Brain: нет настроенных подключений")
    return items


async def _call(method: Any, **kwargs: Any) -> dict[str, Any]:
    try:
        result = await method(**kwargs)
    except BrainError as err:
        raise HomeAssistantError(f"Мозг ответил ошибкой: {err}") from err
    return result if isinstance(result, dict) else {"result": result}


async def _generate_daily(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    n = int(call.data.get("n", 30))
    out = await _call(_entries(hass)[0]["client"].generate_daily, n=n)
    _LOG.info("KumaFlow generate_daily n=%s -> %s", n, list(out)[:8])
    return out


async def _my_wave(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    entry = _entries(hass)[0]
    user_id = entry.get("user_id")
    if not user_id:
        raise HomeAssistantError("KumaFlow Brain: не задан ID пользователя в настройках интеграции")
    settings = {}
    if call.data.get("mood"):
        settings["mood"] = call.data["mood"]
    if call.data.get("activity"):
        settings["activity"] = call.data["activity"]
    out = await _call(
        entry["client"].wave_continue,
        user_id=user_id,
        count=int(call.data.get("count", 20)),
        settings=settings,
    )
    _LOG.info("KumaFlow my_wave -> треков: %s", len(out.get("tracks") or out.get("queue") or []))
    return out


async def _start_scan(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    kind = str(call.data.get("kind", "library"))
    endpoint = SCAN_KIND_ENDPOINTS.get(kind)
    if endpoint is None:
        raise HomeAssistantError(f"KumaFlow Brain: неизвестный kind '{kind}'")
    entry = _entries(hass, admin_only=True)[0]
    out = await _call(entry["client"].start_scan, endpoint=endpoint)
    _LOG.info("KumaFlow start_scan %s -> %s", kind, out)
    return out


async def _wave(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    entry = _entries(hass)[0]
    user_id = entry.get("user_id")
    if not user_id:
        raise HomeAssistantError("KumaFlow Brain: не задан ID пользователя в настройках интеграции")
    preset = call.data.get("preset")
    if preset:
        await _call(entry["client"].wave_preset, user_id=user_id, preset=str(preset))
    settings = {}
    if call.data.get("mood"):
        settings["mood"] = call.data["mood"]
    if call.data.get("activity"):
        settings["activity"] = call.data["activity"]
    out = await _call(
        entry["client"].wave_continue,
        user_id=user_id,
        count=int(call.data.get("count", 20)),
        settings=settings,
    )
    _LOG.info("KumaFlow wave preset=%s mood=%s activity=%s", preset, settings.get("mood"), settings.get("activity"))
    return out


async def _preset(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    entry = _entries(hass)[0]
    user_id = entry.get("user_id")
    if not user_id:
        raise HomeAssistantError("KumaFlow Brain: не задан ID пользователя в настройках интеграции")
    out = await _call(entry["client"].wave_preset, user_id=user_id, preset=str(call.data["preset"]))
    _LOG.info("KumaFlow preset -> %s", out)
    return out


async def _clap_search(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    out = await _call(
        _entries(hass)[0]["client"].search_by_text,
        q=str(call.data["q"]),
        top_k=int(call.data.get("top_k", 20)),
    )
    _LOG.info("KumaFlow clap_search -> режим: %s", out.get("mode"))
    return out


HANDLERS = {
    "generate_daily": _generate_daily,
    "my_wave": _my_wave,
    "start_scan": _start_scan,
    "wave": _wave,
    "preset": _preset,
    "clap_search": _clap_search,
}


def async_register_services(hass: HomeAssistant) -> None:
    """Зарегистрировать сервисы один раз (идемпотентно)."""
    for name, handler in HANDLERS.items():
        if hass.services.has_service(DOMAIN, name):
            continue
        hass.services.async_register(
            DOMAIN,
            name,
            handler,
            supports_response=SupportsResponse.OPTIONAL,
        )


def async_unregister_services(hass: HomeAssistant) -> None:
    if not hass.data.get(DOMAIN):
        for name in _SERVICES:
            if hass.services.has_service(DOMAIN, name):
                hass.services.async_remove(DOMAIN, name)
