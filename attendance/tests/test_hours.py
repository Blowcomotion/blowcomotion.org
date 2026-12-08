import datetime

from django.test import TestCase, override_settings

from attendance.hours import hours_played
from blowcomotion.blocks import HoursPlayedBlock
from blowcomotion.models import AttendanceRecord, CachedGig, Member


def day(n):
    return datetime.date(2026, 1, n)


@override_settings(GIGO_BAND_NAME="Blowcomotion")
class HoursPlayedTests(TestCase):
    def setUp(self):
        self.members = [Member.objects.create(first_name=f"M{i}", last_name="X") for i in range(3)]

    def record(self, n, notes, member=0):
        return AttendanceRecord.objects.create(date=day(n), member=self.members[member], notes=notes)

    def gig(self, n, set_time, end_time, status="Confirmed", gig_id=None, title=None):
        return CachedGig.objects.create(
            gig_id=gig_id or n, title=title or f"Gig {n}", date=day(n), gig_status=status, band="Blowcomotion",
            raw_data={"set_time": set_time, "end_time": end_time},
        )

    def test_counts_rehearsal_and_performance_days(self):
        # Three people at one rehearsal: one rehearsal, three attendances.
        self.record(1, "Rehearsal", member=0)
        self.record(1, "Rehearsal: sectionals", member=1)
        AttendanceRecord.objects.create(date=day(1), guest_name="Guest", notes="Guest - Rehearsal")
        # Untagged notes are a rehearsal.
        self.record(2, None)
        # A gig titled "Rehearsal ..." is still only a performance.
        self.record(3, "Performance: Dress Rehearsal Gala")
        self.gig(3, "23:30", "01:00")  # crosses midnight UTC: 1.5 h
        # A same-day performance and rehearsal count once each; no cached gig uses the default.
        self.record(4, "Performance; Rehearsal")
        # Unconfirmed gig and missing times fall back to the default.
        self.record(5, "Performance")
        self.gig(5, "18:00", "20:00", status="Cancelled")
        self.record(6, "Performance")
        self.gig(6, "18:00", "")

        hours = hours_played(rehearsal_hours=2, default_performance_hours=1)

        self.assertEqual(hours["rehearsals"], 3)  # days 1, 2, 4
        self.assertEqual(hours["performances"], 4)  # days 3, 4, 5, 6
        self.assertEqual(hours["rehearsal_attendance"], 5)  # 3 + 1 + 1
        self.assertEqual(hours["performance_attendance"], 4)
        self.assertEqual(hours["total_attendance"], 9)
        self.assertEqual(hours["rehearsal_hours"], 10)
        self.assertEqual(hours["performance_hours"], 1.5 + 1 + 1 + 1)
        self.assertEqual(hours["total_hours"], 14.5)

    def test_performance_hours_multiply_by_attendees(self):
        self.record(13, "Performance: Gig 13", member=0)
        self.record(13, "Performance: Gig 13", member=1)
        AttendanceRecord.objects.create(date=day(13), guest_name="Guest", notes="Guest - Performance: Gig 13")
        self.gig(13, "18:00", "19:30")
        hours = hours_played(2, 1)
        self.assertEqual(hours["performance_attendance"], 3)
        self.assertEqual(hours["performance_hours"], 4.5)

    def test_counts_only_the_gig_named_in_attendance(self):
        self.record(7, "Performance: Parade")
        self.gig(7, "16:00", "17:00", gig_id=70, title="Parade")
        self.gig(7, "20:00", "23:00", gig_id=71, title="Festival")
        self.assertEqual(hours_played(2, 1)["performance_hours"], 1)

    def test_unnamed_attendee_gets_the_gig_others_named(self):
        self.record(14, "Performance: Parade", member=0)
        self.record(14, "Performance: warmup", member=1)
        self.gig(14, "16:00", "17:00", gig_id=140, title="Parade")
        self.gig(14, "20:00", "22:00", gig_id=141, title="Festival")
        self.assertEqual(hours_played(2, 1)["performance_hours"], 2)

    def test_unnamed_performance_counts_every_gig_that_day(self):
        self.record(8, "Performance")
        self.gig(8, "16:00", "17:00", gig_id=80)
        self.gig(8, "20:00", "", gig_id=81)  # no end time: default hours
        self.assertEqual(hours_played(2, 1.5)["performance_hours"], 2.5)

    def test_semicolon_in_free_text_is_not_another_event(self):
        self.record(9, "Performance: Played; great crowd")
        self.record(10, "Rehearsal: prep; Performance next week")
        hours = hours_played(2, 1)
        self.assertEqual((hours["rehearsals"], hours["performances"]), (1, 1))

    def test_title_match_is_exact(self):
        self.record(11, "Performance: Pride Parade")
        self.gig(11, "16:00", "17:00", gig_id=110, title="Parade")
        self.gig(11, "18:00", "21:00", gig_id=111, title="Pride Parade")
        self.assertEqual(hours_played(2, 1)["performance_hours"], 3)

    def test_end_before_set_uses_default(self):
        self.record(12, "Performance")
        self.gig(12, "18:00", "17:00")
        self.assertEqual(hours_played(2, 1.5)["performance_hours"], 1.5)

    def test_days_limits_to_recent_attendance(self):
        today = datetime.date.today()
        AttendanceRecord.objects.create(date=today - datetime.timedelta(days=5), guest_name="G", notes="Guest - Rehearsal")
        AttendanceRecord.objects.create(date=today - datetime.timedelta(days=45), guest_name="G", notes="Guest - Rehearsal")
        self.assertEqual(hours_played(2, 1, days=30)["rehearsals"], 1)
        self.assertEqual(hours_played(2, 1)["rehearsals"], 2)

    def test_block_renders_selected_totals(self):
        self.record(1, "Rehearsal")
        block = HoursPlayedBlock()
        value = block.to_python({
            "headline": "Hours",
            "rehearsal_hours": 2,
            "default_performance_hours": 1,
            "days": None,
            "show_rehearsal_hours": True,
            "show_performance_hours": False,
            "show_total_hours": True,
        })
        html = block.render(value)
        self.assertIn("hours rehearsing<br>1 attendance at 1 rehearsal", html)
        self.assertNotIn("hours performing", html)
        self.assertIn("total hours playing music", html)
        self.assertIn("All time", html)

    def test_block_defaults_to_past_100_days(self):
        block = HoursPlayedBlock()
        self.assertEqual(block.to_python({})["days"], 100)
        self.assertIn("In the past 100 days", block.render(block.to_python({})))
