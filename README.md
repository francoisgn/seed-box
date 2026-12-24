<!-- readme:banner slot: docs/assets/header.png (2560x720) to be made, house-style §2; until then the logo stays on top.
<p align="center">
  <img src="docs/assets/header.png" width="100%" alt="seed-box banner: the control plane between qBittorrent, Prowlarr and the media library">
</p>
-->
<p align="center">
  <img src="seedbox/web/logo.svg" width="120" alt="seed-box logo">
</p>

<h1 align="center">seed-box</h1>

<p align="center">
  <strong>Seedbox control plane for qBittorrent, cross-seed and Prowlarr: check your library is seeded on every tracker, fix the gaps in one click.</strong><br>
  <sub>coverage per tracker · diagnosis and one-click fixes · release matching · live panels · Plex page · one container</sub>
</p>

<p align="center">
  <a href="https://buymeacoffee.com/francoisgn"><img alt="Buy me a coffee" src="https://img.shields.io/badge/Buy%20me%20a%20coffee-%E2%98%95-FFDD00?logo=buymeacoffee&amp;logoColor=black"></a>
</p>

<p align="center"><sub>English &nbsp;|&nbsp; license <a href="LICENSE">PolyForm Strict 1.0.0</a></sub></p>

<p align="center">
  <a href="https://github.com/francoisgn/seed-box/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/francoisgn/seed-box/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/francoisgn/seed-box/releases/latest"><img alt="Release" src="https://img.shields.io/github/v/release/francoisgn/seed-box?sort=semver"></a>
  <a href="https://github.com/francoisgn/seed-box/pkgs/container/seed-box"><img alt="Container image on ghcr.io" src="https://img.shields.io/badge/image-ghcr.io-2496ED?logo=docker&amp;logoColor=white"></a>
  <a href="https://github.com/francoisgn/seed-box/blob/main/pyproject.toml"><img alt="Python version" src="https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Ffrancoisgn%2Fseed-box%2Fmain%2Fpyproject.toml&amp;logo=python&amp;logoColor=white"></a>
  <a href="LICENSE"><img alt="license PolyForm Strict 1.0.0" src="https://img.shields.io/badge/license-PolyForm%20Strict%201.0.0-lightgrey"></a>
  <a href=".pre-commit-config.yaml"><img alt="pre-commit" src="https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit"></a>
  <a href="https://coderabbit.ai"><img alt="CodeRabbit reviews" src="https://img.shields.io/coderabbit/prs/github/francoisgn/seed-box?label=CodeRabbit%20reviews&amp;labelColor=171717&amp;color=FF570A"></a>
</p>

## TL;DR

- 🟢 One dashboard that answers **is my library actually shared on my trackers, and are all my trackers fed?**, then fixes what is not through qBittorrent.
- 🟢 Torrents are matched to library entries by inode, so an entry stays recognised after a rename or a move; standard library only, one container.
- 🟠 The dashboard has no authentication: keep it on the LAN or behind a reverse proxy with authentication; actions are off unless enabled (`[service] actions = true` in `seedbox.toml` or `SEEDBOX_ACTIONS=true`).
- 🔴 A removal deletes files only for a torrent in the cross-seed link category, in a folder named like a link folder, or under `transient_dir`, and only if no torrent outside the removal has the same content path: keep `transient_dir` and the library roots apart (neither inside the other), no library folder named like a link folder, no library torrent in the link category.

<p align="center">
  <img src="docs/assets/dashboard.png" width="900" alt="seedbox dashboard with demo data: coverage per tracker, library entries and their status">
</p>

In words: the dashboard lists the coverage per tracker, then the library entries with their status (seeded everywhere, partially, downloading, on disk and not seeded).

> [!IMPORTANT]
> **Intended use.** This project is an experiment, for personal use: managing
> a personal media library whose content was legally acquired (discs and files
> the owner bought or is entitled to keep). It is a set of technical tools and
> implementations, and nothing here is meant to encourage or facilitate any use
> contrary to the law or to the rules of the services it talks to. Users are
> responsible for the content they handle and for complying with the terms of
> the trackers and services they use.

A dashboard that answers one question, **is my library actually shared on my
trackers, and are all my trackers fed?**, then helps fix what is not:
duplicates, stopped torrents, failed cross-seed matches, torrents deleted by
their tracker, unreadable files, releases hidden under another name, all
applied through qBittorrent in one click.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/functional-dark.svg">
  <img alt="How a library gets seeded on every tracker: seedbox collects from the media folders, qBittorrent and Prowlarr, shows the coverage in a dashboard, and, if actions are switched on, you fix a torrent, find it under another name or share it where it is missing; qBittorrent applies the change and seeds" src="docs/diagrams/functional.svg">
</picture>

