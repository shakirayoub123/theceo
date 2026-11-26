import shutil
import tempfile
from decimal import Decimal

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from lms.models import ProgramContract, Service
from people.models import Client

PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
TEMP_MEDIA = tempfile.mkdtemp()


def make_user(username, role, **extra):
    return User.objects.create_user(
        username=username, email=f"{username}@example.com", password="StrongPass123!",
        role=role, is_active=True, **extra,
    )


@override_settings(
    MEDIA_ROOT=TEMP_MEDIA,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="noreply@example.com",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
)
class ProgramContractTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.coach = make_user("claire-coach", "trainer", first_name="Claire", last_name="Keogh", is_approved=True)
        self.admin = make_user("c-admin", "admin")
        self.sales = make_user("c-sales", "sales", first_name="Pete", last_name="Gates")
        self.other_sales = make_user("c-other-sales", "sales")
        self.program = Service.objects.create(
            title="Program 1", description="x", price=Decimal("2500"), trainer=self.coach
        )
        self.client_user = make_user("c-client", "client", first_name="Maria")
        self.profile = Client.objects.get(user=self.client_user)
        self.profile.assigned_sales = self.sales
        self.profile.contract_status = "not_sent"
        self.profile.save()
        self.api = APIClient()

    def _upload(self, user, name="contract.pdf", content=PDF_BYTES):
        self.api.force_authenticate(user=user)
        return self.api.post(
            "/api/lms/program-contracts/",
            {"programId": self.program.id, "title": "Program 1 Contract",
             "file": SimpleUploadedFile(name, content, content_type="application/pdf")},
            format="multipart",
        )

    def test_coach_and_admin_can_add_and_delete(self):
        for user in (self.coach, self.admin):
            response = self._upload(user)
            self.assertEqual(response.status_code, 201, response.data)
            contract_id = response.data["id"]
            self.assertEqual(self.api.delete(f"/api/lms/program-contracts/{contract_id}/").status_code, 200)
        self.assertEqual(ProgramContract.objects.count(), 0)

    def test_sales_and_clients_cannot_add_or_delete(self):
        self.assertEqual(self._upload(self.sales).status_code, 403)
        self.assertEqual(self._upload(self.client_user).status_code, 403)
        contract_id = self._upload(self.coach).data["id"]
        self.api.force_authenticate(user=self.sales)
        self.assertEqual(self.api.delete(f"/api/lms/program-contracts/{contract_id}/").status_code, 403)
        self.assertTrue(ProgramContract.objects.filter(id=contract_id).exists())

    def test_non_document_files_are_rejected(self):
        self.assertEqual(self._upload(self.coach, name="contract.exe", content=b"MZ").status_code, 400)

    def test_sales_can_list_and_download_but_clients_cannot(self):
        contract_id = self._upload(self.coach).data["id"]
        self.api.force_authenticate(user=self.sales)
        listing = self.api.get("/api/lms/program-contracts/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(len(listing.data["contracts"]), 1)
        self.assertFalse(listing.data["canManage"])
        download = self.api.get(f"/api/lms/program-contracts/{contract_id}/download/")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(b"".join(download.streaming_content), PDF_BYTES)

        self.api.force_authenticate(user=self.client_user)
        self.assertEqual(self.api.get("/api/lms/program-contracts/").status_code, 403)
        self.assertEqual(self.api.get(f"/api/lms/program-contracts/{contract_id}/download/").status_code, 403)

    def test_sales_sends_contract_to_client_with_attachment_and_status_updates(self):
        contract_id = self._upload(self.coach).data["id"]
        mail.outbox.clear()
        self.api.force_authenticate(user=self.sales)
        response = self.api.post(
            f"/api/lms/program-contracts/{contract_id}/send/", {"clientUserId": self.client_user.id}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["contractStatus"], "sent_unsigned")
        client_mail = [m for m in mail.outbox if self.client_user.email in m.to]
        self.assertEqual(len(client_mail), 1)
        self.assertEqual(client_mail[0].cc, [self.sales.email])
        self.assertIn("Program 1", client_mail[0].subject)
        self.assertEqual(client_mail[0].attachments[0][1], PDF_BYTES)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.contract_status, "sent_unsigned")

    def test_signed_status_is_never_downgraded(self):
        self.profile.contract_status = "signed"
        self.profile.save()
        contract_id = self._upload(self.coach).data["id"]
        self.api.force_authenticate(user=self.sales)
        self.api.post(f"/api/lms/program-contracts/{contract_id}/send/", {"clientUserId": self.client_user.id}, format="json")
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.contract_status, "signed")

    def test_other_salesperson_and_coach_cannot_send(self):
        contract_id = self._upload(self.coach).data["id"]
        mail.outbox.clear()
        for user in (self.other_sales, self.coach):
            self.api.force_authenticate(user=user)
            response = self.api.post(
                f"/api/lms/program-contracts/{contract_id}/send/", {"clientUserId": self.client_user.id}, format="json"
            )
            self.assertEqual(response.status_code, 403, user.role)
        self.assertEqual(len(mail.outbox), 0)
