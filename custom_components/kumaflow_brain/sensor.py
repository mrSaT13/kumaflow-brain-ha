"""Сенсоры KumaFlow Brain (0.5.10+).

Основное — прогресс сканирования библиотеки и sonic-анализа, как и было
в постановке задачи. Плюс дешёвые и полезные рядом: «сейчас играет»,
метрики рекомендаций, статус тяжёлых функций и Audiobookshelf.

Все фазы и статусы сверены с kumaflow-brain 0.5.10
(server/app/api/scan.py, server/app/db/models.py).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN, active_run, latest_run, progress_pct
from .const import (
    CONF_TOKEN_IS_ADMIN,
    CONF_USER_ID,
    PHASE_ANALYSIS,
    PHASE_CLAP,
    PHASE_CLAP_AUDIO,
    PHASE_CLUSTERS,
    PHASE_LIBRARY,
    PHASE_LYRICS,
    PHASE_RECONCILE,
    PHASE_SONAR,
)


def _attr_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _rate_pct(value: Any) -> float | None:
    """Доля 0..1 из /api/rec-metrics в проценты."""
    try:
        if value is None:
            return None
        return round(float(value) * 100.0, 1)
    except (TypeError, ValueError):
        return None


class BrainSensorBase(CoordinatorEntity):
    """Общая часть: доступ к данным координатора."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator,
        entry: ConfigEntry,
        key: str,
        name: str,
        label: str = "",
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_name = name
        # Короткий латинский id для YAML и автоматизаций: без него из-за
        # кириллических имён HA собрал бы entity_id вроде
        # sensor.skanirovanie_biblioteki_progress.
        self._attr_suggested_object_id = f"kf_{key}"

    @property
    def _runs(self) -> list[dict]:
        """Прогоны СВЕЖИЕ, а не снимок на момент создания."""
        data = getattr(self.coordinator, "data", None) or {}
        runs = data.get("runs")
        return runs if isinstance(runs, list) else []

    @property
    def _data(self) -> dict[str, Any]:
        return getattr(self.coordinator, "data", None) or {}

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self._entry.entry_id)},
            "name": f"KumaFlow Brain {self._entry.title}",
            "manufacturer": "KumaFlow",
            "model": "Brain",
            # В 0.5.10 /api/health отдаёт только {"status": "ok"};
            # версия берётся из /api/version.
            "sw_version": (self._data.get("version") or {}).get("version"),
        }

    @property
    def available(self) -> bool:
        return super().available


class BrainRunProgress(BrainSensorBase, SensorEntity):
    """Прогресс активного прогона: процент и «идёт / не идёт»."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:progress-upload"

    def __init__(self, coordinator, entry, key, name, phase) -> None:
        super().__init__(coordinator, entry, key, name)
        self._phase = phase

    @property
    def _run(self) -> dict | None:
        return active_run(self._runs, self._phase) or latest_run(self._runs, self._phase)

    @property
    def native_value(self) -> float | None:
        run = self._run
        return progress_pct(run) if run else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        run = self._run
        if not run:
            return {}
        return {
            "phase": run.get("phase"),
            "status": run.get("status"),
            "running": run.get("status") in ("queued", "running"),
            "processed_items": run.get("processed_items"),
            "total_items": run.get("total_items"),
            "started_at": run.get("started_at"),
            "finished_at": run.get("finished_at"),
            "error": run.get("error"),
            "chained_from": run.get("chained_from"),
        }


class BrainRunStatus(BrainSensorBase, SensorEntity):
    """Строковый статус последнего прогона фазы."""

    _attr_icon = "mdi:state-machine"

    def __init__(self, coordinator, entry, key, name, phase) -> None:
        super().__init__(coordinator, entry, key, name)
        self._phase = phase

    @property
    def _target(self) -> dict | None:
        return active_run(self._runs, self._phase) or latest_run(self._runs, self._phase)

    @property
    def native_value(self) -> str:
        # «Неизвестно» для фазы, которая ни разу не запускалась, неинформативно:
        # показываем честное idle, а при появлении запуска — реальный статус.
        run = self._target
        return str(run.get("status") or "idle") if run else "idle"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        run = self._target
        if not run:
            return {}
        return {
            "run_id": run.get("id"),
            "processed_items": run.get("processed_items"),
            "total_items": run.get("total_items"),
            "error": run.get("error"),
        }


class BrainRunFinished(BrainSensorBase, SensorEntity):
    """Время окончания последнего прогона фазы."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-check"

    def __init__(self, coordinator, entry, key, name, phase) -> None:
        super().__init__(coordinator, entry, key, name)
        self._phase = phase

    @property
    def native_value(self) -> datetime | None:
        run = latest_run(self._runs, self._phase)
        return _attr_ts(run.get("finished_at")) if run else None


