# service/views.py

import logging
import re
from datetime import datetime
from urllib.parse import urlencode

from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth import login, authenticate, logout, get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Sum, Count
from django.utils import timezone
from django.db.models import Q

logger = logging.getLogger(__name__)
from .forms import CustomUserCreationForm, CustomUserChangeForm, ProfileUpdateForm, VehicleForm, ServiceBookingForm, AccountSettingsForm
from .models import Vehicle, ServiceType, ServiceBooking, Payment, Invoice, Notification
from .decorators import customer_required, admin_required
from .services import send_notification, create_payment_for_booking, generate_invoice_for_booking

User = get_user_model()

def home_redirect(request):
    return redirect('login')

@login_required
def dashboard_redirect(request):
    if request.user.role == 'admin' or request.user.is_staff:
        return redirect('admin_dashboard')
    return redirect('customer_dashboard')

# --- AUTHENTICATION VIEWS ---

def login_view(request):
    if request.method == 'POST':
        identifier = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = None

        if identifier:
            user = User.objects.filter(
                Q(username__iexact=identifier) | Q(email__iexact=identifier)
            ).first()

        if user is None:
            messages.error(request, 'User not found.')
            logger.debug('Login failed: user not found for identifier=%s', identifier)
        elif not user.check_password(password):
            messages.error(request, 'Invalid password.')
            logger.debug('Login failed: password mismatch for user=%s', user.username)
            user = None
        elif not user.is_active:
            messages.error(request, 'Account is inactive. Please contact support.')
            logger.debug('Login failed: inactive user=%s', user.username)
            user = None
        else:
            user = authenticate(request, username=user.username, password=password)
            if user is None:
                messages.error(request, 'Authentication backend issue. Please try again later.')
                logger.debug('Login failed during authenticate() for identifier=%s', identifier)

        if user is not None:
            login(request, user)
            if user.is_superuser:
                return redirect('/admin/')
            return redirect('dashboard_redirect')

    return render(request, 'service/auth/login.html')

def register_view(request):
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            login(request, user)
            send_notification(user, "Welcome to Premium Service!", "Your account has been successfully created.")
            return redirect('dashboard_redirect')
    else:
        form = CustomUserCreationForm()
    return render(request, 'service/auth/register.html', {'form': form})

def custom_logout_view(request):
    logout(request)
    return redirect('login')

# --- CUSTOMER VIEWS ---
@login_required
@customer_required
def customer_dashboard(request):
    import datetime
    from .models import CustomUser
    from django.utils import timezone
    from django.db.models import Sum
    debug_user = request.user
    today = timezone.now().date()
    vehicles = Vehicle.objects.filter(user=debug_user)
    for vehicle in vehicles:
        if vehicle.insurance_expiry:
            vehicle.insurance_expiry_days_left = (vehicle.insurance_expiry - today).days
        else:
            vehicle.insurance_expiry_days_left = None
    vehicles_count = vehicles.count()
    active_bookings = ServiceBooking.objects.filter(user=debug_user).exclude(status__in=['completed', 'cancelled'])
    active_bookings_count = active_bookings.count()
    recent_bookings = ServiceBooking.objects.filter(user=debug_user).order_by('-created_at')[:5]
    total_spent = Payment.objects.filter(booking__user=debug_user, payment_status='success').aggregate(Sum('amount'))['amount__sum'] or 0
    notifications = Notification.objects.filter(user=debug_user).order_by('-created_at')[:5]
    upcoming_booking = ServiceBooking.objects.filter(user=debug_user, scheduled_date__gte=today).exclude(status__in=['completed','cancelled']).order_by('scheduled_date').first()
    invoices_count = Invoice.objects.filter(booking__user=debug_user).count()
    total_completed = ServiceBooking.objects.filter(user=debug_user, status='completed').count()
    pending_payments_count = ServiceBooking.objects.filter(user=debug_user, payment_status='unpaid').exclude(status='cancelled').count()
    timeline_items = []
    upcoming_bookings = ServiceBooking.objects.filter(user=debug_user, scheduled_date__gte=today).exclude(status__in=['completed','cancelled']).order_by('scheduled_date')
    for booking in upcoming_bookings:
        date_diff = (booking.scheduled_date - today).days
        if date_diff == 0:
            date_label = "Today"
        elif date_diff == 1:
            date_label = "Tomorrow"
        else:
            date_label = booking.scheduled_date.strftime('%d %b')
        timeline_items.append({
            'date': booking.scheduled_date,
            'label': date_label,
            'title': f"{booking.service_type.name if booking.service_type else 'Service'} - {booking.vehicle.brand}",
            'type': 'service',
            'detail': f"Status: {booking.get_status_display()}"
        })
    for vehicle in vehicles:
        if vehicle.insurance_expiry and vehicle.insurance_expiry >= today:
            date_diff = (vehicle.insurance_expiry - today).days
            if date_diff == 0:
                date_label = "Today"
            elif date_diff == 1:
                date_label = "Tomorrow"
            else:
                date_label = vehicle.insurance_expiry.strftime('%d %b')
            timeline_items.append({
                'date': vehicle.insurance_expiry,
                'label': date_label,
                'title': f"Insurance Renewal - {vehicle.brand}",
                'type': 'insurance',
                'detail': f"Reg: {vehicle.vehicle_number}"
            })
    timeline_items.sort(key=lambda x: x['date'])
    timeline_items = timeline_items[:5]
    chart_labels = []
    chart_data = []
    for i in range(5, -1, -1):
        month_offset = today.month - i
        year_offset = today.year
        while month_offset <= 0:
            month_offset += 12
            year_offset -= 1
        month_date = datetime.date(year_offset, month_offset, 1)
        month_name = month_date.strftime('%b %Y')
        month_sum = Payment.objects.filter(
            booking__user=debug_user,
            payment_status='success',
            paid_at__year=year_offset,
            paid_at__month=month_offset
        ).aggregate(Sum('amount'))['amount__sum'] or 0
        chart_labels.append(month_name)
        chart_data.append(float(month_sum))
    context = {
        'vehicles': vehicles,
        'vehicles_count': vehicles_count,
        'active_bookings': active_bookings,
        'active_bookings_count': active_bookings_count,
        'recent_bookings': recent_bookings,
        'total_spent': total_spent,
        'notifications': notifications,
        'upcoming_booking': upcoming_booking,
        'invoices_count': invoices_count,
        'total_completed': total_completed,
        'pending_payments_count': pending_payments_count,
        'timeline_items': timeline_items,
        'chart_labels': chart_labels,
        'chart_data': chart_data,
        'has_spending': any(x > 0 for x in chart_data),
    }
    return render(request, 'service/customer/customer_dashboard.html', context)

