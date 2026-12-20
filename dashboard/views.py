from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.views.decorators.http import require_POST
from accounts.models import User, VendorProfile, CustomerCoinAccount, CoinTransaction
from django.db.models import Q, Sum, F
from django.core.paginator import Paginator
from orders.models import Order, OrderItem
from products.models import Product, Category

def is_customer(user):
    return user.is_authenticated and user.user_type == 'customer'


@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def customer_dashboard(request):

    coin_account, created = CustomerCoinAccount.objects.get_or_create(
        customer=request.user
    )

    context = {
        'customer': request.user,
        'coin_balance': coin_account.balance,
    }

    return render(
        request,
        'dashboard/customer_dashboard.html',
        context
    )

def is_vendor(user):
    return user.is_authenticated and user.user_type == 'vendor'


@login_required(login_url='website-login')
@user_passes_test(is_vendor, login_url='website-login')
def vendor_dashboard(request):

    vendor_profile = VendorProfile.objects.get(user=request.user)

    products_listed = Product.objects.filter(
        vendor=request.user
    ).count()

    total_orders = OrderItem.objects.filter(
        vendor=request.user
    ).exclude(
        order__order_status='cancelled'
    ).values(
        'order'
    ).distinct().count()

    total_sales = OrderItem.objects.filter(
        vendor=request.user
    ).exclude(
        order__order_status='cancelled'
    ).aggregate(
        total=Sum(F('price') * F('quantity'))
    )['total'] or 0

    context = {
        'vendor_profile': vendor_profile,
        'products_listed': products_listed,
        'total_orders': total_orders,
        'total_sales': total_sales,
    }

    return render(request, 'dashboard/vendor_dashboard.html', context)


@login_required(login_url='website-login')
@user_passes_test(is_vendor, login_url='website-login')
def vendor_profile(request):

    vendor = get_object_or_404(VendorProfile, user=request.user)

    if request.method == 'POST':

        business_name = request.POST.get('business_name', '').strip()
        business_description = request.POST.get('business_description', '').strip()
        business_address = request.POST.get('business_address', '').strip()

        if not business_name or not business_address:
            messages.error(request, 'Business name and address are required.')

        else:
            vendor.business_name = business_name
            vendor.business_description = business_description
            vendor.business_address = business_address

            vendor.save()

            messages.success(request, 'Business profile updated successfully.')

            return redirect('vendor-profile')

    context = {
        'vendor': vendor,
    }

    return render(request, 'dashboard/vendor_profile.html', context)



def is_admin(user):
    return user.is_authenticated and (
        user.is_superuser or user.is_staff
    )



@login_required(login_url='/admin/login/')
@user_passes_test(is_admin, login_url='/admin/login/')
def admin_dashboard(request):

    total_customers = User.objects.filter(
        user_type='customer'
    ).count()

    total_vendors = VendorProfile.objects.count()

    pending_vendors = VendorProfile.objects.filter(
        approval_status='pending'
    ).count()

    approved_vendors = VendorProfile.objects.filter(
        approval_status='approved'
    ).count()

    rejected_vendors = VendorProfile.objects.filter(
        approval_status='rejected'
    ).count()

    pending_vendor_list = VendorProfile.objects.filter(
        approval_status='pending'
    ).select_related('user').order_by('-created_at')[:5]

    approval_percentage = (
        round(approved_vendors / total_vendors * 100)
        if total_vendors else 0
    )

    # Order statistics
    total_orders = Order.objects.count()

    total_sales = Order.objects.exclude(
        order_status='cancelled'
    ).aggregate(
        total=Sum('total_amount')
    )['total'] or 0

    context = {
        'total_customers': total_customers,
        'total_vendors': total_vendors,
        'pending_vendors': pending_vendors,
        'approved_vendors': approved_vendors,
        'rejected_vendors': rejected_vendors,
        'pending_vendor_list': pending_vendor_list,
        'approval_percentage': approval_percentage,
        'total_orders': total_orders,
        'total_sales': total_sales,
    }

    return render(request, 'dashboard/admin_dashboard.html', context)


    

@login_required(login_url='/admin/login/')
@user_passes_test(is_admin, login_url='/admin/login/')
@require_POST
def approve_vendor(request, vendor_id):

    vendor = get_object_or_404(VendorProfile, id=vendor_id)

    vendor.approval_status = 'approved'
    vendor.save()

    messages.success(
        request,
        f'{vendor.business_name} has been approved successfully.'
    )

    return redirect('admin-dashboard')


@login_required(login_url='/admin/login/')
@user_passes_test(is_admin, login_url='/admin/login/')
@require_POST
def reject_vendor(request, vendor_id):

    vendor = get_object_or_404(VendorProfile, id=vendor_id)

    vendor.approval_status = 'rejected'
    vendor.save()

    messages.warning(
        request,
        f'{vendor.business_name} has been rejected.'
    )

    return redirect('admin-dashboard')

