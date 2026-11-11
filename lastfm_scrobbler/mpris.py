import logging
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

import dbus
from dbus.mainloop.glib import DBusGMainLoop
import mpris2

from .cleaner import parse_and_clean_metadata
from .config import Config

logger = logging.getLogger(__name__)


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
        self._setup_signals()

    def _setup_signals(self) -> None:
        try:
            self.bus.add_signal_receiver(
                self._handle_properties_changed,
                dbus_interface="org.freedesktop.DBus.Properties",
                signal_name="PropertiesChanged",
                path="/org/mpris/MediaPlayer2",
                sender_keyword="sender",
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
        if "org.mpris.MediaPlayer2" in name:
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
                if name.startswith("org.mpris.MediaPlayer2.")
            ]
            return names
        except Exception as e:
            logger.warning(f"Error listing D-Bus names: {e}")
            return []

    def is_player_allowed(self, bus_name: str, identity: str = "") -> bool:
        short_name = bus_name.replace("org.mpris.MediaPlayer2.", "").lower()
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

    def get_track_info_for_player(self, bus_name: str) -> Optional[TrackInfo]:
        try:
            player = mpris2.Player(dbus_interface_info={"dbus_uri": bus_name})
            status = str(player.PlaybackStatus)

            identity = ""
            try:
                mp2 = mpris2.MediaPlayer2(dbus_interface_info={"dbus_uri": bus_name})
                identity = str(mp2.Identity)
            except Exception:
                identity = bus_name.split(".")[-1]

            if not self.is_player_allowed(bus_name, identity):
                return None

            metadata = player.Metadata or {}
            raw_title = metadata.get("xesam:title", "")
            raw_artist = metadata.get("xesam:artist", "")
            raw_album = metadata.get("xesam:album", "")
            raw_album_artist = metadata.get("xesam:albumArtist", "")

            # Microseconds to seconds
            length_us = metadata.get("mpris:length", 0)
            duration = int(length_us / 1_000_000) if length_us else 0

            # Current position
            pos_us = 0
            try:
                pos_us = player.Position
            except Exception:
                pass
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
            if info:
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
