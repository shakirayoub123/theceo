from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from lms.models import ClientFormAnswers

User = get_user_model()

TEST_CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


@override_settings(
    CACHES=TEST_CACHES,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class ClientAssessmentsViewTests(TestCase):
    """Regression: the endpoint 500'd because ClientFormAnswers was imported from people.models."""

    def setUp(self):
        self.api = APIClient()
        self.user = User.objects.create_user(
            username="assess-client",
            email="assess-client@example.com",
            password="StrongPass123!",
            role="client",
            is_active=True,
        )
        self.api.force_authenticate(user=self.user)

    def test_get_returns_six_assessments(self):
        response = self.api.get("/api/lms/client/assessments/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["totalCount"], 6)
        self.assertEqual(len(response.data["assessments"]), 6)
        self.assertEqual(response.data["completedCount"], 0)

    def test_post_saves_answers_and_marks_assessment_completed(self):
        response = self.api.post(
            "/api/lms/client/assessments/",
            {
                "assessment_id": 1,
                "questionnaire_title": "MBTI – Meyers-Briggs Personality Profile Assessment",
                "data": [{"question": "Q1", "answer": "Introvert"}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            ClientFormAnswers.objects.filter(user_email=self.user.email).exists()
        )

        listing = self.api.get("/api/lms/client/assessments/")
        self.assertEqual(listing.data["completedCount"], 1)
        self.assertTrue(listing.data["assessments"][0]["completed"])
