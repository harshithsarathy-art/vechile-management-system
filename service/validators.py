from django.core.exceptions import ValidationError
import re

def validate_phone_number(value):
    pattern = re.compile(r'^\+?1?\d{9,15}$')
    if not pattern.match(value):
        raise ValidationError('Phone number must be entered in the format: "+999999999". Up to 15 digits allowed.')

def validate_vehicle_number(value):
    pattern = re.compile(r'^[A-Z]{2}[0-9]{2}[A-Z]{0,2}[0-9]{4}$')
    if not pattern.match(value):
        raise ValidationError('Vehicle number must be in valid format (e.g., MH01AB1234)')
