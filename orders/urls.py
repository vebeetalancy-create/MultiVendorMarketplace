from django.urls import path
from . import views

urlpatterns = [
    path('checkout/', views.checkout, name='checkout'),
    path('create-payment/<int:order_id>/', views.create_payment, name='create-payment'),
    path('verify-payment/<int:order_id>/', views.verify_payment, name='verify-payment'),
    path('success/<int:order_id>/', views.order_success, name='order-success'),

    path('my-orders/', views.my_orders, name='my-orders'),

    path('vendor-orders/', views.vendor_orders, name='vendor-orders'),

    path('update-status/<int:order_id>/',views.update_order_status,name='update-order-status'),

    path('admin-orders/', views.admin_orders, name='admin-orders'),
    path('cancel/<int:order_id>/',views.cancel_order,name='cancel-order'),
    path('razorpay/webhook/', views.razorpay_webhook, name='razorpay-webhook'),


]
