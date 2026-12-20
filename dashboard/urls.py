
from django.urls import path
from django.contrib.auth.views import LogoutView
from . import views

urlpatterns = [
    path('admin/', views.admin_dashboard, name='admin-dashboard'),

    path('admin/vendors/', views.all_vendors, name='all-vendors'),
    path('admin/users/', views.manage_users, name='manage-users'),
    path('admin/products/', views.manage_products, name='manage-products'),
    path('admin/categories/', views.manage_categories, name='manage-categories'),
    path('admin/vendor/<int:vendor_id>/', views.vendor_details, name='vendor-details'),

    path('admin/approve-vendor/<int:vendor_id>/',views.approve_vendor,name='approve-vendor'),

    path('admin/reject-vendor/<int:vendor_id>/',views.reject_vendor,name='reject-vendor'),

    path('vendor/', views.vendor_dashboard, name='vendor-dashboard'),
    path('vendor/profile/', views.vendor_profile, name='vendor-profile'),
    path('customer/', views.customer_dashboard, name='customer-dashboard'),
    path('customer/profile/', views.customer_profile, name='customer-profile'),
    path('customer/supercoins-history/',views.supercoins_history,name='supercoins-history'),
    path('logout/',LogoutView.as_view(next_page='/api/accounts/website-login/'),name='dashboard-logout'),
]