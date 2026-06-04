from django.contrib.auth import get_user_model
from django.urls import reverse

from .models import Payment, ServiceBooking

User = get_user_model()


def display_name(request):
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {'display_name': ''}

    full_name = (getattr(user, 'full_name', '') or '').strip()
    return {'display_name': full_name or user.username}


def admin_notification_panel(request):
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated or not (user.role == 'admin' or user.is_staff):
        return {}

    booking_items = []
    for booking in ServiceBooking.objects.select_related('user', 'vehicle', 'service_type').order_by('-created_at')[:3]:
        booking_items.append({
            'title': f"Booking #{booking.id}",
            'message': f"{booking.user.full_name or booking.user.username} | {booking.vehicle.vehicle_number} | {booking.get_status_display()}",
            'url': reverse('admin_booking_detail', args=[booking.id]),
            'created_at': booking.created_at,
            'icon': 'fa-calendar-check',
        })

    payment_items = []
    for payment in Payment.objects.select_related('booking__user', 'booking__vehicle').order_by('-paid_at')[:3]:
        payment_items.append({
            'title': f"Payment Rs. {payment.amount}",
            'message': f"{payment.booking.user.full_name or payment.booking.user.username} | {payment.payment_method.replace('_', ' ').title()}",
            'url': reverse('admin_payment_detail', args=[payment.id]),
            'created_at': payment.paid_at,
            'icon': 'fa-credit-card',
        })

    customer_items = []
    for customer in User.objects.filter(role='customer').order_by('-date_joined')[:3]:
        customer_items.append({
            'title': customer.full_name or customer.username,
            'message': f"Registered {customer.date_joined.strftime('%d %b %Y')}",
            'url': reverse('admin_user_detail', args=[customer.id]),
            'created_at': customer.date_joined,
            'icon': 'fa-user-plus',
        })

    alert_items = []
    pending_bookings = ServiceBooking.objects.filter(status='pending').count()
    unpaid_bookings = ServiceBooking.objects.filter(payment_status='unpaid').exclude(status='cancelled').count()
    inactive_customers = User.objects.filter(role='customer', is_active=False).count()

    if pending_bookings:
        alert_items.append({
            'title': 'Pending bookings',
            'message': f"{pending_bookings} booking{'s' if pending_bookings != 1 else ''} need review",
            'url': reverse('admin_bookings'),
            'created_at': None,
            'icon': 'fa-triangle-exclamation',
        })
    if unpaid_bookings:
        alert_items.append({
            'title': 'Outstanding payments',
            'message': f"{unpaid_bookings} booking{'s' if unpaid_bookings != 1 else ''} are still unpaid",
            'url': reverse('admin_payments'),
            'created_at': None,
            'icon': 'fa-circle-dollar-to-slot',
        })
    if inactive_customers:
        alert_items.append({
            'title': 'Suspended customers',
            'message': f"{inactive_customers} customer account{'s' if inactive_customers != 1 else ''} are inactive",
            'url': reverse('admin_users'),
            'created_at': None,
            'icon': 'fa-user-shield',
        })
    if not alert_items:
        alert_items.append({
            'title': 'System stable',
            'message': 'No active alerts right now.',
            'url': reverse('admin_dashboard'),
            'created_at': None,
            'icon': 'fa-shield-heart',
        })

    groups = [
        {'label': 'Bookings', 'items': booking_items, 'empty': 'No recent bookings found.'},
        {'label': 'Payments', 'items': payment_items, 'empty': 'No recent payments found.'},
        {'label': 'Customers', 'items': customer_items, 'empty': 'No recent customer registrations found.'},
        {'label': 'System Alerts', 'items': alert_items, 'empty': 'No active system alerts.'},
    ]

    total_items = sum(len(group['items']) for group in groups)
    return {
        'admin_notification_groups': groups,
        'admin_notification_count': total_items,
    }
