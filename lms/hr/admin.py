from django.contrib import admin
from .models import PasswordPolicy

@admin.register(PasswordPolicy)
class PasswordPolicyAdmin(admin.ModelAdmin):
    list_display = (
        "min_length",
        "require_uppercase",
        "require_lowercase",
        "require_digits",
        "require_special",
        "last_updated",
    )
