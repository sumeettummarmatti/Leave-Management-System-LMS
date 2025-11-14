"""
Account Lockout Helper Functions - Story 4.6
"""

from django.utils import timezone
from datetime import timedelta
from .lockout_policy import ACTIVE_LOCKOUT_POLICY
from .utils import mark_user_logged_out

_login_attempts = {}


def check_account_lockout(email):
    """Check if account is locked and return remaining minutes."""
    if email not in _login_attempts:
        return False, 0
    
    attempt_data = _login_attempts[email]
    locked_until = attempt_data.get('locked_until')
    
    if locked_until is None:
        return False, 0
    
    now = timezone.now()
    if now >= locked_until:
        del _login_attempts[email]
        return False, 0
    
    remaining = (locked_until - now).total_seconds() / 60
    return True, int(remaining) + 1


def record_failed_attempt(email):
    """Record failed login and lock account if needed."""
    if email not in _login_attempts:
        _login_attempts[email] = {'attempts': 0, 'locked_until': None}
    
    attempt_data = _login_attempts[email]
    attempt_data['attempts'] += 1
    
    if attempt_data['attempts'] >= ACTIVE_LOCKOUT_POLICY.max_failed_attempts:
        lockout_duration = timedelta(minutes=ACTIVE_LOCKOUT_POLICY.lockout_duration_minutes)
        attempt_data['locked_until'] = timezone.now() + lockout_duration
        mark_user_logged_out(email)


def clear_failed_attempts(email):
    """Clear failed attempts on successful login."""
    if email in _login_attempts:
        del _login_attempts[email]


def get_remaining_attempts(email):
    """Get remaining attempts before lockout."""
    if email not in _login_attempts:
        return ACTIVE_LOCKOUT_POLICY.max_failed_attempts
    
    current_attempts = _login_attempts[email]['attempts']
    remaining = ACTIVE_LOCKOUT_POLICY.max_failed_attempts - current_attempts
    return max(0, remaining)
