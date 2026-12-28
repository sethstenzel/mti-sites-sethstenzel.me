"""Small per-IP limits. The default in-memory cache is enough: production runs one worker process."""

from django.core.cache import cache
from django.http import HttpResponse
from django.urls import reverse


def client_ip(request):
    # nginx always overwrites X-Real-IP, so visitors cannot forge it.
    return request.headers.get("X-Real-IP") or request.META.get("REMOTE_ADDR", "")


def over_limit(request, name, limit, seconds):
    """Count this request and report whether its IP has gone past the limit."""
    key = f"throttle:{name}:{client_ip(request)}"
    if cache.add(key, 1, seconds):
        return False
    try:
        return cache.incr(key) > limit
    except ValueError:  # Expired between the two calls
        return False


class LoginThrottleMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            request.method == "POST"
            and request.path == reverse("wagtailadmin_login")
            and over_limit(request, "login", limit=10, seconds=15 * 60)
        ):
            return HttpResponse(
                "Too many sign-in attempts. Try again in 15 minutes.", status=429, content_type="text/plain"
            )
        return self.get_response(request)
