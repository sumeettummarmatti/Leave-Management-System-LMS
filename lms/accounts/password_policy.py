import re
from django.core.exceptions import ValidationError
from .models import PasswordPolicy
from .password_policy_defaults import ACTIVE_PASSWORD_POLICY


def get_active_policy():
    """
    Return the active PasswordPolicy.
    If no database row exists (model is unmanaged), use default from password_policy_defaults.py
    """
    try:
        # try to fetch last policy if it exists in DB
        return PasswordPolicy.objects.last() or ACTIVE_PASSWORD_POLICY
    except Exception:
        return ACTIVE_PASSWORD_POLICY  # fallback

def validate_password_against_policy(password: str):
    """Validate a raw password against the active policy."""
    policy = get_active_policy()
    if not policy:
        return  # no policy defined → accept any password (backwards compatible)

    errors = []

    if len(password) < policy.min_length:
        errors.append(f"Password must be at least {policy.min_length} characters long.")

    if policy.require_uppercase and not re.search(r"[A-Z]", password):
        errors.append("Password must contain at least one uppercase letter.")

    if policy.require_digit and not re.search(r"\d", password):
        errors.append("Password must contain at least one digit.")

    if policy.require_special and not re.search(r"[^A-Za-z0-9]", password):
        errors.append("Password must contain at least one special character.")

    if policy.require_lowercase and not re.search(r"[a-z]", password):
        errors.append("Password must contain at least one lowercase letter.")

    if errors:
        raise ValidationError(errors)
