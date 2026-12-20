from decimal import Decimal
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.db import transaction
from django.db.models import F
from cart.models import Cart
from .models import Order, OrderItem, RazorpayWebhookEvent
from products.models import InventoryTransaction
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST
from accounts.models import CustomerCoinAccount, CoinTransaction
import razorpay
from django.conf import settings
import uuid
import requests
import hashlib
import hmac
import json
from django.views.decorators.csrf import csrf_exempt
from django.http import HttpResponse
from .models import RazorpayWebhookEvent
from .tasks import (
    send_order_confirmation_email,
    send_vendor_order_notification,
)

# Create your views here.

razorpay_client = razorpay.Client(
    auth=(
        settings.RAZORPAY_KEY_ID,
        settings.RAZORPAY_KEY_SECRET
    )
)


def create_razorpay_refund(order):

    if not order.razorpay_payment_id:
        raise ValueError("Razorpay payment ID is missing.")

    if order.refund_status == 'processed':
        raise ValueError("This order has already been refunded.")

    if order.razorpay_refund_id:
        raise ValueError("A refund has already been created. Check its status.")

    if not order.refund_idempotency_key:
        order.refund_idempotency_key = str(uuid.uuid4())
        order.refund_status = 'pending'

        order.save(update_fields=[
            'refund_idempotency_key',
            'refund_status',
            'updated_at'
        ])

    url = (
        f"https://api.razorpay.com/v1/payments/"
        f"{order.razorpay_payment_id}/refund"
    )

    amount = int(order.total_amount * 100)

    response = requests.post(
        url,
        auth=(
            settings.RAZORPAY_KEY_ID,
            settings.RAZORPAY_KEY_SECRET
        ),
        headers={
            "X-Refund-Idempotency": order.refund_idempotency_key
        },
        json={
            "amount": amount,
            "speed": "normal"
        },
        timeout=30
    )

    response.raise_for_status()

    refund_data = response.json()

    order.razorpay_refund_id = refund_data['id']
    razorpay_status = refund_data.get('status')

    if razorpay_status == 'processed':
        order.refund_status = 'processed'
    elif razorpay_status == 'failed':
        order.refund_status = 'failed'
    else:
        order.refund_status = 'pending'

    order.save(update_fields=[
        'razorpay_refund_id',
        'refund_status',
        'updated_at'
    ])

    return refund_data

def is_customer(user):
    return user.is_authenticated and user.user_type == 'customer'


