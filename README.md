# Last.fm Scrobbler (MPRIS2)

A lightweight, robust command-line and systemd user daemon built with Python (`pylast` and `dbus-python`) to scrobble tracks via MPRIS2 on Linux.

Compatible with any MPRIS2-compliant player: **Spotify, VLC, MPV, Rhythmbox, Strawberry, Clementine, Audacious, Amberol, Lollypop, Cider, Firefox, Chromium**, etc.

---

## Features

- **Standard Last.fm Scrobbling Logic**:
  - Sends immediate **Now Playing** status when a track starts or changes.
  - Scrobbles only when at least **50% of the track** or **4 minutes (240s)** have elapsed (whichever comes first).
  - Filters out tracks shorter than 30 seconds (per Last.fm specification).
  - Freezes elapsed playback time when paused; resets on skip.
- **Smart Metadata Cleaning**:
  - Automatically strips YouTube / music video tags like `(Official Video)`, `[Official Music Video]`, `(Lyrics)`, `(4K)`, `(Audio)`.
  - Splits `"Artist - Title"` when played through players that only report title metadata.
- **Offline Resilient Queue**:
  - Uses an SQLite local queue (`~/.local/share/lastfm-mpris2-scrobbler/offline_queue.db`).
  - If network connection drops or Last.fm API errors out, scrobbles are safely cached and automatically submitted in batches when online.
- **Music Only**:
  - Skips videos and podcasts by default (see `music_only`).
- **Systemd User Daemon**:
  - Can run continuously as a background service managed by `systemd --user`.
  - Auto-restarts on failure, starts on user login.
- **Security & OAuth**:
  - Supports Web Browser Authorization (token exchange for permanent session key) so your Last.fm password is **never stored**.

---

For full installation steps, every setting, architecture and troubleshooting, see [DOCUMENTATION.md](DOCUMENTATION.md).

## Installation & Setup

### 1. Get Free Last.fm API Credentials
Last.fm requires a free API key for applications:
1. Go to **[https://www.last.fm/api/account/create](https://www.last.fm/api/account/create)**.
2. Fill in **Application name** (e.g. `My Linux Scrobbler`) and **Description**.
3. Submit to immediately get your **API Key** and **Shared Secret**.

### 2. Quick Setup

Run the interactive setup wizard:

```bash
lastfm-scrobbler setup
```

The wizard will:
1. Prompt for your API Key and Secret.
2. Open Last.fm in your browser to grant authorization (or authenticate via username/password).
3. Save your credentials to `.env` in the project folder.
4. Optionally install and start the systemd user service immediately.

---

## CLI Usage

### Check Status & Active Players
Inspect current playback, MPRIS player states, and scrobble progress:
```bash
lastfm-scrobbler status
```

### Run in Foreground (Terminal Mode)
```bash
lastfm-scrobbler run
```
To enable verbose debugging logs:
```bash
lastfm-scrobbler -v run
```

### Systemd Background Service Management
```bash
# Install and enable the background daemon
lastfm-scrobbler service install

# Check service status
lastfm-scrobbler service status

# View live daemon logs
lastfm-scrobbler service logs -f

# Start, stop, or restart
lastfm-scrobbler service restart
lastfm-scrobbler service stop

# Uninstall service
lastfm-scrobbler service uninstall
```

### Offline Queue Management
```bash
# View pending offline scrobbles
lastfm-scrobbler queue list

# Manually flush the queue
lastfm-scrobbler queue flush

# Clear the queue
lastfm-scrobbler queue clear
```

### Test Connection & Now Playing
```bash
# Verify connection to Last.fm
lastfm-scrobbler test

# Send a test "Now Playing" status to your Last.fm profile
lastfm-scrobbler test --now-playing --artist "Pink Floyd" --title "Comfortably Numb"
```

---

## Credentials (`.env`)

API keys are kept in a git-ignored `.env` file in the project folder. The setup wizard writes it for you, or you can create it yourself:

```bash
cp .env.example .env
chmod 600 .env
```

```ini
LASTFM_API_KEY=your_api_key
LASTFM_API_SECRET=your_api_secret
LASTFM_SESSION_KEY=your_session_key
LASTFM_USERNAME=your_username
```

If the package is not running from a source checkout, the file is `~/.config/lastfm-mpris2-scrobbler/.env`. Real environment variables with the same names override `.env`. Credentials in an older `config.json` still work and move to `.env` the next time you run setup.

---

## Configuration (`config.json`)

The configuration file is located at `~/.config/lastfm-mpris2-scrobbler/config.json`:

```json
{
  "player_whitelist": [],
  "player_blacklist": [
    "plasma-browser-integration"
  ],
  "min_duration_seconds": 30,
  "scrobble_percent": 0.5,
  "scrobble_max_seconds": 240,
  "music_only": true,
  "clean_metadata": true
}
```

### Music Only
With **`music_only`** on (the default), videos and podcasts are not scrobbled:
- Video files (`.mp4`, `.mkv`, ...) and Spotify podcast episodes are skipped.
- In browsers, a track must have an album or come from a known music site such as YouTube Music. Ordinary YouTube videos are skipped, including music videos.

`lastfm-scrobbler status` shows skipped players as "Ignored: not music". Set it to `false` to scrobble everything.

### Player Filtering
- **`player_whitelist`**: If specified, only player bus names or identities containing these strings will be scrobbled (e.g. `["spotify", "vlc", "strawberry"]`). Leave empty (`[]`) to allow all players.
- **`player_blacklist`**: Blacklist noisy applications (e.g. `["firefox", "chromium"]` if you don't want browser videos scrobbled).

---

## Running Tests

```bash
cd /home/chaaku/projects/lastfm-mpris2-scrobbler
.venv/bin/python3 -m unittest discover tests
```
