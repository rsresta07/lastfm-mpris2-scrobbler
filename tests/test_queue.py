import tempfile
import time
import unittest
from pathlib import Path
from lastfm_scrobbler.queue import OfflineQueue


class TestQueue(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_queue.db"
        self.queue = OfflineQueue(db_path=self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_enqueue_and_peek(self):
        self.assertEqual(self.queue.count(), 0)
        rec_id = self.queue.enqueue(
            artist="Daft Punk",
            title="Around The World",
            timestamp=int(time.time()),
            album="Homework",
            duration=429,
        )
        self.assertGreater(rec_id, 0)
        self.assertEqual(self.queue.count(), 1)

        records = self.queue.peek(limit=10)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].artist, "Daft Punk")
        self.assertEqual(records[0].title, "Around The World")
        self.assertEqual(records[0].album, "Homework")
        self.assertEqual(records[0].duration, 429)

    def test_remove(self):
        id1 = self.queue.enqueue("Artist 1", "Track 1", 1000)
        id2 = self.queue.enqueue("Artist 2", "Track 2", 1001)
        self.assertEqual(self.queue.count(), 2)

        removed = self.queue.remove([id1])
        self.assertEqual(removed, 1)
        self.assertEqual(self.queue.count(), 1)

        remaining = self.queue.peek()
        self.assertEqual(remaining[0].id, id2)

    def test_clear(self):
        self.queue.enqueue("Artist 1", "Track 1", 1000)
        self.queue.enqueue("Artist 2", "Track 2", 1001)
        cleared = self.queue.clear()
        self.assertEqual(cleared, 2)
        self.assertEqual(self.queue.count(), 0)

    def test_prune_expired(self):
        old_time = int(time.time()) - (15 * 86400)  # 15 days ago
        recent_time = int(time.time()) - (1 * 86400)  # 1 day ago

        self.queue.enqueue("Old Artist", "Old Track", old_time)
        self.queue.enqueue("Recent Artist", "Recent Track", recent_time)

        pruned = self.queue.prune_expired(max_days=14)
        self.assertEqual(pruned, 1)
        self.assertEqual(self.queue.count(), 1)
        remaining = self.queue.peek()
        self.assertEqual(remaining[0].title, "Recent Track")


if __name__ == "__main__":
    unittest.main()
