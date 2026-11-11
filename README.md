# Last.fm Scrobbler (MPRIS2)

A lightweight, robust command-line and systemd user daemon built with Python (`pylast` and `mpris2`) to scrobble tracks via MPRIS2 on Linux.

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
- **Desktop Notifications**:
  - Displays lightweight native notifications via `notify-send` when tracks are playing or successfully scrobbled.
- **Systemd User Daemon**:
  - Can run continuously as a background service managed by `systemd --user`.
  - Auto-restarts on failure, starts on user login.
- **Security & OAuth**:
  - Supports Web Browser Authorization (token exchange for permanent session key) so your Last.fm password is **never stored**.

---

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
3. Save your session key to `~/.config/lastfm-mpris2-scrobbler/config.json`.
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

## Configuration (`config.json`)

The configuration file is located at `~/.config/lastfm-mpris2-scrobbler/config.json`:

```json
{
  "api_key": "YOUR_API_KEY",
  "api_secret": "YOUR_API_SECRET",
  "session_key": "YOUR_SESSION_KEY",
  "username": "YOUR_LASTFM_USERNAME",
  "player_whitelist": [],
  "player_blacklist": [
    "plasma-browser-integration"
  ],
  "min_duration_seconds": 30,
  "scrobble_percent": 0.5,
  "scrobble_max_seconds": 240,
  "notifications": true,
  "clean_metadata": true,
  "poll_interval": 1.0
}
```

### Player Filtering
- **`player_whitelist`**: If specified, only player bus names or identities containing these strings will be scrobbled (e.g. `["spotify", "vlc", "strawberry"]`). Leave empty (`[]`) to allow all players.
- **`player_blacklist`**: Blacklist noisy applications (e.g. `["firefox", "chromium"]` if you don't want browser videos scrobbled).

### Environment Variables
You can also configure or override settings via environment variables:
- `LASTFM_API_KEY`
- `LASTFM_API_SECRET`
- `LASTFM_SESSION_KEY`
- `LASTFM_USERNAME`

---

## Running Tests

```bash
cd /home/chaaku/projects/lastfm-mpris2-scrobbler
.venv/bin/python3 -m unittest discover tests
```
