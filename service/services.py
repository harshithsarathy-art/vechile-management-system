from .models import Notification

def send_notification(user, title, message, notification_type='info'):
    """
    Service to send notifications to users
    notification_type: 'info', 'success', 'warning', 'error'
    """
    Notification.objects.create(
        user=user,
        title=title,
        message=message,
        notification_type=notification_type
    )

def create_payment_for_booking(booking, payment_method, amount):
    from .models import Payment
    from .utils import generate_transaction_id
    
    payment = Payment.objects.create(
        booking=booking,
        payment_method=payment_method,
        amount=amount,
        payment_status='success',
        transaction_id=generate_transaction_id()
    )
    booking.payment_status = 'paid'
    booking.save()
    return payment

def generate_invoice_for_booking(booking):
    from .models import Invoice
    from .utils import generate_invoice_number
    
    invoice = Invoice.objects.create(
        booking=booking,
        invoice_number=generate_invoice_number(),
    )
    return invoice
