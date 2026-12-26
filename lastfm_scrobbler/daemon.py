import logging
import signal
import time
from typing import Optional

from gi.repository import GLib

from .config import Config
from .lastfm import LastFMClient
from .mpris import MPRISMonitor, TrackInfo
from .queue import OfflineQueue

logger = logging.getLogger(__name__)

# Player signals drive updates. The poll only covers players that do not emit them.
FALLBACK_POLL_SECONDS = 15.0
# Players often send several signals per track change; handle them together
SIGNAL_DEBOUNCE_MS = 250
QUEUE_FLUSH_SECONDS = 120.0


class CurrentPlaybackState:
    def __init__(self, track: TrackInfo, scrobble_percent: float = 0.5, max_seconds: float = 240.0):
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
            self.scrobble_threshold: float = min(self.duration * scrobble_percent, float(max_seconds))
            # Ensure at least 30s unless track itself is shorter (which won't be scrobbled)
            self.scrobble_threshold = max(30.0, self.scrobble_threshold)
        else:
            self.scrobble_threshold = max(30.0, float(max_seconds))  # Unknown duration / streams

        # Flags
        self.now_playing_sent: bool = False
        self.scrobbled: bool = False

    def update_status(self, is_playing: bool) -> None:
        now = time.monotonic()
        dt = max(0.0, now - self.last_update_monotonic)
        self.last_update_monotonic = now

        # CLOCK_MONOTONIC stops during suspend on Linux, so sleep is not counted
        if self.is_playing:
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
        self.lastfm = LastFMClient(config, self.queue)
        self.monitor = MPRISMonitor(config)

        self.current: Optional[CurrentPlaybackState] = None
        self.loop: Optional[GLib.MainLoop] = None
        self.last_queue_flush_time: float = 0.0
        self._timer_id: Optional[int] = None
        self._change_pending: bool = False

    def start(self) -> None:
        logger.info("Initializing Last.fm Scrobbler daemon...")
        try:
            self.lastfm.initialize()
            logger.info(f"Connected to Last.fm as user: {self.config.username or '(session key active)'}")
        except Exception as e:
            logger.warning(f"Could not connect to Last.fm on startup: {e}. Scrobbles will be queued offline.")

        # Attach D-Bus change listener for reactive updates
        self.monitor.add_change_callback(self._on_player_change)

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

        # Pick up whatever is already playing, then schedule the next check
        self._run_tick()

        logger.info("Scrobbler daemon running. Listening for MPRIS2 events...")
        try:
            self.loop.run()
        except KeyboardInterrupt:
            pass
        finally:
            logger.info("Scrobbler daemon stopped.")

    def _on_player_change(self) -> None:
        if not self._change_pending:
            self._change_pending = True
            GLib.timeout_add(SIGNAL_DEBOUNCE_MS, self._handle_player_change)

    def _handle_player_change(self) -> bool:
        self._change_pending = False
        if self._timer_id is not None:
            GLib.source_remove(self._timer_id)
            self._timer_id = None
        self._run_tick()
        return False  # One-shot

    def _on_timer(self) -> bool:
        self._timer_id = None
        self._run_tick()
        return False  # _run_tick schedules the next one

    def _run_tick(self) -> None:
        try:
            self.tick()
            now = time.monotonic()
            if now - self.last_queue_flush_time > QUEUE_FLUSH_SECONDS:
                self.last_queue_flush_time = now
                if self.queue.count() > 0:
                    self.lastfm.flush_queue()
        except Exception:
            logger.exception("Error while updating playback state")
        finally:
            self._timer_id = GLib.timeout_add(int(self._next_delay() * 1000), self._on_timer)

    def _next_delay(self) -> float:
        """Seconds until the next check: the scrobble point if it comes before the poll."""
        state = self.current
        if state and state.is_playing and not state.scrobbled:
            remaining = state.scrobble_threshold - state.played_seconds
            return min(FALLBACK_POLL_SECONDS, max(0.0, remaining) + 0.05)
        return FALLBACK_POLL_SECONDS

    def tick(self) -> None:
        track = self.monitor.get_active_playing_track()

        if not track:
            if self.current and self.current.is_playing:
                self.current.update_status(is_playing=False)
                if self.current.can_scrobble(self.config.min_duration_seconds):
                    self._do_scrobble(self.current)
            return

        # Check if the active track is different from the current tracked playback
        is_new_track = (
            self.current is None
            or self.current.signature != track.track_signature()
            or self.current.player_bus_name != track.player_bus_name
        )

        if is_new_track:
            # Count the previous track's time up to now, and scrobble it if that was enough
            if self.current:
                self.current.update_status(is_playing=False)
                if self.current.can_scrobble(self.config.min_duration_seconds):
                    self._do_scrobble(self.current)

            # Start tracking new track
            self.current = CurrentPlaybackState(
                track, self.config.scrobble_percent, self.config.scrobble_max_seconds
            )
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
