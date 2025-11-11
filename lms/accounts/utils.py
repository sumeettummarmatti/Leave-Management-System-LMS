# lms/accounts/utils.py
from django.core.cache import cache

ACTIVE_USER_KEY_PREFIX = "active_user_"

def mark_user_logged_in(email, session_key):
    cache.set(f"{ACTIVE_USER_KEY_PREFIX}{email}", session_key, timeout=None)

def is_user_logged_in_elsewhere(email, current_session_key=None):
    existing = cache.get(f"{ACTIVE_USER_KEY_PREFIX}{email}")
    return existing is not None and existing != current_session_key

def mark_user_logged_out(email):
    cache.delete(f"{ACTIVE_USER_KEY_PREFIX}{email}")
