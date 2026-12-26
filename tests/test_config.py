import json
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

    def test_credentials_saved_only_to_env_file(self):
        env_path = self.config_path.parent / ".env"
        env_path.write_text("# mine\nOTHER=1\nLASTFM_API_KEY=old\n", encoding="utf-8")
        Config(api_key="k", api_secret="s", session_key="sk", username="u").save(self.config_path)

        settings = json.loads(self.config_path.read_text(encoding="utf-8"))
        for key in ("api_key", "api_secret", "session_key", "username"):
            self.assertNotIn(key, settings)
        self.assertEqual(
            env_path.read_text(encoding="utf-8").splitlines(),
            ["# mine", "OTHER=1", "LASTFM_API_KEY=k", "LASTFM_API_SECRET=s",
             "LASTFM_SESSION_KEY=sk", "LASTFM_USERNAME=u"],
        )
        self.assertEqual(env_path.stat().st_mode & 0o777, 0o600)

    def test_env_file_overrides_legacy_config(self):
        self.config_path.write_text('{"api_key": "legacy", "api_secret": "legacy"}', encoding="utf-8")
        env_path = self.config_path.parent / ".env"
        env_path.write_text('export LASTFM_API_KEY="from_env"\nLASTFM_API_SECRET=\n', encoding="utf-8")
        loaded = Config.load(self.config_path)
        self.assertEqual(loaded.api_key, "from_env")
        self.assertEqual(loaded.api_secret, "legacy")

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
