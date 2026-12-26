import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse

import dbus
from dbus.mainloop.glib import DBusGMainLoop

from .cleaner import parse_and_clean_metadata
from .config import Config

logger = logging.getLogger(__name__)

MPRIS_PREFIX = "org.mpris.MediaPlayer2."
MPRIS_PATH = "/org/mpris/MediaPlayer2"
ROOT_IFACE = "org.mpris.MediaPlayer2"
PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"
PROPS_IFACE = "org.freedesktop.DBus.Properties"
DBUS_TIMEOUT_SECONDS = 2.0  # A hung player must not stall the daemon

BROWSERS = {
    "brave", "chrome", "chromium", "edge", "epiphany", "firefox", "google-chrome",
    "librewolf", "microsoft-edge", "opera", "plasma-browser-integration", "vivaldi", "zen",
}
MUSIC_SITES = (
    "music.youtube.com", "open.spotify.com", "soundcloud.com", "bandcamp.com",
    "music.apple.com", "tidal.com", "deezer.com", "music.amazon.com",
)
VIDEO_EXTENSIONS = (
    ".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v", ".wmv", ".flv", ".mpg", ".mpeg", ".ogv",
)


def is_music(bus_name: str, metadata: Dict[str, Any]) -> bool:
    """Tell music from videos and podcasts, using what MPRIS exposes.

    MPRIS has no media type. In browsers, music services set an album while
    ordinary videos do not, so an album or a known music site is required there.
    """
    url = urlparse(str(metadata.get("xesam:url", "")))
    track_id = str(metadata.get("mpris:trackid", ""))
    if "/episode/" in track_id or "spotify:episode:" in track_id or "/episode/" in url.path:
        return False
    if url.path.lower().endswith(VIDEO_EXTENSIONS):
        return False

    app = bus_name[len(MPRIS_PREFIX):].split(".")[0].lower()
    if app in BROWSERS:
        host = (url.hostname or "").lower()
        on_music_site = any(host == site or host.endswith("." + site) for site in MUSIC_SITES)
        return on_music_site or bool(str(metadata.get("xesam:album", "")).strip())
    return True


@dataclass
class TrackInfo:
    player_bus_name: str
    player_name: str
    artist: str
    title: str
    album: str
    album_artist: str
    duration: int  # in seconds
    position: int  # in seconds
    playback_status: str  # "Playing", "Paused", "Stopped"
    track_id: str
    is_music: bool = True

    def is_valid(self, min_duration: int = 30) -> bool:
        if not self.artist or not self.title:
            return False
        # If duration is known, check min_duration
        if 0 < self.duration < min_duration:
            return False
        return True

    @property
    def display_str(self) -> str:
        s = f"{self.artist} - {self.title}"
        if self.album:
            s += f" [{self.album}]"
        return s

    def track_signature(self) -> str:
        return f"{self.artist}:::{self.title}:::{self.album}"


