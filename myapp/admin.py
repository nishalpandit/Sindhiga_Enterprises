from django.contrib import admin
from .models import (
    CustomUser, UserProfile, VendorProfile, QuickService,
    Category, Location, State, GlobalSettings, VendorWallet,
    WalletTransaction, PayoutRequest, ServiceReview, ServiceBooking,
    CustomerWallet, CustomerWalletTransaction, PromotionalBanner,
    CustomerDeviceToken, CustomerNotification, SupportFeedbackTicket, SupportTicketMessage
)

@admin.action(description='Suspend selected users')
def suspend_users(modeladmin, request, queryset):
    queryset.update(is_active=False)

@admin.action(description='Activate selected users')
def activate_users(modeladmin, request, queryset):
    queryset.update(is_active=True)

class CustomUserAdmin(admin.ModelAdmin):
    list_display = ('username', 'email', 'role', 'assigned_state', 'is_active')
    list_filter = ('role', 'assigned_state', 'is_active')
    search_fields = ('username', 'email', 'assigned_state', 'assigned_city')
    actions = [suspend_users, activate_users]

admin.site.register(CustomUser, CustomUserAdmin)

class VendorProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'company_name', 'vendor_type', 'rating')
    list_filter = ('vendor_type',)
    search_fields = ('company_name', 'user__username', 'user__email')

admin.site.register(VendorProfile, VendorProfileAdmin)

class QuickServiceAdmin(admin.ModelAdmin):
    list_display = ('title', 'vendor', 'category', 'status', 'created_at')
    list_filter = ('status', 'category')
    search_fields = ('title', 'description', 'vendor__username')

admin.site.register(QuickService, QuickServiceAdmin)

class ServiceBookingAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'vendor', 'quick_service', 'status', 'total_amount', 'scheduled_date')
    list_filter = ('status',)
    search_fields = ('customer__username', 'vendor__username', 'package_name')

admin.site.register(ServiceBooking, ServiceBookingAdmin)


class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'service_type', 'status')
    list_filter = ('service_type', 'status')
    search_fields = ('name',)

admin.site.register(Category, CategoryAdmin)

class StateAdmin(admin.ModelAdmin):
    list_display = ('name', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('name',)

admin.site.register(State, StateAdmin)

class LocationAdmin(admin.ModelAdmin):
    list_display = ('city', 'state', 'status')
    list_filter = ('state', 'status')
    search_fields = ('city',)

admin.site.register(Location, LocationAdmin)


admin.site.register(UserProfile)
@admin.register(GlobalSettings)
class GlobalSettingsAdmin(admin.ModelAdmin):
    pass

class VendorWalletAdmin(admin.ModelAdmin):
    list_display = ('vendor', 'available_balance', 'total_earned', 'total_withdrawn', 'updated_at')
    search_fields = ('vendor__username', 'vendor__email')

class WalletTransactionAdmin(admin.ModelAdmin):
    list_display = ('wallet', 'amount', 'transaction_type', 'created_at')
    list_filter = ('transaction_type',)
    search_fields = ('wallet__vendor__username', 'description')

class PayoutRequestAdmin(admin.ModelAdmin):
    list_display = ('vendor', 'amount', 'payout_method', 'status', 'bank_reference_number', 'requested_at')
    list_filter = ('status', 'payout_method')
    search_fields = ('vendor__username', 'bank_reference_number', 'account_number', 'upi_id')

admin.site.register(VendorWallet, VendorWalletAdmin)
admin.site.register(WalletTransaction, WalletTransactionAdmin)
admin.site.register(PayoutRequest, PayoutRequestAdmin)


@admin.register(ServiceReview)
class ServiceReviewAdmin(admin.ModelAdmin):
    list_display = ('vendor', 'customer', 'rating', 'review_title', 'status', 'created_at')
    list_filter = ('rating', 'status')
    search_fields = ('vendor__username', 'customer__username', 'review_title', 'comment')


admin.site.register(CustomerWallet)
admin.site.register(CustomerWalletTransaction)
admin.site.register(PromotionalBanner)
admin.site.register(CustomerDeviceToken)
admin.site.register(CustomerNotification)
admin.site.register(SupportFeedbackTicket)
admin.site.register(SupportTicketMessage)


