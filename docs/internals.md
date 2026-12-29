# Internals

How seedbox works inside: the data flow, each mechanism and where it lives,
and the runbooks for the usual changes. Read this before touching the code;
update it in the same commit as any change to a mechanism described here.

User-facing behaviour is in the [README](../README.md) and the user docs
indexed in [docs/README.md](README.md) (configuration keys in
[configuration.md](configuration.md): update it with any config change),
deployment in [deployment.md](deployment.md).

## Data flow

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/architecture-dark.svg">
  <img alt="What seedbox is made of: repository folders, workflows and image, then the modules inside the container and the services they talk to" src="diagrams/architecture.svg">
</picture>

```
library roots (disk) ─┐
qBittorrent API ──────┼─> collect.run() ─> snapshot dict ─> report.write()
Prowlarr API ─────────┤        │                               ├─ snapshot.json, inventory.csv
cross-seed.db (copy) ─┘        │                               ├─ history*.csv (append)
                               │                               └─ dashboard.write_pages() -> index/library/plex.html
                               └─ warnings (collect + config)

seedbox run (cli._Service + cli._Handler)
  ├─ collection on schedule or on demand (POST /api/collect)
  ├─ serves the output folder (pages embed the snapshot as JSON; Cache-Control: no-cache)
  ├─ live API: status, metrics, plex, upload, checks, created
  └─ write API: action, match, create, upload, check (LAN only, service.actions)
```

The pages are static HTML with the data embedded: they work as files
(offline copy) and become live when served by `seedbox run`. Everything
visual is computed client-side in `seedbox/web/app.js` from the snapshot.

At start, `seedbox run` collects only when needed (`cli.startup_collection`):
no previous snapshot, a missed scheduled run or interval, or a config change.
The snapshot stores `config.fingerprint(cfg)`, a hash of every `Config` field
except `config.FINGERPRINT_SKIP` (secrets, schedule, port, output, metrics,
Plex and upload settings); a new field counts unless added to that set.

## Modules

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/modules-dark.svg">
  <img alt="seedbox/ module map: cli dispatches to output, collection, live and write actions, release tools and workstation commands; API clients and foundation modules below" src="assets/modules.svg">
</picture>

The module map, the dashboard screenshot and the social preview are generated:
sources and commands in [assets/src/README.md](assets/src/README.md).
Regenerate the module map in the same commit as a new module or a changed
import between modules. The two README diagrams (functional and architecture)
are generated too, from [diagrams/](diagrams/README.md), which says which code
each one follows: update them in the same commit as that code.

| Module | Role |
|---|---|
| `cli.py` | Commands (`collect`, `check`, `status`, `run`, `match`), the HTTP handler and the collection loop |
| `config.py` | TOML + env (+ `_FILE` secrets), validation, `map_path`/`unmap_path` (qBittorrent paths ↔ local), `PALETTE` |
| `library.py` | Disk inventory: roots → entries, inode index |
| `collect.py` | Correlation of disk, qBittorrent, Prowlarr, cross-seed; diagnosis; every table of the snapshot |
| `trackers.py` | Tracker identity: URL → tracker key |
| `prowlarr.py` | Indexers (keyed by tracker key), searches for release matching |
| `qbittorrent.py` | qBittorrent Web API v2 client |
| `crossseed.py` | cross-seed database (read-only copy): searched where, decision |
| `report.py` | Writes the snapshot files and histories; `rerender` after a deploy |
| `dashboard.py` | Page skeletons (sections, nav), inlines `web/` assets and the data |
| `web/app.js`, `web/app.css` | Home and library pages: charts, tiles, tables, actions |
| `web/upload.js`, `web/plex.js` | Upload section, Plex page |
| `actions.py` | Write actions through qBittorrent (move, recheck, start, skip files, strip trackers, remove) and the jobs list |
| `status.py` | What qBittorrent is busy with (rechecks, moves, errors, disk queue) |
| `metrics.py` | Host and qBittorrent samples every `metrics_interval` (System charts) |
| `match.py` | Release matching: find a renamed library file on the trackers, verify, rename or inject |
| `torrentfile.py` | Bencode read/write, piece proof of a local file |
| `create.py` | Create a .torrent (+ .nfo) for a tracker an entry is missing on; seed it |
| `nfo.py` | Release fields from the name and MediaInfo, .nfo text |
| `make.py` | `seedbox make`: .torrent + .nfo for any path, outside the library (workstation/NAS, no config) |
| `upload.py` | Checks against a tracker and uploads through a config-described API |
| `tmdb.py` | Film titles (fr/en/original), year, IMDb id |
| `titles.py` | Release name → title, year, episode, resolution |
| `plex.py` | Plex page data (read-only) |
| `disc.py` | `seedbox disc`: placeholder videos for physical discs in a Plex library (workstation side) |
| `schedule.py` | `"HH:MM"` / `"sun 04:00"` schedules |
| `api.py`, `ui.py` | urllib JSON helper; terminal colours and spinner |