@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def checkout(request):

    cart = Cart.objects.filter(customer=request.user).first()

    if not cart or not cart.items.exists():
        messages.warning(request, 'Your cart is empty.')
        return redirect('cart-detail')

    def get_item_price(item):
        product = item.product

        if hasattr(product, 'discount') and product.discount.is_current:
            return product.discount.discounted_price

        return product.price

    cart_items = list(
        cart.items.select_related(
            'product',
            'product__vendor',
            'product__discount'
        )
    )

    for item in cart_items:
        item.display_price = get_item_price(item)
        item.subtotal = item.display_price * item.quantity

    total = sum(item.subtotal for item in cart_items)

    coin_account, created = CustomerCoinAccount.objects.get_or_create(
        customer=request.user
    )

    available_coins = coin_account.balance
    coins_to_redeem = 0
    coin_discount = Decimal('0.00')
    final_total = total

    if request.method == 'POST':

        shipping_address = request.POST.get(
            'shipping_address', ''
        ).strip()

        payment_method = request.POST.get('payment_method', 'cod')

        if payment_method not in ['cod', 'razorpay']:
            messages.error(request, 'Invalid payment method.')
            return redirect('checkout')

        if not shipping_address:
            messages.error(request, 'Please enter your delivery address.')
            return redirect('checkout')

        try:
            coins_to_redeem = int(
                request.POST.get('coins_to_redeem', 0) or 0
            )
        except ValueError:
            messages.error(request, 'Please enter a valid coin amount.')
            return redirect('checkout')

        if coins_to_redeem < 0:
            messages.error(request, 'Coin amount cannot be negative.')
            return redirect('checkout')

        try:
            with transaction.atomic():

                locked_items = list(
                    cart.items.select_related(
                        'product',
                        'product__vendor'
                    ).select_for_update()
                )

                if not locked_items:
                    raise ValueError('Your cart is empty.')

                # Validate stock and availability
                for item in locked_items:
                    product = item.product

                    if (
                        not product.is_available
                        or product.stock < item.quantity
                        or product.vendor.vendor_profile.approval_status != 'approved'
                    ):
                        raise ValueError(
                            f'{product.name} is no longer available '
                            'in the requested quantity.'
                        )

                # Calculate latest discounted prices
                total = sum(
                    get_item_price(item) * item.quantity
                    for item in locked_items
                )

                # Lock customer coin account
                coin_account = CustomerCoinAccount.objects.select_for_update().get(
                    customer=request.user
                )

                if coins_to_redeem > coin_account.balance:
                    raise ValueError('Insufficient SuperCoins balance.')

                if Decimal(coins_to_redeem) > total:
                    raise ValueError(
                        'You cannot redeem more coins than your order total.'
                    )

                coin_discount = Decimal(coins_to_redeem)
                final_total = total - coin_discount

                if payment_method == 'razorpay' and final_total <= 0:
                    raise ValueError(
                        'For Razorpay, the payable amount must be greater than zero.'
                    )

                # Create order
                order = Order.objects.create(
                    customer=request.user,
                    total_amount=final_total,
                    coins_redeemed=coins_to_redeem,
                    shipping_address=shipping_address,
                    order_status='pending',
                    payment_status='pending',
                    payment_method=payment_method
                )

                # Create order items for both payment methods
                for item in locked_items:

                    product = item.product
                    item_price = get_item_price(item)

                    OrderItem.objects.create(
                        order=order,
                        product=product,
                        vendor=product.vendor,
                        quantity=item.quantity,
                        price=item_price
                    )

                # COD: complete stock and coin processing immediately
                if payment_method == 'cod':

                    if coins_to_redeem > 0:

                        coin_account.balance -= coins_to_redeem

                        coin_account.save(
                            update_fields=['balance', 'updated_at']
                        )

                        CoinTransaction.objects.create(
                            customer=request.user,
                            transaction_type='redeemed',
                            coins=coins_to_redeem,
                            balance_after=coin_account.balance,
                            order=order,
                            description=(
                                f'Redeemed {coins_to_redeem} SuperCoins '
                                f'for Order #{order.id}'
                            )
                        )

                    for item in locked_items:

                        product = item.product
                        previous_stock = product.stock

                        product.stock = F('stock') - item.quantity
                        product.save(update_fields=['stock'])
                        product.refresh_from_db()

                        if product.stock == 0:
                            product.is_available = False
                            product.save(update_fields=['is_available'])

                        InventoryTransaction.objects.create(
                            product=product,
                            transaction_type='order',
                            quantity=item.quantity,
                            previous_stock=previous_stock,
                            new_stock=product.stock,
                            note=f'Customer order #{order.id}',
                            created_by=None
                        )

                    cart.items.all().delete()

            # Redirect according to payment method
            if payment_method == 'razorpay':
                return redirect('create-payment', order_id=order.id)

            # Send emails for COD orders
            send_order_confirmation_email.delay(order.id)
            send_vendor_order_notification.delay(order.id)

            return redirect('order-success', order_id=order.id)

        except (ValueError, AttributeError) as error:
            messages.error(request, str(error))
            return redirect('cart-detail')

    context = {
        'cart_items': cart_items,
        'total': total,
        'available_coins': available_coins,
        'coins_to_redeem': coins_to_redeem,
        'coin_discount': coin_discount,
        'final_total': final_total,
    }

    return render(request, 'orders/checkout.html', context)



