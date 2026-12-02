"""Meeting access rules shared by the coach (trainer) meeting views."""

from django.conf import settings

from scheduling.models import MeetingAttendee


def is_global_meeting_coach(user):
    """True for the coaches who may join every meeting (Claire and James).

    The list comes from settings.GLOBAL_MEETING_COACH_EMAILS.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "role", "") != "trainer" or not user.is_active:
        return False
    allowed = {
        email.strip().lower()
        for email in getattr(settings, "GLOBAL_MEETING_COACH_EMAILS", [])
        if email and email.strip()
    }
    return (user.email or "").strip().lower() in allowed


def get_meeting_attendee(meeting, user):
    """Return the user's attendee record for this meeting.

    Global coaches are added to any meeting they open as a coach, whoever
    scheduled it, so every later step (join, video token, leave) works.
    """
    attendee = meeting.attendees.filter(user=user).first()
    if attendee is None and is_global_meeting_coach(user):
        attendee, _ = MeetingAttendee.objects.get_or_create(
            meeting=meeting,
            user=user,
            defaults={"role": "trainer", "is_confirmed": True},
        )
    return attendee
