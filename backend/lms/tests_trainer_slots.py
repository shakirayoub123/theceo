"""Client booking: coach free slots never include times that have already passed."""
from datetime import datetime
from decimal import Decimal
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from lms.models import Enrollment, Service

UTC = ZoneInfo("UTC")


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class TrainerFreeSlotsTests(TestCase):
    def setUp(self):
        cache.clear()
        coach = User.objects.create_user(
            username="coach", email="coach@example.com", password="StrongPass123!",
            role="trainer", is_active=True, is_approved=True,
        )
        self.client_user = User.objects.create_user(
            username="client", email="client@example.com", password="StrongPass123!",
            role="client", is_active=True,
        )
        self.program = Service.objects.create(
            title="Program", description="d", price=Decimal("1.00"), trainer=coach,
        )
        Enrollment.objects.create(user=self.client_user, service=self.program)
        from people.models import Client
        Client.objects.filter(user=self.client_user).update(program_status="paid")
        User.objects.filter(pk=self.client_user.pk).update(status="paid")
        self.api = APIClient()
        self.api.force_authenticate(self.client_user)

    def _free_days(self, now):
        with patch("django.utils.timezone.now", return_value=now):
            r = self.api.get(f"/api/lms/client/schedule/{self.program.id}/")
        self.assertEqual(r.status_code, 200, r.data)
        return r.data["freeDays"]

    def test_today_only_offers_future_hours(self):
        now = datetime(2030, 1, 2, 14, 20, tzinfo=UTC)  # a Wednesday
        free = self._free_days(now)
        self.assertEqual(free["02-01-2030"], ["15:00", "16:00", "17:00", "18:00"])
        self.assertEqual(free["03-01-2030"][0], "09:00")  # tomorrow is untouched

    def test_today_dropped_once_last_slot_has_started(self):
        now = datetime(2030, 1, 2, 18, 5, tzinfo=UTC)
        free = self._free_days(now)
        self.assertNotIn("02-01-2030", free)

    def test_every_offered_slot_can_be_booked(self):
        now = datetime(2030, 1, 2, 14, 20, tzinfo=UTC)
        free = self._free_days(now)
        with patch("django.utils.timezone.now", return_value=now):
            r = self.api.post(
                f"/api/lms/client/scheduleMeeting/{self.program.id}/",
                {"date": "02-01-2030", "time": free["02-01-2030"][0]}, format="json",
            )
        self.assertEqual(r.status_code, 201, r.data)
