# Upload tools

## `recheck.py`: recheck an upload kit right before uploading

An upload kit (a folder of `.torrent` + `.nfo` waiting for a manual upload)
is a snapshot. Between the day it is built and the day each release goes up,
cross-seed may inject the tracker's own copy of a release, or someone else may
upload it: the tracker then refuses the upload as a dupe. Run this right
before each upload session.

```sh
toolbox/upload/recheck.py --announce tracker.example --save-path-part /TrackerName \
  --prowlarr-indexer 4 --tsv recheck.tsv "path/to/kit"
```

Connection settings, first found wins:

| Setting | Environment | Seedbox config folder (`--seedbox-config DIR`, default `~/.config/seedbox`) |
|---|---|---|
| qBittorrent URL, user | `QBT_URL`, `QBT_USER` (default `admin`) | `seedbox.toml` `[qbittorrent] url`, `username` |
| qBittorrent password | `QBT_PASSWORD` or `QBT_PASSWORD_CMD` | `deploy.conf` `QBT_PASSWORD_CMD` |
| Prowlarr URL | `PROWLARR_URL` | `seedbox.toml` `[prowlarr] url` |
| Prowlarr API key | `PROWLARR_API_KEY` or `PROWLARR_API_KEY_CMD` | `deploy.conf` `PROWLARR_API_KEY_CMD` |

The folder is the one the deployment script reads ([deployment.md](../../docs/deployment.md)):
`deploy.conf` (`KEY=value`, `include` followed, `SEEDBOX_TOML` names the toml) and
`seedbox.toml`. With a deployed seedbox, nothing else needs setting.

| Check | Finds | Status |
|---|---|---|
| qBittorrent | a torrent of the tracker (announce host, or save path part such as cross-seed's link folder) with the kit's total size, or with all its video file sizes | `dupe` |
| qBittorrent | only some of the video files (episodes of a season pack) | `warn` |
| Prowlarr (optional) | a result of the tracker's indexer with the kit's total or video size | `dupe` |
| Prowlarr (optional) | same title and year, same resolution when both names give one, size within 10 % | `warn`: maybe the same video in another container; only the tracker's own content check can tell |

Other versions of the same film are not reported. `skip` = not searched:
`--max-queries` (default 50) reached, or Prowlarr refused a search (indexer
query limit), after which the run stops searching. Searches are spaced by
`--delay` seconds (default 2).

- Read-only by default. `--move-to DIR` (outside the kit) moves each dupe's
  `.torrent` and `.nfo` into `DIR`, keeping sub-folders; nothing is deleted
  or overwritten.
- Exit code 1 when a dupe is found, 2 on a usage or login error.
- Secrets: `QBT_PASSWORD` / `PROWLARR_API_KEY`, or `*_CMD` variants that
  print them (keychain, `pass`, ssh to the host that stores them).
- Python 3 standard library only. Size matching cannot see a remux of the
  same video (other container, other size): the close-size warning is the
  hint, check those by hand.
