from django.urls import path
from . import views

urlpatterns = [
    path('vendor/products/', views.vendor_product_list, name='vendor-product-list'),

    path('vendor/products/add/', views.vendor_product_add, name='vendor-product-add'),

    path('vendor/products/edit/<int:product_id>/', views.vendor_product_edit, name='vendor-product-edit'),
    path('vendor/products/delete/<int:product_id>/', views.vendor_product_delete, name='vendor-product-delete'),

    path('vendor/inventory/',views.vendor_inventory,name='vendor-inventory'),
    path('vendor/inventory/history/',views.vendor_inventory_history,name='vendor-inventory-history'),
    path('vendor/discounts/add/',views.vendor_discount_add,name='vendor-discount-add'),
    path(
            'vendor/discounts/',
            views.vendor_discounts,
            name='vendor-discounts'
        ),
    path(
        'vendor/discounts/edit/<int:discount_id>/',
        views.vendor_discount_edit,
        name='vendor-discount-edit'
    ),
    path(
        'vendor/discounts/toggle/<int:discount_id>/',
        views.vendor_discount_toggle,
        name='vendor-discount-toggle'
    ),
    path('customer/products/', views.customer_product_list, name='customer-product-list'),
    path('customer/products/<int:product_id>/review/',views.submit_review,name='submit-review'),
    path('customer/products/<int:product_id>/',views.customer_product_detail,name='customer-product-detail'),

    path(
        'customer/wishlist/',
        views.customer_wishlist,
        name='customer-wishlist'
    ),

    path(
        'customer/wishlist/add/<int:product_id>/',
        views.add_to_wishlist,
        name='add-to-wishlist'
    ),

    path(
        'customer/wishlist/remove/<int:wishlist_id>/',
        views.remove_from_wishlist,
        name='remove-from-wishlist'
    ),
    
   path(
        'search-suggestions/',
        views.product_search_suggestions,
        name='product-search-suggestions'
    ),
]
