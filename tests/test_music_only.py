import unittest

from lastfm_scrobbler.mpris import is_music

PREFIX = "org.mpris.MediaPlayer2."


class TestIsMusic(unittest.TestCase):
    def check(self, expected, player, **metadata):
        keys = {"url": "xesam:url", "album": "xesam:album", "trackid": "mpris:trackid"}
        self.assertEqual(is_music(PREFIX + player, {keys[k]: v for k, v in metadata.items()}), expected)

    def test_music_players(self):
        self.check(True, "spotify", trackid="/com/spotify/track/1")
        self.check(True, "vlc", url="file:///music/song.flac")
        self.check(True, "strawberry")

    def test_podcasts_and_video_files(self):
        self.check(False, "spotify", trackid="/com/spotify/episode/1", album="Some Show")
        self.check(False, "vlc", url="file:///videos/Film%20Name.MKV")

    def test_browsers(self):
        self.check(False, "firefox.instance_1_2")
        self.check(False, "chromium.instance99", url="https://www.youtube.com/watch?v=x")
        self.check(True, "chromium.instance99", album="The Wall")
        self.check(True, "firefox.instance_1_2", url="https://music.youtube.com/watch?v=x")
        self.check(False, "firefox.instance_1_2", url="https://notsoundcloud.com/x")


if __name__ == "__main__":
    unittest.main()
