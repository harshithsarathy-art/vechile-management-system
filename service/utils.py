import uuid
import datetime

def generate_transaction_id():
    return f"TXN-{uuid.uuid4().hex[:10].upper()}"

def generate_invoice_number():
    date_str = datetime.datetime.now().strftime('%Y%m%d')
    unique_str = uuid.uuid4().hex[:6].upper()
    return f"INV-{date_str}-{unique_str}"