1. **Collect**, on schedule or on demand: seedbox reads the media folders, qBittorrent and Prowlarr, and matches
   torrents to library files by inode.
2. **Dashboard**: you see in a browser the coverage per tracker, the problems and the fixes offered.
3. **Choose a fix**, if actions are switched on (off by default: the dashboard then only reads):
   - *fix a torrent* (move, recheck, start, strip trackers, remove): the server validates the request again;
   - *find it under another name*: a release of the same size on a tracker, proved by hashing pieces of the local file;
   - *share it where it is missing*: seedbox makes the `.torrent` and the `.nfo`; it sends them through an upload API
     only when sending is switched on too, and after a search of that tracker.
4. **qBittorrent applies the change** and seeds on your trackers; the next collection shows the result. One exception:
   seedbox itself deletes orphan files in the cross-seed link folders.

It bridges three sources that do not talk to each other:

| Source | What it tells |
|---|---|
| Disk | what the library contains (entries, sizes) |
| qBittorrent | which torrents seed which files, on which trackers, how much they uploaded |
| Prowlarr *(optional)* | which trackers exist, whether they are enabled or failing, their grabs |

Torrents are matched to library entries **by inode**, not by name or path:
with cross-seed or any hardlink setup, the file seeded by the client and the
file in the organised library are the same data on disk, so an entry stays
recognised after being renamed or moved.

Output: a self-contained HTML dashboard, a CSV inventory, CSV history (one line
per run, overall and per tracker) and a JSON snapshot. Standard library only,
one container.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/architecture-dark.svg">
  <img alt="What seedbox is made of: the Python package, Dockerfile and tests go through the workflows to an image on ghcr.io; deploy.sh installs it over SSH; in the container, cli.py drives the collector, the pages, the actions and the release tools, which talk to the media folders, qBittorrent, Prowlarr and optional services" src="docs/diagrams/architecture.svg">
</picture>

| Part | Role | Talks to |
|---|---|---|
| `seedbox/`, `Dockerfile`, `tests/` | the Python package, its image and its tests | the workflows |
| `.github/workflows/` | tests, image scan; a version tag publishes the image | ghcr.io |
| `deploy/deploy.sh` and the `*.example` templates | installs the compose file, config and secrets, then pulls the image | your Docker host, over SSH |
| `toolbox/`, `seedbox make`, `seedbox disc` | helpers that run outside the service | depends on the tool |
| `cli.py`, `status.py`, `metrics.py`, `plex.py` | web server, API, live panels, collection schedule | qBittorrent, Plex *(optional)* |
| `collect.py`, `library.py` | reads the sources, matches torrents and files by inode | media folders, qBittorrent, Prowlarr and cross-seed's database *(optional)* |
| `report.py`, `dashboard.py`, `web/` | snapshot, histories and pages, written to `/data` | |
| `actions.py` | validates each change, keeps the list of jobs | qBittorrent, Prowlarr, the `.cross-seed` link folder |
| `match.py`, `create.py`, `upload.py` | release tools | media folders, qBittorrent, Prowlarr, TMDB and a tracker's upload API *(optional)* |

The container mounts the media folders read-only, except the `.cross-seed` link folder.

## Features

- **Coverage per entry and per tracker**: seeded everywhere, partially,
  downloading, or on disk and not seeded; "missing on tracker X" for content
  you could still share there.
- **Tracker health**: trackers in Prowlarr that seed nothing, trackers seeding
  but unknown to Prowlarr, trackers Prowlarr disabled after errors, public
  trackers hidden in `.torrent` files.
- **Diagnosis and one-click fixes** through qBittorrent: duplicates, failed or
  never-finishing cross-seed matches, stopped torrents, wrong categories,
  torrents deleted by their tracker, unreadable files. A removal deletes
  files only for a torrent in the link category or in a folder named like a link folder, or under
  `transient_dir`, when no torrent outside the removal has the same content
  path; the orphan
  cleanup only touches the cross-seed link folders (details in the
  [FAQ](docs/faq.md)).
- **Release matching**: finds a release a tracker has under another name (TMDB
  titles, exact size), proves it by hashing pieces of the local file, then
  injects or renames.
- **Create, check and upload**: builds the `.torrent` and `.nfo` for a tracker
  an entry is missing on, checks the tracker first, and can send through an
  upload API described in config.
- **Live panels**: qBittorrent activity, system load, seeded entries over time.
- **Plex page** (optional): libraries, playback against disk load, films never
  watched, transcoding risks; physical discs as placeholder videos.

Details: [how it works](docs/how-it-works.md),
[releases](docs/releases.md), [Plex](docs/plex.md).

## Quick start

With Docker Compose, on the host running qBittorrent:

