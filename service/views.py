# service/views.py

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout, get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Sum, Count
from django.utils import timezone
from django.db.models import Q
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
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            # Redirect based on user role / superuser status
            if user.is_superuser:
                return redirect('/admin/')
            # Use dashboard_redirect which handles admin vs customer routing
            return redirect('dashboard_redirect')
        else:
            messages.error(request, 'Invalid username or password')
    return render(request, 'service/auth/login.html')

def register_view(request):
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            login(request, user)
            send_notification(user, "Welcome to Premium Service!", "Your account has been successfully created.")
            return redirect('login')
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
        form = ServiceBookingForm(request.POST, user=request.user)
        if form.is_valid():
            booking = form.save(commit=False)
            booking.user = request.user
            base_price = booking.service_type.estimated_price if booking.service_type else Decimal('0.00')
            total_cost = base_price
            if booking.priority == 'urgent':
                total_cost += base_price * Decimal('0.20')
            elif booking.priority == 'emergency':
                total_cost += base_price * Decimal('0.40')
            if booking.pickup_option == 'pickup':
                total_cost += Decimal('300.00')
            elif booking.pickup_option == 'both':
                total_cost += Decimal('500.00')
            booking.cost = total_cost
            booking.save()
            send_notification(request.user, "Service Booked", f"Your service for {booking.vehicle.brand} has been booked. Awaiting approval.")
            return redirect('payment', pk=booking.pk)
    else:
        vehicle_id = request.GET.get('vehicle')
        initial_data = {}
        if vehicle_id:
            initial_data['vehicle'] = vehicle_id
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
    context = {
        'form': form,
        'service_types': service_types,
        'service_data_json': json.dumps(service_data),
        'user_vehicles': Vehicle.objects.filter(user=request.user),
        'time_slots': time_slots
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
    from django.db.models import Count
    bookings = ServiceBooking.objects.filter(user=request.user).order_by('-created_at')
    total_bookings = bookings.count()
    # Additional analytics counts
    pending_bookings = ServiceBooking.objects.filter(status__in=['pending', 'approved']).count()
    generated_invoices = Invoice.objects.count()
    unread_notifications_count = Notification.objects.filter(is_read=False).count()
    # Recent customers with total bookings count
    recent_customers = User.objects.filter(role='customer').annotate(total_bookings=Count('bookings')).order_by('-date_joined')[:5]
    # Activity feed items (simple recent actions)
    activity_items = []
    # New user registrations
    for user in User.objects.filter(role='customer').order_by('-date_joined')[:5]:
        activity_items.append({'type': 'user', 'date': user.date_joined, 'detail': f"User {user.username} registered"})
    # New vehicles
    for vehicle in Vehicle.objects.select_related('user').order_by('-created_at')[:5]:
        activity_items.append({'type': 'vehicle', 'date': vehicle.created_at, 'detail': f"Vehicle {vehicle.vehicle_number} added by {vehicle.user.username}"})
    # New bookings
    for booking in ServiceBooking.objects.select_related('user', 'vehicle').order_by('-created_at')[:5]:
        activity_items.append({'type': 'booking', 'date': booking.created_at, 'detail': f"Booking {booking.id} created by {booking.user.username}"})
    # Payments completed
    for payment in Payment.objects.select_related('booking__user').order_by('-paid_at')[:5]:
        activity_items.append({'type': 'payment', 'date': payment.paid_at, 'detail': f"Payment {payment.transaction_id} for {payment.booking.user.username}"})
    # Invoices generated
    for invoice in Invoice.objects.select_related('booking__user').order_by('-generated_at')[:5]:
        activity_items.append({'type': 'invoice', 'date': invoice.generated_at, 'detail': f"Invoice {invoice.invoice_number} for {invoice.booking.user.username}"})
    activity_items.sort(key=lambda x: x['date'], reverse=True)

    pending_bookings = ServiceBooking.objects.filter(status__in=['pending', 'approved']).count()
    generated_invoices = Invoice.objects.count()
    unread_notifications_count = Notification.objects.filter(is_read=False).count()
    recent_customers = User.objects.filter(role='customer').annotate(total_bookings=Count('bookings')).order_by('-date_joined')[:5]
    # Activity feed items (simple recent actions)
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

    pending_services = bookings.filter(status__in=['pending', 'approved']).count()
    total_spent = Payment.objects.filter(booking__user=request.user, payment_status='success').aggregate(Sum('amount'))['amount__sum'] or 0
    status_filter = request.GET.get('status', '')
    if status_filter and status_filter != 'all':
        bookings = bookings.filter(status=status_filter)
    vehicle_filter = request.GET.get('vehicle', '')
    if vehicle_filter:
        bookings = bookings.filter(vehicle_id=vehicle_filter)
    date_from = request.GET.get('date_from', '')
    if date_from:
        bookings = bookings.filter(scheduled_date__gte=date_from)
    date_to = request.GET.get('date_to', '')
    if date_to:
        bookings = bookings.filter(scheduled_date__lte=date_to)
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
        'date_from': date_from,
        'date_to': date_to,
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
    booking = get_object_or_404(ServiceBooking, pk=pk, user=request.user, status='completed')
    return render(request, 'service/customer/invoice_print.html', {'booking': booking})

@login_required
@customer_required
def invoice_view(request, pk):
    booking = get_object_or_404(ServiceBooking, pk=pk, user=request.user)
    invoice = getattr(booking, 'invoice', None)
    return render(request, 'service/customer/invoice.html', {'booking': booking, 'invoice': invoice})

@login_required
@customer_required
def payment_view(request, pk):
    booking = get_object_or_404(ServiceBooking, pk=pk, user=request.user)
    if request.method == 'POST':
        payment_method = request.POST.get('payment_method', 'credit_card')
        # Create payment record and mark as successful
        create_payment_for_booking(booking, payment_method, booking.cost)
        # Update booking status and payment status
        booking.payment_status = 'paid'
        booking.status = 'confirmed'
        booking.save()
        # Generate invoice for the booking
        generate_invoice_for_booking(booking)
        send_notification(request.user, "Payment Successful", f"Payment of ₹{booking.cost} received for {booking.vehicle.vehicle_number}.")
        # Redirect to Service History page after successful payment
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
        {"name": "Booking Requested", "status": "completed" if booking.created_at else "pending"},
        {"name": "Payment Completed", "status": "completed" if booking.payment_status == 'success' else "pending"},
        {"name": "Service Confirmed", "status": "completed" if booking.status in ['confirmed', 'in_progress', 'completed'] else "pending"},
        {"name": "Technician Assigned", "status": "completed" if booking.technician else "pending"},
        {"name": "Vehicle Picked Up", "status": "completed" if booking.pickup_time else "pending"},
        {"name": "Service In Progress", "status": "completed" if booking.status == 'in_progress' else "pending"},
        {"name": "Quality Check", "status": "completed" if booking.quality_check_passed else "pending"},
        {"name": "Ready for Delivery", "status": "completed" if booking.ready_for_delivery else "pending"},
        {"name": "Completed", "status": "completed" if booking.status == 'completed' else "pending"},
    ]
    details = {
        "technician": getattr(booking, 'technician', None),
        "estimated_completion": getattr(booking, 'estimated_completion', None),
        "pickup_address": getattr(booking, 'pickup_address', ''),
        "payment_status": booking.payment_status,
        "notes": getattr(booking, 'notes', ''),
        "progress": getattr(booking, 'progress_percent', 0),
    }
    context = {'booking': booking, 'steps': steps, 'details': details}
    return render(request, 'service/customer/tracker_modal.html', context)

