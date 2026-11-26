from decimal import Decimal

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from lms.models import ReferralFee, ReferralPageSettings, ReferralPartner, Service, StripePayment
from lms.referrals import record_referral_fee
from people.models import Client


def make_user(username, role, **extra):
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="StrongPass123!",
        role=role,
        is_active=True,
        **extra,
    )


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AdminReferralEditTests(TestCase):
    def setUp(self):
        self.admin = make_user("edit-admin", "admin")
        coach = make_user("edit-coach", "trainer", is_approved=True)
        program = Service.objects.create(
            title="Live 2:1 Coaching", description="x", price=Decimal("2500"), trainer=coach
        )
        ReferralPartner.objects.create(name="Jane Referrer", partner_type="tci")
        client_user = make_user("edit-client", "client")
        profile = Client.objects.get(user=client_user)
        profile.referred_by = "Jane Referrer"
        profile.save()
        payment = StripePayment.objects.create(
            user=client_user,
            amount=Decimal("2500.00"),
            currency="usd",
            status="succeeded",
            metadata={"program_id": str(program.id)},
        )
        self.fee = record_referral_fee(payment, client_user, service=program)
        self.api = APIClient()
        self.api.force_authenticate(user=self.admin)

    def _patch(self, payload):
        return self.api.patch(
            f"/api/lms/admin/referral-fees/{self.fee.id}/", payload, format="json"
        )

    # ---- fee rate / amount ----
    def test_changing_rate_recalculates_amount(self):
        response = self._patch({"feePercent": 12.5})

        self.assertEqual(response.status_code, 200)
        self.fee.refresh_from_db()
        self.assertEqual(self.fee.fee_rate, Decimal("0.1250"))
        self.assertEqual(self.fee.fee_amount, Decimal("312.50"))
        self.assertEqual(self.fee.fee_label, "12.5% of program price")
        self.assertEqual(response.data["feeAmount"], "312.50")

    def test_custom_amount_keeps_rate_and_is_labelled(self):
        response = self._patch({"feeAmount": "300"})

        self.assertEqual(response.status_code, 200)
        self.fee.refresh_from_db()
        self.assertEqual(self.fee.fee_rate, Decimal("0.1000"))
        self.assertEqual(self.fee.fee_amount, Decimal("300.00"))
        self.assertEqual(self.fee.fee_label, "Custom amount")

    def test_editing_paid_fee_keeps_status_and_payout_details(self):
        self.api.post(
            f"/api/lms/admin/referral-fees/{self.fee.id}/status/",
            {"status": "paid", "note": "TX-123"},
            format="json",
        )
        self.fee.refresh_from_db()
        paid_at = self.fee.paid_at

        response = self._patch({"feePercent": 15, "feeAmount": "375"})

        self.assertEqual(response.status_code, 200)
        self.fee.refresh_from_db()
        self.assertEqual(self.fee.status, "paid")
        self.assertEqual(self.fee.paid_at, paid_at)
        self.assertEqual(self.fee.payout_note, "TX-123")
        self.assertEqual(self.fee.fee_amount, Decimal("375.00"))

    def test_invalid_values_are_rejected(self):
        for payload in ({"feePercent": 101}, {"feePercent": -1}, {"feeAmount": "-5"}, {"feeAmount": "abc"}, {}):
            self.assertEqual(self._patch(payload).status_code, 400, payload)
        self.fee.refresh_from_db()
        self.assertEqual(self.fee.fee_amount, Decimal("250.00"))

    def test_void_fee_cannot_be_edited(self):
        ReferralFee.objects.filter(id=self.fee.id).update(status="void")
        self.assertEqual(self._patch({"feePercent": 20}).status_code, 400)

    def test_non_admin_cannot_edit(self):
        self.api.force_authenticate(user=make_user("edit-sales", "sales"))
        self.assertEqual(self._patch({"feePercent": 20}).status_code, 403)
        self.assertEqual(
            self.api.put("/api/lms/admin/referrals/page-text/", {"introText": "x"}, format="json").status_code,
            403,
        )

    # ---- section text ----
    def test_page_text_defaults_to_empty_then_saves_and_resets(self):
        listing = self.api.get("/api/lms/admin/referrals/")
        self.assertEqual(listing.data["introText"], "")
        self.assertTrue(listing.data["introTextEditable"])

        saved = self.api.put(
            "/api/lms/admin/referrals/page-text/", {"introText": "  New referral policy.  "}, format="json"
        )
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(ReferralPageSettings.load().intro_text, "New referral policy.")
        self.assertEqual(self.api.get("/api/lms/admin/referrals/").data["introText"], "New referral policy.")

        self.api.put("/api/lms/admin/referrals/page-text/", {"introText": ""}, format="json")
        self.assertEqual(self.api.get("/api/lms/admin/referrals/").data["introText"], "")

    def test_page_text_too_long_is_rejected(self):
        response = self.api.put(
            "/api/lms/admin/referrals/page-text/", {"introText": "x" * 5001}, format="json"
        )
        self.assertEqual(response.status_code, 400)