@login_required
@customer_required
def vehicle_list(request):
    from django.db.models import Q
    vehicles = Vehicle.objects.filter(user=request.user)
    search_query = request.GET.get('q', '').strip()
    if search_query:
        vehicles = vehicles.filter(
            Q(brand__icontains=search_query) |
            Q(model__icontains=search_query) |
            Q(vehicle_number__icontains=search_query)
        )
    vehicle_type_filter = request.GET.get('vehicle_type', '')
    if vehicle_type_filter:
        vehicles = vehicles.filter(vehicle_type=vehicle_type_filter)
    fuel_type_filter = request.GET.get('fuel_type', '')
    if fuel_type_filter:
        vehicles = vehicles.filter(fuel_type=fuel_type_filter)
    sort_order = request.GET.get('sort', 'newest')
    if sort_order == 'oldest':
        vehicles = vehicles.order_by('created_at')
    else:
        vehicles = vehicles.order_by('-created_at')
    context = {
        'vehicles': vehicles,
        'search_query': search_query,
        'vehicle_type_filter': vehicle_type_filter,
        'fuel_type_filter': fuel_type_filter,
        'sort_order': sort_order,
        'vehicle_type_choices': Vehicle.TYPE_CHOICES,
        'fuel_type_choices': Vehicle.FUEL_CHOICES,
    }
    return render(request, 'service/customer/vehicle_list.html', context)

@login_required
@customer_required
def vehicle_detail(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk, user=request.user)
    bookings = vehicle.bookings.all().order_by('-scheduled_date')
    context = {'vehicle': vehicle, 'bookings': bookings}
    return render(request, 'service/customer/vehicle_details.html', context)

@login_required
@customer_required
def add_vehicle(request):
    if request.method == 'POST':
        form = VehicleForm(request.POST, request.FILES)
        if form.is_valid():
            vehicle = form.save(commit=False)
            vehicle.user = request.user
            vehicle.save()
            messages.success(request, "Vehicle added successfully.")
            return redirect('vehicle_list')
    else:
        form = VehicleForm()
    return render(request, 'service/customer/add_vehicle.html', {'form': form})

@login_required
@customer_required
def edit_vehicle(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk, user=request.user)
    if request.method == 'POST':
        form = VehicleForm(request.POST, request.FILES, instance=vehicle)
        if form.is_valid():
            form.save()
            messages.success(request, "Vehicle updated successfully.")
            return redirect('vehicle_list')
    else:
        form = VehicleForm(instance=vehicle)
    return render(request, 'service/customer/edit_vehicle.html', {'form': form, 'vehicle': vehicle})

@login_required
@customer_required
def delete_vehicle(request, pk):
    vehicle = get_object_or_404(Vehicle, pk=pk, user=request.user)
    if request.method == 'POST':
        vehicle_name = f"{vehicle.brand} {vehicle.model}"
        vehicle.delete()
        messages.success(request, f'"{vehicle_name}" has been deleted successfully.')
        return redirect('vehicle_list')
    return redirect('vehicle_list')

