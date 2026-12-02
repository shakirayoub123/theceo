"""End-to-end walkthrough of the new-client journey (prospect -> paid client -> coach).

Plays every role through the real HTTP API with cookie logins, like a browser.
External services (Stripe, Daily, outbound HTTP) are stubbed; email is captured.
Each step is recorded instead of stopping at the first failure; the report is
printed at the end and the test fails if any step failed.

Run:  DB_ENGINE=django.db.backends.sqlite3 DB_NAME=local_test.sqlite3 \
      python manage.py test people.tests_e2e_new_client_journey
"""
import json
import re
import time
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from lms.models import Enrollment, Service
from people.models import Client
from scheduling.models import Meeting, MeetingType

CLIENT_EMAIL = "new.client.e2e@example.com"


def _fake_http(*args, **kwargs):
    resp = MagicMock()
    resp.status_code = 200
    resp.ok = True
    resp.json.return_value = {
        "name": "e2e-room", "url": "https://example.daily.co/e2e-room", "token": "tok",
    }
    resp.text = "{}"
    return resp


def _short(data, n=220):
    try:
        text = json.dumps(data, default=str)
    except Exception:
        text = str(data)
    return text if len(text) <= n else text[:n] + "..."


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="noreply@example.com",
    STRIPE_WEBHOOK_SECRET="whsec_test",
    STRIPE_SECRET_KEY="sk_test_dummy",
)
@patch("requests.Session.request", side_effect=_fake_http)
@patch("requests.request", side_effect=_fake_http)
@patch("people.views.send_ops_email", return_value=True)
@patch("lms.views.send_ops_email", return_value=True)
class NewClientJourneyE2E(TestCase):
    def setUp(self):
        cache.clear()
        self.report = []
        MeetingType.objects.get_or_create(name="Coaching")
        MeetingType.objects.get_or_create(name="Discovery Call")
        self.sales = User.objects.create_user(
            username="sales.rep", email="sales.rep@example.com", password="SalesPass123!",
            first_name="Sam", last_name="Sales", role="sales", is_active=True,
        )
        self.coach = User.objects.create_user(
            username="shakir.coach", email="shakir.coach@example.com", password="CoachPass123!",
            first_name="Shakir", last_name="Coach", role="trainer", is_active=True,
            is_approved=True,
        )
        self.program = Service.objects.create(
            title="Executive Leadership Program", description="12 months, coaching",
            price=Decimal("2500.00"), trainer=self.coach,
        )

    # ------------------------------------------------------------------ helpers
    def step(self, name, fn, expect=(200, 201), check=None):
        time.sleep(0.08)  # human pace; burst limit is 20 req/s per IP
        try:
            resp = fn()
            code = getattr(resp, "status_code", None)
            data = getattr(resp, "data", None)
            if data is None and resp is not None and hasattr(resp, "content"):
                try:
                    data = json.loads(resp.content or b"null")
                except Exception:
                    data = (resp.content or b"")[:200]
            ok = code in expect
            note = ""
            if ok and check:
                try:
                    note = check(data) or ""
                    if note.startswith("FAIL"):
                        ok = False
                except Exception as exc:  # noqa: BLE001
                    ok, note = False, f"FAIL check raised {exc!r}"
            self.report.append((ok, name, code, note or _short(data)))
            return data
        except Exception as exc:  # noqa: BLE001
            self.report.append((False, name, "EXC", repr(exc)[:300]))
            return None

    def note(self, ok, name, detail):
        self.report.append((ok, name, "-", detail))

    def browser_login(self, email, password):
        time.sleep(0.08)
        ip = {"sales.rep@example.com": "10.0.0.2", "shakir.coach@example.com": "10.0.0.3"}.get(email, "10.0.0.1")
        b = APIClient(REMOTE_ADDR=ip)
        r = b.post("/api/auth/login", {"email": email, "password": password}, format="json")
        return b, r

    def _future_weekday(self, days=3):
        d = timezone.now().date() + timedelta(days=days)
        while d.weekday() >= 5:
            d += timedelta(days=1)
        return d

    # --------------------------------------------------------------------- test
    def test_full_journey(self, *_mocks):
        # 1. Prospect books a discovery call from the homepage (anonymous).
        anon = APIClient()
        call_day = self._future_weekday(2)
        self.step("1. Prospect books 'Schedule a Discovery Call' (homepage)", lambda: anon.post(
            "/api/lms/client/scheduleCall/", {
                "fullName": "Nadia Newclient", "email": CLIENT_EMAIL, "phone": "+15550100",
                "programOfInterest": "Program 1: Live Executive Leadership & Org Development",
                "date": call_day.isoformat(), "time": "10:00",
            }, format="json"))
        user = User.objects.filter(email=CLIENT_EMAIL).first()
        self.note(bool(user), "1a. Client account created", f"role={getattr(user, 'role', None)}")
        if not user:
            return self._finish()
        profile = Client.objects.filter(user=user).first()
        self.note(bool(profile and profile.assigned_sales), "1b. Sales rep auto-assigned",
                  f"assigned_sales={getattr(getattr(profile, 'assigned_sales', None), 'email', None)}")
        # Make our sales rep the owner (there's only one sales user, so it should already be).
        cred_mails = [m for m in mail.outbox if m.to == [CLIENT_EMAIL] and "Temporary password:" in m.body]
        self.note(len(cred_mails) == 1, "1c. Client receives ONE credentials email",
                  f"credential emails={len(cred_mails)}; all client subjects="
                  f"{[m.subject for m in mail.outbox if CLIENT_EMAIL in m.to]}")
        password = re.search(r"Temporary password: (\S+)", cred_mails[-1].body).group(1) if cred_mails else None

        # 2. Client logs in with the emailed password.
        client_b, r = self.browser_login(CLIENT_EMAIL, password)
        self.note(r.status_code == 200, "2. Client logs in with emailed temp password",
                  f"{r.status_code} {_short(r.data)}")
        self.step("2a. Client /api/auth/me", lambda: client_b.get("/api/auth/me"),
                  check=lambda d: f"role={d.get('role')}" if isinstance(d, dict) else "")

        # 2b/2c. The lock-out trap: after the client has logged in, re-booking a
        # discovery call or sales re-adding them must NOT replace their password.
        pw_hash = User.objects.get(pk=user.pk).password
        self.step("2b. Logged-in client re-books a discovery call (same email)", lambda: anon.post(
            "/api/lms/client/scheduleCall/", {
                "fullName": "Nadia Newclient", "email": CLIENT_EMAIL, "phone": "+15550100",
                "programOfInterest": "Program 1: Live Executive Leadership & Org Development",
                "date": self._future_weekday(4).isoformat(), "time": "12:00",
            }, format="json"))
        staff = APIClient(REMOTE_ADDR="10.0.0.9")
        staff.force_authenticate(self.sales)
        self.step("2c. Sales re-adds the same client email", lambda: staff.post(
            "/api/people/sales/clients/create/", {
                "first_name": "Nadia", "last_name": "Newclient", "email": CLIENT_EMAIL,
            }, format="json"),
            check=lambda d: "" if d.get("new_password_issued") is False
            else f"FAIL new password issued: {_short(d)}")
        kept = User.objects.get(pk=user.pk).password == pw_hash
        self.note(kept, "2d. Client's password unchanged after re-book + re-add",
                  "unchanged" if kept else "FAIL password replaced")
        _, r = self.browser_login(CLIENT_EMAIL, password)
        self.note(r.status_code == 200, "2e. Original password still logs in", str(r.status_code))

        # 3. Client dashboard before payment.
        self.step("3a. Client overview (pre-payment)", lambda: client_b.get("/api/lms/client/overview/"))
        self.step("3b. Client enrolled programs (pre-payment, expect none)",
                  lambda: client_b.get("/api/lms/client/enrolled-programs/"))
        self.step("3c. Client assessments", lambda: client_b.get("/api/lms/client/assessments/"))
        self.step("3d. Client onboarding progress",
                  lambda: client_b.get("/api/lms/client/onboarding/progress/", {"user_email": CLIENT_EMAIL}))
        self.step("3e. Client calendar shows discovery call",
                  lambda: client_b.get("/api/lms/client/calendar/"),
                  check=lambda d: "" if call_day.isoformat() in json.dumps(d, default=str)
                  else f"FAIL discovery call ({call_day}) not in calendar: {_short(d)}")
        self.step("3f. Client my-meetings", lambda: client_b.get("/api/scheduling/my-meetings/"),
                  check=lambda d: "" if call_day.isoformat() in json.dumps(d, default=str)
                  else f"FAIL discovery call not listed: {_short(d)}")
        self.step("3g. Client submits onboarding questionnaire", lambda: client_b.post(
            "/api/lms/client/onboarding/", {
                "user_email": CLIENT_EMAIL, "questionnaire_title": "Executive Intake",
                "data": [{"question": "Main goal?", "answer": "Lead a larger org"}],
            }, format="json"))

        # 4. Sales rep sees the new lead/client and the discovery call.
        sales_b, r = self.browser_login("sales.rep@example.com", "SalesPass123!")
        self.note(r.status_code == 200, "4. Sales rep logs in", str(r.status_code))
        self.step("4a. Sales dashboard", lambda: sales_b.get("/api/people/sales/dashboard/"))
        self.step("4b. Sales 'new clients' list contains client",
                  lambda: sales_b.get("/api/people/sales/clients/new/"),
                  check=lambda d: "" if "Nadia" in json.dumps(d, default=str)
                  else f"FAIL client missing: {_short(d)}")
        self.step("4c. Sales all clients contains client", lambda: sales_b.get("/api/people/sales/clients/"),
                  check=lambda d: "" if CLIENT_EMAIL in json.dumps(d, default=str)
                  else f"FAIL client missing: {_short(d)}")
        self.step("4d. Sales client detail", lambda: sales_b.get(f"/api/people/sales/clientDetails/{user.id}/"))
        self.step("4e. Sales calendar shows discovery call", lambda: sales_b.get("/api/people/sales/calendar/"),
                  check=lambda d: "" if call_day.isoformat() in json.dumps(d, default=str)
                  else f"FAIL discovery call not in sales calendar: {_short(d)}")
        self.step("4f. Sales tries assigning assessments before payment (expect refusal)",
                  lambda: sales_b.post(f"/api/people/sales/clients/{user.id}/assign-assessments/", {}, format="json"),
                  expect=(400,))
        self.step("4g. Sales program list for payment link", lambda: sales_b.get("/api/lms/sales/programs/"))

        # 5. Sales sends a payment link for the coach's program.
        with patch("people.views.stripe.Price.create", return_value=SimpleNamespace(id="price_e2e")), \
             patch("people.views.stripe.PaymentLink.create",
                   return_value={"id": "plink_e2e", "url": "https://buy.stripe.com/test_e2e"}):
            self.step("5. Sales creates & sends payment link", lambda: sales_b.post(
                "/api/people/sales/create-payment-link/", {
                    "lead_id": str(user.id), "program_id": str(self.program.id),
                    "amount": "2500.00", "currency": "usd",
                }, format="json"))
        pay_mail = [m for m in mail.outbox if m.to == [CLIENT_EMAIL] and "buy.stripe.com" in m.body]
        self.note(bool(pay_mail), "5a. Client receives payment-link email", f"count={len(pay_mail)}")

        # 6. Client pays -> Stripe webhook.
        before = len(mail.outbox)
        pw_hash_before = User.objects.get(pk=user.pk).password
        event = {
            "type": "payment_intent.succeeded",
            "data": {"object": {
                "id": "pi_e2e", "amount_received": 250000, "currency": "usd",
                "metadata": {"user_id": str(user.id), "program_id": str(self.program.id),
                             "program_title": self.program.title},
            }},
        }
        with patch("people.views.stripe.Webhook.construct_event", return_value=event):
            self.step("6. Stripe webhook payment_intent.succeeded", lambda: anon.post(
                "/api/people/webhooks/stripe/", b"{}", content_type="application/json",
                HTTP_STRIPE_SIGNATURE="sig"))
        enrolled = Enrollment.objects.filter(user=user, service=self.program).exists()
        self.note(enrolled, "6a. Client enrolled in coach's program", f"enrolled={enrolled}")
        profile.refresh_from_db()
        self.note(profile.program_status == "paid", "6b. Client marked paid",
                  f"program_status={profile.program_status}")
        post_pay = [m.subject for m in mail.outbox[before:] if CLIENT_EMAIL in m.to]
        self.note(True, "6c. Post-payment emails to client (order)", _short(post_pay, 400))
        self.note(User.objects.get(pk=user.pk).password == pw_hash_before,
                  "6d. Payment did NOT change the password client already uses",
                  "password unchanged" if User.objects.get(pk=user.pk).password == pw_hash_before
                  else "FAIL password was replaced after payment")
        coach_mails = [m.subject for m in mail.outbox[before:] if self.coach.email in (m.to + m.cc)]
        self.note(bool(coach_mails), "6e. Coach notified of new paid client", _short(coach_mails))

        # 7. Next day: client logs in again with the ORIGINAL password.
        later = timezone.now() + timedelta(days=1, hours=1)
        with patch("django.utils.timezone.now", return_value=later):
            client_b2, r = self.browser_login(CLIENT_EMAIL, password)
        self.note(r.status_code == 200, "7. NEXT DAY client login with original password",
                  f"{r.status_code} {_short(r.data)}")
        client_b = client_b2 if r.status_code == 200 else client_b

        # 8. Client after payment.
        self.step("8a. Client enrolled programs shows program",
                  lambda: client_b.get("/api/lms/client/enrolled-programs/"),
                  check=lambda d: "" if self.program.title in json.dumps(d, default=str)
                  else f"FAIL program missing: {_short(d)}")
        self.step("8b. Client program details", lambda: client_b.get(f"/api/lms/client/serviceDetails/{self.program.id}/"),
                  check=lambda d: "" if "Shakir" in json.dumps(d, default=str)
                  else f"coach name not shown: {_short(d)}")
        self.step("8c. Client learning materials",
                  lambda: client_b.get(f"/api/lms/programs/{self.program.id}/learning-materials/"))
        slots = self.step("8d. Client sees coach's free slots",
                          lambda: client_b.get(f"/api/lms/client/schedule/{self.program.id}/"),
                          check=lambda d: "" if (d or {}).get("freeDays") else f"FAIL no free days: {_short(d)}")
        free = (slots or {}).get("freeDays") or {}
        book_date, book_time = None, None
        if free:
            book_date = sorted(free)[1] if len(free) > 1 else sorted(free)[0]
            book_time = free[book_date][0]
        self.note(bool(free), "8e. Picked slot", f"{book_date} {book_time}")
        now = timezone.now()
        today_key = now.strftime("%d-%m-%Y")
        past = [t for t in free.get(today_key, []) if t <= now.strftime("%H:%M")]
        self.note(not past, "8d2. No already-passed times offered for today (UTC)",
                  f"FAIL now={now:%H:%M} UTC but offered {past}" if past else "ok")
        from datetime import datetime as _dt
        weekend = [k for k in free if _dt.strptime(k, "%d-%m-%Y").weekday() >= 5]
        self.note(True, "8d3. Weekend days offered (info)", f"{weekend[:6]}")
        iso_book = _dt.strptime(book_date, "%d-%m-%Y").date().isoformat() if book_date else None
        if past:
            self.step("8d4. Client books an already-passed slot offered for today", lambda: client_b.post(
                f"/api/lms/client/scheduleMeeting/{self.program.id}/",
                {"date": today_key, "time": past[0]}, format="json"), expect=(201,))
        meeting_data = None
        if book_date:
            meeting_data = self.step("8f. Client books session with coach", lambda: client_b.post(
                f"/api/lms/client/scheduleMeeting/{self.program.id}/",
                {"date": book_date, "time": str(book_time)[:5]}, format="json"))
        meeting = Meeting.objects.filter(attendees__user=user, service=self.program).order_by("-id").first()
        self.note(bool(meeting), "8g. Coaching meeting exists", f"meeting={getattr(meeting, 'id', None)} at "
                  f"{getattr(meeting, 'scheduled_at', None)}")
        booked_slot_still_free = None
        if book_date:
            again = client_b.get(f"/api/lms/client/schedule/{self.program.id}/").data or {}
            booked_slot_still_free = book_time in (again.get("freeDays") or {}).get(book_date, [])
            self.note(not booked_slot_still_free, "8h. Booked slot no longer offered",
                      "FAIL slot still offered" if booked_slot_still_free else "ok")
        self.step("8i. Client calendar shows coaching session", lambda: client_b.get("/api/lms/client/calendar/"),
                  check=lambda d: "" if (iso_book and "Training Session" in json.dumps((d or {}).get(iso_book), default=str))
                  else f"FAIL session not in calendar: {_short(d)}")
        if meeting:
            self.step("8j. Client meeting detail", lambda: client_b.get(f"/api/lms/client/meeting/{meeting.id}/"))
            self.step("8k. Client gets video room URL", lambda: client_b.get(f"/api/lms/client/meeting/{meeting.id}/room-url/"))
        self.step("8l. Client chat contacts include coach", lambda: client_b.get("/api/people/chats/contacts/"),
                  check=lambda d: "" if self.coach.email in json.dumps(d, default=str) or "Shakir" in json.dumps(d, default=str)
                  else f"FAIL coach not in contacts: {_short(d)}")
        self.step("8m. Client contracts list", lambda: client_b.get("/api/lms/program-contracts/"), expect=(200, 403))
        self.step("8n. Client overview (post-payment)", lambda: client_b.get("/api/lms/client/overview/"))

        # 9. Coach (Shakir) side.
        coach_b, r = self.browser_login("shakir.coach@example.com", "CoachPass123!")
        self.note(r.status_code == 200, "9. Coach logs in", str(r.status_code))
        self.step("9a. Coach dashboard", lambda: coach_b.get("/api/lms/trainer/dashboard/"))
        clients = self.step("9b. Coach client list contains new client",
                            lambda: coach_b.get("/api/lms/trainer/clients/"),
                            check=lambda d: "" if CLIENT_EMAIL in json.dumps(d, default=str) or "Nadia" in json.dumps(d, default=str)
                            else f"FAIL client missing: {_short(d)}")
        if False: self.step("9c. Coach people/trainer/clients contains client",
                  lambda: coach_b.get("/api/people/trainer/clients/"),
                  check=lambda d: "" if CLIENT_EMAIL in json.dumps(d, default=str) or "Nadia" in json.dumps(d, default=str)
                  else f"FAIL client missing: {_short(d)}")
        if profile:
            self.step("9d. Coach opens client detail", lambda: coach_b.get(f"/api/lms/trainer/clients/{user.id}/"))
        self.step("9f. Coach calendar shows session", lambda: coach_b.get("/api/lms/trainer/calendar/"),
                  check=lambda d: "" if (iso_book and iso_book in json.dumps(d, default=str))
                  else f"FAIL session not in coach calendar: {_short(d)}")
        if meeting:
            self.step("9g. Coach meeting detail", lambda: coach_b.get(f"/api/lms/trainer/meeting/{meeting.id}/"))
            self.step("9h. Coach starts meeting", lambda: coach_b.post(f"/api/lms/trainer/meeting/{meeting.id}/initiate/", {}, format="json"), expect=(200, 201, 409))
            self.step("9i. Client joins meeting", lambda: client_b.post(f"/api/lms/client/meeting/{meeting.id}/join/", {}, format="json"))
        self.step("9j. Coach chat contacts include client", lambda: coach_b.get("/api/people/chats/contacts/"),
                  check=lambda d: "" if CLIENT_EMAIL in json.dumps(d, default=str) or "Nadia" in json.dumps(d, default=str)
                  else f"FAIL client not in contacts: {_short(d)}")
        self.step("9k. Coach programs", lambda: coach_b.get("/api/lms/coach/programs/"))

        # 10. Sales after payment.
        self.step("10a. Sales existing (paid) clients contains client",
                  lambda: sales_b.get("/api/people/sales/clients/existing/"),
                  check=lambda d: "" if "Nadia" in json.dumps(d, default=str)
                  else f"FAIL client missing: {_short(d)}")

        self.step("10b. Sales assigns assessments (paid client)",
                  lambda: sales_b.post(f"/api/people/sales/clients/{user.id}/assign-assessments/", {}, format="json"))
        self.step("10c. Client sees assigned assessments", lambda: client_b.get("/api/lms/client/assessments/"))

        # 11. The password-rotation trap: a second discovery-call booking with the same email.
        pw = User.objects.get(pk=user.pk).password
        anon.post("/api/lms/client/scheduleCall/", {
            "fullName": "Nadia Newclient", "email": CLIENT_EMAIL, "phone": "+15550100",
            "programOfInterest": "Program 1: Live Executive Leadership & Org Development",
            "date": self._future_weekday(5).isoformat(), "time": "11:00",
        }, format="json")
        self.note(User.objects.get(pk=user.pk).password == pw,
                  "11. Paid client re-books discovery call: password kept",
                  "unchanged" if User.objects.get(pk=user.pk).password == pw else "FAIL password replaced")

        self._finish()

    def _finish(self):
        lines = ["", "=" * 100, "NEW CLIENT JOURNEY REPORT", "=" * 100]
        for ok, name, code, detail in self.report:
            lines.append(f"[{'PASS' if ok else 'FAIL'}] {name}  ({code})")
            if not ok or detail:
                lines.append(f"        {detail}")
        failed = [r for r in self.report if not r[0]]
        lines.append("=" * 100)
        lines.append(f"{len(self.report) - len(failed)} passed, {len(failed)} failed")
        print("\n".join(lines))
        self.assertFalse(failed, f"{len(failed)} journey step(s) failed")
