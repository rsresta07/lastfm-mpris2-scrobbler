import logging
import signal
import time
from typing import Optional

from gi.repository import GLib

from .config import Config
from .lastfm import LastFMClient
from .mpris import MPRISMonitor, TrackInfo
from .notifier import Notifier
from .queue import OfflineQueue

logger = logging.getLogger(__name__)


class CurrentPlaybackState:
    def __init__(self, track: TrackInfo):
        self.signature: str = track.track_signature()
        self.player_bus_name: str = track.player_bus_name
        self.artist: str = track.artist
        self.title: str = track.title
        self.album: str = track.album
        self.album_artist: str = track.album_artist
        self.duration: int = track.duration

        # Playback tracking
        self.start_timestamp: int = int(time.time())
        self.last_update_monotonic: float = time.monotonic()
        self.played_seconds: float = 0.0
        self.is_playing: bool = (track.playback_status == "Playing")

        # Thresholds
        if self.duration > 0:
            half_duration = self.duration * 0.5
            self.scrobble_threshold: float = min(half_duration, 240.0)
            # Ensure at least 30s unless track itself is shorter (which won't be scrobbled)
            self.scrobble_threshold = max(30.0, self.scrobble_threshold)
        else:
            self.scrobble_threshold = 240.0  # Default 4 minutes for unknown duration / streams

        # Flags
        self.now_playing_sent: bool = False
        self.scrobbled: bool = False

    def update_status(self, is_playing: bool) -> None:
        now = time.monotonic()
        dt = max(0.0, now - self.last_update_monotonic)
        self.last_update_monotonic = now

        if self.is_playing and dt < 10.0:  # Avoid jump on sleep/wake
            self.played_seconds += dt

        self.is_playing = is_playing

    def can_scrobble(self, min_duration: int = 30) -> bool:
        if self.scrobbled:
            return False
        if not self.artist or not self.title:
            return False
        if 0 < self.duration < min_duration:
            return False
        return self.played_seconds >= self.scrobble_threshold


class ScrobblerDaemon:
    def __init__(self, config: Config):
        self.config = config
        self.queue = OfflineQueue()
        self.notifier = Notifier(enabled=config.notifications)
        self.lastfm = LastFMClient(config, self.queue)
        self.monitor = MPRISMonitor(config)

        self.current: Optional[CurrentPlaybackState] = None
        self.loop: Optional[GLib.MainLoop] = None
        self.last_queue_flush_time: float = 0.0

    def start(self) -> None:
        logger.info("Initializing Last.fm Scrobbler daemon...")
        try:
            self.lastfm.initialize()
            logger.info(f"Connected to Last.fm as user: {self.config.username or '(session key active)'}")
        except Exception as e:
            logger.warning(f"Could not connect to Last.fm on startup: {e}. Scrobbles will be queued offline.")

        # Attach D-Bus change listener for reactive updates
        self.monitor.add_change_callback(self.tick)

        # Flush any pending cached scrobbles
        self.lastfm.flush_queue()

        # Create GLib MainLoop
        self.loop = GLib.MainLoop()

        # Setup OS signal handlers
        def handle_signal(sig, frame):
            logger.info("Received termination signal. Stopping daemon...")
            if self.loop:
                self.loop.quit()

        signal.signal(signal.SIGINT, handle_signal)
        signal.signal(signal.SIGTERM, handle_signal)

        # Add periodic timer (every 1 second)
        GLib.timeout_add_seconds(int(self.config.poll_interval) or 1, self._timer_tick)

        logger.info("Scrobbler daemon running. Listening for MPRIS2 events...")
        try:
            self.loop.run()
        except KeyboardInterrupt:
            pass
        finally:
            logger.info("Scrobbler daemon stopped.")

    def _timer_tick(self) -> bool:
        self.tick()
        # Periodically flush offline queue every 2 minutes
        now = time.monotonic()
        if now - self.last_queue_flush_time > 120.0:
            self.last_queue_flush_time = now
            if self.queue.count() > 0:
                self.lastfm.flush_queue()
        return True

    def tick(self) -> None:
        track = self.monitor.get_active_playing_track()

        if not track:
            if self.current and self.current.is_playing:
                self.current.update_status(is_playing=False)
            return

        # Check if the active track is different from the current tracked playback
        is_new_track = (
            self.current is None
            or self.current.signature != track.track_signature()
            or self.current.player_bus_name != track.player_bus_name
        )

        if is_new_track:
            # If previous track hadn't scrobbled and met criteria, scrobble now
            if self.current and self.current.can_scrobble(self.config.min_duration_seconds):
                self._do_scrobble(self.current)

            # Start tracking new track
            self.current = CurrentPlaybackState(track)
            logger.info(
                f"[{track.player_name}] Track detected: {track.display_str} "
                f"(Status: {track.playback_status}, Length: {track.duration}s, Threshold: {self.current.scrobble_threshold:.0f}s)"
            )

            if track.playback_status == "Playing":
                self._send_now_playing(self.current)
        else:
            # Same track, update played duration
            is_playing = (track.playback_status == "Playing")
            self.current.update_status(is_playing=is_playing)

            # If playing but now playing wasn't sent yet (e.g. was paused previously)
            if is_playing and not self.current.now_playing_sent:
                self._send_now_playing(self.current)

            # Check if scrobble threshold is reached
            if self.current.can_scrobble(self.config.min_duration_seconds):
                self._do_scrobble(self.current)

    def _send_now_playing(self, state: CurrentPlaybackState) -> None:
        state.now_playing_sent = True
        logger.info(f"-> Updating 'Now Playing': {state.artist} - {state.title}")
        self.lastfm.update_now_playing(
            artist=state.artist,
            title=state.title,
            album=state.album,
            album_artist=state.album_artist,
            duration=state.duration,
        )
        self.notifier.now_playing(
            artist=state.artist,
            track=state.title,
            album=state.album,
        )

    def _do_scrobble(self, state: CurrentPlaybackState) -> None:
        state.scrobbled = True
        logger.info(
            f"-> Scrobbled: {state.artist} - {state.title} "
            f"(Played {state.played_seconds:.1f}s / Threshold: {state.scrobble_threshold:.0f}s)"
        )
        self.lastfm.scrobble(
            artist=state.artist,
            title=state.title,
            timestamp=state.start_timestamp,
            album=state.album,
            album_artist=state.album_artist,
            duration=state.duration,
        )
        self.notifier.scrobbled(
            artist=state.artist,
            track=state.title,
        )
