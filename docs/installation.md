# Installation

Three ways to run seedbox:

| Way | When |
|---|---|
| [Deploy script](#deploy-from-your-machine) | a remote host (NAS, server) driven from your machine over SSH; recommended |
| [Compose by hand](#compose-by-hand-on-the-host) | you work directly on the host |
| [Without a container](#without-a-container) | Python on the host, cron or a service manager |

Whatever the way, read the [filesystem constraint](#filesystem-constraint)
and [security](#security) first. Settings: [configuration.md](configuration.md).

## Deploy from your machine

From your machine, over SSH, with your host details and secrets kept in a
local config that never reaches the repo:

```sh
mkdir -p ~/.config/seedbox
cp deploy/deploy.conf.example ~/.config/seedbox/deploy.conf   # host, SSH, secrets commands
cp seedbox.example.toml ~/.config/seedbox/seedbox.toml         # roots, path map, schedule
deploy/deploy.sh --print-config
deploy/deploy.sh                 # upload, pull, start, seedbox check
```

Afterwards, `git pull && deploy/deploy.sh` upgrades. The deploy config can
`include` files from your dotfiles. Details, requirements on the host and
options: [deployment.md](deployment.md).

## Compose by hand, on the host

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
docker compose exec seedbox seedbox status  # what qBittorrent is busy with
```

`seedbox check` tests each source separately (library roots, path mapping,
qBittorrent, Prowlarr, output dir) and is the first thing to run.

## Without a container

Python 3.11+, no dependency:

```sh
python3 -m seedbox -c seedbox.toml check
python3 -m seedbox -c seedbox.toml collect   # one run, for cron
python3 -m seedbox -c seedbox.toml run       # service: serve + collect on schedule
```

## Filesystem constraint

seedbox must see the library and the torrent data on the same filesystem as
qBittorrent, otherwise inodes cannot match. Mount their common parent,
read-only, and map the paths qBittorrent reports with
`[qbittorrent.path_map]`.

## Security

The dashboard has no authentication: keep it on the LAN or behind a reverse
proxy with auth. Actions (move, recheck, start, remove) are off unless
`[service] actions = true`; they only accept JSON POSTs carrying an
`X-Seedbox` header from the same origin, which a page from another site cannot
send.

To report a vulnerability: [SECURITY.md](../SECURITY.md), never a public issue.
