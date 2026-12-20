from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.views.decorators.http import require_POST

from .models import Cart, CartItem
from products.models import Product
from django.utils import timezone

# Create your views here.
def is_customer(user):
    return user.is_authenticated and user.user_type == 'customer'


@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
@require_POST
def add_to_cart(request, product_id):
    product = get_object_or_404(
        Product,
        id=product_id,
        vendor__vendor_profile__approval_status='approved',
        is_available=True,
        stock__gt=0
    )

    cart, created = Cart.objects.get_or_create(customer=request.user)

    cart_item, item_created = CartItem.objects.get_or_create(
        cart=cart,
        product=product,
        defaults={'quantity': 1}
    )

    if not item_created:
        if cart_item.quantity < product.stock:
            cart_item.quantity += 1
            cart_item.save()
        else:
            messages.warning(request, 'You cannot add more than the available stock.')
            return redirect('customer-product-list')

    messages.success(request, f'{product.name} added to your cart!')
    return redirect('customer-product-list')


@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def cart_detail(request):

    cart, created = Cart.objects.get_or_create(
        customer=request.user
    )

    cart_items = cart.items.select_related(
        'product',
        'product__category',
        'product__discount'
    )

    total = 0

    for item in cart_items:

        product = item.product

        if hasattr(product, 'discount') and product.discount.is_current:
            item.display_price = product.discount.discounted_price
        else:
            item.display_price = product.price

        item.subtotal = item.display_price * item.quantity

        total += item.subtotal

    context = {
        'cart': cart,
        'cart_items': cart_items,
        'total': total,
    }

    return render(
        request,
        'cart/cart_detail.html',
        context
    )
    

@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
@require_POST
def update_cart_item(request, item_id):
    cart_item = get_object_or_404(
        CartItem,
        id=item_id,
        cart__customer=request.user
    )

    try:
        quantity = int(request.POST.get('quantity', 1))
    except (ValueError, TypeError):
        quantity = 1

    if quantity < 1:
        messages.error(request, 'Quantity must be at least 1.')
    elif quantity > cart_item.product.stock:
        messages.error(request, 'Requested quantity exceeds available stock.')
    else:
        cart_item.quantity = quantity
        cart_item.save()
        messages.success(request, 'Cart updated successfully.')

    return redirect('cart-detail')


@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
@require_POST
def remove_cart_item(request, item_id):
    cart_item = get_object_or_404(
        CartItem,
        id=item_id,
        cart__customer=request.user
    )

    cart_item.delete()
    messages.success(request, 'Product removed from your cart.')

    return redirect('cart-detail')
