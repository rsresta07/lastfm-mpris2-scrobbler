import unittest
from unittest.mock import MagicMock, patch

from lastfm_scrobbler.config import Config
from lastfm_scrobbler.daemon import FALLBACK_POLL_SECONDS, ScrobblerDaemon
from lastfm_scrobbler.mpris import TrackInfo


def make_track(title, status="Playing"):
    return TrackInfo(
        player_bus_name="org.mpris.MediaPlayer2.spotify", player_name="Spotify",
        artist="Artist", title=title, album="Album", album_artist="", duration=200,
        position=0, playback_status=status, track_id=title,
    )


class TestDaemonScheduling(unittest.TestCase):
    def setUp(self):
        self.clock = 1000.0
        for target, kwargs in (
            ("OfflineQueue", {}), ("LastFMClient", {}), ("MPRISMonitor", {}),
            ("time.monotonic", {"side_effect": lambda: self.clock}),
        ):
            patcher = patch(f"lastfm_scrobbler.daemon.{target}", **kwargs)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.daemon = ScrobblerDaemon(Config())
        self.daemon.lastfm = MagicMock()

    def play(self, track, at):
        self.clock = 1000.0 + at
        self.daemon.monitor.get_active_playing_track.return_value = track
        self.daemon.tick()

    def scrobbled(self):
        return [c.kwargs["title"] for c in self.daemon.lastfm.scrobble.call_args_list]

    def test_wakes_at_scrobble_point_and_scrobbles_once(self):
        self.play(make_track("A"), 0)
        self.assertEqual(self.daemon._next_delay(), FALLBACK_POLL_SECONDS)
        self.play(make_track("A"), 95)
        self.assertAlmostEqual(self.daemon._next_delay(), 5.05)
        self.play(make_track("A"), 100.05)
        self.play(make_track("A"), 150)
        self.assertEqual(self.scrobbled(), ["A"])

    def test_time_since_last_check_counts_on_track_change(self):
        self.play(make_track("A"), 0)
        self.play(make_track("A"), 90)
        self.play(make_track("B"), 101)
        self.assertEqual(self.scrobbled(), ["A"])

    def test_threshold_settings_are_used(self):
        self.daemon.config.scrobble_percent = 0.75
        self.play(make_track("A"), 0)
        self.assertEqual(self.daemon.current.scrobble_threshold, 150.0)
        self.daemon.config.scrobble_max_seconds = 60
        self.play(make_track("B"), 1)
        self.assertEqual(self.daemon.current.scrobble_threshold, 60.0)

    def test_paused_time_and_skipped_tracks_do_not_scrobble(self):
        self.play(make_track("A"), 0)
        self.play(make_track("A", "Paused"), 50)
        self.play(make_track("A"), 500)
        self.play(make_track("B"), 520)
        self.play(None, 530)
        self.assertEqual(self.scrobbled(), [])


if __name__ == "__main__":
    unittest.main()
