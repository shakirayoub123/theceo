"""Hero page 'Schedule a Discovery Call' booking scenarios."""
from datetime import datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from scheduling.models import Meeting, MeetingAttendee, MeetingType

User = get_user_model()
URL = "/api/lms/client/scheduleCall/"
UTC = ZoneInfo("UTC")


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="noreply@example.com",
)
@patch("lms.views.send_ops_email", return_value=True)
class DiscoveryCallBookingTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.meeting_type = MeetingType.objects.create(name="Coaching")
        self.sales = [
            User.objects.create_user(
                username=f"sales{i}", email=f"sales{i}@example.com",
                password="StrongPass123!", role="sales", is_active=True,
            )
            for i in range(2)
        ]
        self.day = (timezone.now() + timedelta(days=1)).date()

    def _book(self, hhmm="10:00", email="prospect@example.com", day=None):
        return self.api.post(
            URL,
            {
                "fullName": "Pat Prospect", "email": email, "phone": "+15550100",
                "programOfInterest": "Program 1: Live Executive Leadership & Org Development",
                "date": (day or self.day).isoformat(), "time": hhmm,
            },
            format="json",
        )

    def _back_to_back(self, user, hours=6):
        start = datetime.combine(self.day, time(9), UTC)
        for h in range(hours):
            meeting = Meeting.objects.create(
                title="Busy", meeting_type=self.meeting_type, scheduled_by=user,
                scheduled_at=start + timedelta(hours=h), duration=timedelta(hours=1),
                status="scheduled",
            )
            MeetingAttendee.objects.create(meeting=meeting, user=user, role="sales")

    def test_books_at_the_entered_time_in_utc(self, _):
        response = self._book("10:00")
        self.assertEqual(response.status_code, 201, response.data)
        meeting = Meeting.objects.get(id=response.data["meeting_id"])
        self.assertEqual(meeting.scheduled_at.astimezone(UTC).hour, 10)

    def test_books_with_free_rep_while_another_is_back_to_back(self, _):
        self._back_to_back(self.sales[0])
        response = self._book("10:00")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["assigned_salesperson"]["email"], self.sales[1].email)

    def test_fully_booked_slot_gives_clear_message(self, _):
        for rep in self.sales:
            self._back_to_back(rep)
        response = self._book("10:00")
        self.assertEqual(response.status_code, 400)
        self.assertIn("fully booked", response.data["error"])
        # A slot after the busy block still books.
        self.assertEqual(self._book("16:00").status_code, 201)

    def test_stale_login_cookie_does_not_block_booking(self, _):
        self.api.cookies[settings.JWT_ACCESS_COOKIE] = "expired.or.invalid.token"
        response = self._book("11:00")
        self.assertEqual(response.status_code, 201, response.data)

    def test_staff_email_is_refused_and_account_untouched(self, _):
        admin = User.objects.create_user(
            username="boss", email="boss@example.com", password="StrongPass123!",
            role="admin", is_active=True,
        )
        old_password = admin.password
        response = self._book("15:00", email="BOSS@example.com")
        self.assertEqual(response.status_code, 400)
        self.assertIn("team account", response.data["error"])
        admin.refresh_from_db()
        self.assertEqual(admin.role, "admin")
        self.assertEqual(admin.password, old_password)

    def test_date_before_today_utc_is_refused(self, _):
        fixed_now = datetime(2030, 1, 2, 1, 0, tzinfo=UTC)
        with patch("django.utils.timezone.now", return_value=fixed_now):
            response = self._book("17:00", day=datetime(2030, 1, 1).date())
        self.assertEqual(response.status_code, 400)

    def test_time_zone_header_is_ignored(self, _):
        response = self.api.post(
            URL,
            {
                "fullName": "Pat Prospect", "email": "tz@example.com", "phone": "+15550100",
                "programOfInterest": "Program 1: Live Executive Leadership & Org Development",
                "date": self.day.isoformat(), "time": "10:00",
            },
            format="json",
            HTTP_X_TIMEZONE="America/New_York",
        )
        self.assertEqual(response.status_code, 201, response.data)
        meeting = Meeting.objects.get(id=response.data["meeting_id"])
        self.assertEqual(meeting.scheduled_at.astimezone(UTC).hour, 10)
