"""Daily boundary semantics, including overnight and overlapping pause windows."""
from datetime import datetime
import unittest
from zoneinfo import ZoneInfo

try:
    from custom_components.whatsminer_local.schedule import in_pause, pause_times
    HAS_HA = True
except ImportError:
    HAS_HA = False


@unittest.skipUnless(HAS_HA, 'Home Assistant is not installed')
class TestDailySchedule(unittest.TestCase):
    def at(self, hour, minute=0):
        return datetime(2026, 12, 3, hour, minute, tzinfo=ZoneInfo('Asia/Irkutsk'))

    def test_exact_default_boundaries_every_day(self):
        times = pause_times({})
        for hour, minute, expected in [(6,59,False),(7,0,True),(8,59,True),(9,0,False),
                                       (16,59,False),(17,0,True),(19,59,True),(20,0,False)]:
            with self.subTest(hour=hour, minute=minute):
                self.assertEqual(in_pause(self.at(hour, minute), times), expected)
        self.assertTrue(in_pause(self.at(7).replace(day=6), times))  # Sunday uses the same schedule.

    def test_overnight_and_overlapping_windows(self):
        overnight = pause_times({'pause_1_start':'23:00:00','pause_1_end':'02:00:00'})
        self.assertTrue(in_pause(self.at(0), overnight))
        self.assertTrue(in_pause(self.at(23), overnight))
        self.assertFalse(in_pause(self.at(2), overnight))
        overlap = pause_times({'pause_1_end':'10:00:00','pause_2_start':'09:00:00','pause_2_end':'12:00:00'})
        self.assertTrue(in_pause(self.at(10), overlap))
        self.assertFalse(in_pause(self.at(12), overlap))

    def test_invalid_times_rejected(self):
        for config in ({'pause_1_start': None}, {'pause_1_start':'25:00:00'},
                       {'pause_1_start':'07:00:00+08:00'}, {'pause_2_end':'17:00:00'}):
            with self.subTest(config=config), self.assertRaises(ValueError):
                pause_times(config)