@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def order_success(request, order_id):

    order = get_object_or_404(
        Order,
        id=order_id,
        customer=request.user
    )

    # Razorpay orders must be paid before showing success
    if (
        order.payment_method == 'razorpay'
        and order.payment_status != 'paid'
    ):
        messages.warning(
            request,
            'Your payment is not completed yet.'
        )
        return redirect('my-orders')

    return render(
        request,
        'orders/order_success.html',
        {'order': order}
    )


@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def my_orders(request):
    orders = Order.objects.filter(
        customer=request.user
    ).order_by('-created_at')

    context = {
        'orders': orders
    }

    return render(request, 'orders/my_orders.html', context)



def is_vendor(user):
    return user.is_authenticated and user.user_type == 'vendor'


@login_required(login_url='website-login')
@user_passes_test(is_vendor, login_url='website-login')
def vendor_orders(request):
    order_items = OrderItem.objects.filter(
        vendor=request.user
    ).select_related(
        'order', 'order__customer', 'product'
    ).order_by('-order__created_at')

    for item in order_items:
        item.subtotal = item.price * item.quantity

    context = {
        'order_items': order_items
    }

    return render(request, 'orders/vendor_orders.html', context)


@login_required(login_url='website-login')
@user_passes_test(is_vendor, login_url='website-login')
@require_POST
def update_order_status(request, order_id):

    new_status = request.POST.get('order_status')

    allowed_statuses = [
        'processing',
        'shipped',
        'delivered'
    ]

    if new_status not in allowed_statuses:
        messages.error(request, 'Invalid order status.')
        return redirect('vendor-orders')

    with transaction.atomic():

        order = get_object_or_404(
            Order.objects.select_for_update(),
            id=order_id,
            items__vendor=request.user
        )

        order.order_status = new_status
        order.save(update_fields=['order_status', 'updated_at'])

        if new_status == 'delivered' and order.payment_method == 'cod':

            already_earned = CoinTransaction.objects.filter(
                customer=order.customer,
                order=order,
                transaction_type='earned'
            ).exists()

            if not already_earned:

                coins = int(order.total_amount / Decimal('500'))

                if coins > 0:

                    coin_account, created = (
                        CustomerCoinAccount.objects.get_or_create(
                            customer=order.customer
                        )
                    )

                    coin_account = (
                        CustomerCoinAccount.objects.select_for_update()
                        .get(id=coin_account.id)
                    )

                    coin_account.balance += coins
                    coin_account.save(update_fields=[
                        'balance',
                        'updated_at'
                    ])

                    CoinTransaction.objects.create(
                        customer=order.customer,
                        transaction_type='earned',
                        coins=coins,
                        balance_after=coin_account.balance,
                        order=order,
                        description=(
                            f'Super Coins earned for delivered '
                            f'Order #{order.id}'
                        )
                    )

                    messages.success(
                        request,
                        f'Order delivered! Customer earned {coins} Super Coins.'
                    )
                else:
                    messages.success(
                        request,
                        'Order delivered successfully. '
                        'No Super Coins earned because the order amount '
                        'is below ₹100.'
                    )
            else:
                messages.success(
                    request,
                    'Order delivered successfully. '
                    'Super Coins were already credited.'
                )
        else:
            messages.success(
                request,
                f'Order #{order.id} status updated successfully.'
            )

    return redirect('vendor-orders')


def is_admin(user):
    return user.is_authenticated and (
        user.is_staff or user.is_superuser
    )


@login_required(login_url='/admin/login/')
@user_passes_test(is_admin, login_url='/admin/login/')
def admin_orders(request):
    orders = Order.objects.select_related(
        'customer'
    ).prefetch_related(
        'items__product',
        'items__vendor'
    ).order_by('-created_at')

    context = {
        'orders': orders
    }

    return render(request, 'orders/admin_orders.html', context)



