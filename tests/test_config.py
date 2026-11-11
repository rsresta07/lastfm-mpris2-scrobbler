import os
import tempfile
import unittest
from pathlib import Path
from lastfm_scrobbler.config import Config


class TestConfig(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.temp_dir.name) / "config.json"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_save_and_load(self):
        cfg = Config(
            api_key="test_key",
            api_secret="test_secret",
            session_key="test_session",
            username="test_user",
            player_whitelist=["spotify"],
            player_blacklist=["firefox"],
            min_duration_seconds=30,
        )
        saved_path = cfg.save(self.config_path)
        self.assertTrue(saved_path.exists())

        loaded = Config.load(self.config_path)
        self.assertEqual(loaded.api_key, "test_key")
        self.assertEqual(loaded.api_secret, "test_secret")
        self.assertEqual(loaded.session_key, "test_session")
        self.assertEqual(loaded.username, "test_user")
        self.assertEqual(loaded.player_whitelist, ["spotify"])
        self.assertEqual(loaded.player_blacklist, ["firefox"])
        self.assertTrue(loaded.is_configured())

    def test_env_var_override(self):
        os.environ["LASTFM_API_KEY"] = "env_key"
        os.environ["LASTFM_API_SECRET"] = "env_secret"
        try:
            loaded = Config.load(self.config_path)
            self.assertEqual(loaded.api_key, "env_key")
            self.assertEqual(loaded.api_secret, "env_secret")
        finally:
            del os.environ["LASTFM_API_KEY"]
            del os.environ["LASTFM_API_SECRET"]


if __name__ == "__main__":
    unittest.main()
