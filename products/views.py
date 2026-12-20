from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.db.models import (
    Q, Avg, F, Case, When, Value,
    DecimalField, ExpressionWrapper
)
from .ai_search import extract_search_filters
from .models import Product, Category, Review, Wishlist, InventoryTransaction, Discount
from django.db import transaction
from decimal import Decimal, InvalidOperation
from django.utils import timezone
from .forms import DiscountForm
from django.http import JsonResponse
import re

# Create your views here.
def is_approved_vendor(user):
    return (
        user.is_authenticated
        and user.user_type == 'vendor'
        and hasattr(user, 'vendor_profile')
        and user.vendor_profile.approval_status == 'approved'
    )


@login_required(login_url='website-login')
@user_passes_test(is_approved_vendor, login_url='website-login')
def vendor_product_list(request):
    products = Product.objects.filter(
        vendor=request.user
    ).select_related('category').order_by('-created_at')

    context = {
        'products': products,
        'total_products': products.count(),
    }

    return render(
        request,
        'products/vendor_product_list.html',
        context
    )


@login_required(login_url='website-login')
@user_passes_test(is_approved_vendor, login_url='website-login')
def vendor_product_add(request):
    categories = Category.objects.all().order_by('name')

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        category_id = request.POST.get('category')
        description = request.POST.get('description', '').strip()
        price = request.POST.get('price')
        stock = request.POST.get('stock')
        image = request.FILES.get('image')

        if not all([name, category_id, description, price, stock]):
            messages.error(request, 'Please fill in all required fields.')
        else:
            category = get_object_or_404(Category, id=category_id)

            try:
                price_value = float(price)
                stock_value = int(stock)

                if price_value <= 0 or stock_value < 0:
                    raise ValueError

                Product.objects.create(
                    vendor=request.user,
                    category=category,
                    name=name,
                    description=description,
                    price=price_value,
                    stock=stock_value,
                    image=image,
                    is_available=stock_value > 0,
                )

                messages.success(request, 'Product added successfully!')
                return redirect('vendor-product-list')

            except (ValueError, TypeError):
                messages.error(request, 'Enter a valid price and stock quantity.')

    return render(request, 'products/vendor_product_form.html', {
        'categories': categories,
        'page_title': 'Add New Product',
    })


@login_required(login_url='website-login')
@user_passes_test(is_approved_vendor, login_url='website-login')
def vendor_product_edit(request, product_id):
    product = get_object_or_404(
        Product,
        id=product_id,
        vendor=request.user
    )

    categories = Category.objects.all().order_by('name')

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        category_id = request.POST.get('category')
        description = request.POST.get('description', '').strip()
        price = request.POST.get('price')
        stock = request.POST.get('stock')

        if not all([name, category_id, description, price, stock]):
            messages.error(request, 'Please fill in all required fields.')
        else:
            category = get_object_or_404(Category, id=category_id)

            try:
                price_value = float(price)
                stock_value = int(stock)

                if price_value <= 0 or stock_value < 0:
                    raise ValueError

                product.name = name
                product.category = category
                product.description = description
                product.price = price_value
                product.stock = stock_value
                product.is_available = stock_value > 0

                if request.FILES.get('image'):
                    product.image = request.FILES['image']

                product.save()

                messages.success(request, 'Product updated successfully!')
                return redirect('vendor-product-list')

            except (ValueError, TypeError):
                messages.error(request, 'Enter a valid price and stock quantity.')

    return render(request, 'products/vendor_product_form.html', {
        'product': product,
        'categories': categories,
        'page_title': 'Edit Product',
    })


@login_required(login_url='website-login')
@user_passes_test(is_approved_vendor, login_url='website-login')
def vendor_product_delete(request, product_id):
    product = get_object_or_404(
        Product,
        id=product_id,
        vendor=request.user
    )

    if request.method == 'POST':
        product.delete()
        messages.success(request, 'Product deleted successfully!')

    return redirect('vendor-product-list')


def is_customer(user):
    return user.is_authenticated and user.user_type == 'customer'




