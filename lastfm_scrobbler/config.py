import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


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


# Credentials live in .env; every other setting lives in config.json.
ENV_VARS = {
    "api_key": "LASTFM_API_KEY",
    "api_secret": "LASTFM_API_SECRET",
    "session_key": "LASTFM_SESSION_KEY",
    "username": "LASTFM_USERNAME",
}


def get_env_path() -> Path:
    """Return the .env in the source checkout, or in the config dir if installed elsewhere.

    Resolved from the package location, not the working directory, so the
    systemd service finds the same file as the CLI.
    """
    project_root = Path(__file__).resolve().parent.parent
    if (project_root / "pyproject.toml").exists():
        return project_root / ".env"
    return get_config_dir() / ".env"


def _parse_env_line(line: str) -> Optional[Tuple[str, str]]:
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    name, value = line.split("=", 1)
    name = name.strip()
    if name.startswith("export "):
        name = name[len("export "):].strip()
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return name, value


def read_env_file(path: Path) -> Dict[str, str]:
    if not path.exists():
        return {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as e:
        print(f"[Warning] Failed to read {path}: {e}")
        return {}
    return dict(filter(None, map(_parse_env_line, lines)))


def write_env_file(path: Path, values: Dict[str, str]) -> None:
    """Set values in a .env file, keeping its comments and unrelated variables."""
    remaining = dict(values)
    lines = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            parsed = _parse_env_line(line)
            if parsed and parsed[0] in values:
                if parsed[0] in remaining:
                    lines.append(f"{parsed[0]}={remaining.pop(parsed[0])}")
                continue
            lines.append(line)
    lines.extend(f"{name}={value}" for name, value in remaining.items())

    path.parent.mkdir(parents=True, exist_ok=True)
    # Restrict permissions before any credentials are written
    path.touch(mode=0o600, exist_ok=True)
    try:
        path.chmod(0o600)
    except OSError:
        pass
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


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

        # Precedence: environment variables, then .env, then credentials left in
        # config.json by older versions (moved to .env on the next save)
        env_file = read_env_file(path.parent / ".env" if path else get_env_path())
        for key, var in ENV_VARS.items():
            value = os.environ.get(var) or env_file.get(var)
            if value:
                data[key] = value

        # Filter unexpected keys to avoid TypeError
        valid_keys = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered)

    def save(self, path: Optional[Path] = None) -> Path:
        """Write credentials to .env and all other settings to config.json."""
        config_path = path or get_config_path()
        settings = asdict(self)
        credentials = {var: settings.pop(key) for key, var in ENV_VARS.items()}
        write_env_file(path.parent / ".env" if path else get_env_path(), credentials)

        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2)
        return config_path

    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_secret and (self.session_key or self.username))
