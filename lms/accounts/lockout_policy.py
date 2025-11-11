"""
Account Lockout Policy Configuration - Story 4.6

In-memory configuration for account lockout settings.
"""


class AccountLockoutPolicy:
    """In-memory account lockout policy configuration."""
    
    def __init__(self, max_failed_attempts=5, lockout_duration_minutes=30):
        self.max_failed_attempts = max_failed_attempts
        self.lockout_duration_minutes = lockout_duration_minutes


ACTIVE_LOCKOUT_POLICY = AccountLockoutPolicy(
    max_failed_attempts=5,
    lockout_duration_minutes=30
)
