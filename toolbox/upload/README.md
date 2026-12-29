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

## `inject.py`: cross-seed a tracker's `.torrent` onto files already on disk

For `.torrent` files fetched by hand from a tracker (a release it already has,
or one it refused as a dupe of ours), when cross-seed has not injected them.

```sh
toolbox/upload/inject.py --tracker-dir TrackerName --ssh nas \
  --host-map /video=/volume1/video "path/to/torrents"          # plan only
toolbox/upload/inject.py ... --apply --tsv run.tsv "path/to/torrents"
```

- Matching: each file of 1 MiB or more against a complete file of the same
  size in qBittorrent (library copies first); smaller files only with the same
  name too. Every video file (> 100 MB) must match and the unmatched files
  must stay under `--max-missing` (default 20 MiB), or the torrent is left alone
  (`nomatch`). Already in qBittorrent (same infohash): `ok`, skipped.
- `--apply`: hardlinks over ssh under `--link-root/--tracker-dir` (default
  link root `/video/.cross-seed`, qBittorrent's path; `--host-map` turns it
  into the host's path) in the torrent's own layout, an existing link reused
  only if it is the same inode. Then the torrent is added stopped there
  (category `--category`, default `cross-seed-link`, optional `--tag`,
  original layout), rechecked, and started only when what is left is no more
  than its unmatched files plus a boundary piece each (`seeding`/`started`);
  otherwise it stays stopped (`stopped`). Nothing is copied, nothing in the
  library is renamed.
- `--library-dir DIR` (qBittorrent's path, repeatable): also match files on
  disk under DIR that no torrent covers, e.g. a library file whose only
  torrent was removed. Listed over ssh (GNU `find`, NAS `#recycle`/`@eaDir`
  skipped), used after qBittorrent's files of the same size; the recheck
  still decides whether the torrent starts.
- `--fetch QUERY --prowlarr-indexer ID --fetch-dir DIR` downloads a release by
  exact title (case, dots and spaces ignored) through Prowlarr first. The
  tracker may refuse downloads for a while (HTTP 429): then fetch the
  `.torrent` by hand.
- Re-runnable: torrents already added are skipped. Exit 1 when one is not
  seeding (`nomatch`, `stopped`, `ko`). Same connection settings as
  `recheck.py`. `.torrent` files carry a passkey: keep them in a private
  folder.
