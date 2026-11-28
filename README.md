<p align="center">
  <img src="seedbox/web/logo.svg" width="280" alt="Clawd watering seeds that sprout in a row">
</p>

<h1 align="center">seed-box</h1>

<p align="center"><b>Seedbox control plane</b> for qBittorrent, cross-seed and Prowlarr</p>

<p align="center">
  <a href="https://github.com/francoisgn/seed-box/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/francoisgn/seed-box/ci.yml?branch=main&amp;label=CI&amp;logo=githubactions&amp;logoColor=white"></a>
  <a href="https://github.com/francoisgn/seed-box/releases/latest"><img alt="Release" src="https://img.shields.io/github/v/release/francoisgn/seed-box?sort=semver"></a>
  <a href="https://github.com/francoisgn/seed-box/pkgs/container/seed-box"><img alt="Container image on ghcr.io" src="https://img.shields.io/badge/image-ghcr.io-2496ED?logo=docker&amp;logoColor=white"></a>
  <a href="https://github.com/francoisgn/seed-box/blob/main/pyproject.toml"><img alt="Python version" src="https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Ffrancoisgn%2Fseed-box%2Fmain%2Fpyproject.toml&amp;logo=python&amp;logoColor=white"></a>
  <a href="LICENSE"><img alt="License: PolyForm Strict 1.0.0" src="https://img.shields.io/badge/license-PolyForm%20Strict%201.0.0-lightgrey"></a>
  <a href="https://pre-commit.com"><img alt="pre-commit" src="https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit"></a>
  <a href="https://coderabbit.ai"><img alt="CodeRabbit reviews" src="https://img.shields.io/coderabbit/prs/github/francoisgn/seed-box?label=CodeRabbit%20reviews&amp;labelColor=171717&amp;color=FF570A"></a>
</p>

<p align="center">
  <img src="docs/assets/dashboard.png" width="900" alt="seedbox dashboard with demo data: coverage per tracker, library entries and their status">
</p>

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

## How it fits together

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
  <img alt="seedbox architecture: the container reads qBittorrent, Prowlarr, the cross-seed database and the media disks, writes a snapshot and static pages, and acts on qBittorrent" src="docs/assets/architecture.svg">
</picture>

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

## Features

- **Coverage per entry and per tracker**: seeded everywhere, partially,
  downloading, or on disk and not seeded; "missing on tracker X" for content
  you could still share there.
- **Tracker health**: trackers in Prowlarr that seed nothing, trackers seeding
  but unknown to Prowlarr, trackers Prowlarr disabled after errors, public
  trackers hidden in `.torrent` files.
- **Diagnosis and one-click fixes** through qBittorrent: duplicates, failed or
  never-finishing cross-seed matches, stopped torrents, wrong categories,
  torrents deleted by their tracker, unreadable files. A removal never deletes
  a library file.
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

## Quick start (Docker Compose)

On the host running qBittorrent:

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

## Development

```sh
pre-commit install
python3 -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request, and
[SECURITY.md](SECURITY.md) to report a vulnerability privately.

## License

[PolyForm Strict 1.0.0](LICENSE): source-available, **not** open source.

- You may **use** the tool for any noncommercial purpose, e.g. on your own seedbox.
- You may **not** copy, redistribute, reuse the code elsewhere, modify it
  outside of contributions, use it commercially, or build a competing product.
- **Contributions are welcome**: forking and changing the code to submit an
  issue or a pull request is explicitly allowed, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Support

If seedbox is useful to you, you can buy me a coffee:

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-francoisgn-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/francoisgn)
