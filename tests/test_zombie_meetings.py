import os, pathlib, sys, unittest
from datetime import date, datetime, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import zombie_meetings as zm

ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
UID:1@example.com
SUMMARY:Weekly Sync
DTSTART:20230102T100000
DTEND:20230102T110000
RRULE:FREQ=WEEKLY
ATTENDEE:mailto:a@example.com
ATTENDEE:mailto:b@example.com
END:VEVENT
BEGIN:VEVENT
UID:2@example.com
SUMMARY:Real meeting
DTSTART:20261215T150000
DTEND:20261215T160000
DESCRIPTION:Agenda: decide the thing.
END:VEVENT
END:VCALENDAR
"""

class Parse(unittest.TestCase):
    def test_parse_ics(self):
        events = zm.parse_ics(ICS)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["attendees"], 2)
        self.assertEqual(events[0]["rrule"], "FREQ=WEEKLY")

    def test_weekly_expansion_in_window(self):
        events = zm.parse_ics(ICS)
        occ = zm.expand(events[0], datetime(2026, 12, 14), datetime(2027, 1, 11))
        self.assertEqual(len(occ), 4)

    def test_byday_weekdays_only(self):
        event = {"summary": "Standup", "start": datetime(2026, 12, 14, 9, 30),
                 "end": datetime(2026, 12, 14, 10), "rrule": "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR",
                 "attendees": 5, "description": "", "created": None}
        occ = zm.expand(event, datetime(2026, 12, 14), datetime(2026, 12, 28))
        self.assertTrue(all(o["start"].weekday() < 5 for o in occ))
        self.assertEqual(len(occ), 10)

class Analyze(unittest.TestCase):
    def test_zombie_scores_high(self):
        r = zm.analyze(zm.parse_ics(ICS), today=date(2026, 12, 14))
        self.assertTrue(r["kill_list"])
        self.assertEqual(r["kill_list"][0]["summary"], "Weekly Sync")
        self.assertGreater(r["estimated_cost"], 0)

    def test_demo(self):
        r = zm.analyze(zm._demo(date(2026, 12, 14)), today=date(2026, 12, 14))
        self.assertGreater(r["meetings"], 20)
        self.assertEqual(r["friday_evening"], 4)

class Privacy(unittest.TestCase):
    def test_no_network_code(self):
        src = pathlib.Path(zm.__file__).read_text()
        for banned in ("socket", "urllib", "requests", "http.client"):
            self.assertNotIn(banned, src)

if __name__ == "__main__":
    unittest.main()