@login_required
@customer_required
def book_service(request):
    import json
    from decimal import Decimal
    if request.method == 'POST':
        post_data = request.POST.copy()
        selected_services = request.POST.getlist('service_types')
        if selected_services:
            post_data['service_type'] = selected_services[0]
        post_data['priority'] = 'normal'
        form = ServiceBookingForm(post_data, user=request.user)
        if form.is_valid():
            booking = form.save(commit=False)
            booking.user = request.user
            booking.priority = 'normal'
            selected_objs = ServiceType.objects.filter(id__in=selected_services)
            base_price = sum(st.estimated_price for st in selected_objs) if selected_objs.exists() else Decimal('0.00')

            if booking.pickup_option == 'pickup':
                total_cost = base_price + Decimal('300.00')
            elif booking.pickup_option == 'both':
                total_cost = base_price + Decimal('500.00')
            else:
                total_cost = base_price
            
            booking.cost = total_cost
            booking.save()
            booking.service_types.set(selected_objs)
            
            send_notification(request.user, "Service Booked", f"Your service for {booking.vehicle.brand} has been booked. Awaiting approval.")
            return redirect('payment', pk=booking.pk)
    else:
        vehicle_id = request.GET.get('vehicle')
        initial_data = {}
        if vehicle_id:
            initial_data['vehicle'] = vehicle_id
        selected_services = request.GET.getlist('service_types')
        if selected_services:
            initial_data['service_type'] = selected_services[0]
        form = ServiceBookingForm(user=request.user, initial=initial_data)
    if not ServiceType.objects.exists():
        from decimal import Decimal
        DEFAULT_SERVICES = [
            {"name": "General Service", "icon": "fas fa-tools", "estimated_price": Decimal('1500.00')},
            {"name": "Oil Change", "icon": "fas fa-oil-can", "estimated_price": Decimal('900.00')},
            {"name": "Brake Service", "icon": "fas fa-car-crash", "estimated_price": Decimal('1200.00')},
            {"name": "Battery Check", "icon": "fas fa-car-battery", "estimated_price": Decimal('600.00')},
            {"name": "Engine Diagnostics", "icon": "fas fa-microchip", "estimated_price": Decimal('800.00')},
            {"name": "Tyre Replacement", "icon": "fas fa-truck-monster", "estimated_price": Decimal('2500.00')},
            {"name": "Wheel Alignment", "icon": "fas fa-dharmachakra", "estimated_price": Decimal('1000.00')},
            {"name": "AC Service", "icon": "fas fa-snowflake", "estimated_price": Decimal('1800.00')},
            {"name": "Wash & Detailing", "icon": "fas fa-shower", "estimated_price": Decimal('700.00')},
            {"name": "Insurance Inspection", "icon": "fas fa-clipboard-check", "estimated_price": Decimal('500.00')},
            {"name": "Emergency Repair", "icon": "fas fa-exclamation-triangle", "estimated_price": Decimal('3000.00')},
        ]
        for srv in DEFAULT_SERVICES:
            ServiceType.objects.create(name=srv['name'], icon=srv['icon'], estimated_price=srv['estimated_price'], duration="2 Hours")
    service_types = ServiceType.objects.all()
    service_data = {st.id: {'price': float(st.estimated_price), 'name': st.name} for st in service_types}
    time_slots = ["09:00:00", "10:00:00", "11:00:00", "12:00:00", "14:00:00", "15:00:00", "16:00:00", "17:00:00"]
    if request.method != 'POST':
        selected_services = request.GET.getlist('service_types')
    service_selection_error = None
    if request.method == 'POST' and not selected_services:
        service_selection_error = 'Select at least one service'
    context = {
        'form': form,
        'service_types': service_types,
        'service_data_json': json.dumps(service_data),
        'user_vehicles': Vehicle.objects.filter(user=request.user),
        'time_slots': time_slots,
        'selected_services': selected_services,
        'service_selection_error': service_selection_error,
    }
    return render(request, 'service/customer/book_service.html', context)

@login_required
@customer_required
def booking_success(request, pk):
    booking = get_object_or_404(ServiceBooking, pk=pk, user=request.user)
    return render(request, 'service/customer/booking_success.html', {'booking': booking})

@login_required
@customer_required
def service_history(request):
    from django.db.models import Sum, Q
    base_bookings = ServiceBooking.objects.filter(user=request.user)
    bookings = base_bookings.select_related('vehicle', 'service_type').order_by('-created_at')
    total_bookings = base_bookings.count()
    completed_services = base_bookings.filter(status='completed').count()
    pending_services = base_bookings.filter(status__in=['pending', 'approved', 'in_progress', 'confirmed']).count()
    total_spent = Payment.objects.filter(
        booking__user=request.user,
        payment_status='success',
    ).aggregate(total=Sum('amount'))['total'] or 0
    status_filter = request.GET.get('status', '')
    if status_filter and status_filter != 'all':
        bookings = bookings.filter(status=status_filter)
    vehicle_filter = request.GET.get('vehicle', '')
    if vehicle_filter:
        bookings = bookings.filter(vehicle_id=vehicle_filter)
    search_query = request.GET.get('q', '').strip()
    if search_query:
        bookings = bookings.filter(
            Q(service_type__name__icontains=search_query) |
            Q(vehicle__brand__icontains=search_query) |
            Q(vehicle__model__icontains=search_query) |
            Q(vehicle__vehicle_number__icontains=search_query) |
            Q(id__icontains=search_query)
        )
    user_vehicles = Vehicle.objects.filter(user=request.user)
    context = {
        'bookings': bookings,
        'total_bookings': total_bookings,
        'completed_services': completed_services,
        'pending_services': pending_services,
        'total_spent': total_spent,
        'user_vehicles': user_vehicles,
        'status_filter': status_filter,
        'vehicle_filter': vehicle_filter,
        'search_query': search_query,
    }
    return render(request, 'service/customer/service_history.html', context)

@login_required
@customer_required
def cancel_booking(request, pk):
    booking = get_object_or_404(ServiceBooking, pk=pk, user=request.user)
    if request.method == 'POST' and booking.status in ['pending', 'approved']:
        booking.status = 'cancelled'
        booking.save()
        messages.success(request, f'Booking #{booking.id} has been cancelled successfully.')
    return redirect('service_history')

