"""Sliding-window rate limiter with Redis support and thread-safe in-memory fallback."""

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from app.core.config import get_settings
from app.core.errors import AppError


class RateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._redis = None
        settings = get_settings()
        if settings.redis_url:
            try:
                import redis

                client = redis.from_url(settings.redis_url, socket_connect_timeout=0.5)
                client.ping()
                self._redis = client
            except Exception:
                self._redis = None

    def check_or_raise(self, key: str, limit: int, window_seconds: int) -> None:
        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                now = time.time()
                min_score = now - window_seconds
                pipe.zremrangebyscore(key, 0, min_score)
                pipe.zcard(key)
                pipe.zadd(key, {f"{now}:{time.monotonic_ns()}": now})
                pipe.expire(key, window_seconds)
                _, current_count, _, _ = pipe.execute()
                if int(current_count) >= limit:
                    raise AppError(
                        message="Too many requests. Please wait before trying again.",
                        status_code=429,
                        code="rate_limit_exceeded",
                    )
                return
            except AppError:
                raise
            except Exception:
                # Fall through to in-memory limiter if Redis drops transiently
                pass

        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise AppError(
                    message="Too many requests. Please wait before trying again.",
                    status_code=429,
                    code="rate_limit_exceeded",
                )
            bucket.append(now)


rate_limiter = RateLimiter()
