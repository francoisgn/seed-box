# FAQ and known limits

## Questions

**Why match by inode rather than by name?**
With cross-seed or any hardlink setup, the file seeded by qBittorrent and the
file in the organised library are the same data on disk. An entry stays
recognised after being renamed or moved. See
[how it works](how-it-works.md#matching-by-inode).

**Everything shows "on disk, not seeded" although qBittorrent seeds it.**
seedbox must see the library and the torrent data on the same filesystem as
qBittorrent, otherwise inodes cannot match: mount their common parent and map
the paths qBittorrent reports with `[qbittorrent.path_map]`. `seedbox check`
tests the path mapping ([installation](installation.md#filesystem-constraint)).

**Is Prowlarr required?**
No. Without it, seedbox still matches the library to qBittorrent; Prowlarr
adds which trackers exist, whether they are enabled or failing, and the
indexers used by release matching and tracker checks.

**Is the TMDB key required?**
No. It is free and optional: without it, the title parsed from the file name
is searched ([releases](releases.md#release-matching)).

**Can seedbox delete my files?**
Only through a removal action, and only when the request asks for it. Then
files are deleted only for a torrent in the cross-seed link category or whose content path has a
link-folder name (such as `.cross-seed`) as any of its components, or whose content sits under `transient_dir`, and
only when no torrent outside the removal has exactly the same content path (the check compares paths, not
nested folders). A library file stays out of reach only if `transient_dir` and the library roots are kept apart
(neither inside the other), no library folder is named like a link folder, and no library torrent is in the link
category. The orphan cleanup only touches the cross-seed link folders. Actions are off unless
`[service] actions = true` (or `SEEDBOX_ACTIONS=true`).

**Can I expose the dashboard on the internet?**
It has no authentication: keep it on the LAN or behind a reverse proxy with
auth ([security](installation.md#security)).

**Every torrent of one tracker answers 404.**
That means its announce URL changed; those torrents are not flagged as
deleted by the tracker.

**The coverage curve is empty.**
It appears from the second run. The seeded-entries chart is rebuilt from the
torrents' add dates, so it is there from the first run.

## Known limits

- 🟠 An orphan may simply not have been searched by cross-seed yet.
- 🟠 A folder holding both media files and sub-folders of other content is one entry.
- 🟠 Torrents whose files are missing from disk are matched by path only.
- 🟠 Two library entries hardlinked to each other count once (first one wins).
