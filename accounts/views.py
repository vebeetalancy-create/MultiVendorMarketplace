from django.shortcuts import render, redirect
from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.views import TokenObtainPairView
from .serializers import CustomTokenObtainPairSerializer
from django.contrib.auth import authenticate, login, logout

from .serializers import (
    CustomerRegistrationSerializer,
    VendorRegistrationSerializer,
)
from .serializers import AdminRegistrationSerializer
from django.contrib.auth.decorators import login_required
from .models import CustomerCoinAccount, CoinTransaction

# Create your views here.

def website_customer_register(request):

    if request.method == 'POST':
        serializer = CustomerRegistrationSerializer(data=request.POST)

        if serializer.is_valid():
            serializer.save()
            return redirect('website-login')

        return render(request, 'accounts/customer_register.html', {
            'errors': serializer.errors
        })

    return render(request, 'accounts/customer_register.html')


def website_vendor_register(request):

    if request.method == 'POST':
        serializer = VendorRegistrationSerializer(data=request.POST)

        if serializer.is_valid():
            serializer.save()
            return redirect('website-login')

        return render(request, 'accounts/vendor_register.html', {
            'errors': serializer.errors
        })

    return render(request, 'accounts/vendor_register.html')


def website_admin_register(request):

    if request.method == 'POST':
        serializer = AdminRegistrationSerializer(data=request.POST)

        if serializer.is_valid():
            serializer.save()
            return redirect('website-login')

        return render(request, 'accounts/admin_register.html', {
            'errors': serializer.errors
        })

    return render(request, 'accounts/admin_register.html')

def website_login(request):

    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None:
            login(request, user)

            if user.is_superuser or user.is_staff or user.user_type == 'admin':
                return redirect('admin-dashboard')

            elif user.user_type == 'vendor':
                return redirect('vendor-dashboard')

            elif user.user_type == 'customer':
                return redirect('customer-dashboard')

        else:
            return render(request, 'accounts/login.html', {
                'error': 'Invalid username or password'
            })

    return render(request, 'accounts/login.html')


def website_logout(request):
    logout(request)
    return redirect('website-login')

class AdminRegistrationView(generics.CreateAPIView):
    serializer_class = AdminRegistrationSerializer
    permission_classes = [AllowAny]

class CustomerRegistrationView(generics.CreateAPIView):

    serializer_class = CustomerRegistrationSerializer
    permission_classes = [AllowAny]


class VendorRegistrationView(generics.CreateAPIView):

    serializer_class = VendorRegistrationSerializer
    permission_classes = [AllowAny]

class CustomTokenObtainPairView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer


@login_required(login_url='website-login')
def customer_coin_wallet(request):

    if request.user.user_type != 'customer':
        return redirect('website-login')

    coin_account, created = CustomerCoinAccount.objects.get_or_create(
        customer=request.user
    )

    transactions = CoinTransaction.objects.filter(
        customer=request.user
    ).select_related(
        'order'
    ).order_by('-created_at')

    context = {
        'coin_account': coin_account,
        'transactions': transactions,
    }

    return render(
        request,
        'accounts/customer_coin_wallet.html',
        context
    )