class MPRISMonitor:
    def __init__(self, config: Config):
        self.config = config
        DBusGMainLoop(set_as_default=True)
        self.bus = dbus.SessionBus()
        self.on_change_callbacks: List[Callable[[], None]] = []
        self._identities: Dict[str, str] = {}
        self._setup_signals()

    def _setup_signals(self) -> None:
        try:
            self.bus.add_signal_receiver(
                self._handle_properties_changed,
                dbus_interface=PROPS_IFACE,
                signal_name="PropertiesChanged",
                path=MPRIS_PATH,
                arg0=PLAYER_IFACE,
            )
            self.bus.add_signal_receiver(
                self._handle_name_owner_changed,
                dbus_interface="org.freedesktop.DBus",
                signal_name="NameOwnerChanged",
            )
        except Exception as e:
            logger.warning(f"Failed to attach D-Bus signal receivers: {e}")

    def _handle_properties_changed(self, *args, **kwargs) -> None:
        self._notify_callbacks()

    def _handle_name_owner_changed(self, name, old_owner, new_owner) -> None:
        if name.startswith(MPRIS_PREFIX):
            self._identities.pop(name, None)
            self._notify_callbacks()

    def add_change_callback(self, cb: Callable[[], None]) -> None:
        self.on_change_callbacks.append(cb)

    def _notify_callbacks(self) -> None:
        for cb in self.on_change_callbacks:
            try:
                cb()
            except Exception as e:
                logger.error(f"Error in change callback: {e}")

    def list_player_bus_names(self) -> List[str]:
        try:
            names = [
                name
                for name in self.bus.list_names()
                if name.startswith(MPRIS_PREFIX)
            ]
            return names
        except Exception as e:
            logger.warning(f"Error listing D-Bus names: {e}")
            return []

    def is_player_allowed(self, bus_name: str, identity: str = "") -> bool:
        short_name = bus_name.replace(MPRIS_PREFIX, "").lower()
        ident_lower = identity.lower() if identity else ""

        # Check blacklist
        for black in self.config.player_blacklist:
            b = black.lower()
            if b in short_name or (ident_lower and b in ident_lower):
                return False

        # Check whitelist if configured
        if self.config.player_whitelist:
            for white in self.config.player_whitelist:
                w = white.lower()
                if w in short_name or (ident_lower and w in ident_lower):
                    return True
            return False

        return True

    def _get_identity(self, bus_name: str, props: dbus.Interface) -> str:
        """Return the player's display name, asking it only once while it is running."""
        if bus_name not in self._identities:
            try:
                self._identities[bus_name] = str(
                    props.Get(ROOT_IFACE, "Identity", timeout=DBUS_TIMEOUT_SECONDS)
                )
            except dbus.DBusException:
                return bus_name.split(".")[-1]
        return self._identities[bus_name]

    def get_track_info_for_player(self, bus_name: str) -> Optional[TrackInfo]:
        try:
            obj = self.bus.get_object(bus_name, MPRIS_PATH, introspect=False)
            props = dbus.Interface(obj, PROPS_IFACE)
            identity = self._get_identity(bus_name, props)
            if not self.is_player_allowed(bus_name, identity):
                return None

            # One call for everything instead of one per property
            player = props.GetAll(PLAYER_IFACE, timeout=DBUS_TIMEOUT_SECONDS)
            status = str(player.get("PlaybackStatus", "Stopped"))
            metadata = player.get("Metadata") or {}
            raw_title = metadata.get("xesam:title", "")
            raw_artist = metadata.get("xesam:artist", "")
            raw_album = metadata.get("xesam:album", "")
            raw_album_artist = metadata.get("xesam:albumArtist", "")

            # Microseconds to seconds
            length_us = metadata.get("mpris:length", 0)
            duration = int(length_us / 1_000_000) if length_us else 0

            # Current position
            pos_us = player.get("Position", 0)
            position = int(pos_us / 1_000_000) if pos_us else 0

            # Clean and parse metadata
            artist, title, album, album_artist = parse_and_clean_metadata(
                raw_artist=raw_artist,
                raw_title=raw_title,
                raw_album=raw_album,
                raw_album_artist=raw_album_artist,
                clean_fluff=self.config.clean_metadata,
            )

            track_id = str(metadata.get("mpris:trackid", "")) or f"{artist}-{title}"

            return TrackInfo(
                player_bus_name=bus_name,
                player_name=identity or bus_name.split(".")[-1],
                artist=artist,
                title=title,
                album=album,
                album_artist=album_artist,
                duration=duration,
                position=position,
                playback_status=status,
                track_id=track_id,
                is_music=is_music(bus_name, metadata),
            )
        except Exception as e:
            # Player might have closed or not fully initialized
            logger.debug(f"Could not read player {bus_name}: {e}")
            return None

    def get_active_playing_track(self) -> Optional[TrackInfo]:
        """
        Returns the TrackInfo of the currently playing player.
        If multiple players are active, prioritizes "Playing", then first one.
        """
        bus_names = self.list_player_bus_names()
        tracks: List[TrackInfo] = []

        for name in bus_names:
            info = self.get_track_info_for_player(name)
            if info and (info.is_music or not self.config.music_only):
                tracks.append(info)

        # Prioritize "Playing" status
        for t in tracks:
            if t.playback_status == "Playing" and t.is_valid(self.config.min_duration_seconds):
                return t

        # If none currently playing, return paused if any
        for t in tracks:
            if t.playback_status == "Paused" and t.is_valid(self.config.min_duration_seconds):
                return t

        return None