## Mechanisms

### Entries and matching by inode

`library.build` turns the roots into entries (a film file with its sidecars,
a folder with one film, a season, a numbered collection) and an index
`(dev, ino) → entries`. `collect.correlate` takes each torrent's file list
from the qBittorrent API, maps the paths (`config.map_path`), stats them and
attaches the torrent to the entries owning those inodes. Renames and moves
keep the match; files not finished or being rechecked are handled apart.
Torrents matching nothing go to "Torrents outside the library" with a reason
(outside the roots, transient folder, link folder leftovers…).

### Tracker identity

One **tracker key** per tracker, used everywhere (snapshot, charts, checks,
uploads). `trackers.key_for_url`: announce or site URL → host → alias if the
host is in `[trackers.aliases]`, else the registrable domain (`domain()`,
with two-level suffixes like `co.uk`), then alias of that domain. Pseudo
trackers (DHT, PeX, LSD) give `None`.

Prowlarr indexers get their key from their site URLs (`prowlarr.indexers`),
torrents from their announce URLs (`collect._torrent_trackers`). When the
announce domain differs from the site domain, the two do not merge: the
torrent shows as an undeclared tracker until an alias maps it.

`tracker_table` = union of Prowlarr indexers (`in_prowlarr: true`, with
Prowlarr's `id`, `enabled`, `failing`) and trackers seen on torrents.

### Declared, undeclared and extra trackers

- **Declared** tracker = a key Prowlarr knows. The target set for "seeded
  everywhere" is the *enabled* declared trackers (`target` in `collect.run`).
- **Undeclared torrent** (`declared: false`, `snapshot.undeclared`): its
  tracker is not in Prowlarr (public or one-off sharing).
- **Extra trackers** (`extra_trackers` on a record, `snapshot.extra_trackers`):
  a torrent on a declared tracker that also announces to unknown ones (public
  trackers shipped in a .torrent). They announce the torrent, and its IP,
  to destinations that were never configured (unintended exposure). The "Undeclared trackers" tile lists both; its Strip button runs
  the `strip_trackers` action (`actions._undeclared_urls`: removes every
  announce URL no declared tracker owns, only on torrents that have a
  declared one).
- Collection warnings: declared tracker seeding nothing, tracker seeding
  library content but not in Prowlarr, tracker failing in Prowlarr,
  cross-seed indexer rate limited.

### Tracker colours

One colour per tracker, the same in every chart, chip, tile and filter
(`web/app.js`, `TRACKERS` / `TCOLOR`). A tracker is shown as its chip
(`trackerChip`: tinted background, coloured dot) wherever it is named: library
rows, ratio tile titles, cross-seed indexers tile (state appended in the
status colour).

1. declared trackers sorted by Prowlarr `id`, then the others;
2. `[trackers.colors]` (copied onto the tracker row by `collect.run` as
   `color`) wins: a `PALETTE` name or `#rrggbb`, validated in `config.load`;
3. otherwise slot *n* of `SLOTS` (n = position in that order);
4. trackers outside Prowlarr: neutral grey.

`PALETTE` (config.py) and `SLOT_NAMES` (app.js) list the same names in the
same order as `SLOTS`: change the three together. Adding a tracker in
Prowlarr with a higher id never recolours the others.

### Coverage, issues, duplicates

`collect.diagnose`: per entry, coverage `everywhere` (all of `target`),
`partial`, `none`; issues (incomplete, tracker errors, missing files…) with
the fixes the dashboard offers; duplicate groups (same file on a tracker
twice, several versions of a work, episodes twice). A work's identity is
`titles.parse` → `title|year|episode or season`: seasons of one show are not
versions of each other, and an episode split in `part1`/`part2` files
(`titles.part_key`) is not counted twice. A lone film (only media file of a
folder whose name is not a release, `library._collect`) is flagged
`lone_film`, a likely leftover of a move, unless a torrent's own layout put
it there (`collect.correlate`: the torrent's file path has that folder, e.g.
a trilogy pack with one subfolder per film). `search_status` crosses
"missing on tracker X" with the cross-seed database: searched and nothing
found (upload opportunity), other release present, not searched yet, outside
cross-seed's data folders.

### Ratios

`collect.ratio_table`: per enabled declared tracker, upload/download/count of
the torrents now in qBittorrent (not the tracker's own ratio). Other trackers
are left out. `report.write` appends them to `history-ratios.csv` and derives
7- and 30-day upload (`upload_since`). Home page: one tile per tracker on a
row of its own (`.ratio-row`, `--n` = number of tiles), in colour order.

### Histories

`history.csv` (coverage per collection), `history-trackers.csv` (entries per
tracker), `history-ratios.csv`. The "Seeded entries over time" chart is
rebuilt from torrent add dates (`collect.timeline`), so it covers the time
before seedbox existed.

### Actions and jobs

`POST /api/action` → `actions.run`: validates against the last snapshot
(destination under the roots, not in a link folder…), then calls
qBittorrent. Media are mounted read-only: every write goes through
qBittorrent, with one exception below. Jobs (`jobs.json`) track long operations (moves, rechecks,
creations, uploads, matching) and are refreshed from the live torrent list.

**Orphan link files** (`collect.orphan_links`, "Orphan link files" card):
files in the link folders no torrent uses. The compose file mounts the
`.cross-seed` folder read-write on top of the read-only media (same
filesystem, inodes unchanged); `writable` in the snapshot says so. Then the
card's Delete button sends `remove_orphans` with the listed paths:
`actions._remove_orphans` recomputes the orphans from qBittorrent at that
moment, deletes only requested paths still orphan (regular files under a
link folder), then empty folders below the per-tracker folders, and records
one finished job. Without the read-write mount the card shows the `rm`
script to run on the NAS instead.

### cross-seed database

`crossseed.read` copies `cross-seed.db` (+ WAL) and reads indexers, rate
limits, and per content and tracker the last search and decision. Decision
URLs carry API keys: reduced to their domain on read. An indexer removed
from the cross-seed config stays in its database, inactive (with its last
status): it is left out of the indexers list, so neither the dashboard chip
nor the rate-limit warning shows it.

### Release matching, creation, checks, upload

- `match.py`: TMDB titles → Prowlarr search per indexer → candidates →
  piece proof (`torrentfile.verify`) → rename the file or inject the
  tracker's torrent (perfect match: same bytes, seed it).
- `create.py`: hashes on the server; announce URL and `source` copied from a
  torrent of that tracker already in qBittorrent (so a tracker needs one
  torrent in the client before creation works).
- `upload.py`: nothing tracker-specific in code; `[upload.api]` describes
  the API (paths, fields, answer codes, limits). Checks (`check`) search the
  tracker through Prowlarr and classify matches (`classify`).

### Make outside the library

`seedbox make PATH... (--announce URL [--source S] | --trackers FILE) [--out DIR] [--each] [--set KEY=VALUE]`
(routed first in `cli.main`, like `disc`: no config, no qBittorrent, no
library roots). For folders the service must never see: `make.spec_for`
lists the files (skip_dirs, `.nfo`/`.torrent` sidecars and junk left out),
`create.hash_pieces` hashes once and `create.assemble` builds one private torrent per tracker (pieces do not depend on announce or source; `--trackers FILE` = lines `label<TAB>announce<TAB>source`, output `<name>.<label>.torrent`), `nfo.describe`
+ `nfo.render` write the same `.nfo` on the biggest media file. Announce URL
and source come from options or `$SEEDBOX_ANNOUNCE` / `$SEEDBOX_SOURCE`, never
the repo. Outputs (mode 600, passkey) go to `--out`, beside nothing else; never
point it into the source folder. Needs `mediainfo`. Seeding is up to you.

### Plex, metrics, status

Read-only side panels: `plex.py` (token from config or the mounted
Preferences.xml), `metrics.py` (`/proc` + one qBittorrent call, never the
media disks), `status.py` (rechecks, moves, errors; deletions only show up
in the log).

### Physical discs

`disc.py`, reached by `seedbox disc …` (routed first thing in `cli.main`,
before the config is loaded and validated: it runs on a workstation where
the deploy secrets are absent). It reads only `[physical]` and `[plex] url`
of the TOML file (`load_settings`). Steps of `add`: `plex_name` ("Title
(Year)" + `{edition-…}`), refuse an existing folder unless `--force`, clip
from `yt-dlp` (search `ytsearchN:`, `--url`) converted by ffmpeg
(`encode_command`: H.264 + AAC .mkv, Direct Play) or a card (`card_command`:
black video + a default forced srt, no `drawtext`), copy over ssh
(`install`: `mkdir -p` + `cat >` with every argument shell-quoted by
`remote_command`), then Plex: library found by its folder (`plex_dir`),
partial refresh of the new folder, poll until the file shows, `PUT` the
collection tags. `playlist`: `[[physical.playlists]]` steps parsed by
`parse_step`, each resolved with `pick_item` over the catalog of every
library of its kind (displayed or original title; a show gives its
episodes, season 0 left out unless named), then `replace_playlist` deletes
the playlist of that title and creates it again in order (URIs in chunks of
80). Pure helpers are tested in `tests/test_disc.py`.

### Toolbox

`toolbox/` holds workstation-side tools the service does not need (not
shipped in the image): `lib/ui.sh` (statuses), `video/probe.sh` (stream
summary), `video/inventory.sh` (bulk TSV scan, ffprobe or mediainfo backend: mtime, container, fps, video Mb/s, bits per pixel, HDR, scan type, audio and subtitle tracks; `--exclude NAME` skips folders, `--cache FILE` re-probes only files whose path, size and mtime changed, so a rescan of a big library is cheap; the cache is the TSV itself, a header change invalidates it; on a NAS without ffprobe it can run inside a container that ships mediainfo, with `PROBE=mediainfo`) and `video/reencode.sh` (x265, resolution cap, language filter, E-AC-3
for lossless audio; remux only with `--codec copy`). Rules: portable bash 3.2,
no reference to any private setup, settings through options or a
`video.conf` built from `toolbox/video.conf.example`, input never modified,
output written to `<out>.part` then renamed after a duration check. Install
instructions and sizing facts live in `toolbox/README.md` and
`toolbox/video/README.md`: update them with the script. `video/dupes.sh` finds probable duplicate videos (duration clusters, frame hashes, loudness
curve; read-only TSV, `--cache`). `video/pipeline.sh` is the offline-tolerant version of `queue.sh` (stages fetch / encode / push with local state and an in/out folder); `video/bd-main.sh` finds the main stream of a Blu-ray folder; `video/encoded-name.sh` gives a re-encoded copy a file name that matches its real resolution and codecs; `video/retitle.sh` sets a file's container title to its file name, stream copy with mkv attachments kept (outputs of `reencode.sh` and `pipeline.sh` get an empty title); `video/bd-queue.sh` lists the extras of a Blu-ray folder for a queue and `video/mpls-chapters.py` rebuilds the disc chapters from the playlist (`reencode.sh --chapters`). `video/notify-queue.sh` shows a desktop notification per finished queue job (ids only). `video/queue.sh` runs `reencode.sh` jobs from a queue file for files on another
host (ssh): fetch, encode, push, state in `state.tsv`/`STATUS`, resumable; the
source is never modified. Not wired into
`seedbox` yet (no category or dashboard action for re-encoded files).

`upload/recheck.py` (Python, standard library) rechecks an upload kit right
before an upload session: a kit `.torrent` whose total size, or all of whose
video file sizes, belong to a torrent of the target tracker in qBittorrent
(announce host or save path part) is a dupe; with `--prowlarr-indexer` it also
searches the tracker by title and year (same size = dupe, same resolution
within 10 % = warn, the remux case) and stops searching at the first refused
query. Connection settings from the environment or the deployment config
folder (`--seedbox-config`, default `~/.config/seedbox`: `deploy.conf`
`*_CMD` secrets, `seedbox.toml` URLs). Read-only unless `--move-to`. Helpers tested in
`tests/test_toolbox_recheck.py`.

`upload/inject.py` (same helpers, imported from `recheck.py`) cross-seeds
hand-fetched tracker `.torrent` files: files matched by size against
complete qBittorrent files (small ones by name too), hardlinked over ssh under
the tracker's link folder in the torrent's layout, torrent added stopped,
rechecked, started only when nothing but its unmatched small files is left.
`--library-dir` also lists files on disk over ssh (GNU `find`, `#recycle` and
`@eaDir` skipped) for library files no torrent covers any more (their only
torrent removed): matched after qBittorrent's files, proven by the recheck.
`--fetch` gets a release by exact title through Prowlarr. Plan only without
`--apply`. Helpers tested in `tests/test_toolbox_inject.py`.

### CI and supply chain

- `ci.yml` (push to main, PRs, and called by `release.yml`): pre-commit (the
  same hooks as locally: syntax, ShellCheck, ruff, hadolint, actionlint,
  zizmor, unit tests), unit tests on Python 3.11 (floor) and 3.13 on the
  runner, then the image build, a `--version` smoke test and the unit tests
  inside the image (its exact Python and MediaInfo).
- Documentation-only pull requests: `tests`, `image` and `trivy` still run
  and report their required checks, but skip their heavy steps when
  `.github/scripts/docs_only.py` answers `docs_only=true`; `pre-commit`
  (unit tests included) always runs. Documentation is `docs/**` and any
  `*.md` outside `seedbox/` (copied into the image) and `tests/`; `LICENSE`
  is not (copied too). One other file, an empty or unreadable diff, or any
  event but `pull_request` runs everything. Pushes to `main` never skip: a
  newer push replaces a queued CI run, so a docs push could hide untested
  code, and code scanning compares PRs with the scan of `main`. When a test
  or the Dockerfile starts reading a documentation file, change `is_doc`.
- `release.yml`: a tag runs `ci.yml` first; no image is published if it
  fails. Permissions are granted per job (none at the top).
- `scan.yml`: Trivy, daily and on every push/PR. Job `trivy` scans the image
  built from the commit; job `published` scans the image of the latest
  release on ghcr.io (what is deployed) and fails on a fixable HIGH/CRITICAL
  CVE, which mails the maintainer. Results land in Security → code scanning
  (categories `container` and `published-image`).
- Pinning: actions by commit SHA with a `# vX` comment, the base image by
  digest. Dependabot (`.github/dependabot.yml`, 7-day cooldown) bumps both;
  a digest PR is an upstream rebuild with OS fixes. The Dockerfile also runs
  `apt-get upgrade`, so any rebuild picks up Debian fixes.
- Repository rulesets (GitHub settings, not in the repo): `main` cannot be
  deleted or force-pushed and needs `pre-commit`, `tests (3.11)`,
  `tests (3.13)`, `image` and `trivy` green (admins can bypass); `v*` tags
  cannot be deleted or moved. Actions must be pinned by SHA
  (`sha_pinning_required`). Renaming a CI job means updating the ruleset.
- Reviews: CodeRabbit (GitHub App), on demand below 10 stars
  (`@coderabbitai review` comment, free OSS quota), configured by
  `.coderabbit.yaml` (repo rules: no real tracker names, stdlib only,
  portable shell, least-privilege workflows). `coderabbit-trigger.yml`
  posts that comment once when a PR to `main` becomes ready (opened
  ready, marked ready, reopened; never on later pushes, so ask again by
  hand). It needs the secret `CODERABBIT_TRIGGER_TOKEN`: one
  fine-grained token of the owner, shared by the owner's public
  repositories that use the trigger ("Pull requests: read and write"
  only; owner's keychain service `github-coderabbit-trigger`, and
  KeePass), because CodeRabbit ignores a comment from
  `github-actions[bot]`. Without it the job only prints a notice, with
  an expired or revoked one a warning: it never fails. Drafts, forks
  and Dependabot PRs are skipped. Not a required check. The free tier
  allows about 1 review per hour (CodeRabbit's review footer): the
  allowance, like the chat-message limit, is shared by all the owner's
  repositories, and a request over it is dropped, not queued; ask again
  with `@coderabbitai review` after the time CodeRabbit gives.

## Runbooks

### Add a tracker

No code change. Private settings (aliases, colours) go in your own
`seedbox.toml`, never in this repository.

1. Add the indexer in Prowlarr (same query/grab limits as the others).
2. Add its Torznab URL to cross-seed's `config.js`, restart cross-seed, check
   its log says the configuration is valid.
3. Optional colour: `[trackers.colors] "<site domain>" = "purple"`.
4. Deploy or wait for the next collection (`Collect now` on the dashboard).
5. After the first cross-seed injections, check the warnings: "tracker X
   seeds N entries but is not in Prowlarr" means the announce domain differs
   from the site domain → add `[trackers.aliases] "<announce domain>" =
   "<site domain>"`.

Charts, chips, ratio tiles, "missing on" filters and checks follow the
Prowlarr list.

### Remove a tracker

Disable or delete the indexer in Prowlarr and remove it from cross-seed.
A disabled indexer leaves the "everywhere" target; its torrents still in
qBittorrent show as undeclared once the indexer is deleted.

To retire it for good:

1. cross-seed first, so its inject job cannot add a torrent back meanwhile:
   remove the Torznab URL (and its `blockList` hashes) from `config.js`,
   and its saved `.torrent` files (`[<type>][<indexer>]…`) from
   `cross-seeds/`: the inject job retries them every run. Restart, check
   "Your configuration is valid!".
2. Inventory its torrents (tracker URL via `torrents/trackers` per hash:
   stopped torrents report no `tracker`) and, per file, inode and link count.
   A torrent of another tracker may be saved in its link folder: leave it.
   A torrent that also announces to another tracker: remove only the
   retired tracker's URL from it, do not delete it.
3. Delete the other torrents with `deleteFiles=false` (link folder files
   share inodes with the library), then remove by hand only the files under
   its link folder that no remaining torrent uses, then the empty folders.
4. Delete the indexer in Prowlarr. Default colours follow Prowlarr id order:
   pin the others in `[trackers.colors]` to keep theirs.

### Cross-seed tracker .torrent files fetched by hand

Recurring: a tracker refuses an upload as a dupe of a release it has under
another name ("download it and cross-seed it"), or the operator grabs a batch
of `.torrent` files cross-seed has not injected (rate limits, `excludeOlder`).
Workstation side, with `toolbox/upload/inject.py` (details in
`toolbox/upload/README.md`):

1. Put the `.torrent` files in one private folder (they carry the passkey).
   A dupe named by the tracker can be fetched with `--fetch "<exact title>"
   --prowlarr-indexer <id> --fetch-dir <folder>`; if the tracker answers
   429 (download limit), download it by hand from its page instead.
2. Plan: `inject.py --tracker-dir <link folder name> --ssh <nas> --host-map
   <qbt prefix>=<host prefix> <folder>` (add `-v` to see each link). Every
   torrent must say `plan`; `nomatch` = not the same files (other size): do
   not inject, do not upload either. A `nomatch` whose file is still in the
   library but seeded by no torrent (e.g. its tracker was removed): re-plan
   with `--library-dir <qbt library folder>` (repeatable).
3. Apply: same command with `--apply --tsv run.tsv`, in the background for big
   packs (the recheck reads every byte). Result per torrent: `seeding` /
   `started` = done, `stopped` = recheck below 100 %, look at it in
   qBittorrent before starting anything, `ok` = was already there.
4. Re-run the same command after adding more files: present torrents are
   skipped.

Hardlinks land in the tracker's link folder (same filesystem as the library,
no extra space); trackers with hit & run rules then need their minimum seeding
time before any removal.

### Release

1. Bump `seedbox/__init__.py` and `SEEDBOX_VERSION` in `.env.example` (the
   quick start copies it), add the CHANGELOG entry.
2. `pre-commit run --all-files`, commit `Release X.Y.Z: …`, check the commit
   landed (subject, clean `git status`) before going on.
3. Push, then the annotated tag `vX.Y.Z` on that commit: it runs the CI
   checks, then builds the image (`.github/workflows/release.yml`). Tags cannot be deleted: a wrong
   tag means a new patch release.
   The same workflow prunes ghcr.io to the 5 latest tagged images
   (`prune-images` job): older versions stop being pullable, so keep
   `SEEDBOX_VERSION` of the deploy recent.
4. Once the image is built: `deploy/deploy.sh` (version read from the
   checkout), see [deployment.md](deployment.md).

### CVE in the deployed image

The `published` job of `scan.yml` fails (mail) or Security → code scanning
shows a `published-image` alert:

- fix in a Debian package: cut a patch release (the rebuild runs
  `apt-get upgrade`) and deploy it;
- fix in the base image itself (Python): merge the pending Dependabot
  digest PR, or if there is none yet, update the `FROM` digest by hand
  (`docker buildx imagetools inspect python:<tag>`), then cut the patch
  release. Unfixed CVEs are
ignored by the scan (`ignore-unfixed`).
