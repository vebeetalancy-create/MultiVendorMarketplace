from celery import shared_task
from django.core.mail import send_mail
from django.conf import settings
from .models import Order


@shared_task
def send_order_confirmation_email(order_id):

    order = Order.objects.get(id=order_id)

    subject = f"Order Confirmation - Order #{order.id}"

    message = f"""
Hello {order.customer.username},

Thank you for shopping with us!

Your order has been successfully placed.

Order ID: #{order.id}
Total Amount: ₹{order.total_amount}
Payment Method: {order.get_payment_method_display()}

Thank you for choosing our marketplace.

Regards,
MultiVendorMarketplace Team
"""

    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [order.customer.email],
        fail_silently=False,
    )


@shared_task
def send_vendor_order_notification(order_id):

    order = Order.objects.get(id=order_id)

    vendors = order.items.values_list(
        'vendor',
        flat=True
    ).distinct()

    for vendor_id in vendors:

        from django.contrib.auth import get_user_model
        User = get_user_model()

        vendor = User.objects.get(id=vendor_id)

        vendor_items = order.items.filter(vendor=vendor)

        message = f"""
Hello {vendor.username},

A new order has been placed.

Order ID: #{order.id}

Products:
"""

        for item in vendor_items:
            product_name = item.product.name if item.product else "Product unavailable"

            message += f"""
{product_name} - Quantity: {item.quantity}
"""

        message += """

Please log in to your vendor dashboard to manage this order.

Regards,
MultiVendorMarketplace Team
"""

        send_mail(
            f"New Order Notification - Order #{order.id}",
            message,
            settings.DEFAULT_FROM_EMAIL,
            [vendor.email],
            fail_silently=False,
        )