from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import CustomUser, Vehicle, ServiceType, ServiceBooking, Payment, Invoice, Notification

class CustomUserAdmin(UserAdmin):
    model = CustomUser
    list_display = ['username', 'email', 'full_name', 'phone', 'role', 'is_active']
    fieldsets = UserAdmin.fieldsets + (
        ('Custom Info', {'fields': ('full_name', 'phone', 'role', 'theme_preference', 'profile_image')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Custom Info', {'fields': ('full_name', 'phone', 'role', 'theme_preference', 'profile_image')}),
    )

admin.site.register(CustomUser, CustomUserAdmin)
admin.site.register(Vehicle)
admin.site.register(ServiceType)
admin.site.register(ServiceBooking)
admin.site.register(Payment)
admin.site.register(Invoice)
admin.site.register(Notification)
