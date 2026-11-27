from datetime import datetime, timedelta, timezone as dt_timezone

from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.utils import timezone

from accounts.models import User
from scheduling.calendar_helpers import format_meeting_for_calendar
from scheduling.models import Meeting, MeetingType
from tci_backend.middleware import UserTimezoneMiddleware


class ViewerTimezoneTests(TestCase):
    """Meetings must show at the right local time for each viewer."""

    def setUp(self):
        coach = User.objects.create_user(
            username="tz-coach", email="tz-coach@example.com", password="x", role="trainer"
        )
        mt = MeetingType.objects.create(name="Program Session", requires_trainers=True)
        # 09:00 UTC on 1 Dec 2026 = 10:00 Madrid (CET) = 14:30 Kolkata.
        self.meeting = Meeting.objects.create(
            title="Coaching", meeting_type=mt, scheduled_by=coach,
            scheduled_at=datetime(2026, 12, 1, 9, 0, tzinfo=dt_timezone.utc),
            duration=timedelta(hours=1), status="scheduled",
        )
        self.factory = RequestFactory()

    def _through_middleware(self, view, tz_header=None):
        headers = {"HTTP_X_TIMEZONE": tz_header} if tz_header else {}
        request = self.factory.get("/api/anything/", **headers)
        return UserTimezoneMiddleware(view)(request).content.decode()

    def _calendar_time(self, tz_header=None):
        return self._through_middleware(
            lambda request: HttpResponse(format_meeting_for_calendar(self.meeting)["time"]), tz_header
        )

    def test_same_meeting_shows_each_viewers_local_time(self):
        self.assertEqual(self._calendar_time("Europe/Madrid"), "10:00 AM")
        self.assertEqual(self._calendar_time("Asia/Kolkata"), "02:30 PM")
        self.assertEqual(self._calendar_time("America/New_York"), "04:00 AM")

    def test_missing_or_invalid_zone_falls_back_to_utc(self):
        self.assertEqual(self._calendar_time(), "09:00 AM")
        self.assertEqual(self._calendar_time("Not/AZone"), "09:00 AM")

    def test_booked_time_is_saved_in_the_bookers_zone(self):
        # Same parsing the booking endpoints use: date + "HH:MM" made aware in the current zone.
        def book(request):
            naive = datetime(2026, 12, 1, 10, 0)
            aware = timezone.make_aware(naive, timezone.get_current_timezone())
            return HttpResponse(aware.astimezone(dt_timezone.utc).strftime("%H:%M"))

        self.assertEqual(self._through_middleware(book, "Europe/Madrid"), "09:00")  # 10:00 CET
        self.assertEqual(self._through_middleware(book, "Asia/Kolkata"), "04:30")  # 10:00 IST

    def test_zone_does_not_leak_between_requests(self):
        self._calendar_time("Asia/Kolkata")
        self.assertEqual(timezone.get_current_timezone_name(), "UTC")
