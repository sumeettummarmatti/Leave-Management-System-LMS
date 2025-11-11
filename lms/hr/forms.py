from django import forms
from accounts.models import PasswordPolicy

class PasswordPolicyForm(forms.ModelForm):
    class Meta:
        model = PasswordPolicy
        fields = ['min_length', 'require_uppercase', 'require_lowercase', 'require_digit', 'require_special']
        widgets = {
            'min_length': forms.NumberInput(attrs={'min': 1}),
            'require_uppercase': forms.CheckboxInput(),
            'require_lowercase': forms.CheckboxInput(),
            'require_digit': forms.CheckboxInput(),
            'require_special': forms.CheckboxInput(),
        }
