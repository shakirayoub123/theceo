import time

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse

from .throttling import IPBanThrottle, apply_ip_ban

# Paths under MEDIA_URL that must never be served directly.
# Requests to these paths are blocked early, before URL routing,
# so they are denied regardless of whether nginx proxies to Django
# or Django is serving media in DEBUG mode.
PROTECTED_MEDIA_PREFIXES = ("/uploads/ebooks/", "/uploads/newsletters/")
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif")


class ProtectedMediaMiddleware:
    """Return 403 for any direct request to protected upload directories."""

    def __init__(self, get_response):
        self.get_response = get_response
        # Local development against the live DB only (unset in production):
        # cover images are redirected to the live site, which serves them publicly.
        self.allow_image_fallback = bool(getattr(settings, "MEDIA_FALLBACK_URL", ""))

    def __call__(self, request):
        path = request.path
        if self.allow_image_fallback and path.lower().endswith(IMAGE_EXTENSIONS):
            return self.get_response(request)
        for prefix in PROTECTED_MEDIA_PREFIXES:
            if path.startswith(prefix):
                return JsonResponse(
                    {"detail": "Direct file access is not allowed. Use the download API."},
                    status=403,
                )
        return self.get_response(request)


class IPBanMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.ban_prefix = getattr(settings, "IP_BAN_PREFIX", "ipban")
        self.history_prefix = getattr(settings, "IP_BAN_HISTORY_PREFIX", "ipban_history")
        rate = getattr(settings, "IP_BAN_RATE", None)
        # Don't instantiate SimpleRateThrottle directly: DRF raises ImproperlyConfigured
        # unless a throttle has either a .scope or .rate configured.
        self.num_requests, self.duration = IPBanThrottle().parse_rate(rate)

    def __call__(self, request):
        ident = IPBanThrottle().get_ident(request)
        if ident:
            ban_key = f"{self.ban_prefix}:{ident}"
            ban_until = cache.get(ban_key)
            if ban_until:
                remaining = int(ban_until - time.time())
                if remaining > 0:
                    response = JsonResponse(
                        {"detail": "Request was throttled. Try again later."},
                        status=429,
                    )
                    response["Retry-After"] = str(remaining)
                    return response
                cache.delete(ban_key)

            if self.num_requests and self.duration:
                now = time.time()
                history_key = f"{self.history_prefix}:{ident}"
                history = cache.get(history_key, [])
                history = [ts for ts in history if ts > now - self.duration]
                if len(history) >= self.num_requests:
                    ban_seconds = apply_ip_ban(ident)
                    response = JsonResponse(
                        {"detail": "Request was throttled. Try again later."},
                        status=429,
                    )
                    response["Retry-After"] = str(ban_seconds)
                    return response
                history.append(now)
                cache.set(history_key, history, timeout=self.duration)

        return self.get_response(request)


class UserTimezoneMiddleware:
    """Use the viewer's own time zone for this request.

    The frontend sends its IANA zone (e.g. "Europe/Madrid") in the
    X-Timezone header. Meeting times typed into booking forms are then saved in
    that zone, and times returned by the API are converted to it, so everyone
    sees meetings in their own local time. Unknown/missing zones fall back to
    the default (UTC).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        from django.utils import timezone

        name = (request.META.get("HTTP_X_TIMEZONE") or "").strip()
        activated = False
        if name and len(name) <= 64:
            try:
                timezone.activate(ZoneInfo(name))
                activated = True
            except (ZoneInfoNotFoundError, ValueError):
                activated = False
        try:
            return self.get_response(request)
        finally:
            if activated:
                timezone.deactivate()
