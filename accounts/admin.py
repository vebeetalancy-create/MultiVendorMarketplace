
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import (
    User,
    VendorProfile,
    CustomerCoinAccount,
    CoinTransaction,
)


admin.site.register(User, UserAdmin)


@admin.register(VendorProfile)
class VendorProfileAdmin(admin.ModelAdmin):

    list_display = (
        'business_name',
        'user',
        'approval_status',
        'created_at',
    )

    list_filter = ('approval_status',)

    search_fields = (
        'business_name',
        'user__username',
    )


@admin.register(CustomerCoinAccount)
class CustomerCoinAccountAdmin(admin.ModelAdmin):

    list_display = (
        'customer',
        'balance',
        'created_at',
        'updated_at',
    )

    search_fields = (
        'customer__username',
        'customer__email',
    )


@admin.register(CoinTransaction)
class CoinTransactionAdmin(admin.ModelAdmin):

    list_display = (
        'customer',
        'transaction_type',
        'coins',
        'balance_after',
        'order',
        'created_at',
    )

    list_filter = (
        'transaction_type',
        'created_at',
    )

    search_fields = (
        'customer__username',
        'description',
    )

    readonly_fields = ('created_at',)
