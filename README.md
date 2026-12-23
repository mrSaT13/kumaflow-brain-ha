<div align="center">

<img src="icon.png" width="128" alt="KumaFlow Brain" />

# 🏠 KumaFlow Brain · Home Assistant

**HACS-интеграция для [KumaFlow Brain](https://github.com/mrSaT13/kumaflow-brain)**

*Сенсоры прогресса · «Сейчас играет» · Метрики вкуса · Кнопки и сервисы для автоматизаций*

[![HACS][hacs-badge]][hacs]
[![Home Assistant][ha-badge]][ha]
[![License: MIT][license-badge]](LICENSE)
[![Brain 0.5.10](https://img.shields.io/badge/brain-0.5.10-blue?logo=python)](https://github.com/mrSaT13/kumaflow-brain)

[🚀 Быстрый старт](#-быстрый-старт) · [✨ Что умеет](#-что-умеет) · [🏗 Архитектура](#-архитектура) · [📊 Сущности](#-сущности) · [🎛 Сервисы](#-сервисы) · [🖼 Карточка](#-пример-карточки) · [🛠 Разработка](#-разработка)

</div>

> 🧩 **Экосистема KumaFlow:** 🧠 **[Brain](https://github.com/mrSaT13/kumaflow-brain)** (серверный анализ и рекомендации) + 🏠 **HA-интеграция** (этот репозиторий) + 🎵 **[Player](https://github.com/mrSaT13/kumaflow)** + 📱 **[Mobile](https://github.com/mrSaT13/KumaFlow_mobile)** + 🔌 **[MA-плагин](https://github.com/mrSaT13/kumaflow-brain-ma)** (Music Assistant).

---

Работает поверх готового API мозга **0.5.10+**, без правок на стороне Brain и без внешних зависимостей (`aiohttp` из ядра Home Assistant).

## ✨ Что умеет

| | Возможность |
|---|---|
| 📈 | **Прогресс всех фаз** — сканирование библиотеки, Sonic-анализ, CLAP-текст, CLAP-аудио, Сонар, тексты, кластеры и сверка Navidrome; статус, процент, время завершения и атрибуты `processed_items / total_items` |
| 🎵 | **«Сейчас играет»** — трек, артист, плеер и источник (`live` / `navidrome` / `idle`) из `/api/now-playing/` |
| 📊 | **Метрики рекомендаций** — ранние скипы (<30 с), доля скипов, дослушивания, лайки за 30 дней |
| 🧠 | **Тяжёлые функции и книги** — статусы `Recall` / `Ranker` / `Warm batches` и подключение Audiobookshelf |
| 🔘 | **Кнопки** — дневной плейлист, «Моя волна» с пилюлями (`calm` / `energetic` / `workout`), запуск анализа, CLAP-аудио, Сонара и «Продолжить задачу» |
| ⚙️ | **Сервисы для автоматизаций и голосовых ассистентов** — `wave`, `preset`, `my_wave`, `generate_daily`, `start_scan`, `clap_search` |
| 🖼 | **Иконка мозга** — белый медведь в наушниках из `brand/`, отображается в HACS и Home Assistant 2026.3+ |

## 🏗 Архитектура

```mermaid
graph LR
  HA[Home Assistant :8123<br/>kumaflow-brain-ha] -->|HTTP + Bearer, 15 с| BRAIN[KumaFlow Brain :8000]
  BRAIN --> PG[(Postgres)]
  BRAIN --> NAV[(Navidrome / Subsonic)]
  BRAIN -.-> MA[Music Assistant<br/>воспроизведение очереди]
```

Интеграция — **слой наблюдения и управления**: она не играет аудио сама (у Brain нет публичного прокси-стрима), а отдаёт очереди и команды; воспроизведением занимаются плеер или Music Assistant.

## 🚀 Быстрый старт

### Через HACS

1. **HACS → Интеграции → ⋮ → Добавить вручную**
2. Вставь `https://github.com/mrSaT13/kumaflow-brain-ha`
3. Найди **KumaFlow Brain** → **Скачать** → **Перезагрузи Home Assistant**

### Вручную

```bash
cp -r custom_components/kumaflow_brain <config>/custom_components/
```

### Настройка

**Настройки → Устройства и службы → Добавить интеграцию → KumaFlow Brain**

| Поле | Значение | Обязательно |
|---|---|---|
| Адрес мозга | `http://<хост>:8000` | да |
| Токен | `BRAIN_API_TOKEN` или admin-токен из веб-UI | да |
| ID пользователя | ID из `/api/users/` или страницы волны | нет |

> **Токен со скоупом `admin`** нужен для кнопок запуска задач, метрик и admin-сенсоров. При первом запуске 0.5.x без `BRAIN_API_TOKEN` первый токен создаётся по одноразовому `BOOTSTRAP CODE` из `docker compose logs backend | grep BOOTSTRAP`. С обычным токеном интеграция сохранится, но часть кнопок и сенсоров не появится.

`ID пользователя` включает сенсоры «сейчас играет» и кнопки волны.

## 📊 Сущности

<details>
<summary><b>Общие и «сейчас играет»</b></summary>

| entity_id | Описание |
|---|---|
| `sensor.kf_health` | доступность мозга: `1` / `0` |
| `sensor.kf_tracks` | треков в библиотеке (`/api/library/overview`), атрибуты `albums`, `artists`, `analyzed_tracks` |
| `sensor.kf_token_is_admin` | `admin` / `limited` |
| `sensor.kf_now_playing_title` | текущий трек |
| `sensor.kf_now_playing_artist` | артист |
| `sensor.kf_now_playing_player` | устройство из живого слота |
| `sensor.kf_now_playing_source` | `live` / `navidrome` / `idle` / `no-server` |

</details>

<details>
<summary><b>Прогресс задач: 8 фаз × 3 сенсора</b></summary>

Фазы: `library`, `analysis`, `clap`, `clap_audio`, `sonar`, `lyrics`, `clusters`, `reconcile`.
Для каждой: `sensor.kf_<фаза>_progress`, `sensor.kf_<фаза>_status`, `sensor.kf_<фаза>_finished`.

У прогресса есть атрибуты `phase`, `status`, `running`, `processed_items`, `total_items`, `started_at`, `finished_at`, `error`, `chained_from`. Координатор кэширует последний завершённый запуск каждой фазы (`/api/scan/runs` в Brain 0.5.10 отдаёт только последние 1000 сырых строк), а для никогда не запускавшейся фазы статус — `idle`.

</details>

<details>
<summary><b>Метрики, тяжёлые функции и книги (админ-токен)</b></summary>

| entity_id | Описание |
|---|---|
| `sensor.kf_rec_early_skips` / `..._early_skip_rate` | ранние скипы (<30 с) и их доля за 30 дней |
| `sensor.kf_rec_completion_rate` / `..._likes` | дослушивания и лайки |
| `sensor.kf_recall` / `sensor.kf_ranker` / `sensor.kf_warm` | `on` / `off` / `unavailable` |
| `sensor.kf_audiobooks` | `available` / `disabled` / `error` |

</details>

### Кнопки

| entity_id | Действие | Условие |
|---|---|---|
| `button.kf_generate_daily` | дневной плейлист | всегда |
| `button.kf_my_wave` | «Моя волна» | `ID пользователя` |
| `button.kf_wave_calm` / `..._energetic` / `..._workout` | волна с пилюлей | `ID пользователя` |
| `button.kf_scan_library` / `..._run_analysis` / `..._clap_audio` / `..._sonar` / `..._resume` | запуск задач | админ-токен |

## 🎛 Сервисы

| service | Действие |
|---|---|
| `kumaflow_brain.generate_daily` | дневной плейлист, `n` треков (по умолчанию 30) |
| `kumaflow_brain.my_wave` | волна, `count`, `mood`, `activity` |
| `kumaflow_brain.wave` | `preset` + `mood`/`activity`/`count`, возвращает очередь |
| `kumaflow_brain.preset` | сохранить пилюлю `preset` на сервере |
| `kumaflow_brain.start_scan` | `kind`: `library` / `analysis` / `lyrics` / `clusters` / `collab` / `smart` / `clap` / `clap_audio` / `sonar` / `reconcile` / `resume` |
| `kumaflow_brain.clap_search` | поиск по смыслу: `q`, `top_k` |

## 🖼 Пример карточки

```yaml
type: vertical-stack
cards:
  - type: entities
    title: "🎵 Сейчас играет · KumaFlow"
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
    title: "🧠 Мозг"
    entities:
      - entity: sensor.kf_clap_audio_progress
        name: CLAP-аудио
        type: gauge
      - entity: sensor.kf_sonar_progress
        name: Сонар
        type: gauge
      - entity: sensor.kf_recall
        name: Recall
      - entity: sensor.kf_audiobooks
        name: Audiobookshelf
```

### Голосовая автоматизация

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

## 📖 Карта вызовов Brain

| Эндпоинт | Зачем |
|---|---|
| `GET /api/health`, `/api/version` | доступность и версия (`sw_version` устройства) |
| `GET /api/library/overview` | счётчик треков |
| `GET /api/scan/runs` | прогресс всех фаз |
| `GET /api/now-playing/` | «сейчас играет» |
| `GET /api/rec-metrics` | метрики рекомендаций |
| `GET /api/settings/heavy` | recall / ranker / warm |
| `GET /api/audiobooks/health` | статус Audiobookshelf |
| `POST /api/scan/*`, `/api/sonar/enroll` | запуск фоновых задач |
| `POST /api/playlists/generate-daily` | дневной плейлист |
| `POST /api/wave/continue`, `/api/wave/preset` | волна и пилюли |
| `POST /api/analysis/search-by-text` | поиск по смыслу |

## 🛠 Разработка

```bash
git clone https://github.com/mrSaT13/kumaflow-brain-ha
cd kumaflow-brain-ha
```

```
custom_components/kumaflow_brain/
├── __init__.py       координатор, регистрация сервисов
├── api.py            асинхронный клиент Brain 0.5.10
├── config_flow.py    мастер настройки
├── sensor.py         сенсоры
├── button.py         кнопки
├── services.py       обработчики сервисов
├── const.py          константы, фазы, эндпоинты
├── services.yaml     описания сервисов
├── brand/            иконка интеграции (та же, что у мозга)
└── icons/icon.json   иконки сущностей
```

Добавить фазу: константа в `const.py` → кортеж в `RUN_SENSOR_SETS` (`sensor.py`) → ключи в `icons/icon.json`.

## 📄 Лицензия

**MIT** — см. [LICENSE](LICENSE). Иконка взята из [KumaFlow Brain](https://github.com/mrSaT13/kumaflow-brain) (`web/public/icon-512.png`).

[🇬🇧 English](README.en.md) · Проблемы и предложения — в [issues](https://github.com/mrSaT13/kumaflow-brain-ha/issues).
