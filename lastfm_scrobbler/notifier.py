import shutil
import subprocess
from typing import Optional


class Notifier:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.notify_send_bin = shutil.which("notify-send")

    def notify(
        self,
        title: str,
        message: str,
        urgency: str = "low",
        icon: str = "audio-speakers",
        expire_time_ms: int = 3000,
    ) -> None:
        if not self.enabled or not self.notify_send_bin:
            return

        try:
            cmd = [
                self.notify_send_bin,
                "-a",
                "Last.fm Scrobbler",
                "-u",
                urgency,
                "-t",
                str(expire_time_ms),
                "-i",
                icon,
                title,
                message,
            ]
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except Exception:
            # Notifications are optional and should never crash the daemon
            pass

    def now_playing(self, artist: str, track: str, album: Optional[str] = None) -> None:
        body = f"{artist} - {track}"
        if album:
            body += f"\nAlbum: {album}"
        self.notify(
            title="Now Playing",
            message=body,
            icon="media-playback-start",
            expire_time_ms=3000,
        )

    def scrobbled(self, artist: str, track: str) -> None:
        self.notify(
            title="Last.fm Scrobbled",
            message=f"{artist} - {track}",
            icon="emblem-default",
            expire_time_ms=3000,
        )
