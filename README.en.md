# KumaFlow Brain

[![hacs][hacs-badge]][hacs]
[![Home Assistant][ha-badge]][ha]
[![License][license-badge]](LICENSE)

Home Assistant integration for
[KumaFlow Brain](https://github.com/mrSaT13/kumaflow-brain): background job
progress, Now Playing, recommendation metrics, buttons and services for
manual and voice control.

[hacs]: https://github.com/mrSaT13/kumaflow-brain-ha
[hacs-badge]: https://img.shields.io/badge/HACS-Custom-41BDF5.svg
[ha]: https://www.home-assistant.io
[ha-badge]: https://img.shields.io/badge/Home%20Assistant-2024.8%2B-41BDF5.svg
[license-badge]: https://img.shields.io/badge/License-MIT-41BDF5.svg

[Русский](README.md) · English

---

Target: **KumaFlow Brain 0.5.10+**. Works over the existing Brain API, no
changes needed on the brain side. No extra dependencies.

## Features

### Sensors

General:

| entity_id | Description |
|---|---|
| `sensor.kf_health` | brain availability: `1` up, `0` down |
| `sensor.kf_tracks` | tracks in the library (from `/api/library/overview`) |
| `sensor.kf_token_is_admin` | `admin` / `limited` |

Background jobs — three sensors per phase (8 phases): `library`, `analysis`,
`clap` (text), `clap_audio`, `sonar`, `lyrics`, `clusters`, `reconcile`
(Navidrome sync). Each gives `*_progress`, `*_status`, `*_finished`.
Progress sensors expose `phase`, `status`, `running`, `processed_items`,
`total_items`, `started_at`, `finished_at`, `error`, `chained_from`.
The brain collapses chained batches into one history row, so progress is
stable across batches.

Now Playing (when `User ID` is set): `sensor.kf_now_playing_title`,
`..._artist`, `..._player`, `..._source`.

Admin-only: `sensor.kf_rec_early_skips`, `..._early_skip_rate`,
`..._completion_rate`, `..._likes`, `sensor.kf_recall`, `sensor.kf_ranker`,
`sensor.kf_warm`, `sensor.kf_audiobooks`.

Progress is `processed_items / total_items`. While `total_items` is 0, the
value is `None` rather than 0 %, so dashboards don't flash zeros. A phase
that has never run reports status `idle`; the coordinator keeps the last
terminal result per phase because `/api/scan/runs` in Brain 0.5.10 returns
only the latest 1000 raw rows before collapsing batches.

### Buttons

| entity_id | Action |
|---|---|
| `button.kf_generate_daily` | generate the daily playlist |
| `button.kf_my_wave` | generate My Wave (requires User ID) |
| `button.kf_wave_calm` / `..._energetic` / `..._workout` | wave with a mood pill (requires User ID) |
| `button.kf_scan_library` / `..._run_analysis` / `..._clap_audio` / `..._sonar` / `..._resume` | start background jobs (admin token) |

### Services

| service | Action |
|---|---|
| `kumaflow_brain.generate_daily` | daily playlist, `n` tracks (default 30) |
| `kumaflow_brain.my_wave` | wave, `count`, `mood`, `activity` |
| `kumaflow_brain.wave` | optional `preset` + `mood`/`activity`/`count`, returns queue |
| `kumaflow_brain.preset` | save `preset` on the server |
| `kumaflow_brain.start_scan` | `kind`: `library` / `analysis` / `lyrics` / `clusters` / `collab` / `smart` / `clap` / `clap_audio` / `sonar` / `reconcile` / `resume` |
| `kumaflow_brain.clap_search` | semantic search: `q`, `top_k` |

## Installation

### HACS

1. Open **HACS → Integrations → ⋮ → Add custom repository**
2. Enter `https://github.com/mrSaT13/kumaflow-brain-ha`
3. Find **KumaFlow Brain** and click **Download**
4. **Restart Home Assistant**

The icon comes from `brand/` (the same polar bear as Brain) and is shown in
HACS and Home Assistant 2026.3+ via local brand assets.

### Manual

Copy `custom_components/kumaflow_brain` into `<config>/custom_components/`
and restart Home Assistant.

## Configuration

**Settings → Devices & services → Add integration → KumaFlow Brain**

| Field | Value | Required |
|---|---|---|
| Brain URL | `http://<host>:8000` | yes |
| Token | `BRAIN_API_TOKEN` or admin token from the web UI | yes |
| User ID | user id from the profile | no |

> **An `admin` scope token is required** for job buttons, recommendation
> metrics and heavy-feature sensors. Admin rights are probed via
> `GET /api/settings/`. On a fresh 0.5.x install without `BRAIN_API_TOKEN`,
> create the first admin token with the one-time `BOOTSTRAP CODE` printed in
> `docker compose logs backend | grep BOOTSTRAP`.

`User ID` is needed for My Wave buttons and Now Playing sensors.

## Example dashboard

```yaml
type: vertical-stack
cards:
  - type: entities
    title: "🎵 Now Playing · KumaFlow"
    entities:
      - entity: sensor.kf_now_playing_title
      - entity: sensor.kf_now_playing_artist
      - entity: sensor.kf_now_playing_source
      - entity: sensor.kf_rec_early_skips
  - type: grid
    columns: 3
    cards:
      - type: button
        entity: button.kf_wave_calm
      - type: button
        entity: button.kf_wave_energetic
      - type: button
        entity: button.kf_generate_daily
  - type: entities
    title: "🧠 Brain"
    entities:
      - entity: sensor.kf_clap_audio_progress
        type: gauge
      - entity: sensor.kf_sonar_progress
        type: gauge
      - entity: sensor.kf_recall
      - entity: sensor.kf_audiobooks
```

Voice automation:

```yaml
alias: "Play calm wave"
mode: single
triggers:
  - trigger: conversation
    command: "play calm wave"
actions:
  - service: kumaflow_brain.wave
    data:
      preset: calm
      count: 20
```

## How it works

Polls the brain every 15 seconds: `/api/health`, `/api/version`,
`/api/library/overview`, `/api/scan/runs`, plus `/api/now-playing/` (with User
ID) and `/api/rec-metrics`, `/api/settings/heavy`, `/api/audiobooks/health`
(with admin token). Buttons call `/api/playlists/generate-daily` (synchronous)
and `/api/scan/*` (queued RQ).

## Limitations

- Playback stays with the player / Music Assistant; the integration controls
  queues and jobs but does not stream audio itself.
- No long-term statistics graphs.
- 15-second polling; sensors do not push updates.

## Requirements

- Home Assistant **2024.8+** (local `brand/` icon: **2026.3+**)
- KumaFlow Brain **0.5.10+**
- `admin` scope token for job buttons and admin sensors

## Development

```
custom_components/kumaflow_brain/
├── __init__.py       coordinator + service registration
├── api.py            async Brain 0.5.10 client
├── config_flow.py    config flow
├── sensor.py         sensors
├── button.py         buttons
├── services.py       service handlers
├── const.py          constants, phases, endpoints
├── services.yaml     service descriptions
├── brand/            integration icon (same as Brain)
└── icons/icon.json   entity icons (keys must match code)
```

License: MIT. Icon from [KumaFlow Brain](https://github.com/mrSaT13/kumaflow-brain)
(`web/public/icon-512.png`), resized to 256×256.
