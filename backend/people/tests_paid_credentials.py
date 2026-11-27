from decimal import Decimal

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from lms.models import StripePayment
from people.views import send_paid_client_credentials_once

SUBJECT = "Your New Account Credentials - The CEO Influencers"


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="noreply@example.com",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
)
class PaidClientCredentialsEmailTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="paid-client", email="paid-client@example.com", password="OriginalPass123!",
            role="client", is_active=True, first_name="Jim",
        )
        self.payment = StripePayment.objects.create(
            user=self.user, amount=Decimal("100"), currency="usd", status="succeeded",
            metadata={"program_title": "Program 4"},
        )

    def test_client_who_already_logged_in_keeps_their_password(self):
        self.user.last_login = timezone.now()
        self.user.save(update_fields=["last_login"])

        send_paid_client_credentials_once(self.payment, self.user)

        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        self.assertEqual(mail.outbox[0].subject, SUBJECT)
        self.assertNotIn("Temporary password", body)
        self.assertIn("Password: please use your existing password", body)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("OriginalPass123!"))

    def test_sent_only_once_per_payment(self):
        send_paid_client_credentials_once(self.payment, self.user)
        self.payment.refresh_from_db()
        send_paid_client_credentials_once(self.payment, self.user)
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(self.payment.metadata["paid_client_credentials_email_sent"])

    def test_successful_login_is_recorded(self):
        self.assertIsNone(self.user.last_login)
        response = APIClient().post(
            "/api/auth/login", {"email": self.user.email, "password": "OriginalPass123!"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.last_login)
