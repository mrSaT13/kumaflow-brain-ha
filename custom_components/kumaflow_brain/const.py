"""Константы интеграции KumaFlow Brain."""

from __future__ import annotations

DOMAIN = "kumaflow_brain"

# Атрибуты runtime-данных в hass.data[DOMAIN][entry_id]
CONF_URL = "url"
CONF_TOKEN = "token"
CONF_USER_ID = "user_id"
# Результат проверки прав при настройке. Кнопки запуска задач без
# админского токена отдают 403, поэтому их проще не создавать, чем
# показывать пользователю ошибку при каждом нажатии.
CONF_TOKEN_IS_ADMIN = "token_is_admin"

# Как долго ждём между обновлениями координатора. Мозг — локальная сеть,
# поэтому 15 с достаточно: это тот же интервал, что уже использует сам
# веб-интерфейс мозга.
DEFAULT_SCAN_INTERVAL = 15

# Таймаут HTTP-запросов. Генерация дневного плейлиста занимает минуты,
# поэтому для кнопок отдельный, увеличенный.
API_TIMEOUT = 30
LONG_TIMEOUT = 600

# Фазы /api/scan/runs. Сверены с kumaflow-brain 0.5.10 (server/app/api/scan.py).
PHASE_LIBRARY = "library"
PHASE_ANALYSIS = "analysis"
PHASE_CLAP = "clap"
PHASE_CLAP_AUDIO = "clap_audio"
PHASE_SONAR = "sonar"
PHASE_LYRICS = "lyrics"
PHASE_CLUSTERS = "clusters"
PHASE_COLLAB = "collab"
PHASE_SMART = "smart"
PHASE_RECONCILE = "navidrome_reconcile"

# Соответствие ключа сервиса start_scan -> путь эндпоинта мозга.
SCAN_KIND_ENDPOINTS: dict[str, str] = {
    "library": "/api/scan/library",
    "analysis": "/api/scan/analysis",
    "lyrics": "/api/scan/lyrics",
    "clusters": "/api/scan/clusters",
    "collab": "/api/scan/collab",
    "smart": "/api/scan/smart",
    "clap": "/api/scan/clap",
    "clap_audio": "/api/scan/clap-audio",
    "sonar": "/api/sonar/enroll",
    "reconcile": "/api/scan/reconcile",
    "resume": "/api/scan/resume",
}

# Пилюли волны для кнопок быстрого запуска (сервис wave принимает произвольные).
WAVE_BUTTON_PRESETS: tuple[tuple[str, str, str, str], ...] = (
    ("wave_calm", "Моя волна: спокойная", "mdi:leaf", "calm"),
    ("wave_energetic", "Моя волна: энергичная", "mdi:lightning-bolt", "energetic"),
    ("wave_workout", "Моя волна: тренировка", "mdi:dumbbell", "workout"),
)
