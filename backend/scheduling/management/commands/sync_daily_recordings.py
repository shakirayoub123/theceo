"""Import finished Daily.co cloud recordings and link them to meetings.

Use for recordings made before the Daily webhook was configured.
By default nothing is emailed; pass --email to email participants of
recordings that haven't been emailed yet.

    python manage.py sync_daily_recordings [--email]
"""

import os

import requests
from django.core.management.base import BaseCommand

from scheduling.recording_views import (
    DAILY_API,
    _daily_headers,
    email_recording_to_participants,
    save_recording,
)


class Command(BaseCommand):
    help = "Import finished Daily.co recordings and link them to meetings."

    def add_arguments(self, parser):
        parser.add_argument("--email", action="store_true", help="Email participants of new recordings.")

    def handle(self, *args, **options):
        if not os.getenv("DAILY_API_KEY"):
            self.stderr.write("DAILY_API_KEY is not set.")
            return
        imported = emailed = 0
        starting_after = None
        while True:
            params = {"limit": 100}
            if starting_after:
                params["starting_after"] = starting_after
            response = requests.get(f"{DAILY_API}/recordings", headers=_daily_headers(), params=params, timeout=30)
            response.raise_for_status()
            batch = response.json().get("data", [])
            if not batch:
                break
            for item in batch:
                if item.get("status") != "finished":
                    continue
                recording = save_recording(
                    item.get("id"), item.get("room_name"), item.get("start_ts"), item.get("duration")
                )
                imported += 1
                meeting = recording.meeting
                self.stdout.write(
                    f"{item.get('id')} | room {item.get('room_name')} | "
                    f"meeting {meeting.id if meeting else '-'} | emailed {bool(recording.emailed_at)}"
                )
                if options["email"]:
                    emailed += email_recording_to_participants(recording)
            starting_after = batch[-1].get("id")
            if len(batch) < 100:
                break
        self.stdout.write(self.style.SUCCESS(f"Imported {imported} recording(s); sent {emailed} email(s)."))
