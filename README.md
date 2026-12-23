# KumaFlow Brain

[![hacs][hacs-badge]][hacs]
[![Home Assistant][ha-badge]][ha]
[![License][license-badge]](LICENSE)

Интеграция [KumaFlow Brain](https://github.com/mrSaT13/kumaflow-brain) для
Home Assistant: прогресс фоновых задач, «сейчас играет», метрики рекомендаций,
кнопки и сервисы для ручного и голосового управления.

[hacs]: https://github.com/mrSaT13/kumaflow-brain-ha
[hacs-badge]: https://img.shields.io/badge/HACS-Custom-41BDF5.svg
[ha]: https://www.home-assistant.io
[ha-badge]: https://img.shields.io/badge/Home%20Assistant-2024.8%2B-41BDF5.svg
[license-badge]: https://img.shields.io/badge/License-MIT-41BDF5.svg

[English](README.en.md) · Русский

---

Сверено с **KumaFlow Brain 0.5.10**. Работает поверх готового API мозга,
без изменений на стороне Brain. Внешних зависимостей нет (`aiohttp` из ядра HA).

## Возможности

### Сенсоры

Базовые:

| entity_id | Описание |
|---|---|
| `sensor.kf_health` | доступность мозга: `1` — отвечает, `0` — нет |
| `sensor.kf_version` (атрибут `sw_version` устройства) | версия мозга из `/api/version` |
| `sensor.kf_tracks` | треков в библиотеке (из `/api/library/overview`) |
| `sensor.kf_token_is_admin` | права токена: `admin` / `limited` |

Прогресс фоновых задач — по три сенсора на фазу (8 фаз):

| Фаза | progress / status / finished |
|---|---|
| Сканирование библиотеки | `sensor.kf_library_progress`, `..._status`, `..._finished` |
| Sonic-анализ | `sensor.kf_analysis_progress`, `..._status`, `..._finished` |
| CLAP-текст | `sensor.kf_clap_progress`, `..._status`, `..._finished` |
| CLAP-аудио | `sensor.kf_clap_audio_progress`, `..._status`, `..._finished` |
| Сонар | `sensor.kf_sonar_progress`, `..._status`, `..._finished` |
| Тексты треков | `sensor.kf_lyrics_progress`, `..._status`, `..._finished` |
| Кластеры | `sensor.kf_clusters_progress`, `..._status`, `..._finished` |
| Сверка Navidrome | `sensor.kf_reconcile_progress`, `..._status`, `..._finished` |

У прогресса есть атрибуты `phase`, `status`, `running`, `processed_items`,
`total_items`, `started_at`, `finished_at`, `error`, `chained_from` — из них
удобно строить дашборд. Мозг сам сворачивает цепочки пачек CLAP/Сонара
в одну строку, поэтому прогресс не «прыгает» между пачками.

«Сейчас играет» (появляются, если указан `ID пользователя`):

| entity_id | Описание |
|---|---|
| `sensor.kf_now_playing_title` | текущий трек |
| `sensor.kf_now_playing_artist` | артист |
| `sensor.kf_now_playing_player` | устройство/плеер из живого слота |
| `sensor.kf_now_playing_source` | `live` / `navidrome` / `idle` / `no-server` |

Метрики и статусы (появляются при админ-токене):

| entity_id | Описание |
|---|---|
| `sensor.kf_rec_early_skips` | ранние скипы (<30 с) за 30 дней |
| `sensor.kf_rec_early_skip_rate` | доля ранних скипов, % |
| `sensor.kf_rec_completion_rate` | дослушивания, % |
| `sensor.kf_rec_likes` | лайки за 30 дней |
| `sensor.kf_recall` / `sensor.kf_ranker` / `sensor.kf_warm` | статус тяжёлых функций: `on` / `off` / `unavailable` |
| `sensor.kf_audiobooks` | подключение Audiobookshelf: `available` / `disabled` / `error` |

Прогресс считается как `processed_items / total_items`. Пока задача только
создана и `total_items` ещё 0, значение — `None`, а не 0 %, чтобы в дашборде
не мигали нули. Статус фазы, которая ещё ни разу не запускалась, — `idle`;

интеграция кэширует последний завершённый запуск каждой фазы, потому что
`/api/scan/runs` в Brain 0.5.10 отдаёт только последние 1000 сырых строк
и длинные цепочки пачек могут вытеснить старые фазы из ответа.

### Кнопки

| entity_id | Действие | Условие |
|---|---|---|
| `button.kf_generate_daily` | сгенерировать дневной плейлист | всегда |
| `button.kf_my_wave` | «Моя волна» | `ID пользователя` |
| `button.kf_wave_calm` | волна: спокойная | `ID пользователя` |
| `button.kf_wave_energetic` | волна: энергичная | `ID пользователя` |
| `button.kf_wave_workout` | волна: тренировка | `ID пользователя` |
| `button.kf_scan_library` | сканировать библиотеку | админ-токен |
| `button.kf_run_analysis` | sonic-анализ | админ-токен |
| `button.kf_clap_audio` | CLAP-аудио | админ-токен |
| `button.kf_sonar` | снять отпечатки Сонара | админ-токен |
| `button.kf_resume` | продолжить прерванную задачу | админ-токен |

### Сервисы

Реально зарегистрированы (в 1.0.4 были только описаны в `services.yaml`):

| service | Действие |
|---|---|
| `kumaflow_brain.generate_daily` | дневной плейлист, `n` треков (по умолчанию 30) |
| `kumaflow_brain.my_wave` | волна, `count`, `mood`, `activity` |
| `kumaflow_brain.wave` | пресет `preset` + `mood`/`activity`/`count`, возвращает очередь |
| `kumaflow_brain.preset` | сохранить пилюлю `preset` на сервере |
| `kumaflow_brain.start_scan` | запуск задачи, `kind`: `library` / `analysis` / `lyrics` / `clusters` / `collab` / `smart` / `clap` / `clap_audio` / `sonar` / `reconcile` / `resume` |
| `kumaflow_brain.clap_search` | поиск по смыслу: `q`, `top_k` |

## Установка

### Через HACS

1. Открой **HACS → Интеграции → ⋮ → Добавить вручную**
2. Вставь адрес репозитория:
   `https://github.com/mrSaT13/kumaflow-brain-ha`
3. Открой **HACS → Интеграции**, найди **KumaFlow Brain**,
   нажми **Скачать**
4. **Перезагрузи Home Assistant**

Иконка берётся из `brand/` (та же, что у мозга: белый медведь в наушниках) —
в HACS и в Home Assistant 2026.3+ она отображается из локальных brand-ассетов.

### Вручную

Скопируй папку `custom_components/kumaflow_brain` в
`<config>/custom_components/` и перезагрузи Home Assistant:

```bash
cp -r custom_components/kumaflow_brain <config>/custom_components/
```

## Настройка

**Настройки → Устройства и службы → Добавить интеграцию → KumaFlow Brain**

| Поле | Значение | Обязательно |
|---|---|---|
| Адрес мозга | `http://<хост>:8000` | да |
| Токен | `BRAIN_API_TOKEN` или admin-токен из веб-UI | да |
| ID пользователя | ID юзера из профиля | нет |

> **Нужен токен со скоупом `admin`** для кнопок запуска задач, метрик и
> статусов тяжёлых функций. Проверка прав идёт по `GET /api/settings/`.
> При первом запуске 0.5.x без `BRAIN_API_TOKEN` первый админ-токен
> создаётся по одноразовому `BOOTSTRAP CODE` из лога
> `docker compose logs backend | grep BOOTSTRAP`.
> Мастер настройки сохранится и с обычным токеном, но кнопки и
> admin-сенсоры будут недоступны.

`ID пользователя` нужен для кнопок «Моя волна» и сенсоров «сейчас играет».
Возьми его из адреса страницы волны в веб-интерфейсе мозга или из
`GET /api/users/`.

## Использование

### Карточка

```yaml
type: vertical-stack
cards:
  - type: entities
    title: 🎵 Сейчас играет · KumaFlow
    entities:
      - entity: sensor.kf_now_playing_title
        name: Трек
      - entity: sensor.kf_now_playing_artist
        name: Исполнитель
      - entity: sensor.kf_now_playing_source
        name: Источник
      - entity: sensor.kf_rec_early_skips
        name: Ранние скипы (30д)

  - type: grid
    columns: 3
    cards:
      - type: button
        entity: button.kf_wave_calm
        name: calm
      - type: button
        entity: button.kf_wave_energetic
        name: драйв
      - type: button
        entity: button.kf_generate_daily
        name: Дневной

  - type: entities
    title: 🧠 Мозг
    entities:
      - entity: sensor.kf_clap_audio_progress
        name: CLAP-аудио
        type: gauge
        severity: green
        min: 0
        max: 100
      - entity: sensor.kf_sonar_progress
        name: Сонар
        type: gauge
        severity: green
        min: 0
        max: 100
      - entity: sensor.kf_recall
        name: Recall
      - entity: sensor.kf_audiobooks
        name: Audiobookshelf
```

### Автоматизация

```yaml
alias: KumaFlow — дневной плейлист
mode: single
triggers:
  - platform: time
    at: "07:30:00"
  - platform: state
    entity_id: sensor.kf_health
    to: "1"
conditions:
  - condition: state
    entity_id: sensor.kf_analysis_status
    state: done
actions:
  - service: button.press
    target:
      entity_id: button.kf_generate_daily
```

Второй триггер нужен для случая, когда Home Assistant запустился после
мозга: сенсор доступности станет `1` и автоматизация отработает.

### Голосовая автоматизация через сервисы

```yaml
alias: «Включи спокойную волну»
mode: single
triggers:
  - trigger: conversation
    command: "включи спокойную волну"
actions:
  - service: kumaflow_brain.wave
    data:
      preset: calm
      count: 20
```

## Как это работает

Интеграция опрашивает мозг раз в 15 секунд. Используемые эндпоинты:

| Эндпоинт | Зачем |
|---|---|
| `GET /api/health` | проверка связи, датчик доступности |
| `GET /api/version` | версия мозга (`sw_version` устройства) |
| `GET /api/library/overview` | счётчик треков |
| `GET /api/scan/runs` | прогресс и статусы всех фаз (уже свёрнутые цепочки) |
| `GET /api/now-playing/` | «сейчас играет» + источник |
| `GET /api/rec-metrics` | метрики рекомендаций (admin) |
| `GET /api/settings/heavy` | recall / ranker / warm (admin) |
| `GET /api/audiobooks/health` | статус Audiobookshelf |
| `POST /api/scan/*`, `/api/sonar/enroll` | запуск задач (admin) |
| `POST /api/playlists/generate-daily` | кнопка дневного плейлиста |
| `POST /api/wave/continue`, `/preset` | волна и пилюли |
| `POST /api/analysis/search-by-text` | поиск по смыслу |

Кнопка дневного плейлиста обращается к `generate-daily`, а не к
`/api/cron/{id}/run`: первый выполняет работу в текущем запросе и
возвращает результат, второй только ставит задачу в очередь RQ.
Операция занимает минуты, таймаут клиента — 600 с.

## Ограничения

- **Воспроизведение** остаётся за плеером / Music Assistant: интеграция
  управляет очередью и задачами, но не играет mp3 сама (у мозга нет
  прокси-стрима для аудио).
- **Нет графиков** — `long-term statistics` не реализованы.
- **Обновление раз в 15 секунд** — сенсоры не пушат изменения.

## Требования

- Home Assistant **2024.8** или новее; для локальной иконки `brand/` — **2026.3+**
- KumaFlow Brain **0.5.10+** с доступным `GET /api/health`
- Токен со скоупом `admin` для кнопок и admin-сенсоров

## Разработка

```bash
git clone https://github.com/mrSaT13/kumaflow-brain-ha
cd kumaflow-brain-ha
```

Структура:

```
custom_components/kumaflow_brain/
├── __init__.py       координатор, регистрация сервисов
├── api.py            асинхронный клиент мозга 0.5.10
├── config_flow.py    мастер настройки
├── sensor.py         сенсоры
├── button.py         кнопки
├── services.py       обработчики сервисов
├── const.py          домен, дефолты, фазы, эндпоинты
├── services.yaml     описания сервисов для автоматизаций
├── brand/            иконка интеграции (та же, что у мозга)
└── icons/icon.json   иконки сущностей (ключи должны совпадать с кодом)
```

Добавить сенсор новой фазы: добавить константу в `const.py`, затем
кортеж в `RUN_SENSOR_SETS` в `sensor.py` и ключи в `icons/icon.json`.
Ключи в `icon.json` должны совпадать с ключами в коде.

## Лицензия

MIT — см. [LICENSE](LICENSE).

Иконка взята из проекта
[KumaFlow Brain](https://github.com/mrSaT13/kumaflow-brain)
(`web/public/icon-512.png`), уменьшена до 256×256.

Проблемы и предложения — в
[issues](https://github.com/mrSaT13/kumaflow-brain-ha/issues).
