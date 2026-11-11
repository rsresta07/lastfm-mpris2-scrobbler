import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


def get_config_dir() -> Path:
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    if xdg_config:
        base = Path(xdg_config)
    else:
        base = Path.home() / ".config"
    config_dir = base / "lastfm-mpris2-scrobbler"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


def get_data_dir() -> Path:
    xdg_data = os.environ.get("XDG_DATA_HOME")
    if xdg_data:
        base = Path(xdg_data)
    else:
        base = Path.home() / ".local" / "share"
    data_dir = base / "lastfm-mpris2-scrobbler"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_config_path() -> Path:
    return get_config_dir() / "config.json"


@dataclass
class Config:
    api_key: str = ""
    api_secret: str = ""
    session_key: str = ""
    username: str = ""
    player_whitelist: List[str] = field(default_factory=list)
    player_blacklist: List[str] = field(default_factory=lambda: ["plasma-browser-integration"])
    min_duration_seconds: int = 30
    scrobble_percent: float = 0.5
    scrobble_max_seconds: int = 240
    notifications: bool = True
    clean_metadata: bool = True
    poll_interval: float = 1.0

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "Config":
        config_path = path or get_config_path()
        data: Dict[str, Any] = {}
        if config_path.exists():
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception as e:
                print(f"[Warning] Failed to read config at {config_path}: {e}")

        # Override with environment variables if present
        if os.environ.get("LASTFM_API_KEY"):
            data["api_key"] = os.environ["LASTFM_API_KEY"]
        if os.environ.get("LASTFM_API_SECRET"):
            data["api_secret"] = os.environ["LASTFM_API_SECRET"]
        if os.environ.get("LASTFM_SESSION_KEY"):
            data["session_key"] = os.environ["LASTFM_SESSION_KEY"]
        if os.environ.get("LASTFM_USERNAME"):
            data["username"] = os.environ["LASTFM_USERNAME"]

        # Filter unexpected keys to avoid TypeError
        valid_keys = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered)

    def save(self, path: Optional[Path] = None) -> Path:
        config_path = path or get_config_path()
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)
        # Protect config permissions if credentials are saved
        try:
            os.chmod(config_path, 0o600)
        except OSError:
            pass
        return config_path

    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_secret and (self.session_key or self.username))
