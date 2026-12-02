from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from scheduling.models import Meeting, MeetingAttendee, MeetingType

TEST_CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "test-global-coach-cache",
    }
}


@override_settings(
    CACHES=TEST_CACHES,
    GLOBAL_MEETING_COACH_EMAILS=["global.coach@example.com"],
)
class GlobalCoachMeetingAccessTests(TestCase):
    """Global coaches can open any meeting; other coaches still cannot."""

    def setUp(self):
        self.api = APIClient()
        self.client_user = User.objects.create_user(
            username="gc-client", email="gc-client@example.com", password="x",
            role="client", is_active=True,
        )
        self.sales = User.objects.create_user(
            username="gc-sales", email="gc-sales@example.com", password="x",
            role="sales", is_active=True,
        )
        self.global_coach = User.objects.create_user(
            username="gc-coach", email="Global.Coach@example.com", password="x",
            first_name="Global", last_name="Coach",
            role="trainer", is_active=True, is_approved=True,
        )
        self.other_coach = User.objects.create_user(
            username="gc-other", email="other.coach@example.com", password="x",
            role="trainer", is_active=True, is_approved=True,
        )
        meeting_type, _ = MeetingType.objects.get_or_create(name="Discovery Call")
        # A discovery call: only the client and sales are on it.
        self.meeting = Meeting.objects.create(
            title="Discovery Call with Client",
            meeting_type=meeting_type,
            scheduled_by=self.sales,
            scheduled_at=timezone.now() + timedelta(hours=2),
            duration=timedelta(hours=1),
            status="scheduled",
        )
        MeetingAttendee.objects.create(meeting=self.meeting, user=self.client_user, role="client")
        MeetingAttendee.objects.create(meeting=self.meeting, user=self.sales, role="sales")

    def test_global_coach_can_open_meeting_they_were_not_invited_to(self):
        self.api.force_authenticate(user=self.global_coach)

        response = self.api.get(f"/api/lms/trainer/meeting/{self.meeting.id}/")

        self.assertEqual(response.status_code, 200, response.data)
        attendee = MeetingAttendee.objects.get(meeting=self.meeting, user=self.global_coach)
        self.assertEqual(attendee.role, "trainer")

    def test_opening_twice_does_not_duplicate_attendee(self):
        self.api.force_authenticate(user=self.global_coach)

        self.api.get(f"/api/lms/trainer/meeting/{self.meeting.id}/")
        self.api.get(f"/api/lms/trainer/meeting/{self.meeting.id}/")

        self.assertEqual(
            MeetingAttendee.objects.filter(meeting=self.meeting, user=self.global_coach).count(),
            1,
        )

    def test_other_coach_is_still_blocked(self):
        self.api.force_authenticate(user=self.other_coach)

        response = self.api.get(f"/api/lms/trainer/meeting/{self.meeting.id}/")

        self.assertEqual(response.status_code, 403)
        self.assertFalse(
            MeetingAttendee.objects.filter(meeting=self.meeting, user=self.other_coach).exists()
        )


@override_settings(
    CACHES=TEST_CACHES,
    GLOBAL_MEETING_COACH_EMAILS=["global.coach@example.com"],
)
class TrainerProgramResourcesTests(TestCase):
    """Coaches see a program's learning resources on their meeting page."""

    def setUp(self):
        from lms.models import Service

        self.api = APIClient()
        self.program_coach = User.objects.create_user(
            username="pr-coach", email="pr-coach@example.com", password="x",
            role="trainer", is_active=True, is_approved=True,
        )
        self.global_coach = User.objects.create_user(
            username="pr-global", email="global.coach@example.com", password="x",
            role="trainer", is_active=True, is_approved=True,
        )
        self.other_coach = User.objects.create_user(
            username="pr-other", email="pr-other@example.com", password="x",
            role="trainer", is_active=True, is_approved=True,
        )
        self.program = Service.objects.create(
            title="Program With Resources", description="d", price="100.00",
            trainer=self.program_coach,
        )
        self.url = f"/api/lms/trainer/programs/{self.program.id}/resources/"

    def test_program_coach_gets_resources(self):
        self.api.force_authenticate(user=self.program_coach)
        response = self.api.get(self.url)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("chapters", response.data)
        self.assertIn("files", response.data)

    def test_global_coach_gets_resources(self):
        self.api.force_authenticate(user=self.global_coach)
        self.assertEqual(self.api.get(self.url).status_code, 200)

    def test_unrelated_coach_is_blocked(self):
        self.api.force_authenticate(user=self.other_coach)
        self.assertEqual(self.api.get(self.url).status_code, 403)
