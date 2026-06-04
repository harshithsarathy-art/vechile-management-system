from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path('', views.home_redirect, name='home'),
    path('dashboard-redirect/', views.dashboard_redirect, name='dashboard_redirect'),
    
    # Auth
    path('auth/register/', views.register_view, name='register'),
    path('auth/login/', views.login_view, name='login'),
    path('auth/logout/', views.custom_logout_view, name='logout'),
    path('auth/password-reset/', auth_views.PasswordResetView.as_view(template_name='service/auth/forgot_password.html'), name='password_reset'),
    path('auth/password-reset/done/', auth_views.PasswordResetDoneView.as_view(template_name='service/auth/password_reset_done.html'), name='password_reset_done'),
    path('auth/password-reset-confirm/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(template_name='service/auth/reset_password.html'), name='password_reset_confirm'),
    path('auth/password-reset-complete/', auth_views.PasswordResetCompleteView.as_view(template_name='service/auth/password_reset_complete.html'), name='password_reset_complete'),

    # Customer
    path('dashboard/', views.customer_dashboard, name='customer_dashboard'),
    path('vehicles/', views.vehicle_list, name='vehicle_list'),
    path('vehicles/add/', views.add_vehicle, name='add_vehicle'),
    path('vehicles/<int:pk>/', views.vehicle_detail, name='vehicle_detail'),
    path('vehicles/<int:pk>/edit/', views.edit_vehicle, name='edit_vehicle'),
    path('vehicles/<int:pk>/delete/', views.delete_vehicle, name='delete_vehicle'),
    path('book-service/', views.book_service, name='book_service'),
    path('book-service/success/<int:pk>/', views.booking_success, name='booking_success'),
    path('history/<int:pk>/track/', views.tracker_view, name='tracker_view'),
    path('history/', views.service_history, name='service_history'),
    path('history/<int:pk>/rebook/', views.rebook_service, name='rebook_service'),
    path('history/<int:pk>/cancel/', views.cancel_booking, name='cancel_booking'),
    path('history/<int:pk>/invoice/', views.download_invoice, name='download_invoice'),
    path('payment/<int:pk>/', views.payment_view, name='payment'),
    path('invoice/<int:pk>/', views.invoice_view, name='invoice_view'),
    path('profile/', views.profile_view, name='profile'),
    path('notifications/', views.notifications_view, name='notifications'),

    # Admin
    path('admin-panel/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-panel/profile/', views.admin_profile, name='admin_profile'),
    path('admin-panel/bookings/', views.admin_bookings, name='admin_bookings'),
    path('admin-panel/users/', views.admin_users, name='admin_users'),
    path('admin-panel/users/<int:pk>/', views.admin_user_detail, name='admin_user_detail'),
    path('admin-panel/users/<int:pk>/edit/', views.admin_user_edit, name='admin_user_edit'),
    path('admin-panel/vehicles/', views.admin_vehicles, name='admin_vehicles'),
    path('admin-panel/vehicles/<int:pk>/', views.admin_vehicle_detail, name='admin_vehicle_detail'),
    path('admin-panel/vehicles/<int:pk>/edit/', views.admin_vehicle_edit, name='admin_vehicle_edit'),
    path('admin-panel/vehicles/<int:pk>/delete/', views.admin_vehicle_delete, name='admin_vehicle_delete'),
    path('admin-panel/payments/', views.admin_payments, name='admin_payments'),
    path('admin-panel/payments/<int:pk>/', views.admin_payment_detail, name='admin_payment_detail'),
    path('admin-panel/invoices/', views.admin_invoices, name='admin_invoices'),
    path('admin-panel/invoices/<int:pk>/', views.admin_invoice_detail, name='admin_invoice_detail'),
    path('admin-panel/notifications/', views.admin_notifications, name='admin_notifications'),
    path('admin-panel/reports/', views.admin_reports, name='admin_reports'),
    path('admin-panel/reports/export/<str:export_format>/<str:report_type>/', views.admin_reports_export, name='admin_reports_export'),
    path('admin-panel/settings/', views.admin_settings, name='admin_settings'),
    path('admin-panel/users/<int:user_id>/suspend/', views.admin_user_suspend, name='admin_user_suspend'),
    path('admin-panel/users/<int:user_id>/delete/', views.admin_user_delete, name='admin_user_delete'),
    path('admin-panel/users/<int:user_id>/notify/', views.admin_user_notify, name='admin_user_notify'),
    path('admin-panel/bookings/<int:pk>/', views.admin_booking_detail, name='admin_booking_detail'),
    path('admin-panel/bookings/<int:pk>/update/', views.admin_booking_update, name='admin_booking_update'),
    path('admin-panel/bookings/<int:pk>/cancel/', views.admin_booking_cancel, name='admin_booking_cancel'),
    path('admin-panel/bookings/<int:pk>/invoice/', views.admin_booking_generate_invoice, name='admin_booking_generate_invoice'),
]
