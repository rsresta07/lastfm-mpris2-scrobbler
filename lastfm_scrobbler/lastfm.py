import logging
from typing import Any, Dict, List, Optional, Tuple

import pylast

from .config import Config
from .queue import OfflineQueue, ScrobbleRecord

logger = logging.getLogger(__name__)


class LastFMAuthError(Exception):
    pass


class LastFMClient:
    def __init__(self, config: Config, queue: Optional[OfflineQueue] = None):
        self.config = config
        self.queue = queue or OfflineQueue()
        self.network: Optional[pylast.LastFMNetwork] = None

    def initialize(self) -> pylast.LastFMNetwork:
        if not self.config.api_key or not self.config.api_secret:
            raise LastFMAuthError("Last.fm API key and API secret are not configured.")

        if not self.config.session_key:
            raise LastFMAuthError(
                "Last.fm session key is missing. Run 'lastfm-scrobbler setup' first."
            )

        self.network = pylast.LastFMNetwork(
            api_key=self.config.api_key,
            api_secret=self.config.api_secret,
            session_key=self.config.session_key,
            username=self.config.username,
        )
        return self.network

    def verify_credentials(self) -> Dict[str, Any]:
        net = self.network or self.initialize()
        user = net.get_authenticated_user()
        if not user:
            raise LastFMAuthError("Could not retrieve authenticated user.")
        name = user.get_name()
        playcount = user.get_playcount()
        return {"username": name, "playcount": playcount}

    def update_now_playing(
        self,
        artist: str,
        title: str,
        album: Optional[str] = None,
        album_artist: Optional[str] = None,
        duration: Optional[int] = None,
    ) -> bool:
        if not self.network:
            try:
                self.initialize()
            except Exception as e:
                logger.warning(f"Cannot update now playing: {e}")
                return False

        try:
            self.network.update_now_playing(
                artist=artist,
                title=title,
                album=album or None,
                album_artist=album_artist or None,
                duration=duration or None,
            )
            logger.info(f"[Now Playing] {artist} - {title}")
            return True
        except (pylast.NetworkError, pylast.MalformedResponseError, Exception) as e:
            logger.warning(f"Failed to update Now Playing ({artist} - {title}): {e}")
            return False

    def scrobble(
        self,
        artist: str,
        title: str,
        timestamp: int,
        album: Optional[str] = None,
        album_artist: Optional[str] = None,
        duration: Optional[int] = None,
    ) -> bool:
        """
        Scrobbles a track to Last.fm. If network fails, enqueues to offline queue.
        """
        # Attempt direct scrobble if network is available
        if self.network:
            try:
                self.network.scrobble(
                    artist=artist,
                    title=title,
                    timestamp=timestamp,
                    album=album or None,
                    album_artist=album_artist or None,
                    duration=duration or None,
                )
                logger.info(f"[Scrobbled] {artist} - {title} (timestamp: {timestamp})")
                # Try flushing any previously queued tracks now that connection works
                self.flush_queue()
                return True
            except (pylast.NetworkError, pylast.MalformedResponseError, Exception) as e:
                logger.warning(
                    f"Network error while scrobbling ({artist} - {title}): {e}. Saving to offline queue."
                )

        # Enqueue for later submission
        self.queue.enqueue(
            artist=artist,
            title=title,
            timestamp=timestamp,
            album=album or "",
            album_artist=album_artist or "",
            duration=duration or 0,
        )
        logger.info(f"Enqueued {artist} - {title} to offline scrobble queue.")
        return False

    def flush_queue(self, batch_size: int = 50) -> int:
        if not self.network:
            try:
                self.initialize()
            except Exception:
                return 0

        # Remove tracks older than 14 days since Last.fm will reject them
        self.queue.prune_expired(max_days=14)

        records: List[ScrobbleRecord] = self.queue.peek(limit=batch_size)
        if not records:
            return 0

        tracks = [
            {
                "artist": rec.artist,
                "title": rec.title,
                "timestamp": rec.timestamp,
                "album": rec.album or None,
                "album_artist": rec.album_artist or None,
                "duration": rec.duration or None,
            }
            for rec in records
        ]

        try:
            self.network.scrobble_many(tracks)
            scrobbled_ids = [rec.id for rec in records]
            self.queue.remove(scrobbled_ids)
            logger.info(f"Successfully scrobbled {len(tracks)} cached tracks from offline queue.")
            return len(tracks)
        except Exception as e:
            logger.warning(f"Failed to flush offline queue: {e}")
            for rec in records:
                self.queue.record_failure(rec.id, str(e))
            return 0

    @staticmethod
    def get_web_auth_url(api_key: str, api_secret: str) -> Tuple[str, pylast.SessionKeyGenerator]:
        network = pylast.LastFMNetwork(api_key=api_key, api_secret=api_secret)
        sg = pylast.SessionKeyGenerator(network)
        url = sg.get_web_auth_url()
        return url, sg

    @staticmethod
    def complete_web_auth(sg: pylast.SessionKeyGenerator, url: str) -> Tuple[str, str]:
        session_key, username = sg.get_web_auth_session_key_username(url)
        return str(session_key), str(username)

    @staticmethod
    def password_auth(
        api_key: str, api_secret: str, username: str, password: str
    ) -> Tuple[str, str]:
        network = pylast.LastFMNetwork(api_key=api_key, api_secret=api_secret)
        sg = pylast.SessionKeyGenerator(network)
        password_hash = pylast.md5(password)
        session_key = sg.get_session_key(username, password_hash)
        return str(session_key), username
