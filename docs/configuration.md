# Configuration

One TOML file holds connections, secrets and schedule
([`seedbox.example.toml`](../seedbox.example.toml), commented key by key),
found through `--config`, `$SEEDBOX_CONFIG`, `./seedbox.toml` or
`/config/seedbox.toml`. Environment variables override it. Any of them can be
read from a file with the `_FILE` suffix (Docker secrets), e.g.
`SEEDBOX_QBT_PASSWORD_FILE`.

Deploy-side settings (host, SSH, secret commands) are not here: see
[deployment.md](deployment.md).

## Keys and environment variables

| Variable | TOML key | Default |
|---|---|---|
| `SEEDBOX_ROOTS` (comma-separated) | `library.roots` | *(required)* |
| `SEEDBOX_MAX_DEPTH` | `library.max_depth` | `4` |
| `SEEDBOX_QBT_URL` | `qbittorrent.url` | `http://localhost:8080` |
| `SEEDBOX_QBT_USERNAME` | `qbittorrent.username` | `admin` |
| `SEEDBOX_QBT_PASSWORD` | `qbittorrent.password` | empty = no login (whitelisted client) |
| | `qbittorrent.path_map` | none |
| `SEEDBOX_PROWLARR_URL` | `prowlarr.url` | empty = disabled |
| `SEEDBOX_PROWLARR_API_KEY` | `prowlarr.api_key` | |
| `SEEDBOX_TMDB_API_KEY` | `tmdb.api_key`: film titles for release matching | empty = title from the file name |
| | `trackers.aliases` | none |
| | `trackers.colors`: tracker → palette name or `#rrggbb` | palette in Prowlarr id order |
| `SEEDBOX_OUTPUT_DIR` | `output.dir` | `/data` |
| | `output.csv_delimiter` | `,` |
| | `output.created_max` | `10` |
| `SEEDBOX_SCHEDULE` | `service.schedule` (`"04:00"`, `"sun 04:00"`, `"mon,thu 03:30"`) | empty |
| `SEEDBOX_INTERVAL_HOURS` | `service.interval_hours` (used when no schedule) | `24` |
| `SEEDBOX_PORT` | `service.port` | `8080` |
| `SEEDBOX_ACTIONS` | `service.actions`: dashboard actions through qBittorrent | `false` |
| `SEEDBOX_METRICS_INTERVAL` | `service.metrics_interval` (seconds, `0` = off) | `300` |
| | `service.metrics_days`: metrics kept | `14` |
| | `library.link_dirs`: cross-seed link folder names | `[".cross-seed"]` |
| | `library.transient_dir`: folder of partial and one-off downloads | none |
| | `cross_seed.db`, `cross_seed.link_category` | `/cross-seed/cross-seed.db`, `cross-seed-link` |
| | `cross_seed.dead_partial_days`: days without a seeder before a partial match counts as never finishing | `7` |
| | `upload.tracker` and `[upload.api]`: tracker with an upload API, and that API | none = off |
| `SEEDBOX_UPLOAD_PASSKEY` | `upload.passkey` | from the announce URL in qBittorrent |
| | `upload.send`: real uploads, once approved and the rules checked | `false` |
| | `upload.nfo`: `seedbox` (header, summary, MediaInfo) or `mediainfo` (report only) | `seedbox` |
| | `upload.roots`: roots holding films | all, series told by name |
| `SEEDBOX_PLEX_URL` | `plex.url`: the [Plex page](plex.md#plex-page) | empty = off |
| `SEEDBOX_PLEX_TOKEN` | `plex.token` | from `Preferences.xml` in `plex.data_dir` |
| | `plex.data_dir`: Plex's config folder, mounted read-only | `/plex` |

`[physical]` (placeholder videos for discs, used by `seedbox disc` on your
computer) is described in [plex.md](plex.md#settings).

## Secrets

In a container, secrets are files under `secrets/`, mounted read-only and read
through the `_FILE` variables of
[`compose.example.yaml`](../compose.example.yaml) (`qbt_password`,
`prowlarr_api_key`, `tmdb_api_key`, `plex_token`). An empty file means "not
set": the value from `seedbox.toml`, if any, applies. With the deploy script,
they are read from your secret store at deploy time
([deployment.md](deployment.md)).

Tracker-specific values (announce URLs with a passkey, upload API settings)
stay in your private `seedbox.toml`, never in the repository.