```sh
cp compose.example.yaml compose.yaml
cp .env.example .env                  # host values: version, PUID/PGID, TZ, paths
cp seedbox.example.toml seedbox.toml  # roots, path map, schedule
mkdir -p secrets && chmod 700 secrets
printf '%s' 'qbt-password' > secrets/qbt_password
# Every secret file compose mounts must exist: an empty file means unused.
printf '%s' 'prowlarr-api-key' > secrets/prowlarr_api_key   # optional
printf '%s' 'tmdb-api-key' > secrets/tmdb_api_key           # optional, release matching
: > secrets/plex_token                                      # optional, Plex page
chmod 600 secrets/*
docker compose run --rm seedbox check    # validate every source
docker compose up -d                     # first collection now, then on schedule; serve on :8080
```

- **Constraint:** seedbox must see the library and the torrent data on the
  same filesystem as qBittorrent, otherwise inodes cannot match. Mount their
  common parent, read-only, and map paths with `[qbittorrent.path_map]`.
- The dashboard has **no authentication**: keep it on the LAN or behind a
  reverse proxy with auth. Actions are off unless `[service] actions = true`.

Deploying from your machine over SSH (`deploy/deploy.sh`), running without a
container, and the details above: [installation](docs/installation.md) and
[deployment](docs/deployment.md).

## Documentation

| Doc | For |
|---|---|
| [Installation](docs/installation.md) | compose by hand, without a container, first checks, security |
| [Deployment](docs/deployment.md) | `deploy/deploy.sh`: remote host over SSH, upgrades, rollback |
| [Configuration](docs/configuration.md) | `seedbox.toml`, environment variables, secrets |
| [How it works](docs/how-it-works.md) | matching, statuses, trackers, diagnosis and fixes, live panels, output files |
| [Releases](docs/releases.md) | release matching, `.torrent`/`.nfo` creation, tracker checks, upload API, `seedbox make` |
| [Plex](docs/plex.md) | Plex page, physical discs and playlists |
| [FAQ and known limits](docs/faq.md) | common questions, what seedbox cannot tell |
| [Internals](docs/internals.md) | maintainers and agents: modules, mechanisms, runbooks |
| [Toolbox](toolbox/README.md) | workstation helpers (video inspection, re-encoding with ffmpeg) |

All docs: [docs/README.md](docs/README.md). Changes: [CHANGELOG.md](CHANGELOG.md).

## Source map

<!-- readme:begin sitemap -->
```text
seedbox/        — the Python package, standard library only: collect, match, status, report, dashboard, actions, create, make, plex
tests/          — unit tests (python3 -m unittest discover -s tests)
toolbox/        — workstation helpers: video inspection, re-encoding with ffmpeg, hand-fetched .torrent injection
deploy/         — deploy.sh: remote host over SSH, upgrades, rollback
docs/           — installation, deployment, configuration, how it works, releases, Plex, FAQ, internals, diagrams and their sources
Dockerfile      — the container image
compose.example.yaml  — Docker Compose template (copy to compose.yaml)
seedbox.example.toml  — configuration template (copy to seedbox.toml)
.env.example    — host values: version, PUID/PGID, TZ, paths
pyproject.toml  — package metadata and Python version
CLAUDE.md       — notes for coding agents
CONTRIBUTING.md — how to contribute (permission to fork, checks, PR)
SECURITY.md     — private vulnerability reporting
CHANGELOG.md    — release notes
LICENSE         — PolyForm Strict 1.0.0
README.md       — this page
```
<!-- readme:end sitemap -->

## Development

```sh
pre-commit install
python3 -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request, and
[SECURITY.md](SECURITY.md) to report a vulnerability privately.

## Contributing

Contributions are welcome: bug reports, ideas, new data sources, fixes. Forking to prepare an issue or a pull request
is explicitly allowed by the licence; the rules (focused pull requests, no real tracker or release names, checks to run)
are in [CONTRIBUTING.md](CONTRIBUTING.md). Report a vulnerability privately: [SECURITY.md](SECURITY.md).

## License

[PolyForm Strict 1.0.0](LICENSE): source-available, **not** open source.

- You may **use** the tool for any noncommercial purpose, e.g. on your own seedbox.
- You may **not** copy, redistribute, reuse the code elsewhere, modify it
  outside of contributions, use it commercially, or build a competing product.
- **Contributions are welcome**: forking and changing the code to submit an
  issue or a pull request is explicitly allowed, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Support

If seedbox is useful to you, you can buy me a coffee:

<p align="center">
  <a href="https://buymeacoffee.com/francoisgn"><img alt="Buy me a coffee" src="https://img.shields.io/badge/Buy%20me%20a%20coffee-%E2%98%95-FFDD00?logo=buymeacoffee&amp;logoColor=black"></a>
</p>