@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def customer_product_list(request):

    products = Product.objects.filter(
        vendor__vendor_profile__approval_status='approved',
        is_available=True,
        stock__gt=0
    ).select_related(
        'category',
        'vendor'
    ).prefetch_related(
        'reviews__customer',
        'discount'
    ).annotate(
        average_rating=Avg('reviews__rating')
    ).order_by('-created_at')

    categories = Category.objects.all().order_by('name')

    search = request.GET.get('search', '').strip()
    category_id = request.GET.get('category', '').strip()
    ai_search = request.GET.get('ai_search', '').strip()
    selected_product_id = request.GET.get(
        'selected_product_id', ''
    ).strip()

    # Exact product selection from autocomplete
    if selected_product_id.isdigit():
        products = products.filter(id=selected_product_id)
   
    ai_filters = None

    # AI Search
    if ai_search:

        category_names = list(
            categories.values_list('name', flat=True)
        )

        ai_filters = extract_search_filters(
            ai_search,
            category_names
        )
        # Extract product keywords from AI search
        product_query = ai_search.lower()

        # Remove price conditions
        product_query = re.sub(
            r'(under|below|less than|within|maximum|max)\s*₹?\s*[\d,]+',
            '',
            product_query
        )

        # Remove discount conditions
        product_query = re.sub(
            r'(more than|above|over|at least|minimum|min)\s*\d+\s*%?\s*discount?',
            '',
            product_query
        )

        # Remove category name if directly mentioned
        for category_name in category_names:
            product_query = product_query.replace(
                category_name.lower(), ''
            )

        # Remove unnecessary words
        stop_words = ['with', 'and', 'for', 'the', 'a', 'an', 'discount']

        keywords = [
            word.strip()
            for word in product_query.split()
            if word.strip() and word.strip() not in stop_words
            and not word.strip().isdigit()
        ]

        # Apply product-name filtering only when a product keyword exists
        product_query = ai_search.lower()

        # Remove price conditions
        product_query = re.sub(
            r'(under|below|less than|within|maximum|max)\s*₹?\s*[\d,]+',
            '',
            product_query
        )

        # Remove discount conditions
        product_query = re.sub(
            r'(more than|above|over|at least|minimum|min)\s*\d+\s*%?\s*discount?',
            '',
            product_query
        )

        # Remove category names
        for category_name in category_names:
            product_query = product_query.replace(
                category_name.lower(), ''
            )

        keywords = product_query.strip().split()

       
        # Category filter
        ai_category = ai_filters.get('category')
        
        if ai_category:
            products = products.filter(
                category__name__iexact=ai_category
            )
        
        product_keyword = (
            ai_filters.get('product_keyword')
            or ai_filters.get('product_type')
        )

        if product_keyword:

            keyword = product_keyword.lower()

            # Handle singular and plural product names
            if keyword.endswith('ies'):
                singular = keyword[:-3] + 'y'
            elif keyword.endswith('s') and not keyword.endswith('ss'):
                singular = keyword[:-1]
            else:
                singular = keyword

            products = products.filter(
                Q(name__icontains=keyword) |
                Q(name__icontains=singular)
            )
        
        # Maximum original price filter
        max_price = ai_filters.get('max_price')

        if max_price is not None:
            try:
                max_price = Decimal(str(max_price))

                if Decimal('0') < max_price <= Decimal('10000000'):
                    products = products.filter(
                        price__lte=max_price
                    )

            except (InvalidOperation, ValueError, TypeError):
                pass

        # Minimum discount percentage filter
        min_discount = ai_filters.get('min_discount')

        if min_discount is not None:
            try:
                min_discount = Decimal(str(min_discount))

                if Decimal('0') < min_discount <= Decimal('100'):
                    products = products.filter(
                        discount__is_active=True,
                        discount__start_date__lte=timezone.now(),
                        discount__end_date__gte=timezone.now()
                    ).annotate(
                        discount_percentage=Case(
                            When(
                                discount__discount_type='percentage',
                                then=F('discount__discount_value')
                            ),
                            When(
                                discount__discount_type='fixed',
                                then=ExpressionWrapper(
                                    F('discount__discount_value') * Value(100)
                                    / F('price'),
                                    output_field=DecimalField(
                                        max_digits=10,
                                        decimal_places=2
                                    )
                                )
                            ),
                            default=Value(0),
                            output_field=DecimalField(
                                max_digits=10,
                                decimal_places=2
                            )
                        )
                    ).filter(
                        discount_percentage__gte=min_discount
                    )

            except (InvalidOperation, ValueError, TypeError):
                pass

    # Existing normal search
    elif search:
        products = products.filter(
            Q(name__icontains=search) |
            Q(description__icontains=search)
        )

    # Existing category dropdown
    if category_id.isdigit():
        products = products.filter(
            category_id=category_id
        )
    # AI Sorting
    sort_by = ai_filters.get('sort_by') if ai_filters else None

    if sort_by == 'price_low':
        products = products.order_by('price')

    elif sort_by == 'price_high':
        products = products.order_by('-price')

    elif sort_by == 'rating':
        products = products.order_by(
            F('average_rating').desc(nulls_last=True)
        )

    elif sort_by == 'newest':
        products = products.order_by('-created_at')

    elif sort_by == 'discount':

        products = products.annotate(
            discount_percentage=Case(
                When(
                    discount__is_active=True,
                    discount__start_date__lte=timezone.now(),
                    discount__end_date__gte=timezone.now(),
                    discount__discount_type='percentage',
                    then=F('discount__discount_value')
                ),
                When(
                    discount__is_active=True,
                    discount__start_date__lte=timezone.now(),
                    discount__end_date__gte=timezone.now(),
                    discount__discount_type='fixed',
                    then=ExpressionWrapper(
                        F('discount__discount_value') * Value(100)
                        / F('price'),
                        output_field=DecimalField(
                            max_digits=10,
                            decimal_places=2
                        )
                    )
                ),
                default=Value(0),
                output_field=DecimalField(
                    max_digits=10,
                    decimal_places=2
                )
            )
        ).order_by('-discount_percentage')

    context = {
        'products': products,
        'categories': categories,
        'search': search,
        'selected_category': category_id,
        'ai_search': ai_search,
        'ai_filters': ai_filters,
    }

    return render(
        request,
        'products/customer_product_list.html',
        context
    )

