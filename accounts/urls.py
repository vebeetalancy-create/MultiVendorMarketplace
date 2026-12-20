from django.urls import path
from . import views
# from .views import (
#     CustomerRegistrationView,
#     VendorRegistrationView,
# )
# from .views import CustomTokenObtainPairView
# from rest_framework_simplejwt.views import TokenRefreshView

urlpatterns = [
    # path('register/customer/',CustomerRegistrationView.as_view(),name='customer-register'),
    # path('register/vendor/',VendorRegistrationView.as_view(),name='vendor-register'),
    # path('login/', views.CustomTokenObtainPairView.as_view(), name='token_obtain_pair'),
    # path('token/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    
   
    path('website-login/', views.website_login, name='website-login'),
    path('admin-register/', views.website_admin_register, name='admin-register'),
    path('customer-register/', views.website_customer_register, name='customer-register'),
    path('vendor-register/', views.website_vendor_register, name='vendor-register'),
    path('logout/', views.website_logout, name='website-logout'),

    path('customer/wallet/', views.customer_coin_wallet, name='customer-coin-wallet'),

]