@login_required
@customer_required
def download_invoice(request, pk):
    booking = get_object_or_404(ServiceBooking, pk=pk, user=request.user, payment_status='paid')
    return render(request, 'service/customer/invoice_print.html', {'booking': booking})

@login_required
@customer_required
def invoice_view(request, pk):
    booking = get_object_or_404(ServiceBooking, pk=pk, user=request.user, payment_status='paid')
    invoice = getattr(booking, 'invoice', None)
    return render(request, 'service/customer/invoice.html', {'booking': booking, 'invoice': invoice})

@login_required
@customer_required
def payment_view(request, pk):
    booking = get_object_or_404(ServiceBooking, pk=pk, user=request.user)
    if request.method == 'POST':
        payment_method = request.POST.get('payment_method', 'card')
        logger.debug('Received payment method: %s', payment_method)
        errors = {}
        # Accept both 'credit_card' and 'card' as credit card methods
        if payment_method in ['credit_card', 'card']:
            payment_method = 'card'
            card_number = request.POST.get('card_number', '').replace(' ', '')
            expiry = request.POST.get('card_expiry', '')
            cvv = request.POST.get('card_cvv', '')
            logger.debug('Card details received: number=%s, expiry=%s, cvv=%s', card_number, expiry, cvv)
            # Card number validation
            if not re.fullmatch(r'\d{16}', card_number):
                errors['card_number'] = "Enter a valid 16-digit card number"
            # Expiry validation
            if not re.fullmatch(r'(0[1-9]|1[0-2])/\d{2}', expiry):
                errors['card_expiry'] = "Enter a valid expiry (MM/YY)"
            else:
                month, year = expiry.split('/')
                exp_date = datetime(int('20' + year), int(month), 1)
                if exp_date < datetime.now().replace(day=1):
                    errors['card_expiry'] = "Card is expired"
            # CVV validation
            if not re.fullmatch(r'\d{3}', cvv):
                errors['card_cvv'] = "CVV must be 3 digits"
        else:
            upi_id = request.POST.get('upi_id', '')
            logger.debug('UPI ID received: %s', upi_id)
            if not re.fullmatch(r'[a-zA-Z0-9._-]+@[a-zA-Z]+', upi_id):
                errors['upi_id'] = "Enter a valid UPI ID"
        if errors:
            logger.debug('Payment validation errors: %s', errors)
            # Re-render with error messages
            return render(request, 'service/customer/payment.html', {'booking': booking, 'errors': errors})
        # Validation passed, proceed with payment processing
        create_payment_for_booking(booking, payment_method, booking.cost)
        booking.payment_status = 'paid'
        booking.status = 'confirmed'
        booking.save()
        generate_invoice_for_booking(booking)
        send_notification(request.user, "Payment Successful", f"Payment of ₹{booking.cost} received for {booking.vehicle.vehicle_number}.")
        return redirect('service_history')

    return render(request, 'service/customer/payment.html', {'booking': booking})
    # Duplicate block removed

# --- TRACKER VIEW ---
@login_required
@customer_required
def tracker_view(request, pk):
    """Render the service tracker modal with timeline steps for a booking."""
    booking = get_object_or_404(ServiceBooking, pk=pk, user=request.user)
    steps = [
        {"name": "Booking Requested", "status": "completed"},
        {"name": "Payment Completed", "status": "completed" if booking.payment_status == 'paid' else "pending"},
        {"name": "Service Confirmed", "status": "completed" if booking.status in ['confirmed', 'in_progress', 'completed'] else "pending"},
        {"name": "Service In Progress", "status": "completed" if booking.status in ['in_progress', 'completed'] else "pending"},
        {"name": "Completed", "status": "completed" if booking.status == 'completed' else "pending"},
    ]
    context = {'booking': booking, 'steps': steps}
    return render(request, 'service/customer/tracker_modal.html', context)

# --- REBOOK SERVICE VIEW ---
@login_required
@customer_required
def rebook_service(request, pk):
    """Create a new booking pre-filled with the details of an existing completed/ cancelled booking."""
    old_booking = get_object_or_404(ServiceBooking, pk=pk, user=request.user)
    service_ids = list(old_booking.service_types.values_list('id', flat=True))
    if not service_ids and old_booking.service_type_id:
        service_ids = [old_booking.service_type_id]
    params = [
        ("vehicle", old_booking.vehicle.id),
        *[("service_types", sid) for sid in service_ids],
        ("pickup_option", old_booking.pickup_option),
    ]
    query = urlencode(params, doseq=True)
    return redirect(f"{reverse('book_service')}?{query}")

