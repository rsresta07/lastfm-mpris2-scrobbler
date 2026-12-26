import argparse
import getpass
import logging
import sys
import time
import webbrowser
from pathlib import Path

from .config import Config, get_config_dir, get_config_path, get_env_path
from .daemon import ScrobblerDaemon
from .lastfm import LastFMClient
from .mpris import MPRISMonitor
from .queue import OfflineQueue
from .service import ServiceManager


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )


def cmd_setup(args) -> None:
    print("=" * 60)
    print("      Last.fm MPRIS2 Scrobbler - Setup & Authentication     ")
    print("=" * 60)
    print("\nTo connect to Last.fm, an API Key and Shared Secret are required.")
    print("If you do not have one, create one for free at:")
    print("  👉 https://www.last.fm/api/account/create\n")

    cfg = Config.load()

    current_key_display = f" [{cfg.api_key[:6]}...]" if cfg.api_key else ""
    api_key = input(f"Enter your Last.fm API Key{current_key_display}: ").strip()
    if not api_key:
        api_key = cfg.api_key

    current_sec_display = " [Saved]" if cfg.api_secret else ""
    api_secret = input(f"Enter your Last.fm API Secret{current_sec_display}: ").strip()
    if not api_secret:
        api_secret = cfg.api_secret

    if not api_key or not api_secret:
        print("\n[Error] Both API Key and API Secret are required to continue.")
        sys.exit(1)

    print("\nChoose an authentication method:")
    print("  1) Web Browser Authorization (Recommended - No password required)")
    print("  2) Username and Password (Password is never saved)")
    print("  3) Manual Session Key Entry")
    choice = input("Select [1/2/3] (default: 1): ").strip() or "1"

    session_key = ""
    username = ""

    if choice == "1":
        print("\nGenerating Last.fm Web Authorization URL...")
        try:
            url, sg = LastFMClient.get_web_auth_url(api_key, api_secret)
            print(f"\nPlease open this URL in your web browser:\n  {url}\n")
            try:
                webbrowser.open(url)
                print("(Opened automatically in your default browser)")
            except Exception:
                pass

            input("Press Enter after clicking 'Yes, allow access' on Last.fm...")
            print("Authorizing...")
            session_key, username = LastFMClient.complete_web_auth(sg, url)
            print(f"[Success] Authenticated as '{username}'!")
        except Exception as e:
            print(f"\n[Error] Web authorization failed: {e}")
            sys.exit(1)

    elif choice == "2":
        uname = input("Last.fm Username: ").strip()
        pwd = getpass.getpass("Last.fm Password: ")
        try:
            print("Authenticating with Last.fm...")
            session_key, username = LastFMClient.password_auth(
                api_key, api_secret, uname, pwd
            )
            print(f"[Success] Authenticated as '{username}'!")
        except Exception as e:
            print(f"\n[Error] Authentication failed: {e}")
            sys.exit(1)

    elif choice == "3":
        session_key = input("Enter your Last.fm Session Key: ").strip()
        username = input("Enter your Last.fm Username (optional): ").strip()

    else:
        print("Invalid choice.")
        sys.exit(1)

    # Save to config
    cfg.api_key = api_key
    cfg.api_secret = api_secret
    cfg.session_key = session_key
    if username:
        cfg.username = username

    config_path = cfg.save()
    print(f"\n[OK] Credentials saved to: {get_env_path()}")
    print(f"[OK] Settings saved to: {config_path}")

    # Verify credentials
    try:
        client = LastFMClient(cfg)
        info = client.verify_credentials()
        print(f"[OK] Connection verified! User: {info['username']} | Total scrobbles: {info['playcount']}")
    except Exception as e:
        print(f"[Warning] Could not verify credentials: {e}")

    # Offer to install systemd service
    print("\nWould you like to install and start the systemd user daemon now?")
    start_service = input("Install systemd service? [Y/n]: ").strip().lower()
    if start_service in ("", "y", "yes"):
        ServiceManager.install(start_now=True)
        print("\nAll done! The scrobbler is now running as a background service.")
        print("Use 'lastfm-scrobbler status' to check playback and scrobbler status.")


def cmd_status(args) -> None:
    cfg = Config.load()
    print("=" * 60)
    print("            Last.fm MPRIS2 Scrobbler - Status              ")
    print("=" * 60)
    print(f"Config path:     {get_config_path()}")
    print(f"Credentials:     {get_env_path()}")
    print(f"Configured:      {'Yes' if cfg.is_configured() else 'No (Run: lastfm-scrobbler setup)'}")

    if cfg.is_configured():
        print(f"Username:        {cfg.username or '(session key saved)'}")
        try:
            client = LastFMClient(cfg)
            info = client.verify_credentials()
            print(f"Last.fm Status:  Connected (Total Scrobbles: {info['playcount']})")
        except Exception as e:
            print(f"Last.fm Status:  Connection error ({e})")
    else:
        print("Last.fm Status:  Not authenticated")

    # Queue info
    queue = OfflineQueue()
    q_count = queue.count()
    print(f"Offline Queue:   {q_count} scrobbles pending")

    # MPRIS Players
    print("\n--- Detected MPRIS2 Players ---")
    monitor = MPRISMonitor(cfg)
    players = monitor.list_player_bus_names()
    if not players:
        print("  No active MPRIS2 players found on D-Bus.")
    else:
        for p in players:
            info = monitor.get_track_info_for_player(p)
            if info:
                allowed = monitor.is_player_allowed(p, info.player_name)
                if not allowed:
                    allow_str = "Blacklisted/Ignored"
                elif cfg.music_only and not info.is_music:
                    allow_str = "Ignored: not music"
                else:
                    allow_str = "Allowed"
                print(f"  • {info.player_name} ({p}) [{allow_str}]")
                print(f"    Status:   {info.playback_status}")
                if info.title:
                    pos_str = f"{info.position}s / " if info.position else ""
                    dur_str = f"{info.duration}s" if info.duration else "Unknown length"
                    print(f"    Track:    {info.display_str} ({pos_str}{dur_str})")
            else:
                print(f"  • {p}")

    # Active track
    active = monitor.get_active_playing_track()
    print("\n--- Active Scrobble Target ---")
    if active:
        print(f"  Player:  {active.player_name}")
        print(f"  Track:   {active.display_str}")
        print(f"  Status:  {active.playback_status}")
    else:
        print("  No track currently actively playing.")
    print("=" * 60)


