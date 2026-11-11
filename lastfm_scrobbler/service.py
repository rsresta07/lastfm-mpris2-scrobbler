import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

SERVICE_NAME = "lastfm-mpris2-scrobbler.service"


def get_user_systemd_dir() -> Path:
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    if xdg_config:
        base = Path(xdg_config)
    else:
        base = Path.home() / ".config"
    systemd_dir = base / "systemd" / "user"
    systemd_dir.mkdir(parents=True, exist_ok=True)
    return systemd_dir


def get_service_file_path() -> Path:
    return get_user_systemd_dir() / SERVICE_NAME


def get_exec_command() -> str:
    # Check if lastfm-scrobbler is installed in the same bin directory as current python
    bin_dir = Path(sys.executable).parent
    cli_bin = bin_dir / "lastfm-scrobbler"
    if cli_bin.exists():
        return f"{cli_bin.resolve()} run"

    # Fallback to python -m
    return f"{sys.executable} -m lastfm_scrobbler.cli run"


def generate_service_content(exec_cmd: Optional[str] = None) -> str:
    cmd = exec_cmd or get_exec_command()
    return f"""[Unit]
Description=Last.fm MPRIS2 Scrobbler Daemon
Documentation=https://github.com/chaaku/lastfm-mpris2-scrobbler
After=default.target sound.target

[Service]
Type=simple
ExecStart={cmd}
Restart=on-failure
RestartSec=5s
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=default.target
"""


class ServiceManager:
    @staticmethod
    def install(start_now: bool = True) -> bool:
        service_path = get_service_file_path()
        content = generate_service_content()
        service_path.write_text(content, encoding="utf-8")
        print(f"[OK] Created systemd service at: {service_path}")

        # Reload daemon
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)

        if start_now:
            subprocess.run(["systemctl", "--user", "enable", "--now", SERVICE_NAME], check=True)
            print(f"[OK] Enabled and started {SERVICE_NAME}")
        else:
            subprocess.run(["systemctl", "--user", "enable", SERVICE_NAME], check=True)
            print(f"[OK] Enabled {SERVICE_NAME}")
        return True

    @staticmethod
    def uninstall() -> bool:
        service_path = get_service_file_path()
        try:
            subprocess.run(["systemctl", "--user", "stop", SERVICE_NAME], check=False)
            subprocess.run(["systemctl", "--user", "disable", SERVICE_NAME], check=False)
        except Exception:
            pass

        if service_path.exists():
            service_path.unlink()
            print(f"[OK] Removed service file {service_path}")

        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
        print(f"[OK] Service {SERVICE_NAME} uninstalled.")
        return True

    @staticmethod
    def start() -> None:
        subprocess.run(["systemctl", "--user", "start", SERVICE_NAME], check=True)
        print(f"[OK] Started {SERVICE_NAME}")

    @staticmethod
    def stop() -> None:
        subprocess.run(["systemctl", "--user", "stop", SERVICE_NAME], check=True)
        print(f"[OK] Stopped {SERVICE_NAME}")

    @staticmethod
    def restart() -> None:
        subprocess.run(["systemctl", "--user", "restart", SERVICE_NAME], check=True)
        print(f"[OK] Restarted {SERVICE_NAME}")

    @staticmethod
    def status() -> None:
        subprocess.run(["systemctl", "--user", "status", SERVICE_NAME])

    @staticmethod
    def logs(follow: bool = False, lines: int = 50) -> None:
        cmd = ["journalctl", "--user", "-u", SERVICE_NAME, "-n", str(lines)]
        if follow:
            cmd.append("-f")
        else:
            cmd.append("--no-pager")
        subprocess.run(cmd)
