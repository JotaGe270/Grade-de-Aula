from datetime import time
from django.test import SimpleTestCase

from core.services.time_utils import intervals_overlap, parse_time_mins
from core.solver.constraints import ConstraintTracker, precompute_overlaps


class TimeAndConstraintUnitTests(SimpleTestCase):
    def test_parse_time_mins_accepts_time_and_strings(self):
        self.assertEqual(parse_time_mins(time(8, 30)), 510)
        self.assertEqual(parse_time_mins("19:00:00"), 1140)
        self.assertEqual(parse_time_mins("07:45"), 465)
        self.assertIsNone(parse_time_mins(None))
        self.assertIsNone(parse_time_mins("invalid"))

    def test_intervals_overlap(self):
        self.assertTrue(intervals_overlap(0, 480, 540, 0, 510, 570))
        self.assertFalse(intervals_overlap(0, 480, 540, 0, 540, 600))
        self.assertFalse(intervals_overlap(0, 480, 540, 1, 480, 540))
        self.assertFalse(intervals_overlap(0, None, 540, 0, 480, 540))

    def test_constraint_tracker_blocks_overlapping_slots_and_overload(self):
        slots = [
            {"id": 1, "weekday": 0, "start": "19:00:00", "end": "20:00:00"},
            {"id": 2, "weekday": 0, "start": "19:30:00", "end": "20:30:00"},
            {"id": 3, "weekday": 0, "start": "20:30:00", "end": "21:30:00"},
        ]
        overlaps = precompute_overlaps(slots)
        self.assertEqual(overlaps[1], {1, 2})
        self.assertEqual(overlaps[3], {3})

        tracker = ConstraintTracker(overlaps)
        self.assertTrue(tracker.can_assign(course_id=10, prof_id=1, slot_id=1, duration_mins=60, max_weekly_mins=100))
        tracker.assign(course_id=10, prof_id=1, slot_id=1, duration_mins=60)

        # Overlapping slot blocked for same course and same professor
        self.assertFalse(tracker.can_assign(course_id=10, prof_id=2, slot_id=2, duration_mins=60, max_weekly_mins=120))
        self.assertFalse(tracker.can_assign(course_id=20, prof_id=1, slot_id=2, duration_mins=60, max_weekly_mins=120))
        # Non-overlapping slot blocked if exceeds professor max_weekly_mins
        self.assertFalse(tracker.can_assign(course_id=10, prof_id=1, slot_id=3, duration_mins=60, max_weekly_mins=100))
        self.assertTrue(tracker.can_assign(course_id=10, prof_id=1, slot_id=3, duration_mins=60, max_weekly_mins=120))
