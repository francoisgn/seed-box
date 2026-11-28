# Plex

Two optional, independent features: a Plex page in the dashboard, and
physical discs shown in Plex as placeholder videos.

## Plex page

With `[plex] url` set (optional), a third page, `plex.html`, reads Plex's own
API. Plex and seedbox see the media under the same `/media` paths, so every
film Plex plays is matched to the library entry that holds it.

- **Libraries**: size on disk, films or series and episodes, watched, last
  scan, unmatched items, missing files, per library and in all (how much a
  library takes, at a glance), plus what is started and not finished;
- **Playback**: what plays now, on which player, Direct Play or transcode and
  the bitrate, next to the disk load at the same moment and qBittorrent's
  upload; Plex streams are sampled with the system metrics, so the charts
  show over days whether the disks keep up;
- **Never watched**: films never played, biggest first, with their seeding
  status and trackers: the list for the next purge;
- **Transcoding risks** per player (PS5, Apple TV 4K): AVI/XviD, AV1, TrueHD
  and DTS (first audio track), PGS/ASS subtitles, Dolby Vision profiles 5 and 7.
  A NAS that cannot transcode 4K plays those better on the other player.
  Audio and subtitle tracks are read in the background, once per film;
- **Recently added** and the **server**: version, update available,
  maintenance window and tasks, scans running, and with Plex's config folder
  mounted, the size of its database, metadata and thumbnails.

The token comes from `[plex] token` / `SEEDBOX_PLEX_TOKEN`, or from Plex's
`Preferences.xml` when its config folder is mounted read-only (`PLEX_CONFIG_DIR`).

## Physical discs in Plex

Discs you own (Blu-ray, DVD) can sit in Plex next to the files: one short
placeholder video per disc, in a Plex movie library kept for them. Plex
matches the film from the folder name, so the library shows the real poster
and summary, collections and playlists can include the disc, and playing it
shows the clip: time to put the disc in.

`seedbox disc` runs on your computer (not in the container), with `ffmpeg`,
`yt-dlp` for clips, and SSH access to the host holding the folder:

```sh
python3 -m seedbox disc add "Some Film" 1999                 # search "<title> <year> opening scene", pick a clip
python3 -m seedbox disc add "Some Film" 1999 --url URL --start 12 --length 90
python3 -m seedbox disc add "Some Film" 2001 --edition 4K --collection "Some Saga"
python3 -m seedbox disc add "Some Film" 1999 --card          # no clip: a black card with the title
python3 -m seedbox disc list
python3 -m seedbox disc playlist "Some Saga" --dry-run   # (re)build a playlist from [[physical.playlists]]
```

Each disc becomes `<dir>/Some Film (1999)/Some Film (1999).mkv` (H.264 +
AAC, plays everywhere without transcoding; `--edition` adds Plex's
`{edition-…}` tag). Then Plex scans that folder, the matched title is shown
(check it is the right film) and the item is tagged with the collections.
`--dry-run` shows the chosen clip and changes nothing; an existing disc is
kept unless `--force`. The card is a subtitle over a black screen: ffmpeg
builds without `drawtext` work.

### Settings

`[physical]` in the same TOML file (default
`~/.config/seedbox/seedbox.toml` or `$SEEDBOX_CONFIG`), plus `[plex] url`:

| Key | Meaning |
|---|---|
| `host` | SSH alias of the host holding the folder (empty: a local folder) |
| `dir` | the folder of the physical-disc library, on that host |
| `plex_dir` | the same folder as Plex sees it (default: `dir`) |
| `plex_token_cmd` | shell command printing the Plex token (else `[plex] token`, `SEEDBOX_PLEX_TOKEN`) |
| `length`, `search_suffix`, `card_text`, `collection` | seconds kept (150), search words after the year, card line, collection for every disc |

Keep that folder out of `[library] roots` and of cross-seed's data dirs:
placeholders are not media to seed.

### Playlists across libraries

A saga in story order, films and episodes mixed, discs included: each
`[[physical.playlists]]` has a `title` and `steps`, `"movie: Title"` or
`"show: Title | 1,2"` (seasons; specials never). A step is looked up in every
Plex library of its kind by displayed or original title (exact first, else the
shortest title containing it); steps not in Plex yet are listed and skipped.
`seedbox disc playlist "Some Saga"` replaces the playlist of that title: rerun
it after adding a disc or a season.

```toml
[[physical.playlists]]
title = "Some Saga in order"
steps = ["show: Some Prequel Show", "movie: Some Film", "show: Some Show | 1,2", "movie: Some Film Returns"]
```
