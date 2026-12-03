"""Meeting recordings: Daily webhook -> email participants -> secure playback.

Endpoints (under /api/scheduling/):
  POST daily/webhook/              Daily.co webhook (HMAC-signed). Handles
                                   "recording.ready-to-download".
  GET  recordings/                 recordings of meetings the user attended
                                   (?meetingId= to filter). Admins see all.
  GET  recordings/<id>/            details + a fresh, short-lived video link
                                   (meeting participants and admins only).

Daily's own download links expire, so emails link to the site's recording page,
which requests a new link each time it is opened.
"""

import base64
import binascii
import hashlib
import hmac
import json
import logging
import os
from datetime import datetime, timezone as dt_timezone

import requests
from django.conf import settings
from django.core.mail import EmailMessage
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Meeting, MeetingRecording

logger = logging.getLogger(__name__)

DAILY_API = os.getenv("DAILY_REST_DOMAIN", "https://api.daily.co/v1")
SITE_URL = getattr(settings, "FRONTEND_BASE_URL", "https://theceoinfluencers.com").rstrip("/")
LINK_VALID_SECONDS = 3 * 60 * 60
WEBHOOK_MAX_SKEW_SECONDS = 5 * 60


def _daily_headers():
    return {"Authorization": f"Bearer {os.getenv('DAILY_API_KEY', '')}"}


def _is_admin(user):
    return user.is_superuser or getattr(user, "role", "") == "admin"


def _can_view(user, recording):
    if _is_admin(user):
        return True
    return bool(recording.meeting_id) and recording.meeting.attendees.filter(user=user).exists()


def _recording_data(recording):
    meeting = recording.meeting
    return {
        "id": recording.id,
        "meetingId": meeting.id if meeting else None,
        "meetingTitle": meeting.title if meeting else recording.room_name,
        "scheduledAt": meeting.scheduled_at.isoformat() if meeting and meeting.scheduled_at else None,
        "recordedAt": recording.recorded_at.isoformat() if recording.recorded_at else None,
        "durationSeconds": recording.duration_seconds,
        "url": f"{SITE_URL}/recordings/{recording.id}",
    }


