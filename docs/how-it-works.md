# How it works

What the dashboard shows, how it decides, and what it can fix. Setup is in
[installation.md](installation.md), settings in
[configuration.md](configuration.md), code-level detail in
[internals.md](internals.md).

## Matching by inode

Torrents are matched to library entries **by inode**, not by name or path.
With cross-seed or any hardlink setup, the file seeded by the client and the
file in the organised library are the same data on disk:

```
/media/movies/Some.Collection/Some.Entry/file.mkv   <- library
          | same inode (hardlink)
/media/downloads/.cross-seed/tracker-a/Other.Name/x.mkv   <- seeded by qBittorrent
```

An entry stays recognised after being renamed or moved. The torrent file list
comes from the qBittorrent API, so a torrent only claims its own files.

## Entries and statuses

An **entry** is one work as stored: a film file (with its sidecars and
CD1/CD2 parts) when films sit side by side in a folder (`downloads`,
`unsorted`…), a folder when it holds one film with extras, a season, or a
numbered collection (`Anime-A - 001…`). Grouping folders are walked through.

| Status | Meaning |
|---|---|
| 🟢 seeded everywhere | on every enabled Prowlarr tracker |
| 🔵 partially seeded | on some trackers |
| 🟠 downloading | torrents exist but none is at 100 % |
| ⚪ on disk, not seeded | no torrent at all |

## Trackers

For trackers, announce hosts (qBittorrent) and indexer URLs (Prowlarr) are
reduced to their domain and merged. The dashboard flags:

- 🟠 a tracker in Prowlarr that seeds nothing from the library,
- 🟠 a tracker seeding content but missing from Prowlarr (cross-seed will not search it),
- 🔴 a tracker Prowlarr disabled after errors,
- per entry, **"missing on tracker X"**: content you could still share there.
  In the library, one chip per declared tracker (each tracker keeps one
  colour everywhere): the selected trackers must seed the entry, the others
  must not. All but one selected: what that tracker misses and all the
  others have.

## Diagnosis and fixes

| Issue | Cause | Fix from the dashboard |
|---|---|---|
| Same file, same tracker | a tracker holds several uploads of one release; cross-seed injects each | remove the extras, the most seeded complete one is kept |
| Several versions | same title and year, different files (1080p and 2160p, or in two folders) | pick one; the other has a move or `rm` hint |
| Episodes twice | same episode number twice in a season folder | by hand |
| Failed match | cross-seed partial match stopped at 0 %: the data did not verify | recheck, or remove |
| Stopped | a torrent neither seeds nor downloads | start, recheck |
| Missing extras | a cross-seed match waits for a `.nfo`/`.jpg` nobody seeds (files stay `.!qB`), each on pieces of its own | skip them (file priority 0) |
| Never finishes | a cross-seed match short of 100 %: the extras it lacks share a piece with the video (skipping them changes nothing), or pieces of the video itself are missing, and no seeder for `dead_partial_days` (7 by default). It seeds nothing | remove them all in one click (link files deleted, library kept), then paste the copied `infoHash:` lines into cross-seed's `blockList` so it does not inject them again |
| Video differs | a cross-seed match whose video, hardlinked to the library, fails some pieces: the release differs from your file, and finishing it would rewrite the library file through the hardlink | remove it, then block its infohash in cross-seed |
| Lone film | the only film of a grouping folder: fine while moving, not as a lasting state | move it |
| Category | torrent not in the category of its folder, cross-seed link without the link category, finished download still in the transient folder | set the matching category, or apply the category folder (qBittorrent moves it) |
| Outside declared trackers | tracker unknown to Prowlarr (public, one-off) | clean it when done |
| Extra trackers | a torrent of a declared tracker that also announces to trackers Prowlarr does not know (public trackers shipped in the `.torrent`): it announces to destinations you never configured, exposing the torrent and your IP | strip them: announces stay limited to your declared trackers |
| Outside the library | torrent matched to no entry: library copy deleted (only cross-seed links left), other share, missing files. Unfinished downloads in `transient_dir` are the download queue: only counted, not listed | shown with the reason |
| Deleted by the tracker | the tracker answers "unregistered" or 404 for this torrent (a 404 on every torrent of a tracker means its announce URL changed, and is not flagged) | remove them all in one click |
| Unreadable file | a media file nobody can read (mode 000): its torrents look fine until a peer asks, then fail with `file_open` | `seedbox check` lists them; `chmod a+r` |

Moves go through qBittorrent (`setLocation`), one at a time on its side, so
torrents follow their files and cross-seed hardlinks stay valid. A removal deletes files only when the request asks for it. Then
files are deleted only for a torrent in the cross-seed link category or whose content path has a
link-folder name (such as `.cross-seed`) as any of its components, or whose content sits under `transient_dir`, and
only when no torrent outside the removal has exactly the same content path (the check compares paths, not
nested folders). A library file stays out of reach only if `transient_dir` and the library roots are kept apart
(neither inside the other), no library folder is named like a link folder, and no library torrent is in the link
category. The orphan cleanup only touches the cross-seed link folders.

Actions are off unless `[service] actions = true`; see
[installation.md](installation.md#security) for how they are protected.

## Live panels

Served by `seedbox run`, the dashboard also shows:

- **qBittorrent activity**: queued moves and removals with their progress,
  rechecks (running, waiting their turn) and bytes left to read, the disk I/O
  queue and the torrents causing it, latest warnings and errors from its log,
  busy torrents, jobs sent from the dashboard (the 60 most recent, more
  while more are still open);
- **system**: CPU and IO wait, busiest disk, memory, transfer, volume usage,
  sampled every 5 minutes from `/proc` (host-wide in a container) and one light
  qBittorrent call, kept 14 days in `metrics.jsonl`;
- **seeded entries over time**, per tracker and stacked, rebuilt from the
  torrents' add dates, so the trend is there from the first run.

Auto refresh reloads live panels and metrics every 90 s. The search box of
the Library section filters entries by name, folder or tracker.

`seedbox status` (`docker compose exec seedbox seedbox status` in a container)
prints what qBittorrent is busy with.

## Output

Written to `output.dir` (`/data` by default):

| File | Content |
|---|---|
| `index.html` | the dashboard, works offline |
| `inventory.csv` | current state, one line per entry |
| `history.csv` | one line per run: coverage, sizes, upload |
| `history-trackers.csv` | one line per run and tracker |
| `snapshot.json` | everything above, for other tools |
| `jobs.json` | actions sent from the dashboard and their status |
| `created/` | the last `.torrent` files created for upload (passkey inside, not served as files) |
| `metrics.jsonl` | host and qBittorrent samples |
| `uploads.jsonl` | upload API answers: name, size, infohash, code, torrent id |

The coverage curve appears from the second run. Files written by the release
tools (`checks.json`, `review/`) are described in [releases.md](releases.md).

What seedbox cannot tell: [known limits](faq.md#known-limits).
