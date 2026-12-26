# Last.fm MPRIS2 Scrobbler: Documentation

A small Linux daemon that watches your media players over D-Bus (MPRIS2) and scrobbles the music you play to Last.fm. It runs quietly as a systemd user service and shows no desktop notifications.

- [Installation](#installation)
- [Authentication](#authentication)
- [Running as a service](#running-as-a-service)
- [Command reference](#command-reference)
- [Configuration](#configuration)
- [What gets scrobbled](#what-gets-scrobbled)
- [Offline queue](#offline-queue)
- [Files on disk](#files-on-disk)
- [Architecture](#architecture)
- [Development](#development)
- [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations)

## Installation

You need Linux with a D-Bus session, Python 3.8 or newer, and a player that supports MPRIS2 (Spotify, VLC, Strawberry, Firefox, Chromium and many others). systemd is only needed for the background service.

On Debian or Ubuntu:

```bash
sudo apt install python3-venv python3-dbus python3-gi

git clone https://github.com/rsresta07/lastfm-mpris2-scrobbler.git
cd lastfm-mpris2-scrobbler
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -e .
```

`--system-site-packages` lets the virtual environment use the system's D-Bus and GLib bindings. Without it, pip has to compile them.

The commands below assume the environment is active (`source .venv/bin/activate`). Otherwise, use `.venv/bin/lastfm-scrobbler`.

## Authentication

1. Create a free API account at <https://www.last.fm/api/account/create> and note the API key and shared secret.
2. Run the setup wizard:

   ```bash
   lastfm-scrobbler setup
   ```

3. Choose how to sign in:

   | Option | What happens |
   |---|---|
   | 1. Web browser (recommended) | You approve access on Last.fm. No password is entered here. |
   | 2. Username and password | The password is exchanged for a session key and is not saved. |
   | 3. Manual session key | You paste a session key you already have. |

4. The wizard saves your credentials, checks them, and offers to install the service.

Check the result at any time with `lastfm-scrobbler test`.

### The `.env` file

Credentials are stored in `.env`, readable only by you and ignored by git. See [.env.example](.env.example) for a template.

| Variable | Purpose |
|---|---|
| `LASTFM_API_KEY` | API key |
| `LASTFM_API_SECRET` | Shared secret |
| `LASTFM_SESSION_KEY` | Permanent session key, written by setup |
| `LASTFM_USERNAME` | Your Last.fm username |
| `LASTFM_AUTH_TOKEN` | One-time token, only used by `finish_auth.py` |

Values are looked up in this order: real environment variables, then `.env`, then credentials left in `config.json` by older versions. Older credentials move to `.env` the next time you run setup.

### Finishing web sign-in by hand

If you already have a web auth token that you approved on Last.fm, `finish_auth.py` exchanges it for a session key. It needs the API key and secret in `.env`, and **it also installs and starts the service**.

```bash
python finish_auth.py YOUR_TOKEN
```

Without an argument it uses `LASTFM_AUTH_TOKEN`.

## Running as a service

```bash
lastfm-scrobbler service install     # create, enable and start
lastfm-scrobbler service status
lastfm-scrobbler service logs -f     # follow the log
lastfm-scrobbler service restart     # needed after changing .env or config.json
lastfm-scrobbler service stop
lastfm-scrobbler service uninstall
```

The service starts when you log in and restarts after a failure. It points at the environment it was installed from, so run `service install` again if you move the project.

To run in a terminal instead, use `lastfm-scrobbler run` and stop it with Ctrl+C. Don't run both at once, or tracks will be scrobbled twice.

## Command reference

Put `-v` before the command for debug logging in `run`, as in `lastfm-scrobbler -v run`.

| Command | Description |
|---|---|
| `setup` (or `auth`) | Enter credentials and sign in |
| `run` | Run the daemon in the foreground |
| `status` | Show the connection, queue size, detected players and current track |
| `service ACTION` | `install`, `uninstall`, `start`, `stop`, `restart`, `status` or `logs` |
| `service install --no-start` | Install and enable without starting now |
| `service logs -f -n 100` | Follow the log, starting with the last 100 lines |
| `queue list` | Show up to 50 waiting scrobbles |
| `queue flush` | Submit up to 50 waiting scrobbles now |
| `queue clear` | Delete all waiting scrobbles |
| `test` | Check the credentials |
| `test --now-playing --artist A --title T` | Also send a test "Now Playing" to your profile |

## Configuration

Settings are in `~/.config/lastfm-mpris2-scrobbler/config.json`. Setup creates the file; anything you leave out uses the default. Restart the service after a change.

| Setting | Default | Description |
|---|---|---|
| `music_only` | `true` | Skip videos and podcasts |
| `player_whitelist` | `[]` | If not empty, only use players whose name contains one of these |
| `player_blacklist` | `["plasma-browser-integration"]` | Never use players whose name contains one of these |
| `min_duration_seconds` | `30` | Skip tracks shorter than this |
| `scrobble_percent` | `0.5` | Share of the track you must hear |
| `scrobble_max_seconds` | `240` | Listening time that is always enough |
| `clean_metadata` | `true` | Remove text such as "(Official Video)" from titles |

Name matching ignores case, and the blacklist wins over the whitelist. For example, to use only Spotify and Strawberry:

```json
{
  "player_whitelist": ["spotify", "strawberry"]
}
```

Older versions had `notifications` and `poll_interval`. Both are gone and are ignored if present.

## What gets scrobbled

A track needs an artist and a title. "Now Playing" is sent when it starts, and it is scrobbled once you have heard half of it or 4 minutes, whichever comes first, but never less than 30 seconds. Paused time doesn't count. If the player doesn't report a length, 4 minutes are required.

### Music only

MPRIS doesn't say whether something is music, so `music_only` relies on these rules:

| Source | Skipped | Scrobbled |
|---|---|---|
| Browsers | Anything without an album, including YouTube music videos | Tracks with an album, or from a known site such as YouTube Music, SoundCloud or Bandcamp |
| Spotify | Podcast episodes | Songs |
| Other players | Video files (`.mp4`, `.mkv`, `.webm` and similar) | Everything else |

`lastfm-scrobbler status` marks skipped players as "Ignored: not music".

### Several players at once

The first one that is playing an accepted track is used. If none is playing, a paused one is tracked.

### Title clean-up

If the artist is missing or generic (such as "YouTube"), a title like `Artist - Title` is split into both parts. With `clean_metadata` on, tags like `[Official Music Video]`, `(Lyrics)` and `(4K)`, and anything after a `|`, are removed from the title.

## Offline queue

If a scrobble can't be sent, it is saved in a local SQLite database. The daemon retries at startup, after each successful scrobble and about every two minutes, sending up to 50 at a time. Entries older than 14 days are deleted, because Last.fm rejects them.

## Files on disk

| Path | Contents |
|---|---|
| `.env` in the project folder | Credentials |
| `~/.config/lastfm-mpris2-scrobbler/.env` | Credentials, if installed without the source folder |
| `~/.config/lastfm-mpris2-scrobbler/config.json` | Settings |
| `~/.local/share/lastfm-mpris2-scrobbler/offline_queue.db` | Waiting scrobbles |
| `~/.config/systemd/user/lastfm-mpris2-scrobbler.service` | Service file |

`XDG_CONFIG_HOME` and `XDG_DATA_HOME` are respected.

## Architecture

```mermaid
flowchart LR
    P[Media players] -- D-Bus signals --> M[mpris.py]
    M -- current track --> D[daemon.py]
    C[cleaner.py] --> M
    D -- now playing, scrobble --> L[lastfm.py]
    L --> API[Last.fm API]
    L -- on failure --> Q[(queue.py: SQLite)]
    Q -- retry --> L
```

| Module | Responsibility |
|---|---|
| [cli.py](lastfm_scrobbler/cli.py) | Commands and the setup wizard |
| [config.py](lastfm_scrobbler/config.py) | Settings and `.env` credentials |
| [daemon.py](lastfm_scrobbler/daemon.py) | Listening time, scrobble decisions and scheduling |
| [mpris.py](lastfm_scrobbler/mpris.py) | Finds players, reads tracks, applies player and music filters |
| [cleaner.py](lastfm_scrobbler/cleaner.py) | Artist and title clean-up |
| [lastfm.py](lastfm_scrobbler/lastfm.py) | Last.fm calls and queue submission |
| [queue.py](lastfm_scrobbler/queue.py) | Offline storage |
| [service.py](lastfm_scrobbler/service.py) | systemd user service |

The daemon sleeps until something happens:

- **Player signals** trigger an update. Signals within 250 ms are handled together, because players often send several per track change.
- **A timer** wakes it at the moment the current track qualifies for scrobbling.
- **A fallback check** every 15 seconds covers players that don't send signals, and retries the queue.

Each update reads all of a player's properties in one D-Bus call, with a 2-second timeout so a frozen player can't block the daemon for long.

## Development

```bash
.venv/bin/python -m unittest discover tests
```

The MPRIS integration test starts a fake player, so it needs a D-Bus session. Without a desktop session, use:

```bash
dbus-run-session -- .venv/bin/python -m unittest discover tests
```

No test contacts Last.fm.

## Troubleshooting

| Problem | What to try |
|---|---|
| "Last.fm is not configured" | Run `lastfm-scrobbler setup`. |
| Nothing is scrobbled | Run `lastfm-scrobbler status` and check the player is listed as "Allowed", then look at `service logs`. |
| A player is missing from `status` | It may not support MPRIS2, or needs a plugin or setting to enable it. |
| Music in the browser is ignored | The page probably reports no album. Set `music_only` to `false` to allow it, along with other browser media. |
| A change has no effect | Run `lastfm-scrobbler service restart`. |
| `No module named 'dbus'` or `'gi'` | Install the system packages and recreate the environment with `--system-site-packages`. |
| Scrobbles pile up in the queue | Run `lastfm-scrobbler test`, then `queue list` to see the last error. |
| Tracks are scrobbled twice | Stop any second copy, and disable the player's own Last.fm integration. |

## Known limitations

- A song on repeat is scrobbled once, until a different track plays.
- YouTube music videos are skipped while `music_only` is on.
- Changes to `.env` and `config.json` are only read at startup.
