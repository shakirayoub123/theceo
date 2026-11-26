import re
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from lms.models import Enrollment, Service
from messaging.routing import websocket_urlpatterns
from people.models import Client


def make_user(username, role, **extra):
    return User.objects.create_user(
        username=username, email=f"{username}@example.com", password="StrongPass123!",
        role=role, is_active=True, **extra,
    )


class ClientStartsChatWithCoachesTests(TestCase):
    """Clients could not message their coaches: they had no contacts and starting a chat was refused."""

    def setUp(self):
        self.coach = make_user("cc-james", "trainer", is_approved=True, first_name="James", last_name="Armstrong")
        self.advisor = make_user("cc-claire", "trainer", is_approved=True, first_name="Claire", last_name="Keogh")
        self.other_coach = make_user("cc-other", "trainer", is_approved=True)
        self.sales = make_user("cc-sales", "sales", first_name="Pete", last_name="Gates")
        self.program = Service.objects.create(
            title="Program 1", description="x", price=Decimal("100"), trainer=self.coach
        )
        self.program.advisors.add(self.advisor)
        self.client_user = make_user("cc-client", "client", first_name="Maria")
        profile = Client.objects.get(user=self.client_user)
        profile.program_status = "paid"
        profile.assigned_sales = self.sales
        profile.save()
        Enrollment.objects.create(user=self.client_user, service=self.program)
        self.api = APIClient()
        self.api.force_authenticate(self.client_user)

    def test_client_contacts_are_their_coaches_and_salesperson(self):
        response = self.api.get("/api/people/chats/contacts/")
        self.assertEqual(response.status_code, 200)
        ids = {c["userId"] for c in response.data["contacts"]}
        self.assertEqual(ids, {str(self.coach.id), str(self.advisor.id), str(self.sales.id)})

    def test_client_can_start_chat_and_send_message_to_coach(self):
        start = self.api.post("/api/people/chats/", {"userId": self.coach.id}, format="json")
        self.assertEqual(start.status_code, 201, start.content)
        chat_id = start.json()["chatId"]

        sent = self.api.post(f"/api/people/chats/{chat_id}/messages/", {"text": "Hello James"}, format="json")
        self.assertEqual(sent.status_code, 201, sent.content)

        coach_api = APIClient()
        coach_api.force_authenticate(self.coach)
        chats = coach_api.get("/api/all-chats/")
        self.assertEqual(chats.status_code, 200)
        self.assertIn(chat_id, str(chats.content))

        # Starting again reuses the same conversation, from either side.
        again = coach_api.post("/api/people/chats/", {"userId": self.client_user.id}, format="json")
        self.assertEqual(again.json()["chatId"], chat_id)

    def test_client_cannot_start_chat_outside_their_team(self):
        stranger = make_user("cc-stranger", "client")
        for target in (self.other_coach, stranger):
            response = self.api.post("/api/people/chats/", {"userId": target.id}, format="json")
            self.assertEqual(response.status_code, 403, target.username)

    def test_staff_contacts_unchanged(self):
        coach_api = APIClient()
        coach_api.force_authenticate(self.coach)
        response = coach_api.get("/api/people/chats/contacts/")
        self.assertEqual([c["userId"] for c in response.data["contacts"]], [str(self.client_user.id)])


class MessagingWebsocketRouteTests(TestCase):
    def test_route_accepts_plain_and_ws_prefixed_paths(self):
        pattern = websocket_urlpatterns[0].pattern.regex
        for path in ("messaging/sessions/abc-123", "ws/messaging/sessions/abc-123/"):
            match = re.match(pattern, path)
            self.assertIsNotNone(match, path)
            self.assertEqual(match.group("session_id"), "abc-123")
        self.assertIsNone(re.match(pattern, "ai-chat/messaging/sessions/x"))
