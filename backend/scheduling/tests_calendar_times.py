"""Coach and client calendars must show a meeting at the same time.

All meeting times are booked and shown in the server time zone (UTC),
whatever time zone the viewer's browser is in.
"""
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="noreply@example.com",
)
class CoachAndClientCalendarTimesTests(TestCase):
    def setUp(self):
        self.coach = User.objects.create_user(
            username="coach", email="coach@example.com", password="StrongPass123!",
            role="trainer", is_active=True, is_approved=True,
        )
        self.client_user = User.objects.create_user(
            username="client", email="client@example.com", password="StrongPass123!",
            role="client", is_active=True,
        )
        self.day = (timezone.now() + timedelta(days=3)).date()

    def _api(self, user, tz):
        api = APIClient(HTTP_X_TIMEZONE=tz)
        api.force_authenticate(user)
        return api

    def _calendar_times(self, response):
        data = response.data.get("meetings", response.data)
        return [
            (date, m["time"])
            for date, meetings in data.items()
            if isinstance(meetings, list)
            for m in meetings
            if isinstance(m, dict) and "time" in m
        ]

    def test_coach_booking_shows_same_time_on_both_calendars(self):
        booked = self._api(self.coach, "Asia/Kolkata").post(
            "/api/scheduling/trainer/schedule-meeting/",
            {
                "client_uuid": str(self.client_user.id),
                "meeting_date": self.day.isoformat(),
                "meeting_time": "10:00",
                "meeting_title": "Coaching Session",
            },
            format="json",
        )
        self.assertEqual(booked.status_code, 201, booked.data)
        self.assertEqual(booked.data["scheduled_at"].astimezone(timezone.utc).hour, 10)

        params = {"year": self.day.year, "month": self.day.month}
        coach_cal = self._api(self.coach, "Asia/Kolkata").get(
            "/api/lms/trainer/calendar/", params
        )
        client_cal = self._api(self.client_user, "America/New_York").get(
            "/api/lms/client/calendar/", params
        )
        self.assertEqual(coach_cal.status_code, 200)
        self.assertEqual(client_cal.status_code, 200)

        expected = (self.day.isoformat(), "10:00 AM")
        self.assertIn(expected, self._calendar_times(coach_cal))
        self.assertIn(expected, self._calendar_times(client_cal))

    def test_invitation_email_time_is_utc(self):
        from django.core import mail

        self._api(self.coach, "Asia/Kolkata").post(
            "/api/scheduling/trainer/schedule-meeting/",
            {
                "client_uuid": str(self.client_user.id),
                "meeting_date": self.day.isoformat(),
                "meeting_time": "10:00",
                "meeting_title": "Coaching Session",
            },
            format="json",
        )
        client_mail = [m for m in mail.outbox if m.to == [self.client_user.email]]
        self.assertTrue(client_mail)
        self.assertIn(f"{self.day.isoformat()} 10:00 UTC", client_mail[0].body)