# --- REBOOK SERVICE VIEW ---
@login_required
@customer_required
def rebook_service(request, pk):
    """Create a new booking pre‑filled with the details of an existing completed/ cancelled booking."""
    old_booking = get_object_or_404(ServiceBooking, pk=pk, user=request.user)
    params = {
        "vehicle": old_booking.vehicle.id,
        "service_type": old_booking.service_type.id if old_booking.service_type else '',
        "priority": old_booking.priority,
        "pickup_option": old_booking.pickup_option,
    }
    query = "?" + "&".join([f"{k}={v}" for k, v in params.items() if v])
    return redirect('book_service' + query)

@login_required
@customer_required
def profile_view(request):
    """Display user profile with activity overview and recent activity."""
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        settings_form = AccountSettingsForm(request.POST, instance=request.user)
        if form.is_valid() and settings_form.is_valid():
            form.save()
            settings_form.save()
            messages.success(request, "Profile updated successfully.")
            return redirect('profile')
    else:
        form = ProfileUpdateForm(instance=request.user)
        settings_form = AccountSettingsForm(instance=request.user)
    total_vehicles = Vehicle.objects.filter(user=request.user).count()
    total_bookings = ServiceBooking.objects.filter(user=request.user).count()
    completed_services = ServiceBooking.objects.filter(user=request.user, status='completed').count()
    pending_services = ServiceBooking.objects.filter(user=request.user).exclude(status__in=['completed', 'cancelled']).count()
    notifications_count = Notification.objects.filter(user=request.user, is_read=False).count()
    recent_bookings = ServiceBooking.objects.filter(user=request.user).order_by('-created_at')[:5]
    recent_payments = Payment.objects.filter(booking__user=request.user).order_by('-paid_at')[:5]
    recent_notifications = Notification.objects.filter(user=request.user).order_by('-created_at')[:5]
    context = {
        'form': form,
        'settings_form': settings_form,
        'total_vehicles': total_vehicles,
        'total_bookings': total_bookings,
        'completed_services': completed_services,
        'pending_services': pending_services,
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

def notifications_view(request):
    notifications = Notification.objects.filter(user=request.user)
    notifications.update(is_read=True)
    return render(request, 'service/customer/notifications.html', {'notifications': notifications})

# --- ADMIN VIEWS ---
def admin_dashboard(request):
    total_users = User.objects.filter(role='customer').count()
    total_vehicles = Vehicle.objects.count()
    total_bookings = ServiceBooking.objects.count()
    total_revenue = Payment.objects.filter(payment_status='success').aggregate(total=Sum('amount'))['total'] or 0
    pending_payments = Payment.objects.filter(payment_status='pending').count()
    pending_bookings = ServiceBooking.objects.filter(status__in=['pending', 'approved']).count()
    completed_services = ServiceBooking.objects.filter(status='completed').count()
    generated_invoices = Invoice.objects.count()
    unread_notifications_count = Notification.objects.filter(is_read=False).count()
    recent_customers = User.objects.filter(role='customer').annotate(total_bookings=Count('bookings')).order_by('-date_joined')[:5]
    # Activity feed items (simple recent actions)
    activity_items = []
    # New user registrations
    for user in User.objects.filter(role='customer').order_by('-date_joined')[:5]:
        activity_items.append({'type': 'user', 'date': user.date_joined, 'detail': f"User {user.username} registered"})
    # New vehicles
    for vehicle in Vehicle.objects.select_related('user').order_by('-created_at')[:5]:
        activity_items.append({'type': 'vehicle', 'date': vehicle.created_at, 'detail': f"Vehicle {vehicle.vehicle_number} added by {vehicle.user.username}"})
    # New bookings
    for booking in ServiceBooking.objects.select_related('user', 'vehicle').order_by('-created_at')[:5]:
        activity_items.append({'type': 'booking', 'date': booking.created_at, 'detail': f"Booking {booking.id} created by {booking.user.username}"})
    # Payments completed
    for payment in Payment.objects.select_related('booking__user').order_by('-paid_at')[:5]:
        activity_items.append({'type': 'payment', 'date': payment.paid_at, 'detail': f"Payment {payment.transaction_id} for {payment.booking.user.username}"})
    # Invoices generated
    for invoice in Invoice.objects.select_related('booking__user').order_by('-generated_at')[:5]:
        activity_items.append({'type': 'invoice', 'date': invoice.generated_at, 'detail': f"Invoice {invoice.invoice_number} for {invoice.booking.user.username}"})
    activity_items.sort(key=lambda x: x['date'], reverse=True)

    recent_users = User.objects.filter(role='customer').order_by('-date_joined')[:5]
    recent_vehicles = Vehicle.objects.select_related('user').order_by('-created_at')[:5]
    recent_payments = Payment.objects.select_related('booking').order_by('-paid_at')[:5]
    recent_bookings = ServiceBooking.objects.select_related('user', 'vehicle', 'service_type').order_by('-created_at')[:5]
    recent_invoices = Invoice.objects.select_related('booking').order_by('-generated_at')[:5]
    recent_notifications = Notification.objects.filter(is_read=False).order_by('-created_at')[:5]
    # Revenue chart data (last 6 months)
    from datetime import datetime, timedelta
    chart_labels = []
    chart_values = []
    today = datetime.today()
    for i in range(5, -1, -1):
        month = (today.month - i - 1) % 12 + 1
        year = today.year - ((today.month - i - 1) // 12)
        label = datetime(year, month, 1).strftime('%b %Y')
        month_sum = Payment.objects.filter(
            payment_status='success',
            paid_at__year=year,
            paid_at__month=month
        ).aggregate(total=Sum('amount'))['total'] or 0
        chart_labels.append(label)
        chart_values.append(float(month_sum))
    # Booking trends (bookings per month last 6 months)
    trend_labels = []
    trend_values = []
    for i in range(5, -1, -1):
        month = (today.month - i - 1) % 12 + 1
        year = today.year - ((today.month - i - 1) // 12)
        label = datetime(year, month, 1).strftime('%b %Y')
        count = ServiceBooking.objects.filter(
            created_at__year=year,
            created_at__month=month
        ).count()
        trend_labels.append(label)
        trend_values.append(count)
    # Service distribution (count per service type)
    dist_qs = ServiceBooking.objects.values('service_type__name').annotate(cnt=Count('id'))
    dist_labels = [item['service_type__name'] or 'Other' for item in dist_qs]
    dist_values = [item['cnt'] for item in dist_qs]

    context = {
        'total_users': total_users,
        'total_vehicles': total_vehicles,
        'total_bookings': total_bookings,
        'total_revenue': total_revenue,
        'pending_payments': pending_payments,
        'pending_bookings': pending_bookings,
        'generated_invoices': generated_invoices,
        'unread_notifications_count': unread_notifications_count,
        'completed_services': completed_services,
        'recent_customers': recent_customers,
        'recent_users': recent_users,
        'recent_vehicles': recent_vehicles,
        'recent_bookings': recent_bookings,
        'recent_payments': recent_payments,
        'recent_invoices': recent_invoices,
        'recent_notifications': recent_notifications,
        'activity_items': activity_items,
        'chart_labels': chart_labels,
        'chart_values': chart_values,
        'trend_labels': trend_labels,
        'trend_values': trend_values,
        'dist_labels': dist_labels,
        'dist_values': dist_values,
    }
    return render(request, 'service/admin/admin_dashboard.html', context)

@login_required
@admin_required
def admin_bookings(request):
    # Base queryset with related objects for efficiency
    bookings = ServiceBooking.objects.select_related('user', 'vehicle', 'service_type').order_by('-created_at')

    # ---------- Filtering ----------
    status_filter = request.GET.get('status', '')
    priority_filter = request.GET.get('priority', '')
    pickup_filter = request.GET.get('pickup', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    search_query = request.GET.get('q', '').strip()

    if status_filter:
        bookings = bookings.filter(status=status_filter)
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
        'pending': ServiceBooking.objects.filter(status='pending').count(),
        'approved': ServiceBooking.objects.filter(status='approved').count(),
        'in_progress': ServiceBooking.objects.filter(status='in_progress').count(),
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
        'statuses': ServiceBooking.STATUS_CHOICES,
        'priorities': ServiceBooking.PRIORITY_CHOICES,
        'pickups': ServiceBooking.PICKUP_CHOICES,
    }

    # ---------- POST handling for status updates ----------
    if request.method == 'POST':
        booking_id = request.POST.get('booking_id')
        new_status = request.POST.get('status')
        if booking_id and new_status:
            booking = get_object_or_404(ServiceBooking, id=booking_id)
            booking.status = new_status
            booking.save()
            send_notification(booking.user, "Booking Status Update", f"Your booking for {booking.vehicle.vehicle_number} is now: {new_status}")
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

    # ---------- Recent activity feed (reuse admin_dashboard logic) ----------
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
    """Placeholder view for payment detail. Redirects to payments list."""
    return redirect('admin_payments')

@login_required
@admin_required
def admin_invoice_detail(request, pk):
    """Placeholder view for invoice detail. Redirects to invoices list."""
    return redirect('admin_invoices')

@login_required
@admin_required
def admin_booking_detail(request, pk):
    """Placeholder view for booking detail. Redirects to bookings list."""
    return redirect('admin_bookings')

@login_required
@admin_required
def admin_booking_update(request, pk):
    """Placeholder view for booking update. Redirects to bookings list."""
    return redirect('admin_bookings')

@login_required
@admin_required
def admin_booking_cancel(request, pk):
    """Placeholder view for booking cancellation. Redirects to bookings list."""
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