class BrainLibraryCount(BrainSensorBase, SensorEntity):
    """Всего треков в библиотеке (из /api/library/overview)."""

    _attr_icon = "mdi:music-note-multiple"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        for src in (self._data.get("overview") or {}, self._data.get("health") or {}):
            for key in ("tracks", "total_tracks", "track_count"):
                if isinstance(src.get(key), int):
                    return src[key]
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ov = self._data.get("overview") or {}
        return {
            k: ov.get(k) for k in ("albums", "artists", "analyzed_tracks", "active_server")
            if k in ov
        }


class BrainHealthSensor(BrainSensorBase, SensorEntity):
    """Доступность мозга: 1 — отвечает, 0 — нет."""

    _attr_icon = "mdi:heart-pulse"

    @property
    def native_value(self) -> int:
        return 1 if (self._data and isinstance(self._data.get("health"), dict)) else 0


class BrainTokenAdminSensor(BrainSensorBase, SensorEntity):
    """Есть ли у токена права админа."""

    _attr_icon = "mdi:shield-key"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> str:
        return "admin" if self._entry.data.get(CONF_TOKEN_IS_ADMIN) else "limited"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        admin = bool(self._entry.data.get(CONF_TOKEN_IS_ADMIN))
        return {
            "can_start_jobs": admin,
            "can_generate_daily": True,
            "hint": (
                "BRAIN_API_TOKEN из окружения сервиса backend или admin-токен "
                "из Настройки → API-токены мозга"
                if admin
                else "Кнопки запуска задач недоступны: нужен токен со скоупом admin"
            ),
        }


class BrainNowPlaying(BrainSensorBase, SensorEntity):
    """Поле из ответа GET /api/now-playing/."""

    _attr_entity_category = None

    def __init__(self, coordinator, entry, key, name, icon: str, field: str) -> None:
        super().__init__(coordinator, entry, key, name)
        self._attr_icon = icon
        self._field = field

    @property
    def _playing(self) -> dict[str, Any]:
        np = self._data.get("now_playing") or {}
        playing = np.get("playing") if isinstance(np, dict) else None
        return playing if isinstance(playing, dict) else {}

    @property
    def native_value(self) -> str | None:
        np = self._data.get("now_playing") or {}
        if self._field == "source":
            val = np.get("source") if isinstance(np, dict) else None
        else:
            val = self._playing.get(self._field)
        return str(val) if val not in (None, "") else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        np = self._data.get("now_playing") or {}
        return {
            "source": np.get("source"),
            "track_id": self._playing.get("track_id"),
            "external_id": self._playing.get("external_id"),
            "album_name": self._playing.get("album_name"),
            "live_age_sec": self._playing.get("live_age_sec"),
            "minutes_ago": self._playing.get("minutes_ago"),
            "next_count": len(np.get("next") or []),
        }


class BrainRecMetric(BrainSensorBase, SensorEntity):
    """Метрика из GET /api/rec-metrics."""

    def __init__(
        self,
        coordinator,
        entry,
        key: str,
        name: str,
        icon: str,
        field: str,
        *,
        percentage: bool = False,
    ) -> None:
        super().__init__(coordinator, entry, key, name)
        self._attr_icon = icon
        self._field = field
        self._percentage = percentage
        if percentage:
            self._attr_native_unit_of_measurement = PERCENTAGE
            self._attr_state_class = SensorStateClass.MEASUREMENT
        else:
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def _metrics(self) -> dict[str, Any]:
        m = self._data.get("rec_metrics") or {}
        return m if isinstance(m, dict) else {}

    @property
    def native_value(self) -> float | int | None:
        value = self._metrics.get(self._field)
        if self._percentage:
            return _rate_pct(value)
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        m = self._metrics
        return {"days": m.get("days"), "since": m.get("since"), "events": m.get("events")}


