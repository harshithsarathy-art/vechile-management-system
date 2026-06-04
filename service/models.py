from django.db import models
from django.contrib.auth.models import AbstractUser
from django.conf import settings

class CustomUser(AbstractUser):
    ROLE_CHOICES = (
        ('customer', 'Customer'),
        ('admin', 'Admin'),
    )

    phone = models.CharField(max_length=20, blank=True, null=True)
    full_name = models.CharField(max_length=255, blank=True, null=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='customer')
    theme_preference = models.CharField(max_length=10, default='dark')
    profile_image = models.ImageField(upload_to='profile_images/', blank=True, null=True)
    # New optional preference fields for account settings
    email_alerts = models.BooleanField(default=True)
    sms_alerts = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.username} ({self.role})"

class Vehicle(models.Model):
    TYPE_CHOICES = (('Bike', 'Bike'), ('Car', 'Car'), ('Truck', 'Truck'))
    FUEL_CHOICES = (('Petrol', 'Petrol'), ('Diesel', 'Diesel'), ('Electric', 'Electric'), ('Hybrid', 'Hybrid'))
    
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='vehicles')
    vehicle_number = models.CharField(max_length=50, unique=True)
    rc_number = models.CharField(max_length=50, blank=True, null=True)
    brand = models.CharField(max_length=100)
    model = models.CharField(max_length=100)
    vehicle_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    fuel_type = models.CharField(max_length=20, choices=FUEL_CHOICES)
    purchase_year = models.IntegerField()
    mileage = models.IntegerField(default=0)
    insurance_expiry = models.DateField(blank=True, null=True)
    image = models.ImageField(upload_to='vehicle_images/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.brand} {self.model} ({self.vehicle_number})"

    @property
    def total_bookings(self):
        return self.bookings.count()

    @property
    def last_service_date(self):
        last_service = self.bookings.filter(status='completed').order_by('-scheduled_date').first()
        return last_service.scheduled_date if last_service else None

    @property
    def upcoming_service(self):
        from django.utils import timezone
        today = timezone.now().date()
        return self.bookings.filter(
            status__in=['pending', 'approved', 'in_progress'],
            scheduled_date__gte=today
        ).order_by('scheduled_date').first()

    @property
    def insurance_days_left(self):
        from django.utils import timezone
        today = timezone.now().date()
        if not self.insurance_expiry:
            return None
        return (self.insurance_expiry - today).days

    @property
    def insurance_status(self):
        days_left = self.insurance_days_left
        if days_left is None:
            return 'unknown'
        if days_left < 0:
            return 'expired'
        elif days_left <= 30:
            return 'expiring'
        else:
            return 'valid'

    @property
    def service_due_status(self):
        from django.utils import timezone
        today = timezone.now().date()
        if (timezone.now() - self.created_at).days <= 7:
            return 'new'
        if self.insurance_status == 'expired':
            return 'insurance_expired'
        last_svc = self.last_service_date
        if not last_svc:
            return 'due'
        if (today - last_svc).days > 180:
            return 'due'
        return 'active'

class ServiceType(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField()
    estimated_price = models.DecimalField(max_digits=10, decimal_places=2)
    duration = models.CharField(max_length=50) # e.g. '2 Hours', '1 Day'
    icon = models.CharField(max_length=50, default='fa-wrench') # FontAwesome class

    def __str__(self):
        return self.name

class ServiceBooking(models.Model):

    STATUS_CHOICES = (
        ('pending', 'Pending Approval'),
        ('approved', 'Approved'),
        ('in_progress', 'In Progress'),
        ('confirmed', 'Confirmed'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled')
    )
    
    PRIORITY_CHOICES = (
        ('normal', 'Normal'),
        ('urgent', 'Urgent'),
        ('emergency', 'Emergency')
    )
    PICKUP_CHOICES = (
        ('center', 'Bring to service center'),
        ('pickup', 'Doorstep pickup'),
        ('both', 'Pickup + Drop')
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='bookings')
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='bookings')
    service_type = models.ForeignKey(ServiceType, on_delete=models.SET_NULL, null=True)
    service_types = models.ManyToManyField(ServiceType, blank=True, related_name='bookings_multi')
    scheduled_date = models.DateField()
    scheduled_time = models.TimeField(null=True, blank=True)
    additional_notes = models.TextField(blank=True, null=True)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='normal')
    pickup_option = models.CharField(max_length=20, choices=PICKUP_CHOICES, default='center')
    address = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    cost = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    final_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    payment_status = models.CharField(max_length=20, default='unpaid') # unpaid, paid
    assigned_mechanic = models.CharField(max_length=100, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.vehicle.vehicle_number} - {self.service_type} ({self.status})"

class Payment(models.Model):
    booking = models.OneToOneField(ServiceBooking, on_delete=models.CASCADE, related_name='payment')
    payment_method = models.CharField(max_length=50) # e.g., 'credit_card', 'upi'
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_status = models.CharField(max_length=20, default='success')
    transaction_id = models.CharField(max_length=100, unique=True)
    paid_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Payment {self.transaction_id} for Booking {self.booking.id}"

class Invoice(models.Model):
    booking = models.OneToOneField(ServiceBooking, on_delete=models.CASCADE, related_name='invoice')
    invoice_number = models.CharField(max_length=100, unique=True)
    generated_at = models.DateTimeField(auto_now_add=True)
    pdf_path = models.FileField(upload_to='invoices/', blank=True, null=True)

    def __str__(self):
        return f"Invoice {self.invoice_number}"

class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=255)
    message = models.TextField()
    notification_type = models.CharField(max_length=50, default='info') # info, success, warning, error
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']