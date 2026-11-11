import unittest
from lastfm_scrobbler.daemon import CurrentPlaybackState
from lastfm_scrobbler.mpris import TrackInfo


class TestPlaybackState(unittest.TestCase):
    def test_threshold_calculation(self):
        # 1. Normal track (200s): threshold should be 50% = 100s
        t1 = TrackInfo(
            player_bus_name="org.mpris.MediaPlayer2.spotify",
            player_name="spotify",
            artist="Queen",
            title="Bohemian Rhapsody",
            album="A Night at the Opera",
            album_artist="Queen",
            duration=200,
            position=0,
            playback_status="Playing",
            track_id="1",
        )
        s1 = CurrentPlaybackState(t1)
        self.assertEqual(s1.scrobble_threshold, 100.0)

        # 2. Long track (600s / 10 mins): threshold should be capped at 240s (4 mins)
        t2 = TrackInfo(
            player_bus_name="org.mpris.MediaPlayer2.spotify",
            player_name="spotify",
            artist="Pink Floyd",
            title="Echoes",
            album="Meddle",
            album_artist="Pink Floyd",
            duration=600,
            position=0,
            playback_status="Playing",
            track_id="2",
        )
        s2 = CurrentPlaybackState(t2)
        self.assertEqual(s2.scrobble_threshold, 240.0)

        # 3. Short track (50s): 50% = 25s, but floor is 30s
        t3 = TrackInfo(
            player_bus_name="org.mpris.MediaPlayer2.spotify",
            player_name="spotify",
            artist="Short",
            title="Intro",
            album="Album",
            album_artist="Short",
            duration=50,
            position=0,
            playback_status="Playing",
            track_id="3",
        )
        s3 = CurrentPlaybackState(t3)
        self.assertEqual(s3.scrobble_threshold, 30.0)

        # 4. Unknown length track (0s stream): default to 240s
        t4 = TrackInfo(
            player_bus_name="org.mpris.MediaPlayer2.vlc",
            player_name="vlc",
            artist="Radio",
            title="Live Song",
            album="",
            album_artist="",
            duration=0,
            position=0,
            playback_status="Playing",
            track_id="4",
        )
        s4 = CurrentPlaybackState(t4)
        self.assertEqual(s4.scrobble_threshold, 240.0)

    def test_can_scrobble_threshold_logic(self):
        track = TrackInfo(
            player_bus_name="org.mpris.MediaPlayer2.spotify",
            player_name="spotify",
            artist="The Beatles",
            title="Come Together",
            album="Abbey Road",
            album_artist="The Beatles",
            duration=240,
            position=0,
            playback_status="Playing",
            track_id="10",
        )
        state = CurrentPlaybackState(track)
        self.assertEqual(state.scrobble_threshold, 120.0)

        # Initially played 0s: cannot scrobble
        self.assertFalse(state.can_scrobble())

        # Played 100s: still under 120s
        state.played_seconds = 100.0
        self.assertFalse(state.can_scrobble())

        # Played 120s: threshold reached!
        state.played_seconds = 120.0
        self.assertTrue(state.can_scrobble())

        # Once marked scrobbled: cannot scrobble again
        state.scrobbled = True
        self.assertFalse(state.can_scrobble())

    def test_track_under_min_duration_not_scrobbled(self):
        # Last.fm rejects tracks shorter than 30s
        track = TrackInfo(
            player_bus_name="org.mpris.MediaPlayer2.vlc",
            player_name="vlc",
            artist="Artist",
            title="Short Sound Effect",
            album="",
            album_artist="",
            duration=15,
            position=0,
            playback_status="Playing",
            track_id="99",
        )
        state = CurrentPlaybackState(track)
        state.played_seconds = 15.0
        self.assertFalse(state.can_scrobble(min_duration=30))


if __name__ == "__main__":
    unittest.main()