class BrainHeavyFeature(BrainSensorBase, SensorEntity):
    """Статус recall / ranker / warm из /api/settings/heavy."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, entry, key: str, name: str, feature: str) -> None:
        super().__init__(coordinator, entry, key, name)
        self._attr_icon = "mdi:brain"
        self._feature = feature

    @property
    def _info(self) -> dict[str, Any]:
        heavy = self._data.get("heavy") or {}
        info = heavy.get(self._feature) if isinstance(heavy, dict) else None
        return info if isinstance(info, dict) else {}

    @property
    def native_value(self) -> str | None:
        info = self._info
        if not info:
            return None
        if not info.get("available"):
            return "unavailable"
        return "on" if info.get("enabled") else "off"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {k: v for k, v in self._info.items() if k != "flags"}


class BrainAudiobooks(BrainSensorBase, SensorEntity):
    """Статус подключения Audiobookshelf из /api/audiobooks/health."""

    _attr_icon = "mdi:book-play"

    @property
    def _info(self) -> dict[str, Any]:
        ab = self._data.get("audiobooks") or {}
        return ab if isinstance(ab, dict) else {}

    @property
    def native_value(self) -> str | None:
        info = self._info
        if not info:
            return None
        if not info.get("configured"):
            return "disabled"
        return "available" if info.get("available") else "error"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        info = self._info
        return {
            "configured": info.get("configured"),
            "enabled": info.get("enabled"),
            "url": info.get("url"),
            "has_token": info.get("has_token"),
            "libraries": info.get("libraries"),
            "error": info.get("error"),
        }


# Полные ключи объявлены строками, а не собираются из фазы. Иначе их
# невозможно сверить с icons/icon.json — а именно эту сверку делает
# check.py, раздел 5. Три ключа на фазу: прогресс, статус, завершён.
#
#   (ключ_прогресса, ключ_статуса, ключ_завершения, подпись, фаза)
RUN_SENSOR_SETS: tuple[tuple[str, str, str, str, str], ...] = (
    ("library_progress", "library_status", "library_finished", "Сканирование библиотеки", PHASE_LIBRARY),
    ("analysis_progress", "analysis_status", "analysis_finished", "Sonic-анализ", PHASE_ANALYSIS),
    ("clap_progress", "clap_status", "clap_finished", "CLAP-текст", PHASE_CLAP),
    ("clap_audio_progress", "clap_audio_status", "clap_audio_finished", "CLAP-аудио", PHASE_CLAP_AUDIO),
    ("sonar_progress", "sonar_status", "sonar_finished", "Сонар", PHASE_SONAR),
    ("lyrics_progress", "lyrics_status", "lyrics_finished", "Тексты треков", PHASE_LYRICS),
    ("clusters_progress", "clusters_status", "clusters_finished", "Кластеры", PHASE_CLUSTERS),
    ("reconcile_progress", "reconcile_status", "reconcile_finished", "Сверка Navidrome", PHASE_RECONCILE),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    user_id: str | None = data.get(CONF_USER_ID)
    is_admin: bool = bool(data.get("is_admin") or entry.data.get(CONF_TOKEN_IS_ADMIN))

    entities: list[SensorEntity] = [
        BrainHealthSensor(coordinator, entry, "health", "Доступность"),
        BrainTokenAdminSensor(coordinator, entry, "token_is_admin", "Права токена"),
        BrainLibraryCount(coordinator, entry, "tracks", "Треков в библиотеке"),
    ]

    for prog_key, stat_key, fin_key, label, phase in RUN_SENSOR_SETS:
        entities.append(BrainRunProgress(coordinator, entry, prog_key, f"{label}: прогресс", phase))
        entities.append(BrainRunStatus(coordinator, entry, stat_key, f"{label}: статус", phase))
        entities.append(BrainRunFinished(coordinator, entry, fin_key, f"{label}: завершён", phase))

    if user_id:
        entities.extend([
            BrainNowPlaying(coordinator, entry, "now_playing_title", "Сейчас играет: трек", "mdi:music-note", "title"),
            BrainNowPlaying(coordinator, entry, "now_playing_artist", "Сейчас играет: артист", "mdi:account-music", "artist_name"),
            BrainNowPlaying(coordinator, entry, "now_playing_player", "Сейчас играет: плеер", "mdi:speaker", "player"),
            BrainNowPlaying(coordinator, entry, "now_playing_source", "Источник «сейчас играет»", "mdi:source-branch", "source"),
        ])

    if is_admin:
        entities.extend([
            BrainRecMetric(coordinator, entry, "rec_early_skips", "Ранние скипы", "mdi:skip-previous", "early_skips"),
            BrainRecMetric(coordinator, entry, "rec_early_skip_rate", "Доля ранних скипов", "mdi:chart-line", "early_skip_rate", percentage=True),
            BrainRecMetric(coordinator, entry, "rec_completion_rate", "Дослушивания", "mdi:check-circle-outline", "completion_rate", percentage=True),
            BrainRecMetric(coordinator, entry, "rec_likes", "Лайки", "mdi:heart", "likes"),
            BrainHeavyFeature(coordinator, entry, "recall", "Recall", "recall"),
            BrainHeavyFeature(coordinator, entry, "ranker", "Ranker", "ranker"),
            BrainHeavyFeature(coordinator, entry, "warm", "Warm batches", "warm"),
            BrainAudiobooks(coordinator, entry, "audiobooks", "Audiobookshelf"),
        ])

    async_add_entities(entities)
