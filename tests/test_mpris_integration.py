import multiprocessing
import time
import unittest
import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

from lastfm_scrobbler.config import Config
from lastfm_scrobbler.mpris import MPRISMonitor


def run_mock_player_process(ready_event, stop_event):
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()

    class MockPlayer(dbus.service.Object):
        def __init__(self):
            bus_name = dbus.service.BusName(
                "org.mpris.MediaPlayer2.mock_test_integration", bus=bus
            )
            super().__init__(bus_name, "/org/mpris/MediaPlayer2")

        @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="ss", out_signature="v")
        def Get(self, interface, prop):
            if prop == "PlaybackStatus":
                return dbus.String("Playing", variant_level=1)
            elif prop == "Metadata":
                meta = dbus.Dictionary({
                    dbus.String("xesam:artist"): dbus.Array([dbus.String("Pink Floyd")], signature="s"),
                    dbus.String("xesam:title"): dbus.String("Comfortably Numb"),
                    dbus.String("xesam:album"): dbus.String("The Wall"),
                    dbus.String("mpris:length"): dbus.Int64(382000000),
                }, signature="sv", variant_level=1)
                return meta
            elif prop == "Identity":
                return dbus.String("Mock Test Player", variant_level=1)
            elif prop == "Position":
                return dbus.Int64(45000000, variant_level=1)
            return dbus.String("", variant_level=1)

        @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="s", out_signature="a{sv}")
        def GetAll(self, interface):
            if interface == "org.mpris.MediaPlayer2.Player":
                meta = dbus.Dictionary({
                    dbus.String("xesam:artist"): dbus.Array([dbus.String("Pink Floyd")], signature="s"),
                    dbus.String("xesam:title"): dbus.String("Comfortably Numb"),
                    dbus.String("xesam:album"): dbus.String("The Wall"),
                    dbus.String("mpris:length"): dbus.Int64(382000000),
                }, signature="sv")
                return dbus.Dictionary({
                    dbus.String("PlaybackStatus"): dbus.String("Playing", variant_level=1),
                    dbus.String("Metadata"): dbus.Dictionary(meta, signature="sv", variant_level=1),
                    dbus.String("Position"): dbus.Int64(45000000, variant_level=1),
                }, signature="sv")
            elif interface == "org.mpris.MediaPlayer2":
                return dbus.Dictionary({
                    dbus.String("Identity"): dbus.String("Mock Test Player", variant_level=1),
                    dbus.String("CanQuit"): dbus.Boolean(False, variant_level=1),
                    dbus.String("CanRaise"): dbus.Boolean(False, variant_level=1),
                }, signature="sv")
            return dbus.Dictionary({}, signature="sv")

    mock = MockPlayer()
    loop = GLib.MainLoop()

    def check_stop():
        if stop_event.is_set():
            loop.quit()
            return False
        return True

    GLib.timeout_add(100, check_stop)
    ready_event.set()
    loop.run()


class TestMPRISIntegration(unittest.TestCase):
    def test_mpris_detection_and_metadata(self):
        ready_event = multiprocessing.Event()
        stop_event = multiprocessing.Event()
        proc = multiprocessing.Process(
            target=run_mock_player_process, args=(ready_event, stop_event)
        )
        proc.start()

        try:
            self.assertTrue(ready_event.wait(timeout=5.0))
            time.sleep(0.2)

            cfg = Config()
            monitor = MPRISMonitor(cfg)

            players = monitor.list_player_bus_names()
            self.assertIn("org.mpris.MediaPlayer2.mock_test_integration", players)

            track = monitor.get_active_playing_track()
            self.assertIsNotNone(track)
            self.assertEqual(track.artist, "Pink Floyd")
            self.assertEqual(track.title, "Comfortably Numb")
            self.assertEqual(track.album, "The Wall")
            self.assertEqual(track.duration, 382)
            self.assertEqual(track.playback_status, "Playing")

        finally:
            stop_event.set()
            proc.join(timeout=2.0)
            if proc.is_alive():
                proc.terminate()


if __name__ == "__main__":
    unittest.main()
