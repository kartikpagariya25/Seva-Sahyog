from django.core.cache import cache


def client_ip(request) -> str | None:
    return request.META.get("REMOTE_ADDR")


def too_many(request, action: str, limit: int, seconds: int = 3600) -> bool:
    who = request.user.pk if request.user.is_authenticated else client_ip(request)
    key = f"limit:{action}:{who}"
    cache.add(key, 0, seconds)
    return cache.incr(key) > limit
