# seedbox documentation

Start with the [project README](../README.md) for the pitch and the quick
start.

## Using seedbox

| Doc | Content |
|---|---|
| [installation.md](installation.md) | deploy script, compose by hand, without a container, filesystem constraint, security |
| [deployment.md](deployment.md) | `deploy/deploy.sh` in depth: what lives where, host requirements, options, upgrade and rollback |
| [configuration.md](configuration.md) | config file lookup, every key and environment variable, secrets |
| [how-it-works.md](how-it-works.md) | matching by inode, entries and statuses, trackers, diagnosis and fixes, live panels, output files |
| [releases.md](releases.md) | release matching, creating a `.torrent` and `.nfo`, checks against a tracker, upload API, `seedbox make` |
| [plex.md](plex.md) | Plex page, physical discs, playlists across libraries |
| [faq.md](faq.md) | common questions and known limits |

## Working on seedbox

| Doc | Content |
|---|---|
| [internals.md](internals.md) | data flow, modules, mechanisms and where they live, runbooks (add a tracker, release). Read first before touching the code |
| [../CONTRIBUTING.md](../CONTRIBUTING.md) | permission to contribute, conventions, no real tracker or release names |
| [../SECURITY.md](../SECURITY.md) | private vulnerability reporting |
| [../CHANGELOG.md](../CHANGELOG.md) | release notes |
| [../toolbox/README.md](../toolbox/README.md) | workstation helpers (video inspection, re-encoding) |

The functional and architecture diagrams and their sources live in
[diagrams/](diagrams/README.md), the other images in [assets/](assets/).
