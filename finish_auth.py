import sys
import pylast
from lastfm_scrobbler.config import Config
from lastfm_scrobbler.service import ServiceManager

cfg = Config.load()
token = sys.argv[1] if len(sys.argv) > 1 else "CaVM7S-CpCgE3-t1M8j8y68ciSv4tnRt"
network = pylast.LastFMNetwork(api_key=cfg.api_key, api_secret=cfg.api_secret)
sg = pylast.SessionKeyGenerator(network)

try:
    session_key, username = sg.get_web_auth_session_key_username(url=None, token=token)
    cfg.session_key = str(session_key)
    cfg.username = str(username)
    cfg.save()
    print(f"SUCCESS: Authenticated as {username}! Session key saved.")
    ServiceManager.install(start_now=True)
    print("SUCCESS: Systemd daemon enabled and started!")
except Exception as e:
    print(f"ERROR: {e}")
    sys.exit(1)
