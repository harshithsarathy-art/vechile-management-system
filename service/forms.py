from django import forms
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from django.contrib.auth import get_user_model
from .models import Vehicle, ServiceBooking

User = get_user_model()


class CustomUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = (
            'username',
            'email',
            'phone',
            'role',
            'profile_image',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({
                'class': 'form-control glass-input'
            })


class CustomUserChangeForm(UserChangeForm):
    class Meta:
        model = User
        fields = (
            'username',
            'email',
            'phone',
            'role',
            'profile_image',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({
                'class': 'form-control glass-input'
            })


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = (
            'full_name',
            'email',
            'phone',
            'profile_image',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            attrs = {
                'class': 'form-control glass-input',
            }
            if name == 'full_name':
                attrs.update({'placeholder': ' ', 'autocomplete': 'name'})
            elif name == 'email':
                attrs.update({'placeholder': ' ', 'autocomplete': 'email'})
            elif name == 'phone':
                attrs.update({'placeholder': ' ', 'autocomplete': 'tel'})
                field.widget.input_type = 'tel'
            field.widget.attrs.update(attrs)


class AccountSettingsForm(forms.ModelForm):
    class Meta:
        model = User
        fields = (
            'email_alerts',
            'sms_alerts',
            'theme_preference',
        )
        widgets = {
            'email_alerts': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'sms_alerts': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'theme_preference': forms.Select(
                choices=[('dark', 'Dark'), ('light', 'Light')],
                attrs={'class': 'form-select glass-input'}
            ),
        }


class VehicleForm(forms.ModelForm):
    class Meta:
        model = Vehicle
        fields = (
            'brand',
            'model',
            'vehicle_type',
            'fuel_type',
            'vehicle_number',
            'rc_number',
            'purchase_year',
            'mileage',
            'insurance_expiry',
            'image',
        )
        widgets = {
            'insurance_expiry': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({
                'class': 'form-control glass-input'
            })


class ServiceBookingForm(forms.ModelForm):
    class Meta:
        model = ServiceBooking
        fields = (
            'vehicle',
            'service_type',
            'scheduled_date',
            'scheduled_time',
            'additional_notes',
            'priority',
            'pickup_option',
            'address',
        )
        widgets = {
            'scheduled_date': forms.DateInput(attrs={'type': 'date'}),
            'scheduled_time': forms.TimeInput(attrs={'type': 'time'}),
            'additional_notes': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        if user:
            self.fields['vehicle'].queryset = Vehicle.objects.filter(user=user)

        for field in self.fields.values():
            field.widget.attrs.update({
                'class': 'form-control glass-input'
            })
