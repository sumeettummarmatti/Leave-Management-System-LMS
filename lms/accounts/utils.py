# lms/accounts/utils.py
from django.core.cache import cache
from django.contrib.sessions.models import Session
from django.utils import timezone

ACTIVE_USER_KEY_PREFIX = "active_user_"

def mark_user_logged_in(email, session_key):
    cache.set(f"{ACTIVE_USER_KEY_PREFIX}{email}", session_key, timeout=None)

def is_user_logged_in_elsewhere(email, current_session_key=None):
    existing = cache.get(f"{ACTIVE_USER_KEY_PREFIX}{email}")
    return existing is not None and existing != current_session_key

def mark_user_logged_out(email):
    cache.delete(f"{ACTIVE_USER_KEY_PREFIX}{email}")

def clear_expired_session_cache(email):
    """Clear cache entry if the session has expired. Story 4.7"""
    cached_session_key = cache.get(f"{ACTIVE_USER_KEY_PREFIX}{email}")
    if cached_session_key:
        try:
            # Check if session exists and is not expired
            session = Session.objects.get(session_key=cached_session_key)
            # Check if session has expired
            if session.expire_date < timezone.now():
                # Session expired, clear the cache
                cache.delete(f"{ACTIVE_USER_KEY_PREFIX}{email}")
        except Session.DoesNotExist:
            # Session doesn't exist in database, clear the cache
            cache.delete(f"{ACTIVE_USER_KEY_PREFIX}{email}")
