import unittest
from lastfm_scrobbler.cleaner import clean_artist, clean_title, parse_and_clean_metadata


class TestCleaner(unittest.TestCase):
    def test_clean_artist(self):
        self.assertEqual(clean_artist("Pink Floyd"), "Pink Floyd")
        self.assertEqual(clean_artist(["Daft Punk", "Pharrell Williams"]), "Daft Punk, Pharrell Williams")
        self.assertEqual(clean_artist([]), "")
        self.assertEqual(clean_artist(None), "")

    def test_clean_title(self):
        self.assertEqual(clean_title("Time"), "Time")
        self.assertEqual(clean_title("Bohemian Rhapsody (Official Video)"), "Bohemian Rhapsody")
        self.assertEqual(clean_title("Get Lucky [Official Music Video]"), "Get Lucky")
        self.assertEqual(clean_title("Comfortably Numb (Audio)"), "Comfortably Numb")
        self.assertEqual(clean_title("Song Title (Official Lyric Video)"), "Song Title")
        self.assertEqual(clean_title("Track (4K)"), "Track")
        self.assertEqual(clean_title('"Quoted Title"'), "Quoted Title")

    def test_split_artist_from_title(self):
        # When artist is empty
        artist, title, _, _ = parse_and_clean_metadata(
            raw_artist="",
            raw_title="Queen - Another One Bites The Dust (Official Video)",
        )
        self.assertEqual(artist, "Queen")
        self.assertEqual(title, "Another One Bites The Dust")

    def test_split_with_generic_artist(self):
        artist, title, _, _ = parse_and_clean_metadata(
            raw_artist="YouTube",
            raw_title="The Beatles - Let It Be",
        )
        self.assertEqual(artist, "The Beatles")
        self.assertEqual(title, "Let It Be")

    def test_proper_tags_remain_untouched(self):
        artist, title, album, _ = parse_and_clean_metadata(
            raw_artist=["Radiohead"],
            raw_title="Karma Police",
            raw_album="OK Computer",
        )
        self.assertEqual(artist, "Radiohead")
        self.assertEqual(title, "Karma Police")
        self.assertEqual(album, "OK Computer")


if __name__ == "__main__":
    unittest.main()