@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def submit_review(request, product_id):

    product = get_object_or_404(Product, id=product_id)

    if request.method == 'POST':

        rating = request.POST.get('rating', '').strip()
        comment = request.POST.get('comment', '').strip()

        try:
            rating = int(rating)

            if rating < 1 or rating > 5:
                raise ValueError

            review, created = Review.objects.update_or_create(
                customer=request.user,
                product=product,
                defaults={
                    'rating': rating,
                    'comment': comment,
                }
            )

            if created:
                messages.success(request, 'Your review was submitted successfully.')
            else:
                messages.success(request, 'Your review was updated successfully.')

        except (ValueError, TypeError):
            messages.error(request, 'Please select a valid rating between 1 and 5.')

    return redirect('customer-product-list')


@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def customer_product_detail(request, product_id):

    product = get_object_or_404(
        Product.objects.filter(
            vendor__vendor_profile__approval_status='approved',
            is_available=True,
            stock__gt=0
        ).select_related(
            'category',
            'vendor',
            'discount'
        ).annotate(
            average_rating=Avg('reviews__rating')
        ),
        id=product_id
    )

    reviews = product.reviews.select_related(
        'customer'
    ).order_by('-created_at')

    customer_review = reviews.filter(
        customer=request.user
    ).first()

    context = {
        'product': product,
        'reviews': reviews,
        'customer_review': customer_review,
    }

    return render(
        request,
        'products/customer_product_detail.html',
        context
    )


@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def add_to_wishlist(request, product_id):

    if request.method == 'POST':

        product = get_object_or_404(
            Product,
            id=product_id,
            vendor__vendor_profile__approval_status='approved',
            is_available=True,
            stock__gt=0
        )

        wishlist_item, created = Wishlist.objects.get_or_create(
            customer=request.user,
            product=product
        )

        if created:
            messages.success(request, 'Product added to your wishlist.')
        else:
            messages.info(request, 'This product is already in your wishlist.')

    return redirect(request.META.get('HTTP_REFERER', 'customer-product-list'))


@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def customer_wishlist(request):

    wishlist_items = Wishlist.objects.filter(
        customer=request.user,
        product__vendor__vendor_profile__approval_status='approved',
        product__is_available=True,
        product__stock__gt=0
    ).select_related(
        'product',
        'product__category',
        'product__vendor'
    ).annotate(
        average_rating=Avg('product__reviews__rating')
    ).order_by('-created_at')

    context = {
        'wishlist_items': wishlist_items,
    }

    return render(
        request,
        'products/customer_wishlist.html',
        context
    )


@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def remove_from_wishlist(request, wishlist_id):

    if request.method == 'POST':

        wishlist_item = get_object_or_404(
            Wishlist,
            id=wishlist_id,
            customer=request.user
        )

        wishlist_item.delete()

        messages.success(request, 'Product removed from your wishlist.')

    return redirect('customer-wishlist')



