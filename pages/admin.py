from django.contrib import admin

from .models import AnimalProfile, BusinessCardProfile, Page, PaymentPage, QRCodeIdentity, Visit


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'page_type', 'slug', 'is_activated', 'is_active', 'created_at')
    search_fields = ('name', 'slug', 'owner__username')
    list_filter = ('page_type', 'is_activated', 'is_active')
    readonly_fields = ('owner', 'page_type', 'slug', 'is_activated')


@admin.register(QRCodeIdentity)
class QRCodeIdentityAdmin(admin.ModelAdmin):
    list_display = ('slug', 'owner', 'page', 'activated_at')
    readonly_fields = ('slug', 'owner', 'page', 'activated_at')


admin.site.register(BusinessCardProfile)
admin.site.register(AnimalProfile)
admin.site.register(PaymentPage)


@admin.register(Visit)
class VisitAdmin(admin.ModelAdmin):
    list_display = ('page', 'visited_at')
    search_fields = ('page__name', 'page__slug')