@login_required
@user_passes_test(is_customer)
@require_POST
def cancel_order(request, order_id):

    with transaction.atomic():

        order = get_object_or_404(
            Order.objects.select_for_update(),
            id=order_id,
            customer=request.user
        )

        # Only pending or confirmed orders can be cancelled
        if order.order_status not in ['pending', 'confirmed']:
            messages.error(
                request,
                "This order cannot be cancelled."
            )
            return redirect('my-orders')
        
        # Prevent cancellation of paid Razorpay orders
        # until gateway refund integration is implemented
        if (
            order.payment_method == 'razorpay'
            and order.payment_status == 'paid'
        ):
            messages.error(
                request,
                "Paid Razorpay orders cannot be cancelled yet. Please contact support."
            )
            return redirect('my-orders')
        
        # Determine whether stock and coins were actually deducted
        should_restore = order.payment_method == 'cod'

        if should_restore:

            # Restore product stock
            for item in order.items.select_related('product'):

                product = item.product

                if product is None:
                    continue

                previous_stock = product.stock
                product.stock += item.quantity
                product.is_available = product.stock > 0

                product.save(update_fields=[
                    'stock',
                    'is_available',
                    'updated_at'
                ])

                InventoryTransaction.objects.create(
                    product=product,
                    transaction_type='stock_in',
                    quantity=item.quantity,
                    previous_stock=previous_stock,
                    new_stock=product.stock,
                    note=f"Stock restored from cancelled Order #{order.id}",
                    created_by=request.user
                )

            # Refund redeemed SuperCoins
            if order.coins_redeemed > 0:

                already_refunded = CoinTransaction.objects.filter(
                    order=order,
                    transaction_type='refunded'
                ).exists()

                if not already_refunded:

                    coin_account = CustomerCoinAccount.objects.select_for_update().get(
                        customer=request.user
                    )

                    coin_account.balance += order.coins_redeemed

                    coin_account.save(update_fields=[
                        'balance',
                        'updated_at'
                    ])

                    CoinTransaction.objects.create(
                        customer=request.user,
                        transaction_type='refunded',
                        coins=order.coins_redeemed,
                        balance_after=coin_account.balance,
                        order=order,
                        description=(
                            f"Refunded {order.coins_redeemed} "
                            f"SuperCoins for cancelled Order #{order.id}"
                        )
                    )

        # Update order status
        order.order_status = 'cancelled'
        order.save(update_fields=['order_status', 'updated_at'])

    messages.success(
        request,
        "Your order has been cancelled successfully."
    )

    return redirect('my-orders')


@login_required
def create_payment(request, order_id):

    order = get_object_or_404(
        Order,
        id=order_id,
        customer=request.user
    )

    # Prevent payment if already paid
    if order.payment_status == 'paid':
        messages.success(request, "This order is already paid.")
        return redirect('order-success', order_id=order.id)

    # Prevent payment for cancelled orders
    if order.order_status == 'cancelled':
        messages.error(request, "This order has been cancelled.")
        return redirect('my-orders')

    if order.payment_method != 'razorpay':
        messages.error(request, "Invalid payment method.")
        return redirect('checkout')

    amount = int(order.total_amount * 100)

    if amount <= 0:
        messages.error(request, "Invalid payment amount.")
        return redirect('my-orders')

    try:
        razorpay_order = razorpay_client.order.create({
            'amount': amount,
            'currency': 'INR',
            'receipt': f'order_{order.id}',
        })

        order.razorpay_order_id = razorpay_order['id']

        order.save(update_fields=['razorpay_order_id'])

    except Exception as e:
        print("RAZORPAY ERROR:", repr(e))

        messages.error(
            request,
            "Unable to start payment. Please try again."
        )
        return redirect('my-orders')

    return render(request, 'orders/payment.html', {
        'order': order,
        'razorpay_order_id': razorpay_order['id'],
        'razorpay_key_id': settings.RAZORPAY_KEY_ID,
        'amount': amount,
    })