def _verify_signature(raw_body, timestamp, signature):
    """Daily signs `{timestamp}.{body}` with HMAC-SHA256 using the base64 webhook secret."""
    secret = os.getenv("DAILY_WEBHOOK_SECRET", "")
    if not secret or not timestamp or not signature:
        return False
    try:
        key = base64.b64decode(secret)
        if abs(int(timezone.now().timestamp()) - int(float(timestamp))) > WEBHOOK_MAX_SKEW_SECONDS:
            return False
    except (binascii.Error, ValueError):
        return False
    message = f"{timestamp}.".encode() + raw_body
    expected = base64.b64encode(hmac.new(key, message, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(expected, signature)


def email_recording_to_participants(recording):
    """Email each meeting participant a link to the recording (once per recording)."""
    meeting = recording.meeting
    if meeting is None or recording.emailed_at:
        return 0
    recipients = []
    seen = set()
    for attendee in meeting.attendees.select_related("user"):
        user = attendee.user
        email = (user.email or "").strip().lower()
        if not email or email in seen or not user.is_active:
            continue
        seen.add(email)
        recipients.append(user)

    when = timezone.localtime(meeting.scheduled_at).strftime("%A, %B %d, %Y") if meeting.scheduled_at else ""
    link = f"{SITE_URL}/recordings/{recording.id}"
    sent = 0
    for user in recipients:
        first_name = (user.first_name or "").strip() or "there"
        body = (
            f"Hi {first_name},\n\n"
            f"The recording of your meeting \"{meeting.title}\"{f' on {when}' if when else ''} is now ready.\n\n"
            f"Watch the recording: {link}\n\n"
            "Please log in with your CEO Influencers account to view it. For privacy, the recording "
            "is only available to the people who took part in the meeting.\n\n"
            "This meeting was recorded.\n\n"
            "Best regards,\n"
            "The CEO Influencers Team"
        )
        try:
            sent += EmailMessage(
                subject=f"Your meeting recording is ready - {meeting.title}",
                body=body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[user.email],
            ).send(fail_silently=False)
        except Exception:
            logger.exception("Recording email to %s failed (recording %s)", user.email, recording.id)
    if sent:
        recording.emailed_at = timezone.now()
        recording.save(update_fields=["emailed_at"])
    logger.info("Recording %s: emailed %s of %s participants", recording.id, sent, len(recipients))
    return sent


def save_recording(recording_id, room_name, start_ts=None, duration=None):
    """Create (or fetch) the recording record and link it to its meeting."""
    recorded_at = None
    if start_ts:
        try:
            recorded_at = datetime.fromtimestamp(int(start_ts), tz=dt_timezone.utc)
        except (TypeError, ValueError, OverflowError):
            recorded_at = None
    meeting = Meeting.objects.filter(daily_room_name=room_name).first() if room_name else None
    recording, created = MeetingRecording.objects.get_or_create(
        daily_recording_id=recording_id,
        defaults={
            "meeting": meeting,
            "room_name": room_name or "",
            "duration_seconds": int(duration or 0),
            "recorded_at": recorded_at,
        },
    )
    if not created and recording.meeting_id is None and meeting is not None:
        recording.meeting = meeting
        recording.save(update_fields=["meeting"])
    return recording


SYNC_CACHE_KEY = "daily_recordings_last_sync"
SYNC_INTERVAL_SECONDS = 120


def sync_recent_recordings():
    """Import finished Daily recordings not yet in the database.

    Safety net for when the webhook is missing or fails, so recordings still
    appear on dashboards. Runs at most once per SYNC_INTERVAL_SECONDS and sends
    no email (the webhook and `sync_daily_recordings --email` handle that).
    """
    from django.core.cache import cache

    if not os.getenv("DAILY_API_KEY") or not cache.add(SYNC_CACHE_KEY, 1, SYNC_INTERVAL_SECONDS):
        return 0
    try:
        response = requests.get(
            f"{DAILY_API}/recordings", headers=_daily_headers(), params={"limit": 50}, timeout=10
        )
        response.raise_for_status()
        items = [i for i in response.json().get("data", []) if i.get("status") == "finished" and i.get("id")]
    except Exception:
        logger.exception("Daily recordings sync failed")
        return 0
    # Skip recordings already saved and linked to a meeting; retry unlinked ones.
    linked = set(
        MeetingRecording.objects.filter(
            daily_recording_id__in=[i["id"] for i in items], meeting__isnull=False
        ).values_list("daily_recording_id", flat=True)
    )
    imported = 0
    for item in items:
        if item["id"] in linked:
            continue
        save_recording(item["id"], item.get("room_name"), item.get("start_ts"), item.get("duration"))
        imported += 1
    if imported:
        logger.info("Daily recordings sync imported/linked %s recording(s)", imported)
    return imported


class DailyWebhookView(APIView):
    """Receives Daily.co webhook events."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        raw_body = request.body or b""
        try:
            event = json.loads(raw_body or b"{}")
        except ValueError:
            return Response({"error": "Invalid JSON"}, status=status.HTTP_400_BAD_REQUEST)

        # Daily sends an unsigned test request when a webhook is created; acknowledge it.
        if not isinstance(event, dict) or not event.get("type"):
            return Response({"message": "ok"}, status=status.HTTP_200_OK)

        if not _verify_signature(
            raw_body,
            request.META.get("HTTP_X_WEBHOOK_TIMESTAMP"),
            request.META.get("HTTP_X_WEBHOOK_SIGNATURE"),
        ):
            return Response({"error": "Invalid signature"}, status=status.HTTP_401_UNAUTHORIZED)

        if event.get("type") != "recording.ready-to-download":
            return Response({"message": f"Ignored {event.get('type')}"}, status=status.HTTP_200_OK)

        payload = event.get("payload") or {}
        recording_id = payload.get("recording_id")
        if not recording_id:
            return Response({"error": "Missing recording_id"}, status=status.HTTP_400_BAD_REQUEST)
        recording = save_recording(
            recording_id, payload.get("room_name"), payload.get("start_ts"), payload.get("duration")
        )
        emailed = email_recording_to_participants(recording)
        return Response({"message": "Recording saved", "emailed": emailed}, status=status.HTTP_200_OK)


class RecordingListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        sync_recent_recordings()
        recordings = MeetingRecording.objects.select_related("meeting").exclude(meeting__isnull=True)
        if not _is_admin(request.user):
            recordings = recordings.filter(meeting__attendees__user=request.user)
        meeting_id = request.query_params.get("meetingId")
        if meeting_id:
            recordings = recordings.filter(meeting_id=meeting_id)
        return Response({"recordings": [_recording_data(r) for r in recordings.distinct()[:200]]})


class RecordingDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, recording_id):
        recording = get_object_or_404(MeetingRecording.objects.select_related("meeting"), id=recording_id)
        if not _can_view(request.user, recording):
            return Response(
                {"error": "This recording is only available to the meeting's participants."},
                status=status.HTTP_403_FORBIDDEN,
            )
        data = _recording_data(recording)
        try:
            response = requests.get(
                f"{DAILY_API}/recordings/{recording.daily_recording_id}/access-link",
                headers=_daily_headers(),
                params={"valid_for_secs": LINK_VALID_SECONDS},
                timeout=20,
            )
            response.raise_for_status()
            data["videoUrl"] = response.json().get("download_link")
        except Exception:
            logger.exception("Could not get Daily access link for recording %s", recording.id)
            return Response(
                {**data, "error": "The recording is not available right now. Please try again shortly."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(data, status=status.HTTP_200_OK)
