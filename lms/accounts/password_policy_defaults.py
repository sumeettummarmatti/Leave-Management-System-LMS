from .models import PasswordPolicy

# Default / active password policy (used by the validator)
ACTIVE_PASSWORD_POLICY = PasswordPolicy(
    min_length=8,
    require_uppercase=True,
    require_lowercase=True,
    require_digit=True,
    require_special=False
)