@login_required
@require_POST
def verify_payment(request, order_id):

    order = get_object_or_404(
        Order,
        id=order_id,
        customer=request.user
    )

    if order.payment_status == 'paid':
        return redirect('order-success', order_id=order.id)

    razorpay_payment_id = request.POST.get('razorpay_payment_id')
    razorpay_order_id = request.POST.get('razorpay_order_id')
    razorpay_signature = request.POST.get('razorpay_signature')

    if not all([
        razorpay_payment_id,
        razorpay_order_id,
        razorpay_signature
    ]):
        messages.error(request, 'Payment details are incomplete.')
        return redirect('checkout')

    if razorpay_order_id != order.razorpay_order_id:
        messages.error(request, 'Invalid payment order.')
        return redirect('checkout')

    try:
        razorpay_client.utility.verify_payment_signature({
            'razorpay_order_id': razorpay_order_id,
            'razorpay_payment_id': razorpay_payment_id,
            'razorpay_signature': razorpay_signature,
        })

    except razorpay.errors.SignatureVerificationError:
        messages.error(request, 'Payment verification failed.')
        return redirect('checkout')

    
    # Confirm payment status directly with Razorpay
    try:
        payment = razorpay_client.payment.fetch(
            razorpay_payment_id
        )

        expected_amount = int(order.total_amount * 100)

        if (
            payment.get('status') != 'captured'
            or payment.get('order_id') != razorpay_order_id
            or payment.get('amount') != expected_amount
            or payment.get('currency') != 'INR'
        ):
            messages.error(
                request,
                'Payment has not been successfully captured. Please contact support if money was deducted.'
            )
            return redirect('my-orders')

    except Exception:
        messages.error(
            request,
            'Unable to confirm payment with Razorpay. Please try again or contact support.'
        )
        return redirect('my-orders')

    try:
        with transaction.atomic():

            order = Order.objects.select_for_update().get(
                id=order_id,
                customer=request.user
            )

            # Prevent duplicate processing
            if order.payment_status == 'paid':
                return redirect('order-success', order_id=order.id)

            order_items = list(
                order.items.select_related(
                    'product',
                    'vendor'
                ).all()
            )

            if not order_items:
                raise ValueError('No products found in this order.')

            # Validate product stock
            for item in order_items:

                product = item.product

                if product is None:
                    raise ValueError('A product in this order is unavailable.')

                if (
                    not product.is_available
                    or product.stock < item.quantity
                ):
                    raise ValueError(
                        f'{product.name} is no longer available in the required quantity. '
                        'Please contact support regarding your payment.'
                    )

            # Validate and deduct SuperCoins
            coin_account = CustomerCoinAccount.objects.select_for_update().get(
                customer=request.user
            )

            # Check whether SuperCoins reward was already credited
            already_earned = CoinTransaction.objects.filter(
                customer=request.user,
                order=order,
                transaction_type='earned'
            ).exists()

            if order.coins_redeemed > coin_account.balance:
                raise ValueError(
                    'Insufficient SuperCoins balance. Please contact support.'
                )

            if order.coins_redeemed > 0:

                coin_account.balance -= order.coins_redeemed

                coin_account.save(
                    update_fields=['balance', 'updated_at']
                )

                CoinTransaction.objects.create(
                    customer=request.user,
                    transaction_type='redeemed',
                    coins=order.coins_redeemed,
                    balance_after=coin_account.balance,
                    order=order,
                    description=(
                        f'Redeemed {order.coins_redeemed} SuperCoins '
                        f'for Order #{order.id}'
                    )
                )

            # Reduce product stock
            for item in order_items:

                product = item.product
                previous_stock = product.stock

                product.stock = F('stock') - item.quantity
                product.save(update_fields=['stock'])

                product.refresh_from_db()

                if product.stock == 0:
                    product.is_available = False
                    product.save(update_fields=['is_available'])

                InventoryTransaction.objects.create(
                    product=product,
                    transaction_type='order',
                    quantity=item.quantity,
                    previous_stock=previous_stock,
                    new_stock=product.stock,
                    note=f'Customer order #{order.id}',
                    created_by=None
                )

            # Clear purchased products from cart
            cart = Cart.objects.filter(
                customer=request.user
            ).first()

            if cart:
                product_ids = [
                    item.product_id for item in order_items
                ]

                cart.items.filter(
                    product_id__in=product_ids
                ).delete()

            # Mark order as paid
            order.payment_status = 'paid'
            order.razorpay_payment_id = razorpay_payment_id
            order.razorpay_signature = razorpay_signature

            order.save(update_fields=[
                'payment_status',
                'razorpay_payment_id',
                'razorpay_signature',
                'updated_at'
            ])
            # Award SuperCoins after successful payment
            if not already_earned:
                coins_earned = int(order.total_amount // Decimal('500'))

                if coins_earned > 0:
                    coin_account.balance += coins_earned
                    coin_account.save(update_fields=[
                        'balance',
                        'updated_at'
                    ])

                    CoinTransaction.objects.create(
                        customer=request.user,
                        transaction_type='earned',
                        coins=coins_earned,
                        balance_after=coin_account.balance,
                        order=order,
                        description=f'SuperCoins earned for successful payment of Order #{order.id}'
                    )

            messages.success(request, 'Payment successful!')

        # Send emails only after successful payment verification
        send_order_confirmation_email.delay(order.id)
        send_vendor_order_notification.delay(order.id)

        return redirect('order-success', order_id=order.id)

    except (ValueError, CustomerCoinAccount.DoesNotExist) as error:
        messages.error(request, str(error))
        return redirect('checkout')


@csrf_exempt
@require_POST
def razorpay_webhook(request):

    webhook_signature = request.headers.get(
        'X-Razorpay-Signature'
    )

    if not webhook_signature or not settings.RAZORPAY_WEBHOOK_SECRET:
        return HttpResponse(status=400)

    body = request.body

    expected_signature = hmac.new(
        settings.RAZORPAY_WEBHOOK_SECRET.encode(),
        body,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(
        expected_signature,
        webhook_signature
    ):
        return HttpResponse(status=400)

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return HttpResponse(status=400)

    event_id = request.headers.get('X-Razorpay-Event-Id')
    event_type = payload.get('event')

    if not event_id or not event_type:
        return HttpResponse(status=400)

    if event_type not in ['refund.processed', 'refund.failed']:
        return HttpResponse(status=200)

    refund_entity = (
        payload.get('payload', {})
        .get('refund', {})
        .get('entity', {})
    )

    refund_id = refund_entity.get('id')
    payment_id = refund_entity.get('payment_id')
    refund_amount = refund_entity.get('amount')

    if not refund_id or not payment_id or refund_amount is None:
        return HttpResponse(status=400)

    try:
        with transaction.atomic():

            order = Order.objects.select_for_update().get(
                razorpay_payment_id=payment_id
            )

            expected_amount = int(order.total_amount * 100)

            if refund_amount != expected_amount:
                return HttpResponse(status=400)

            if (
                order.razorpay_refund_id
                and order.razorpay_refund_id != refund_id
            ):
                return HttpResponse(status=400)

            event, created = RazorpayWebhookEvent.objects.get_or_create(
                event_id=event_id,
                defaults={'event_type': event_type}
            )

            if not created:
                return HttpResponse(status=200)

            order.razorpay_refund_id = refund_id

            if event_type == 'refund.processed':
                order.refund_status = 'processed'

            elif (
                event_type == 'refund.failed'
                and order.refund_status != 'processed'
            ):
                order.refund_status = 'failed'

            order.save(update_fields=[
                'razorpay_refund_id',
                'refund_status',
                'updated_at'
            ])

    except Order.DoesNotExist:
        return HttpResponse(status=500)

    return HttpResponse(status=200)
