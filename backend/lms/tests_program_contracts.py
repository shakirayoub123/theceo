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

    def test_admin_can_add_and_delete(self):
        response = self._upload(self.admin)
        self.assertEqual(response.status_code, 201, response.data)
        contract_id = response.data["id"]
        self.assertEqual(self.api.delete(f"/api/lms/program-contracts/{contract_id}/").status_code, 200)
        self.assertEqual(ProgramContract.objects.count(), 0)

    def test_coaches_sales_and_clients_cannot_add_edit_or_delete(self):
        for user in (self.coach, self.sales, self.client_user):
            self.assertEqual(self._upload(user).status_code, 403, user.role)
        contract_id = self._upload(self.admin).data["id"]
        url = f"/api/lms/program-contracts/{contract_id}/"
        for user in (self.coach, self.sales):
            self.api.force_authenticate(user=user)
            self.assertEqual(self.api.delete(url).status_code, 403, user.role)
            self.assertEqual(self.api.patch(url, {"title": "x"}, format="multipart").status_code, 403, user.role)
        self.assertEqual(ProgramContract.objects.get(id=contract_id).title, "Program 1 Contract")

    def test_coach_can_list_and_download_but_not_manage(self):
        contract_id = self._upload(self.admin).data["id"]
        self.api.force_authenticate(user=self.coach)
        listing = self.api.get("/api/lms/program-contracts/")
        self.assertEqual(listing.status_code, 200)
        self.assertFalse(listing.data["canManage"])
        self.assertTrue(listing.data["canSend"])
        self.assertEqual(self.api.get(f"/api/lms/program-contracts/{contract_id}/download/").status_code, 200)

    def test_non_document_files_are_rejected(self):
        self.assertEqual(self._upload(self.admin, name="contract.exe", content=b"MZ").status_code, 400)

    def test_sales_can_list_and_download_but_clients_cannot(self):
        contract_id = self._upload(self.admin).data["id"]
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
        contract_id = self._upload(self.admin).data["id"]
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
        contract_id = self._upload(self.admin).data["id"]
        self.api.force_authenticate(user=self.sales)
        self.api.post(f"/api/lms/program-contracts/{contract_id}/send/", {"clientUserId": self.client_user.id}, format="json")
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.contract_status, "signed")

    def test_other_salesperson_and_clients_cannot_send(self):
        contract_id = self._upload(self.admin).data["id"]
        mail.outbox.clear()
        for user in (self.other_sales, self.client_user):
            self.api.force_authenticate(user=user)
            response = self.api.post(
                f"/api/lms/program-contracts/{contract_id}/send/", {"clientUserId": self.client_user.id}, format="json"
            )
            self.assertEqual(response.status_code, 403, user.role)
        self.assertEqual(len(mail.outbox), 0)

    def test_coach_and_admin_can_send_to_any_client(self):
        contract_id = self._upload(self.admin).data["id"]
        for user in (self.coach, self.admin):
            mail.outbox.clear()
            self.api.force_authenticate(user=user)
            response = self.api.post(
                f"/api/lms/program-contracts/{contract_id}/send/", {"clientUserId": self.client_user.id}, format="json"
            )
            self.assertEqual(response.status_code, 200, (user.role, response.data))
            self.assertTrue(any(self.client_user.email in m.to for m in mail.outbox))

    def test_admin_can_rename_and_replace_file(self):
        contract_id = self._upload(self.admin).data["id"]
        old_name = ProgramContract.objects.get(id=contract_id).file.name
        self.api.force_authenticate(user=self.admin)
        renamed = self.api.patch(f"/api/lms/program-contracts/{contract_id}/", {"title": "Program 1 Contract v2"}, format="multipart")
        self.assertEqual(renamed.status_code, 200, renamed.data)
        self.assertEqual(renamed.data["title"], "Program 1 Contract v2")

        new_bytes = PDF_BYTES + b"% v2\n"
        replaced = self.api.patch(
            f"/api/lms/program-contracts/{contract_id}/",
            {"file": SimpleUploadedFile("contract-v2.pdf", new_bytes, content_type="application/pdf")},
            format="multipart",
        )
        self.assertEqual(replaced.status_code, 200, replaced.data)
        contract = ProgramContract.objects.get(id=contract_id)
        self.assertNotEqual(contract.file.name, old_name)
        with contract.file.open("rb") as handle:
            self.assertEqual(handle.read(), new_bytes)
        self.assertEqual(contract.title, "Program 1 Contract v2")

    def test_edit_rules(self):
        contract_id = self._upload(self.admin).data["id"]
        url = f"/api/lms/program-contracts/{contract_id}/"
        self.api.force_authenticate(user=self.sales)
        self.assertEqual(self.api.patch(url, {"title": "x"}, format="multipart").status_code, 403)
        self.api.force_authenticate(user=self.admin)
        self.assertEqual(self.api.patch(url, {"title": "   "}, format="multipart").status_code, 400)
        self.assertEqual(self.api.patch(url, {}, format="multipart").status_code, 400)
        bad = SimpleUploadedFile("bad.exe", b"MZ", content_type="application/octet-stream")
        self.assertEqual(self.api.patch(url, {"file": bad}, format="multipart").status_code, 400)

    def test_recipients_by_role(self):
        unassigned = make_user("c-unassigned", "client")
        other_sales_client = make_user("c-other-client", "client")
        profile = Client.objects.get(user=other_sales_client)
        profile.assigned_sales = self.other_sales
        profile.save()

        def ids(user):
            self.api.force_authenticate(user=user)
            response = self.api.get("/api/lms/program-contracts/recipients/")
            self.assertEqual(response.status_code, 200)
            return {r["userId"] for r in response.data["recipients"]}

        # Sales: own + unassigned clients only.
        self.assertEqual(ids(self.sales), {str(self.client_user.id), str(unassigned.id)})
        # Coaches and admins: every client.
        everyone = {str(self.client_user.id), str(unassigned.id), str(other_sales_client.id)}
        self.assertEqual(ids(self.coach), everyone)
        self.assertEqual(ids(self.admin), everyone)
        self.api.force_authenticate(user=self.client_user)
        self.assertEqual(self.api.get("/api/lms/program-contracts/recipients/").status_code, 403)