def cmd_run(args) -> None:
    setup_logging(args.verbose)
    cfg = Config.load()
    if not cfg.is_configured():
        print("[Error] Last.fm is not configured. Please run 'lastfm-scrobbler setup' first.")
        sys.exit(1)

    daemon = ScrobblerDaemon(cfg)
    daemon.start()


def cmd_service(args) -> None:
    action = args.action
    if action == "install":
        ServiceManager.install(start_now=not args.no_start)
    elif action == "uninstall":
        ServiceManager.uninstall()
    elif action == "start":
        ServiceManager.start()
    elif action == "stop":
        ServiceManager.stop()
    elif action == "restart":
        ServiceManager.restart()
    elif action == "status":
        ServiceManager.status()
    elif action == "logs":
        ServiceManager.logs(follow=args.follow, lines=args.lines)
    else:
        print("Unknown service action.")


def cmd_queue(args) -> None:
    queue = OfflineQueue()
    action = args.action
    if action == "list":
        records = queue.peek(limit=50)
        print(f"Offline Scrobble Queue ({len(records)} shown of {queue.count()} total):")
        if not records:
            print("  (Queue is empty)")
        for r in records:
            t_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r.timestamp))
            print(f"  [{r.id}] {r.artist} - {r.title} (Played at {t_str}, Attempts: {r.attempts})")
            if r.last_error:
                print(f"       Error: {r.last_error}")
    elif action == "flush":
        cfg = Config.load()
        client = LastFMClient(cfg, queue)
        flushed = client.flush_queue()
        print(f"[OK] Flushed {flushed} tracks from offline queue.")
    elif action == "clear":
        count = queue.clear()
        print(f"[OK] Cleared {count} tracks from offline queue.")


def cmd_test(args) -> None:
    cfg = Config.load()
    if not cfg.is_configured():
        print("[Error] Not configured. Run 'lastfm-scrobbler setup' first.")
        sys.exit(1)

    client = LastFMClient(cfg)
    print("Testing connection to Last.fm...")
    try:
        info = client.verify_credentials()
        print(f"[OK] Authentication verified! User: {info['username']} (Play count: {info['playcount']})")
    except Exception as e:
        print(f"[Error] Failed to verify authentication: {e}")
        sys.exit(1)

    if args.now_playing:
        artist = args.artist or "Test Artist"
        title = args.title or "Test Track"
        print(f"Sending test 'Now Playing': {artist} - {title}...")
        ok = client.update_now_playing(artist=artist, title=title)
        if ok:
            print("[OK] 'Now Playing' status sent! Check your Last.fm profile page.")
        else:
            print("[Error] Failed to send 'Now Playing'.")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="lastfm-scrobbler",
        description="Lightweight MPRIS2 Last.fm Scrobbler daemon.",
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="Enable verbose debug logging"
    )

    subparsers = parser.add_subparsers(dest="subcommand", help="Available subcommands")

    # setup / auth
    sub_setup = subparsers.add_parser("setup", aliases=["auth"], help="Configure and authenticate with Last.fm")
    sub_setup.set_defaults(func=cmd_setup)

    # run
    sub_run = subparsers.add_parser("run", help="Run the scrobbler daemon in the foreground")
    sub_run.set_defaults(func=cmd_run)

    # status
    sub_status = subparsers.add_parser("status", help="Show current playback and scrobbler status")
    sub_status.set_defaults(func=cmd_status)

    # service
    sub_service = subparsers.add_parser("service", help="Manage systemd user service")
    sub_service.add_argument(
        "action",
        choices=["install", "uninstall", "start", "stop", "restart", "status", "logs"],
        help="Action to perform on systemd service",
    )
    sub_service.add_argument("--no-start", action="store_true", help="Do not start service after install")
    sub_service.add_argument("-f", "--follow", action="store_true", help="Follow logs (for 'logs' action)")
    sub_service.add_argument("-n", "--lines", type=int, default=50, help="Number of lines to show (for 'logs')")
    sub_service.set_defaults(func=cmd_service)

    # queue
    sub_queue = subparsers.add_parser("queue", help="Inspect or flush offline scrobble queue")
    sub_queue.add_argument("action", choices=["list", "flush", "clear"], help="Queue action")
    sub_queue.set_defaults(func=cmd_queue)

    # test
    sub_test = subparsers.add_parser("test", help="Test connection or send test Now Playing")
    sub_test.add_argument("--now-playing", action="store_true", help="Send a test 'Now Playing' signal")
    sub_test.add_argument("--artist", default="Test Artist", help="Artist name for test")
    sub_test.add_argument("--title", default="Test Song", help="Track title for test")
    sub_test.set_defaults(func=cmd_test)

    args = parser.parse_args()
    if not args.subcommand:
        parser.print_help()
        sys.exit(0)

    args.func(args)


if __name__ == "__main__":
    main()
