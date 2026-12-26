import os
import sys
import pylast
from lastfm_scrobbler.config import Config, get_env_path, read_env_file
from lastfm_scrobbler.service import ServiceManager

cfg = Config.load()
token = (
    sys.argv[1]
    if len(sys.argv) > 1
    else os.environ.get("LASTFM_AUTH_TOKEN") or read_env_file(get_env_path()).get("LASTFM_AUTH_TOKEN")
)
if not token:
    sys.exit(f"ERROR: Pass a token as an argument or set LASTFM_AUTH_TOKEN in {get_env_path()}")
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