@login_required(login_url='website-login')
@user_passes_test(is_approved_vendor, login_url='website-login')
def vendor_inventory(request):

    if request.method == 'POST':

        product_id = request.POST.get('product_id')
        transaction_type = request.POST.get('transaction_type')
        note = request.POST.get('note', '').strip()

        try:
            quantity = int(request.POST.get('quantity', 0))
        except (ValueError, TypeError):
            quantity = 0

        if quantity <= 0:
            messages.error(request, 'Please enter a valid quantity.')

        elif transaction_type not in ['stock_in', 'stock_out']:
            messages.error(request, 'Invalid stock transaction type.')

        else:
            with transaction.atomic():

                product = get_object_or_404(
                    Product.objects.select_for_update(),
                    id=product_id,
                    vendor=request.user
                )

                previous_stock = product.stock

                if transaction_type == 'stock_in':
                    new_stock = previous_stock + quantity

                else:
                    if quantity > previous_stock:
                        messages.error(
                            request,
                            'Stock Out quantity cannot exceed available stock.'
                        )
                        return redirect('vendor-inventory')

                    new_stock = previous_stock - quantity

                product.stock = new_stock
                product.is_available = new_stock > 0

                product.save(update_fields=[
                    'stock',
                    'is_available',
                    'updated_at'
                ])

                InventoryTransaction.objects.create(
                    product=product,
                    transaction_type=transaction_type,
                    quantity=quantity,
                    previous_stock=previous_stock,
                    new_stock=new_stock,
                    note=note,
                    created_by=request.user
                )

            messages.success(
                request,
                f'Stock updated successfully for {product.name}.'
            )

        return redirect('vendor-inventory')

    products = Product.objects.filter(
        vendor=request.user
    ).select_related(
        'category'
    ).order_by('name')

    total_products = products.count()

    low_stock_products = products.filter(
        stock__gt=0,
        stock__lte=F('reorder_level')
    ).count()

    out_of_stock_products = products.filter(
        stock=0
    ).count()

    total_stock = sum(
        product.stock for product in products
    )

    context = {
        'products': products,
        'total_products': total_products,
        'total_stock': total_stock,
        'low_stock_products': low_stock_products,
        'out_of_stock_products': out_of_stock_products,
    }

    return render(
        request,
        'products/vendor_inventory.html',
        context
    )



@login_required(login_url='website-login')
@user_passes_test(is_approved_vendor, login_url='website-login')
def vendor_inventory_history(request):

    transactions = InventoryTransaction.objects.filter(
        product__vendor=request.user
    ).select_related(
        'product',
        'created_by'
    ).order_by('-created_at')

    context = {
        'transactions': transactions,
    }

    return render(
        request,
        'products/vendor_inventory_history.html',
        context
    )


@login_required(login_url='website-login')
@user_passes_test(is_approved_vendor, login_url='website-login')
def vendor_discount_add(request):

    form = DiscountForm(request.POST or None)

    # Vendors can select only their own products
    form.fields['product'].queryset = Product.objects.filter(
        vendor=request.user
    ).exclude(
        discount__isnull=False
    )

    if request.method == 'POST':

        if form.is_valid():

            discount = form.save(commit=False)

            if discount.product.vendor != request.user:
                messages.error(request, 'Invalid product selection.')
                return redirect('vendor-discounts')

            discount.save()

            messages.success(
                request,
                'Discount offer created successfully.'
            )

            return redirect('vendor-discounts')

    return render(
        request,
        'products/vendor_discount_form.html',
        {'form': form}
    )


@login_required(login_url='website-login')
@user_passes_test(is_approved_vendor, login_url='website-login')
def vendor_discounts(request):

    discounts = Discount.objects.filter(
        product__vendor=request.user
    ).select_related(
        'product'
    ).order_by('-created_at')

    context = {
        'discounts': discounts,
    }

    return render(
        request,
        'products/vendor_discounts.html',
        context
    )


@login_required(login_url='website-login')
@user_passes_test(is_approved_vendor, login_url='website-login')
def vendor_discount_edit(request, discount_id):

    discount = get_object_or_404(
        Discount,
        id=discount_id,
        product__vendor=request.user
    )

    form = DiscountForm(
        request.POST or None,
        instance=discount
    )

    # Vendors can edit only their own products
    form.fields['product'].queryset = Product.objects.filter(
        vendor=request.user
    )

    if request.method == 'POST':

        if form.is_valid():

            form.save()

            messages.success(
                request,
                'Discount updated successfully.'
            )

            return redirect('vendor-discounts')

    return render(
        request,
        'products/vendor_discount_form.html',
        {
            'form': form,
            'edit_mode': True,
        }
    )



@login_required(login_url='website-login')
@user_passes_test(is_approved_vendor, login_url='website-login')
def vendor_discount_toggle(request, discount_id):

    if request.method == 'POST':

        discount = get_object_or_404(
            Discount,
            id=discount_id,
            product__vendor=request.user
        )

        discount.is_active = not discount.is_active

        discount.save(update_fields=['is_active', 'updated_at'])

        messages.success(
            request,
            'Discount status updated successfully.'
        )

    return redirect('vendor-discounts')



def product_search_suggestions(request):
    query = request.GET.get('q', '').strip()

    if len(query) < 2:
        return JsonResponse({'suggestions': []})

    products = Product.objects.filter(
        vendor__vendor_profile__approval_status='approved',
        is_available=True,
        stock__gt=0,
        name__icontains=query
    ).values('id', 'name')[:8]

    suggestions = [
        {
            'id': product['id'],
            'name': product['name']
        }
        for product in products
    ]

    return JsonResponse({'suggestions': suggestions})
