
from django.urls import path
from . import views

urlpatterns = [
    path('add/<int:product_id>/', views.add_to_cart, name='add-to-cart'),
    path('', views.cart_detail, name='cart-detail'),
    path('update/<int:item_id>/', views.update_cart_item, name='update-cart-item'),
    path('remove/<int:item_id>/', views.remove_cart_item, name='remove-cart-item'),
]
