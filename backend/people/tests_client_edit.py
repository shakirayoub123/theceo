from datetime import date, time

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from lms.models import ClientFormAnswers
from people.models import Client, Lead

User = get_user_model()

TEST_CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


def make_user(username, role, **extra):
    return User.objects.create_user(
        username=username,
        email=extra.pop("email", f"{username}@example.com"),
        password="StrongPass123!",
        role=role,
        is_active=True,
        **extra,
    )


@override_settings(
    CACHES=TEST_CACHES,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="noreply@example.com",
)
class ClientEditTests(TestCase):
    def setUp(self):
        self.admin = make_user("edit-admin", "admin")
        self.sales = make_user("edit-sales", "sales", first_name="Pete", last_name="Gates")
        self.other_sales = make_user("other-sales", "sales")
        self.user = make_user(
            "typo-client", "client", email="claire.typo@example.com", first_name="Claire", last_name="Keegn"
        )
        self.client_profile = Client.objects.get(user=self.user)
        self.client_profile.assigned_sales = self.sales
        self.client_profile.email = self.user.email
        self.client_profile.program_status = "unpaid"
        self.client_profile.save()
        self.api = APIClient()
        self.url = f"/api/people/clients/{self.user.id}/edit/"

    def _patch(self, payload, as_user=None):
        self.api.force_authenticate(user=as_user or self.admin)
        return self.api.patch(self.url, payload, format="json")

    def test_admin_corrects_name_and_email_and_everything_follows(self):
        ClientFormAnswers.objects.create(
            user_email="claire.typo@example.com", questionnaire_title="MBTI", data=[{"question": "q", "answer": "a"}]
        )
        Lead.objects.create(
            first_name="Claire", last_name="Keegn", email="claire.typo@example.com", phone="1",
            requested_meeting_date=date(2026, 12, 1), requested_meeting_time=time(10, 0),
        )

        response = self._patch({"lastName": "Keegan", "email": "Claire.Fixed@Example.com", "phone": "+34 600"})

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["emailChanged"])
        self.user.refresh_from_db()
        self.client_profile.refresh_from_db()
        self.assertEqual(self.user.email, "claire.fixed@example.com")
        self.assertEqual(self.user.last_name, "Keegan")
        self.assertEqual(self.client_profile.email, "claire.fixed@example.com")
        self.assertEqual(self.client_profile.last_name, "Keegan")
        self.assertEqual(self.client_profile.phone, "+34 600")
        self.assertTrue(ClientFormAnswers.objects.filter(user_email="claire.fixed@example.com").exists())
        self.assertFalse(ClientFormAnswers.objects.filter(user_email="claire.typo@example.com").exists())
        self.assertTrue(Lead.objects.filter(email="claire.fixed@example.com").exists())
        # Login works with the corrected email.
        self.assertTrue(self.user.check_password("StrongPass123!"))

    def test_assigned_salesperson_can_edit(self):
        response = self._patch({"jobTitle": "CEO"}, as_user=self.sales)
        self.assertEqual(response.status_code, 200)
        self.client_profile.refresh_from_db()
        self.assertEqual(self.client_profile.job_title, "CEO")

    def test_others_cannot_edit(self):
        trainer = make_user("edit-coach", "trainer")
        for user in (self.other_sales, trainer, self.user):
            self.assertEqual(self._patch({"firstName": "Hacked"}, as_user=user).status_code, 403, user.role)
        self.api.force_authenticate(user=None)
        self.assertEqual(self.api.patch(self.url, {"firstName": "x"}, format="json").status_code, 401)
        self.client_profile.refresh_from_db()
        self.assertEqual(self.client_profile.first_name, "Claire")

    def test_duplicate_invalid_and_blank_values_are_rejected(self):
        make_user("taken", "client", email="taken@example.com")
        self.assertEqual(self._patch({"email": "TAKEN@example.com"}).status_code, 400)
        self.assertEqual(self._patch({"email": "not-an-email"}).status_code, 400)
        self.assertEqual(self._patch({"firstName": "   "}).status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "claire.typo@example.com")

    def test_status_fields_cannot_be_edited(self):
        response = self._patch({"programStatus": "paid", "firstName": "Claire"})
        self.assertEqual(response.status_code, 400)
        self.client_profile.refresh_from_db()
        self.assertEqual(self.client_profile.program_status, "unpaid")

    def test_get_returns_current_details(self):
        self.api.force_authenticate(user=self.sales)
        response = self.api.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["email"], "claire.typo@example.com")

    def test_resend_login_sets_new_password_and_emails_corrected_address(self):
        self._patch({"email": "claire.fixed@example.com"})
        mail.outbox.clear()

        self.api.force_authenticate(user=self.sales)
        response = self.api.post(f"/api/people/clients/{self.user.id}/resend-login/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["claire.fixed@example.com"])
        self.user.refresh_from_db()
        self.assertFalse(self.user.check_password("StrongPass123!"))

    def test_resend_login_forbidden_for_other_sales(self):
        self.api.force_authenticate(user=self.other_sales)
        response = self.api.post(f"/api/people/clients/{self.user.id}/resend-login/")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(mail.outbox), 0)


@override_settings(CACHES=TEST_CACHES)
class UpdateUserDetailsLockdownTests(TestCase):
    """The old updateUserDetails endpoint used to accept anonymous requests."""

    def test_anonymous_and_non_admin_are_refused(self):
        user = make_user("victim", "client")
        url = f"/api/people/sales/updateUserDetails/{user.id}/"
        api = APIClient()
        self.assertIn(api.put(url, {"program_status": "paid"}, format="json").status_code, (401, 403))
        api.force_authenticate(user=make_user("some-sales", "sales"))
        self.assertEqual(api.put(url, {"program_status": "paid"}, format="json").status_code, 403)
        self.assertNotEqual(Client.objects.get(user=user).program_status, "paid")