@login_required
@customer_required
def profile_view(request):
    """Display user profile with activity overview and recent activity."""
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        settings_form = AccountSettingsForm(instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully.")
            return redirect('profile')
    else:
        form = ProfileUpdateForm(instance=request.user)
        settings_form = AccountSettingsForm(instance=request.user)
    total_vehicles = Vehicle.objects.filter(user=request.user).count()
    total_bookings = ServiceBooking.objects.filter(user=request.user).count()
    completed_services = ServiceBooking.objects.filter(user=request.user, status='completed').count()
    pending_services = ServiceBooking.objects.filter(user=request.user).exclude(status__in=['completed', 'cancelled']).count()
    total_spent = Payment.objects.filter(booking__user=request.user, payment_status='success').aggregate(total=Sum('amount'))['total'] or 0
    notifications_count = Notification.objects.filter(user=request.user, is_read=False).count()
    recent_bookings = ServiceBooking.objects.filter(user=request.user).order_by('-created_at')[:5]
    recent_payments = Payment.objects.filter(booking__user=request.user).order_by('-paid_at')[:5]
    recent_notifications = Notification.objects.filter(user=request.user).order_by('-created_at')[:5]
    display_name = (request.user.full_name or '').strip() or request.user.username
    context = {
        'form': form,
        'settings_form': settings_form,
        'display_name': display_name,
        'total_vehicles': total_vehicles,
        'total_bookings': total_bookings,
        'completed_services': completed_services,
        'pending_services': pending_services,
        'total_spent': total_spent,
        'notifications_count': notifications_count,
        'recent_bookings': recent_bookings,
        'recent_payments': recent_payments,
        'recent_notifications': recent_notifications,
    }
    return render(request, 'service/customer/profile.html', context)

@login_required
@customer_required
def edit_profile(request):
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully.")
            return redirect('profile')
    else:
        form = ProfileUpdateForm(instance=request.user)
    return render(request, 'service/customer/edit_profile.html', {'form': form})

@login_required
@customer_required
def change_password(request):
    from django.contrib.auth.forms import PasswordChangeForm
    from django.contrib.auth import update_session_auth_hash
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Password changed successfully.")
            return redirect('profile')
    else:
        form = PasswordChangeForm(request.user)
    return render(request, 'service/customer/change_password.html', {'form': form})

@login_required
@customer_required
def account_settings(request):
    if request.method == 'POST':
        form = AccountSettingsForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Account settings updated.")
            return redirect('profile')
    else:
        form = AccountSettingsForm(instance=request.user)
    return render(request, 'service/customer/account_settings.html', {'form': form})

@login_required
def notifications_view(request):
    notifications = Notification.objects.filter(user=request.user)
    notifications.update(is_read=True)
    return render(request, 'service/customer/notifications.html', {'notifications': notifications})

@login_required
@admin_required
def admin_profile(request):
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Admin profile updated successfully.")
            return redirect('admin_profile')
    else:
        form = ProfileUpdateForm(instance=request.user)

    total_customers = User.objects.filter(role='customer').count()
    total_vehicles = Vehicle.objects.count()
    total_bookings = ServiceBooking.objects.count()
    total_revenue = Payment.objects.filter(
        payment_status__in=['success', 'paid', 'completed']
    ).aggregate(total=Sum('amount'))['total'] or 0
    unread_alerts = Notification.objects.filter(user=request.user, is_read=False).count()
    recent_notifications = Notification.objects.filter(user=request.user).order_by('-created_at')[:5]

    context = {
        'form': form,
        'display_name': (request.user.full_name or '').strip() or request.user.username,
        'total_customers': total_customers,
        'total_vehicles': total_vehicles,
        'total_bookings': total_bookings,
        'total_revenue': total_revenue,
        'unread_alerts': unread_alerts,
        'recent_notifications': recent_notifications,
    }
    return render(request, 'service/admin/admin_profile.html', context)

# --- ADMIN VIEWS ---
def admin_dashboard(request):
    total_users = User.objects.filter(role='customer').count()
    total_vehicles = Vehicle.objects.count()
    total_bookings = ServiceBooking.objects.count()
    total_revenue = Payment.objects.filter(
        payment_status__in=['success', 'paid', 'completed']
    ).aggregate(total=Sum('amount'))['total'] or 0
    total_payments = Payment.objects.count()

    recent_payments = Payment.objects.select_related('booking__user', 'booking__vehicle').order_by('-paid_at')[:5]
    recent_bookings = ServiceBooking.objects.select_related('user', 'vehicle', 'service_type').order_by('-created_at')[:5]

    context = {
        'total_users': total_users,
        'total_vehicles': total_vehicles,
        'total_bookings': total_bookings,
        'total_revenue': total_revenue,
        'total_payments': total_payments,
        'recent_bookings': recent_bookings,
        'recent_payments': recent_payments,
    }
    return render(request, 'service/admin/admin_dashboard.html', context)

@login_required
@admin_required
def admin_bookings(request):
    # Base queryset with related objects for efficiency
    bookings = ServiceBooking.objects.select_related('user', 'vehicle', 'service_type').order_by('-created_at')

    status_alias_map = {
        'booked': 'pending',
        'confirmed': 'confirmed',
        'in_service': 'in_progress',
        'completed': 'completed',
        'cancelled': 'cancelled',
    }
    status_label_map = {
        'pending': 'Booked',
        'approved': 'Confirmed',
        'confirmed': 'Confirmed',
        'in_progress': 'In Service',
        'completed': 'Completed',
        'cancelled': 'Cancelled',
    }

    # ---------- Filtering ----------
    status_filter = request.GET.get('status', '')
    priority_filter = request.GET.get('priority', '')
    pickup_filter = request.GET.get('pickup', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    search_query = request.GET.get('q', '').strip()

    if status_filter:
        bookings = bookings.filter(status=status_alias_map.get(status_filter, status_filter))
    if priority_filter:
        bookings = bookings.filter(priority=priority_filter)
    if pickup_filter:
        bookings = bookings.filter(pickup_option=pickup_filter)
    if date_from:
        bookings = bookings.filter(scheduled_date__gte=date_from)
    if date_to:
        bookings = bookings.filter(scheduled_date__lte=date_to)
    if search_query:
        bookings = bookings.filter(
            Q(user__username__icontains=search_query) |
            Q(user__phone__icontains=search_query) |
            Q(vehicle__vehicle_number__icontains=search_query) |
            Q(service_type__name__icontains=search_query) |
            Q(id__icontains=search_query)
        )

    # ---------- Analytics counts per status ----------
    status_counts = {
        'booked': ServiceBooking.objects.filter(status='pending').count(),
        'confirmed': ServiceBooking.objects.filter(status__in=['approved', 'confirmed']).count(),
        'in_service': ServiceBooking.objects.filter(status='in_progress').count(),
        'completed': ServiceBooking.objects.filter(status='completed').count(),
        'cancelled': ServiceBooking.objects.filter(status='cancelled').count(),
    }

    # ---------- Recent activity feed (reuse logic from admin_dashboard) ----------
    activity_items = []
    for user in User.objects.filter(role='customer').order_by('-date_joined')[:5]:
        activity_items.append({'type': 'user', 'date': user.date_joined, 'detail': f"User {user.username} registered"})
    for vehicle in Vehicle.objects.select_related('user').order_by('-created_at')[:5]:
        activity_items.append({'type': 'vehicle', 'date': vehicle.created_at, 'detail': f"Vehicle {vehicle.vehicle_number} added by {vehicle.user.username}"})
    for booking in ServiceBooking.objects.select_related('user', 'vehicle').order_by('-created_at')[:5]:
        activity_items.append({'type': 'booking', 'date': booking.created_at, 'detail': f"Booking {booking.id} created by {booking.user.username}"})
    for payment in Payment.objects.select_related('booking__user').order_by('-paid_at')[:5]:
        activity_items.append({'type': 'payment', 'date': payment.paid_at, 'detail': f"Payment {payment.transaction_id} for {payment.booking.user.username}"})
    for invoice in Invoice.objects.select_related('booking__user').order_by('-generated_at')[:5]:
        activity_items.append({'type': 'invoice', 'date': invoice.generated_at, 'detail': f"Invoice {invoice.invoice_number} for {invoice.booking.user.username}"})
    activity_items.sort(key=lambda x: x['date'], reverse=True)

    # ---------- Filter options for template dropdowns ----------
    filter_options = {
        'statuses': [
            ('booked', 'Booked'),
            ('confirmed', 'Confirmed'),
            ('in_service', 'In Service'),
            ('completed', 'Completed'),
            ('cancelled', 'Cancelled'),
        ],
        'priorities': ServiceBooking.PRIORITY_CHOICES,
        'pickups': ServiceBooking.PICKUP_CHOICES,
    }

    # ---------- POST handling for status updates ----------
    if request.method == 'POST':
        booking_id = request.POST.get('booking_id')
        new_status = request.POST.get('status')
        if booking_id and new_status:
            booking = get_object_or_404(ServiceBooking, id=booking_id)
            booking.status = status_alias_map.get(new_status, new_status)
            booking.save()
            send_notification(
                booking.user,
                "Booking Status Update",
                f"Your booking for {booking.vehicle.vehicle_number} is now: {status_label_map.get(booking.status, booking.get_status_display())}"
            )
            messages.success(request, "Booking status updated.")
            return redirect('admin_bookings')

    context = {
        'bookings': bookings,
        'status_counts': status_counts,
        'filter_options': filter_options,
        'activity_items': activity_items,
        'selected_status': status_filter,
        'selected_priority': priority_filter,
        'selected_pickup': pickup_filter,
        'date_from': date_from,
        'date_to': date_to,
        'search_query': search_query,
    }
    return render(request, 'service/admin/admin_bookings.html', context)

@login_required
@admin_required
def admin_users(request):
    # ---------- Analytics ----------
    total_customers = User.objects.filter(role='customer').count()
    active_customers = User.objects.filter(role='customer', is_active=True).count()
    from datetime import datetime
    now = datetime.now()
    month_start = now.replace(day=1).date()
    new_customers_month = User.objects.filter(role='customer', date_joined__date__gte=month_start).count()
    total_vehicles = Vehicle.objects.count()
    total_bookings = ServiceBooking.objects.count()
    total_revenue = Payment.objects.filter(payment_status='success').aggregate(total=Sum('amount'))['total'] or 0

    # ---------- Filtering ----------
    status_filter = request.GET.get('status', '')
    sort_filter = request.GET.get('sort', 'newest')
    search_query = request.GET.get('q', '').strip()
    users_qs = User.objects.filter(role='customer')
    if status_filter == 'active':
        users_qs = users_qs.filter(is_active=True)
    elif status_filter == 'inactive':
        users_qs = users_qs.filter(is_active=False)
    if search_query:
        users_qs = users_qs.filter(
            Q(username__icontains=search_query) |
            Q(email__icontains=search_query) |
            Q(phone__icontains=search_query) |
            Q(vehicles__vehicle_number__icontains=search_query)
        ).distinct()
    
    users = users_qs.annotate(
        vehicle_count=Count('vehicles', distinct=True),
        booking_count=Count('bookings', distinct=True),
        total_spent=Sum('bookings__payment__amount', filter=Q(bookings__payment__payment_status='success'))
    )
    
    if sort_filter == 'oldest':
        users = users.order_by('date_joined')
    else:
        users = users.order_by('-date_joined')

    # ---------- Recent activity feed ----------
    activity_items = []
    for user in User.objects.filter(role='customer').order_by('-date_joined')[:5]:
        activity_items.append({
            'type': 'user',
            'date': user.date_joined,
            'detail': f"Customer {user.username} registered",
        })
    for booking in ServiceBooking.objects.select_related('user', 'vehicle').order_by('-created_at')[:5]:
        activity_items.append({
            'type': 'booking',
            'date': booking.created_at,
            'detail': f"Booking #{booking.id} created by {booking.user.username}",
        })
    for payment in Payment.objects.select_related('booking__user').order_by('-paid_at')[:5]:
        activity_items.append({
            'type': 'payment',
            'date': payment.paid_at,
            'detail': f"Payment {payment.transaction_id} for {payment.booking.user.username}",
        })
    activity_items.sort(key=lambda x: x['date'], reverse=True)
    activity_items = activity_items[:5]

    context = {
        'total_customers': total_customers,
        'active_customers': active_customers,
        'new_customers_month': new_customers_month,
        'total_vehicles': total_vehicles,
        'total_bookings': total_bookings,
        'total_revenue': total_revenue,
        'users': users,
        'status_filter': status_filter,
        'sort_filter': sort_filter,
        'search_query': search_query,
        'activity_items': activity_items,
    }
    return render(request, 'service/admin/admin_users.html', context)

@login_required
@admin_required
def admin_user_suspend(request, user_id):
    user = get_object_or_404(User, id=user_id)
    user.is_active = not user.is_active
    user.save()
    status_str = "activated" if user.is_active else "suspended"
    messages.success(request, f"Customer {user.username} has been {status_str}.")
    return redirect('admin_users')

@login_required
@admin_required
def admin_user_delete(request, user_id):
    user = get_object_or_404(User, id=user_id)
    username = user.username
    user.delete()
    messages.success(request, f"Customer {username} has been deleted.")
    return redirect('admin_users')

# Detail view for admin to see user information
@login_required
@admin_required
def admin_user_detail(request, pk):
    user = get_object_or_404(User, id=pk)
    # Gather related info if needed
    vehicles = Vehicle.objects.filter(user=user)
    bookings = ServiceBooking.objects.filter(user=user)
    context = {
        'user_obj': user,
        'vehicles': vehicles,
        'bookings': bookings,
    }
    return render(request, 'service/admin/admin_user_detail.html', context)

@login_required
@admin_required
def admin_user_notify(request, user_id):
    if request.method == 'POST':
        user = get_object_or_404(User, id=user_id)
        title = request.POST.get('title')
        message = request.POST.get('message')
        notification_type = request.POST.get('notification_type', 'info')
        Notification.objects.create(
            user=user,
            title=title,
            message=message,
            notification_type=notification_type
        )
        messages.success(request, f"Notification sent to {user.username}.")
    return redirect('admin_users')

@login_required
@admin_required
def admin_vehicles(request):
    vehicles_qs = Vehicle.objects.select_related('user').order_by('-created_at')
    search_query = request.GET.get('q', '').strip()
    if search_query:
        vehicles_qs = vehicles_qs.filter(
            Q(vehicle_number__icontains=search_query) |
            Q(brand__icontains=search_query) |
            Q(model__icontains=search_query) |
            Q(user__username__icontains=search_query) |
            Q(user__email__icontains=search_query)
        )
    
    total_count = Vehicle.objects.count()
    car_count = Vehicle.objects.filter(vehicle_type='Car').count()
    bike_count = Vehicle.objects.filter(vehicle_type='Bike').count()
    truck_count = Vehicle.objects.filter(vehicle_type='Truck').count()

    context = {
        'vehicles': vehicles_qs,
        'search_query': search_query,
        'total_count': total_count,
        'car_count': car_count,
        'bike_count': bike_count,
        'truck_count': truck_count,
    }
    return render(request, 'service/admin/admin_vehicles.html', context)

@login_required
@admin_required
def admin_payments(request):
    payments_qs = Payment.objects.select_related('booking__user').order_by('-paid_at')
    search_query = request.GET.get('q', '').strip()
    if search_query:
        payments_qs = payments_qs.filter(
            Q(transaction_id__icontains=search_query) |
            Q(booking__user__username__icontains=search_query) |
            Q(booking__user__email__icontains=search_query) |
            Q(payment_method__icontains=search_query)
        )
    
    total_amount = Payment.objects.filter(payment_status='success').aggregate(total=Sum('amount'))['total'] or 0
    success_count = Payment.objects.filter(payment_status='success').count()
    pending_count = Payment.objects.filter(payment_status='pending').count()

    context = {
        'payments': payments_qs,
        'search_query': search_query,
        'total_amount': total_amount,
        'success_count': success_count,
        'pending_count': pending_count,
    }
    return render(request, 'service/admin/admin_payments.html', context)

@login_required
@admin_required
def admin_invoices(request):
    invoices_qs = Invoice.objects.select_related('booking__user').order_by('-generated_at')
    search_query = request.GET.get('q', '').strip()
    if search_query:
        invoices_qs = invoices_qs.filter(
            Q(invoice_number__icontains=search_query) |
            Q(booking__user__username__icontains=search_query) |
            Q(booking__user__email__icontains=search_query)
        )
    
    total_invoices = Invoice.objects.count()

    context = {
        'invoices': invoices_qs,
        'search_query': search_query,
        'total_invoices': total_invoices,
    }
    return render(request, 'service/admin/admin_invoices.html', context)

@login_required
@admin_required
def admin_notifications(request):
    notifications_qs = Notification.objects.select_related('user').order_by('-created_at')
    search_query = request.GET.get('q', '').strip()
    if search_query:
        notifications_qs = notifications_qs.filter(
            Q(title__icontains=search_query) |
            Q(message__icontains=search_query) |
            Q(user__username__icontains=search_query)
        )
    
    if request.method == 'POST':
        user_id = request.POST.get('user_id')
        title = request.POST.get('title')
        message = request.POST.get('message')
        notification_type = request.POST.get('notification_type', 'info')
        
        if user_id == 'all':
            for user in User.objects.filter(role='customer'):
                Notification.objects.create(
                    user=user,
                    title=title,
                    message=message,
                    notification_type=notification_type
                )
            messages.success(request, "Broadcast notification sent to all customers.")
        else:
            user = get_object_or_404(User, id=user_id)
            Notification.objects.create(
                user=user,
                title=title,
                message=message,
                notification_type=notification_type
            )
            messages.success(request, f"Notification sent to {user.username}.")
        return redirect('admin_notifications')

    users = User.objects.filter(role='customer')
    context = {
        'notifications': notifications_qs,
        'search_query': search_query,
        'users': users,
    }
    return render(request, 'service/admin/admin_notifications.html', context)

@login_required
@admin_required
def admin_reports(request):
    total_users = User.objects.filter(role='customer').count()
    total_vehicles = Vehicle.objects.count()
    total_bookings = ServiceBooking.objects.count()
    total_revenue = Payment.objects.filter(payment_status='success').aggregate(total=Sum('amount'))['total'] or 0
    completed_bookings = ServiceBooking.objects.filter(status='completed').count()
    cancelled_bookings = ServiceBooking.objects.filter(status='cancelled').count()
    
    context = {
        'total_users': total_users,
        'total_vehicles': total_vehicles,
        'total_bookings': total_bookings,
        'total_revenue': total_revenue,
        'completed_bookings': completed_bookings,
        'cancelled_bookings': cancelled_bookings,
    }
    return render(request, 'service/admin/admin_reports.html', context)

@login_required
@admin_required
def admin_settings(request):
    if request.method == 'POST':
        messages.success(request, "System settings updated successfully.")
        return redirect('admin_settings')
    return render(request, 'service/admin/admin_settings.html')

@login_required
@admin_required
def admin_user_edit(request, pk):
    """Placeholder view for editing a user. Redirects to user detail page."""
    return redirect('admin_user_detail', pk=pk)

@login_required
@admin_required
def admin_vehicle_detail(request, pk):
    """Placeholder view for vehicle detail. Redirects to vehicle list."""
    return redirect('admin_vehicles')

@login_required
@admin_required
def admin_vehicle_edit(request, pk):
    """Placeholder view for editing a vehicle. Redirects to vehicle list."""
    return redirect('admin_vehicles')

@login_required
@admin_required
def admin_vehicle_delete(request, pk):
    """Placeholder view for deleting a vehicle. Redirects to vehicle list."""
    return redirect('admin_vehicles')

@login_required
@admin_required
def admin_payment_detail(request, pk):
    payment = get_object_or_404(
        Payment.objects.select_related('booking__user', 'booking__vehicle', 'booking__service_type'),
        pk=pk
    )
    return render(request, 'service/admin/admin_payment_detail.html', {'payment': payment})

@login_required
@admin_required
def admin_invoice_detail(request, pk):
    """Placeholder view for invoice detail. Redirects to invoices list."""
    return redirect('admin_invoices')

@login_required
@admin_required
def admin_booking_detail(request, pk):
    booking = get_object_or_404(
        ServiceBooking.objects.select_related('user', 'vehicle', 'service_type').prefetch_related('service_types'),
        pk=pk
    )
    return render(request, 'service/admin/admin_booking_detail.html', {'booking': booking})

@login_required
@admin_required
def admin_booking_update(request, pk):
    """Placeholder view for booking update. Redirects to bookings list."""
    return redirect('admin_bookings')

@login_required
@admin_required
def admin_booking_cancel(request, pk):
    booking = get_object_or_404(ServiceBooking, pk=pk)
    if request.method == 'POST':
        booking.status = 'cancelled'
        booking.save(update_fields=['status', 'updated_at'])
        send_notification(
            booking.user,
            "Booking Cancelled",
            f"Your booking for {booking.vehicle.vehicle_number} has been cancelled by the admin."
        )
        messages.success(request, f"Booking #{booking.id} cancelled.")
    return redirect('admin_bookings')

@login_required
@admin_required
def admin_booking_generate_invoice(request, pk):
    """Placeholder view for generating invoice from a booking. Redirects to invoices list."""
    return redirect('admin_invoices')

@login_required
@admin_required
def admin_reports_export(request, export_format, report_type):
    """Placeholder view for exporting reports. Returns a simple HTTP response."""
    from django.http import HttpResponse
    return HttpResponse(f"Export {report_type} as {export_format}")
