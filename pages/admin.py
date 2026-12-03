from django.contrib import admin

from .models import (
    AnimalProfile,
    BusinessCardProfile,
    Page,
    PaymentPage,
    PremiumModule,
    PremiumOffer,
    PremiumPlan,
    PremiumPlanModule,
    QRCodeIdentity,
    QRCodeModulePurchase,
    ConstructorSettings,
    StudioBlock,
    StudioPage,
    UserSubscription,
    Visit,
)


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'page_type', 'destination_type', 'slug', 'is_activated', 'is_active', 'created_at')
    search_fields = ('name', 'slug', 'owner__username')
    list_filter = ('page_type', 'destination_type', 'is_activated', 'is_active')
    readonly_fields = ('owner', 'page_type', 'slug', 'is_activated')


@admin.register(QRCodeIdentity)
class QRCodeIdentityAdmin(admin.ModelAdmin):
    list_display = ('slug', 'owner', 'page', 'activated_at')
    search_fields = ('slug', 'owner__username')
    readonly_fields = ('slug', 'owner', 'page', 'activated_at')


admin.site.register(BusinessCardProfile)
admin.site.register(AnimalProfile)
admin.site.register(PaymentPage)


class StudioBlockInline(admin.TabularInline):
    model = StudioBlock
    extra = 0
    fields = ('block_type', 'position', 'is_visible', 'content', 'style', 'image_file')


@admin.register(StudioPage)
class StudioPageAdmin(admin.ModelAdmin):
    list_display = ('title', 'page', 'status', 'updated_at', 'published_at')
    list_filter = ('status',)
    search_fields = ('title', 'page__name', 'page__owner__username')
    autocomplete_fields = ('page',)
    inlines = (StudioBlockInline,)


@admin.register(StudioBlock)
class StudioBlockAdmin(admin.ModelAdmin):
    list_display = ('studio_page', 'block_type', 'position', 'is_visible', 'updated_at')
    list_filter = ('block_type', 'is_visible')
    search_fields = ('studio_page__title', 'studio_page__page__owner__username')
    autocomplete_fields = ('studio_page',)


@admin.register(ConstructorSettings)
class ConstructorSettingsAdmin(admin.ModelAdmin):
    list_display = ('max_blocks', 'max_upload_size_mb', 'is_enabled')


@admin.register(Visit)
class VisitAdmin(admin.ModelAdmin):
    list_display = ('page', 'visited_at', 'device_category', 'browser', 'operating_system')
    list_filter = ('device_category', 'browser', 'operating_system', 'visited_at')
    search_fields = ('page__name', 'page__slug', 'page__owner__username')
    readonly_fields = ('page', 'visited_at', 'device_category', 'browser', 'operating_system', 'referrer')


@admin.register(PremiumModule)
class PremiumModuleAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'is_active', 'sort_order')
    list_filter = ('is_active',)
    search_fields = ('name', 'code')


class PremiumPlanModuleInline(admin.TabularInline):
    model = PremiumPlanModule
    extra = 0


@admin.register(PremiumPlan)
class PremiumPlanAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'price', 'currency', 'duration_days', 'is_active', 'sort_order')
    list_filter = ('is_active', 'code')
    search_fields = ('name', 'code')
    inlines = (PremiumPlanModuleInline,)


@admin.register(PremiumOffer)
class PremiumOfferAdmin(admin.ModelAdmin):
    list_display = ('code', 'plan', 'scope', 'price', 'currency', 'duration_days', 'duration_months', 'is_active')
    list_filter = ('scope', 'is_active', 'plan')
    search_fields = ('code', 'plan__name')
    autocomplete_fields = ('plan',)


@admin.register(UserSubscription)
class UserSubscriptionAdmin(admin.ModelAdmin):
    list_display = ('user', 'plan', 'offer', 'status', 'acquisition_type', 'started_at', 'ends_at', 'auto_renew')
    list_filter = ('status', 'acquisition_type', 'plan')
    search_fields = ('user__username', 'external_reference')
    autocomplete_fields = ('user', 'plan', 'offer', 'activated_by')


@admin.register(QRCodeModulePurchase)
class QRCodeModulePurchaseAdmin(admin.ModelAdmin):
    list_display = ('qr_code', 'owner', 'module', 'offer', 'status', 'acquisition_type', 'started_at', 'ends_at')
    list_filter = ('status', 'acquisition_type', 'module')
    search_fields = ('qr_code__slug', 'owner__username', 'external_reference')
    autocomplete_fields = ('owner', 'qr_code', 'module', 'offer', 'activated_by')