@login_required(login_url='/admin/login/')
@user_passes_test(is_admin, login_url='/admin/login/')
def all_vendors(request):

    vendors = VendorProfile.objects.select_related('user').order_by('-created_at')

    search = request.GET.get('search', '').strip()
    status = request.GET.get('status', '').strip()

    if search:
        vendors = vendors.filter(
            Q(business_name__icontains=search) |
            Q(user__username__icontains=search) |
            Q(business_address__icontains=search)
        )

    if status in ['pending', 'approved', 'rejected']:
        vendors = vendors.filter(approval_status=status)

    paginator = Paginator(vendors, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'search': search,
        'selected_status': status,
        'total_vendors': vendors.count(),
    }

    return render(request, 'dashboard/all_vendors.html', context)


@login_required(login_url='/admin/login/')
@user_passes_test(is_admin, login_url='/admin/login/')
def manage_users(request):

    users = User.objects.all().order_by('-date_joined')

    search = request.GET.get('search', '').strip()
    user_type = request.GET.get('user_type', '').strip()

    if search:
        users = users.filter(
            Q(username__icontains=search) |
            Q(email__icontains=search) |
            Q(first_name__icontains=search) |
            Q(last_name__icontains=search)
        )

    if user_type in ['admin', 'vendor', 'customer']:
        users = users.filter(user_type=user_type)

    paginator = Paginator(users, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'search': search,
        'selected_user_type': user_type,
        'total_users': users.count(),
    }

    return render(request, 'dashboard/manage_users.html', context)


@login_required(login_url='/admin/login/')
@user_passes_test(is_admin, login_url='/admin/login/')
def manage_products(request):

    products = Product.objects.select_related(
        'vendor', 'category'
    ).order_by('-created_at')

    search = request.GET.get('search', '').strip()

    if search:
        products = products.filter(
            Q(name__icontains=search) |
            Q(vendor__username__icontains=search) |
            Q(category__name__icontains=search)
        )

    paginator = Paginator(products, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'search': search,
        'total_products': products.count(),
    }

    return render(
        request,
        'dashboard/manage_products.html',
        context
    )


@login_required(login_url='/admin/login/')
@user_passes_test(is_admin, login_url='/admin/login/')
def manage_categories(request):

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add':
            name = request.POST.get('name', '').strip()
            description = request.POST.get('description', '').strip()

            if not name:
                messages.error(request, 'Category name is required.')

            elif Category.objects.filter(name__iexact=name).exists():
                messages.error(request, 'This category already exists.')

            else:
                Category.objects.create(
                    name=name,
                    description=description
                )
                messages.success(request, 'Category added successfully.')

        elif action == 'delete':
            category_id = request.POST.get('category_id')
            category = get_object_or_404(Category, id=category_id)
            category.delete()
            messages.success(request, 'Category deleted successfully.')

        return redirect('manage-categories')

    categories = Category.objects.all().order_by('-created_at')

    search = request.GET.get('search', '').strip()

    if search:
        categories = categories.filter(name__icontains=search)

    paginator = Paginator(categories, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'search': search,
        'total_categories': categories.count(),
    }

    return render(request, 'dashboard/manage_categories.html', context)


@login_required(login_url='/admin/login/')
@user_passes_test(is_admin, login_url='/admin/login/')
def vendor_details(request, vendor_id):

    vendor = get_object_or_404(
        VendorProfile.objects.select_related('user'),
        id=vendor_id
    )

    context = {
        'vendor': vendor,
    }

    return render(request, 'dashboard/vendor_details.html', context)



@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def customer_profile(request):

    user = request.user

    if request.method == 'POST':

        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()

        if not first_name or not email:
            messages.error(request, 'First name and email are required.')

        else:
            user.first_name = first_name
            user.last_name = last_name
            user.email = email
            user.phone = phone

            user.save()

            messages.success(request, 'Profile updated successfully.')

            return redirect('customer-profile')

    context = {
        'user': user,
    }

    return render(request, 'dashboard/customer_profile.html', context)

@login_required(login_url='website-login')
@user_passes_test(is_customer, login_url='website-login')
def supercoins_history(request):

    coin_account, created = CustomerCoinAccount.objects.get_or_create(
        customer=request.user
    )

    transactions = CoinTransaction.objects.filter(
        customer=request.user
    ).select_related('order').order_by('-created_at')

    transaction_type = request.GET.get('type', '')

    if transaction_type in ['earned', 'redeemed', 'refunded']:
        transactions = transactions.filter(
            transaction_type=transaction_type
        )

    paginator = Paginator(transactions, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'coin_balance': coin_account.balance,
        'transactions': transactions,
        'page_obj': page_obj,
        'selected_type': transaction_type,
    }

    return render(
        request,
        'dashboard/supercoins_history.html',
        context
    )