
from django.contrib import admin
from .models import Category, Product, Review, Wishlist, InventoryTransaction, Discount


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'created_at')
    search_fields = ('name',)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'vendor',
        'category',
        'price',
        'stock',
        'is_available'
    )

    list_filter = ('category', 'is_available')
    search_fields = ('name', 'vendor__username')


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):

    list_display = (
        'customer',
        'product',
        'rating',
        'created_at'
    )

    list_filter = ('rating',)
    search_fields = ('customer__username', 'product__name')


@admin.register(Wishlist)
class WishlistAdmin(admin.ModelAdmin):

    list_display = (
        'customer',
        'product',
        'created_at'
    )

    search_fields = (
        'customer__username',
        'product__name'
    )


@admin.register(InventoryTransaction)
class InventoryTransactionAdmin(admin.ModelAdmin):

    list_display = (
        'product',
        'transaction_type',
        'quantity',
        'previous_stock',
        'new_stock',
        'created_by',
        'created_at',
    )

    list_filter = ('transaction_type', 'created_at')

    search_fields = ('product__name', 'created_by__username')

    readonly_fields = (
        'product',
        'transaction_type',
        'quantity',
        'previous_stock',
        'new_stock',
        'note',
        'created_by',
        'created_at',
    )


@admin.register(Discount)
class DiscountAdmin(admin.ModelAdmin):

    list_display = (
        'product',
        'discount_type',
        'discount_value',
        'start_date',
        'end_date',
        'is_active',
    )

    list_filter = (
        'discount_type',
        'is_active',
    )

    search_fields = ('product__name',)
