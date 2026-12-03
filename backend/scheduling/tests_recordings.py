import base64
import hashlib
import hmac
import json
import time
from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from scheduling.models import Meeting, MeetingAttendee, MeetingRecording, MeetingType

SECRET = base64.b64encode(b"test-webhook-secret-bytes").decode()
WEBHOOK = "/api/scheduling/daily/webhook/"


def make_user(username, role, **extra):
    return User.objects.create_user(
        username=username, email=f"{username}@example.com", password="StrongPass123!",
        role=role, is_active=True, **extra,
    )


def signed(body, secret=SECRET, ts=None):
    ts = str(ts or int(time.time()))
    sig = base64.b64encode(
        hmac.new(base64.b64decode(secret), f"{ts}.".encode() + body, hashlib.sha256).digest()
    ).decode()
    return {"HTTP_X_WEBHOOK_TIMESTAMP": ts, "HTTP_X_WEBHOOK_SIGNATURE": sig}


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="noreply@example.com",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
)
@patch.dict("os.environ", {"DAILY_WEBHOOK_SECRET": SECRET, "DAILY_API_KEY": "test-key"})
class MeetingRecordingTests(TestCase):
    def setUp(self):
        self.coach = make_user("rec-coach", "trainer", first_name="James", is_approved=True)
        self.client_user = make_user("rec-client", "client", first_name="Claire")
        self.outsider = make_user("rec-outsider", "client")
        self.admin = make_user("rec-admin", "admin")
        mt = MeetingType.objects.create(name="Program Session", requires_trainers=True)
        self.meeting = Meeting.objects.create(
            title="Program 1 Coaching", meeting_type=mt, scheduled_by=self.coach,
            scheduled_at=timezone.now() - timedelta(hours=1), duration=timedelta(hours=1),
            status="completed", daily_room_name="meeting-99-abc",
        )
        MeetingAttendee.objects.create(meeting=self.meeting, user=self.client_user, role="client")
        MeetingAttendee.objects.create(meeting=self.meeting, user=self.coach, role="trainer")
        self.api = APIClient()

    def _event(self, recording_id="rec-1", room="meeting-99-abc"):
        return json.dumps({
            "version": "1.0.0", "type": "recording.ready-to-download", "id": "evt-1",
            "payload": {"recording_id": recording_id, "room_name": room, "start_ts": int(time.time()) - 600,
                        "status": "finished", "duration": 540},
            "event_ts": time.time(),
        }).encode()

    def _post(self, body, headers):
        return self.client.post(WEBHOOK, data=body, content_type="application/json", **headers)

    def test_ready_recording_emails_both_participants_once(self):
        body = self._event()
        response = self._post(body, signed(body))
        self.assertEqual(response.status_code, 200, response.content)
        recording = MeetingRecording.objects.get(daily_recording_id="rec-1")
        self.assertEqual(recording.meeting, self.meeting)
        self.assertEqual(recording.duration_seconds, 540)
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), sorted([self.client_user.email, self.coach.email]))
        self.assertIn(f"/recordings/{recording.id}", mail.outbox[0].body)
        self.assertIn("Program 1 Coaching", mail.outbox[0].subject)

        # Daily retries / duplicate deliveries don't re-send.
        self._post(body, signed(body))
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(MeetingRecording.objects.count(), 1)

    def test_bad_or_missing_signature_is_rejected(self):
        body = self._event()
        self.assertEqual(self._post(body, {}).status_code, 401)
        wrong = signed(body, secret=base64.b64encode(b"other").decode())
        self.assertEqual(self._post(body, wrong).status_code, 401)
        old = signed(body, ts=int(time.time()) - 3600)
        self.assertEqual(self._post(body, old).status_code, 401)
        self.assertEqual(MeetingRecording.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_daily_verification_ping_is_acknowledged(self):
        self.assertEqual(self._post(b'{"test": "test"}', {}).status_code, 200)

    def test_unknown_room_is_saved_without_email(self):
        body = self._event(recording_id="rec-x", room="unknown-room")
        self.assertEqual(self._post(body, signed(body)).status_code, 200)
        self.assertIsNone(MeetingRecording.objects.get(daily_recording_id="rec-x").meeting)
        self.assertEqual(len(mail.outbox), 0)

    @patch("scheduling.recording_views.requests.get")
    def test_only_participants_and_admin_get_video_link(self, mock_get):
        mock_get.return_value = MagicMock(status_code=200, json=lambda: {"download_link": "https://daily/video.mp4"})
        mock_get.return_value.raise_for_status = lambda: None
        recording = MeetingRecording.objects.create(meeting=self.meeting, daily_recording_id="rec-2", room_name="meeting-99-abc")
        url = f"/api/scheduling/recordings/{recording.id}/"

        for user in (self.client_user, self.coach, self.admin):
            self.api.force_authenticate(user)
            response = self.api.get(url)
            self.assertEqual(response.status_code, 200, user.username)
            self.assertEqual(response.data["videoUrl"], "https://daily/video.mp4")

        self.api.force_authenticate(self.outsider)
        self.assertEqual(self.api.get(url).status_code, 403)
        self.api.force_authenticate(None)
        self.assertEqual(self.api.get(url).status_code, 401)

    @patch("scheduling.recording_views.sync_recent_recordings", return_value=0)
    def test_list_shows_only_my_meetings(self, _sync):
        MeetingRecording.objects.create(meeting=self.meeting, daily_recording_id="rec-3", room_name="meeting-99-abc")
        self.api.force_authenticate(self.client_user)
        self.assertEqual(len(self.api.get("/api/scheduling/recordings/").data["recordings"]), 1)
        self.api.force_authenticate(self.outsider)
        self.assertEqual(len(self.api.get("/api/scheduling/recordings/").data["recordings"]), 0)

    @patch("scheduling.recording_views.requests.get")
    def test_list_imports_missed_recordings_from_daily_without_email(self, mock_get):
        from django.core.cache import cache

        cache.clear()
        mock_get.return_value = MagicMock(json=lambda: {"data": [
            {"id": "rec-missed", "room_name": "meeting-99-abc", "status": "finished", "start_ts": int(time.time()), "duration": 30},
            {"id": "rec-live", "room_name": "meeting-99-abc", "status": "in-progress"},
        ]})
        mock_get.return_value.raise_for_status = lambda: None

        for user in (self.client_user, self.coach):
            self.api.force_authenticate(user)
            ids = [r["id"] for r in self.api.get("/api/scheduling/recordings/").data["recordings"]]
            self.assertEqual(len(ids), 1, user.username)

        self.assertEqual(MeetingRecording.objects.get(daily_recording_id="rec-missed").meeting, self.meeting)
        self.assertFalse(MeetingRecording.objects.filter(daily_recording_id="rec-live").exists())
        self.assertEqual(mock_get.call_count, 1)  # throttled: second request did not call Daily
        self.assertEqual(len(mail.outbox), 0)


class RecordButtonTokenTests(TestCase):
    """Who sees Daily's Record button: staff yes (even if they didn't schedule), clients no."""

    def setUp(self):
        self.sales = make_user("tok-sales", "sales")
        self.coach = make_user("tok-coach", "trainer", is_approved=True)
        self.client_user = make_user("tok-client", "client")
        mt = MeetingType.objects.create(name="Sales Call")
        self.meeting = Meeting.objects.create(
            title="Sales Meeting with Jack", meeting_type=mt, scheduled_by=self.sales,
            scheduled_at=timezone.now(), duration=timedelta(hours=1),
            daily_room_name="meeting-tok", is_daily_room_active=True,
        )

    @patch("services.daily_service.requests.post")
    def _token_props(self, user, mock_post):
        mock_post.return_value = MagicMock(status_code=200)
        mock_post.return_value.json.return_value = {"token": "t"}
        with patch.dict("os.environ", {"DAILY_API_KEY": "test-key"}):
            self.meeting.get_daily_room_token(user)
        return mock_post.call_args.kwargs["json"]["properties"]

    def test_coach_who_did_not_schedule_can_record(self):
        props = self._token_props(self.coach)
        self.assertFalse(props["is_owner"])
        self.assertNotIn("enable_recording_ui", props)

    def test_scheduler_can_record(self):
        props = self._token_props(self.sales)
        self.assertTrue(props["is_owner"])
        self.assertNotIn("enable_recording_ui", props)

    def test_client_cannot_record(self):
        props = self._token_props(self.client_user)
        self.assertFalse(props["is_owner"])
        self.assertIs(props["enable_recording_ui"], False)
