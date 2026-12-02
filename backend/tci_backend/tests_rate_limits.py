"""Rate limits: signed-in users are limited per account, not per shared office IP."""
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User

OFFICE_IP = "203.0.113.10"


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    IP_BAN_RATE="5/minute",
)
class OfficeIpRateLimitTests(TestCase):
    def setUp(self):
        cache.clear()

    def _browser_for(self, user):
        b = APIClient(REMOTE_ADDR=OFFICE_IP)
        b.cookies[settings.JWT_ACCESS_COOKIE] = str(RefreshToken.for_user(user).access_token)
        return b

    def _user(self, n):
        return User.objects.create_user(
            username=f"u{n}", email=f"u{n}@example.com", password="StrongPass123!",
            role="client", is_active=True,
        )

    def test_signed_in_colleagues_on_one_ip_are_not_banned(self):
        browsers = [self._browser_for(self._user(n)) for n in range(4)]
        for _ in range(3):
            for b in browsers:  # 12 requests from one IP, limit is 5/minute
                self.assertEqual(b.get("/api/auth/me").status_code, 200)

    def test_anonymous_traffic_from_one_ip_is_still_banned(self):
        anon = APIClient(REMOTE_ADDR=OFFICE_IP)
        codes = [anon.get("/api/auth/me").status_code for _ in range(8)]
        self.assertIn(429, codes)

    def test_forged_cookie_does_not_bypass_ip_limit(self):
        anon = APIClient(REMOTE_ADDR=OFFICE_IP)
        anon.cookies[settings.JWT_ACCESS_COOKIE] = "forged.token.value"
        codes = [anon.get("/api/auth/me").status_code for _ in range(8)]
        self.assertIn(429, codes)

    def test_burst_limit_is_per_user_not_per_ip(self):
        from tci_backend.throttling import BurstRateThrottle

        a, b = self._user(1), self._user(2)
        req_a = type("R", (), {"user": a, "META": {"REMOTE_ADDR": OFFICE_IP}})()
        req_b = type("R", (), {"user": b, "META": {"REMOTE_ADDR": OFFICE_IP}})()
        t = BurstRateThrottle()
        self.assertNotEqual(t.get_cache_key(req_a, None), t.get_cache_key(req_b, None))
