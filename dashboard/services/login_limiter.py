from django.core.cache import cache

LOGIN_TRIES_PER_MINUTE = 5


class LoginLimiter:
    """Dashboard login tries per IP: at most LOGIN_TRIES_PER_MINUTE a minute (fixed window, in the cache)."""

    window_seconds = 60

    def allow(self, ip_address) -> bool:
        """Count a try from ``ip_address``; False once the limit is passed. A cache outage allows the try."""
        key = f"dashboard-login:{ip_address}"
        cache.add(key, 0, self.window_seconds)
        try:
            tries = cache.incr(key)
        except ValueError:  # the key expired between add and incr
            cache.set(key, 1, self.window_seconds)
            tries = 1
        return tries is None or tries <= LOGIN_TRIES_PER_MINUTE
