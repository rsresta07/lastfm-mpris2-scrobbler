import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from lastfm_scrobbler.config import Config
from lastfm_scrobbler.daemon import CurrentPlaybackState
from lastfm_scrobbler.lastfm import LastFMClient
from lastfm_scrobbler.mpris import TrackInfo
from lastfm_scrobbler.queue import OfflineQueue


class TestDaemonFlow(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_flow.db"
        self.queue = OfflineQueue(db_path=self.db_path)
        self.cfg = Config(
            api_key="key",
            api_secret="secret",
            session_key="session",
            username="testuser",
        )
        self.client = LastFMClient(self.cfg, self.queue)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_now_playing_and_scrobble_mocked(self):
        mock_network = MagicMock()
        self.client.network = mock_network

        track = TrackInfo(
            player_bus_name="org.mpris.MediaPlayer2.spotify",
            player_name="spotify",
            artist="Daft Punk",
            title="Get Lucky",
            album="Random Access Memories",
            album_artist="Daft Punk",
            duration=240,
            position=0,
            playback_status="Playing",
            track_id="spotify:track:123",
        )
        state = CurrentPlaybackState(track)

        # 1. Update Now Playing
        self.client.update_now_playing(
            artist=state.artist,
            title=state.title,
            album=state.album,
            album_artist=state.album_artist,
            duration=state.duration,
        )
        mock_network.update_now_playing.assert_called_once_with(
            artist="Daft Punk",
            title="Get Lucky",
            album="Random Access Memories",
            album_artist="Daft Punk",
            duration=240,
        )

        # 2. Scrobble threshold: 50% of 240s is 120s
        self.assertEqual(state.scrobble_threshold, 120.0)
        self.assertFalse(state.can_scrobble())

        state.played_seconds = 120.0
        self.assertTrue(state.can_scrobble())

        # Perform scrobble
        self.client.scrobble(
            artist=state.artist,
            title=state.title,
            timestamp=state.start_timestamp,
            album=state.album,
            album_artist=state.album_artist,
            duration=state.duration,
        )
        mock_network.scrobble.assert_called_once_with(
            artist="Daft Punk",
            title="Get Lucky",
            timestamp=state.start_timestamp,
            album="Random Access Memories",
            album_artist="Daft Punk",
            duration=240,
        )

    def test_offline_queue_fallback_and_flush(self):
        mock_network = MagicMock()
        # Simulate network error on direct scrobble
        mock_network.scrobble.side_effect = Exception("Connection timeout")
        self.client.network = mock_network

        # Attempt scrobble
        now = int(time.time())
        ok = self.client.scrobble(
            artist="Queen",
            title="Radio Ga Ga",
            timestamp=now,
            album="The Works",
            duration=343,
        )
        self.assertFalse(ok)
        self.assertEqual(self.queue.count(), 1)

        # Now network recovers
        mock_network.scrobble.side_effect = None
        mock_network.scrobble_many.return_value = None

        flushed = self.client.flush_queue()
        self.assertEqual(flushed, 1)
        self.assertEqual(self.queue.count(), 0)
        mock_network.scrobble_many.assert_called_once()


if __name__ == "__main__":
    unittest.main()
