# Releases: match, create, check, upload

Tools that work on releases rather than on torrents already seeded: find a
release a tracker has under another name, build a `.torrent` and `.nfo` for a
tracker an entry is missing on, check that tracker first, and send through an
upload API. Dashboard actions need `[service] actions = true`
([configuration.md](configuration.md)).

## Release matching

cross-seed searches by name. A file renamed on disk, or a film released under
its French title and stored under its English one, stays "absent" everywhere
although the tracker has it. **Find on trackers** (in an entry's detail, with
actions enabled) searches the other way:

1. **Search**: every title TMDB knows the film under (French, English,
   original) with its year, plus its IMDb id where the indexer supports it, on
   each Prowlarr indexer. Some indexers return 50 results at most, fewer than a
   popular title has releases: title + year + release group, then + resolution,
   are searched first. A result of **exactly the file's size** is a candidate;
   the TMDB id can be given when the name is too far off.
2. **Verify**: fetch the candidate's `.torrent` and hash a sample of its pieces
   from the local file. Same SHA-1, same bytes: the release is proven, whatever
   the file is called.
3. **Apply**, as a background job:
   - **inject**: add the torrent to qBittorrent, stopped, pointing at the library
     file; start it only if the recheck confirms 100 % (nothing is ever
     downloaded into the library);
   - **rename**: rename the library file to the release name (suggestions: the
     torrent's own file name first, then the other trackers' spellings) through
     qBittorrent, the other torrents on that file following; sidecars (`.srt`,
     `.nfo`) get a ready-to-run `mv` script.

`seedbox match "part of the name" [--tmdb ID] [--verify]` does steps 1 and 2 from
the command line. A TMDB API key (free) is optional: without it, the title
parsed from the file name is searched.

## Creating a .torrent for a tracker

An entry missing on a declared tracker can be uploaded there: **Create a
.torrent for** (in its detail, with actions enabled, one button per tracker it
is missing on) builds the `.torrent` on the server, where the files are. Only
the `.torrent` goes to the tracker; the data leaves by seeding.

- **Announce URL**: taken from a torrent of that tracker already in qBittorrent
  (passkey included), nothing to configure. The `source` field is copied from
  that tracker's `.torrent` files when they have one.
- **Content**: the film file alone (sidecars stay out), or the whole folder of a
  season or a film with extras, NAS metadata (`@eaDir`, dot files) left out.
  Private flag set, piece size from the total size (256 KiB to 16 MiB).
- **Release form and `.nfo`**: before creating, a form shows what the upload
  form of the tracker asks for, prefilled from the release name (title, year,
  language, source, group) and from [MediaInfo](https://mediaarea.net/MediaInfo)
  (resolution, video and audio codecs, channels, bit depth, HDR / Dolby
  Vision; the audio tracks give the language when the name does not).
  Title, year, language, resolution and codecs are mandatory: fill in what is
  missing. The `.nfo` (these fields, the audio and subtitle tracks, then the
  full MediaInfo report) comes beside the `.torrent`, not inside it.
- **Hashing** reads every byte once, as a background job, one entry at a time.
  A creation still queued can be cancelled from the jobs list; a restart of
  seedbox stops the queue (those jobs show as failed, start them again).
- The page **downloads the `.torrent` and the `.nfo` as soon as they are
  ready**. Upload it to the tracker by hand, then **Seed** it from Activity,
  jobs: the torrent is added to qBittorrent on the library files, hash check
  skipped. If the tracker hands back another `.torrent` (a dupe, a rewritten
  one), add that one to qBittorrent instead.

A copy stays in `<output>/created/` for the Seed button, owner-only: it holds
the passkey, so the dashboard serves it only through its API, actions enabled.
At most `output.created_max` (10) are kept: the next one replaces the oldest, or
delete them from the jobs list once uploaded.

## Checks against a tracker

Before creating or uploading a film for a tracker it is missing on, the
library checks it there (**Check on** a tracker, from the selection bar or an
entry's detail), on every tracker with a Prowlarr indexer:

- targeted searches on that tracker through Prowlarr (title + year + group,
  + resolution, then title + year): a release of the same size (±1 %) or the
  same group and resolution blocks it; a tracker answering nothing at all
  (down, rate limited) gives "search failed", never "clear";
- MediaInfo against the name: a language, resolution or codec the file does
  not have blocks it (a name says what the file holds); spaces, a missing year
  or resolution are pointed out;
- TMDB: the film the tracker should identify from the name, with its link;
- a release the tracker already has: **Verify** it against the local file and
  **Inject** it ([release matching](#release-matching)), or **Keep for
  review**: its `.torrent` goes to `<output>/review/` with a JSON of the local
  entry (paths, files on disk, files in the torrent), to be matched by hand.

Results are kept in `<output>/checks.json`, by file and tracker, across
restarts and collections: a column and filter chips in the library show them,
with resolution and language chips.

## Upload API

A tracker with an upload API (`.torrent` and `.nfo` sent over HTTPS, the
release page built by the tracker) gets an **Upload** section on the library
page once `[upload]` names it. seedbox knows no tracker: `[upload.api]`
describes that tracker's API as its documentation does (paths, headers, form
fields, answer codes, limits; see [`seedbox.example.toml`](../seedbox.example.toml)),
with placeholders such as `{tmdb_id}` or `{year}` for values taken from the
film. The section shows the API's answer to the probe and the torrents kept
for review.

**Send**, films checked on that tracker only, one at a time: the `.torrent`
and `.nfo` are created as above, sent, and on acceptance the same torrent is
seeded from the library file. Answers marked for review stop there and are
never retried; the rate limit and `Retry-After` are respected; each answer is
logged in `uploads.jsonl`.

The `.nfo` opens with a drawing of the seedbox mascot watering seedlings and
"automated through seedbox" (no link), then the release, its fields, its
video, audio and subtitle tracks, and MediaInfo's full report; the drawing
goes if the tracker's size limit requires it, and the text never holds a path
of the machine.

The passkey goes only in the configured headers: taken from the tracker's
announce URL in qBittorrent (or `SEEDBOX_UPLOAD_PASSKEY`), never in a URL, a
form field, a log or the page. Sending stays off (`[upload] send = false`)
until the tracker approved the account and you checked its upload rules; the
page shows the API's answer to the probe.

## .torrent and .nfo for a folder outside the library

`seedbox make` needs no config and never touches the library or qBittorrent:
it hashes any file or folder into a private `.torrent` and writes the same
`.nfo` as the dashboard (needs `mediainfo`). The announce URL carries your
passkey: pass it by option or environment, never commit it.

```sh
export SEEDBOX_ANNOUNCE='https://tracker.example/PASSKEY/announce' SEEDBOX_SOURCE=EXAMPLE
python3 -m seedbox make --each /path/to/sources --out ~/torrents   # one per child
python3 -m seedbox make "/path/to/Some Film (1999)" --set language=MULTI
```

For several trackers, hash once with `--trackers FILE` (lines
`label<TAB>announce<TAB>source`, keep it private): one
`<name>.<label>.torrent` each.

Outputs (`<name>.torrent`, `<name>.nfo`, mode 600) go to `--out`, never into
the source folder. Missing mandatory `.nfo` fields are reported; fill them
with `--set KEY=VALUE`.
