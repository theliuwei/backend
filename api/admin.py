from django.contrib import admin

from .models import (
    ConsentLog,
    TenantPartnerCompany,
    TenantSite,
    TenantSiteFeaturedCard,
    TenantSiteHeroSlide,
    TenantSiteHomeSpotlight,
    TenantSiteNavItem,
    TenantSiteNavItemTranslation,
    TenantSitePartnerShowcaseBlock,
    TenantSitePartnerShowcaseItem,
    TenantSitePrivacyPolicySection,
    VATRate,
)


@admin.register(VATRate)
class VATRateAdmin(admin.ModelAdmin):
    list_display = (
        'country_code',
        'name',
        'rate',
        'is_price_included_default',
        'effective_from',
        'effective_to',
        'is_active',
    )
    list_filter = ('country_code', 'is_active', 'is_price_included_default')
    search_fields = ('country_code', 'name')


@admin.register(ConsentLog)
class ConsentLogAdmin(admin.ModelAdmin):
    list_display = (
        'consent_type',
        'action',
        'user',
        'policy_version',
        'created_at',
    )
    list_filter = ('consent_type', 'action')
    search_fields = ('policy_version', 'user__username', 'ip_address')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(TenantSite)
class TenantSiteAdmin(admin.ModelAdmin):
    list_display = (
        'site_name',
        'domain',
        'default_language',
        'default_currency',
        'contact_email',
        'is_active',
    )
    list_filter = ('is_active', 'default_language', 'default_currency')
    search_fields = (
        'site_name',
        'domain',
        'contact_email',
        'contact_phone',
        'contact_address',
    )


@admin.register(TenantPartnerCompany)
class TenantPartnerCompanyAdmin(admin.ModelAdmin):
    list_display = ('name', 'country', 'contact_name', 'contact_email', 'is_active')
    list_filter = ('is_active', 'country')
    search_fields = ('name', 'short_name', 'contact_name', 'contact_email')


@admin.register(TenantSiteHeroSlide)
class TenantSiteHeroSlideAdmin(admin.ModelAdmin):
    list_display = ('title', 'language', 'site', 'sort_order', 'is_visible', 'is_deleted')
    list_filter = ('language', 'is_visible', 'is_deleted')
    search_fields = ('title', 'subtitle', 'link_url', 'site__site_name', 'site__domain')
    raw_id_fields = ('site',)


@admin.register(TenantSiteHomeSpotlight)
class TenantSiteHomeSpotlightAdmin(admin.ModelAdmin):
    list_display = ('site', 'sort_order', 'product', 'spotlight_display_name', 'is_visible', 'is_deleted')
    list_filter = ('is_visible', 'is_deleted')
    search_fields = ('product__name', 'product__sku', 'spotlight_display_name', 'site__site_name', 'site__domain')
    raw_id_fields = ('site', 'product')


@admin.register(TenantSiteFeaturedCard)
class TenantSiteFeaturedCardAdmin(admin.ModelAdmin):
    list_display = ('site', 'sort_order', 'product', 'card_badge', 'card_title', 'is_visible', 'is_deleted')
    list_filter = ('is_visible', 'is_deleted')
    search_fields = ('card_title', 'product__name', 'product__sku', 'site__site_name', 'site__domain')
    raw_id_fields = ('site', 'product')


@admin.register(TenantSitePartnerShowcaseBlock)
class TenantSitePartnerShowcaseBlockAdmin(admin.ModelAdmin):
    list_display = (
        'column_heading',
        'site',
        'partner_company',
        'sort_order',
        'is_visible',
        'is_deleted',
    )
    list_filter = ('is_visible', 'is_deleted')
    search_fields = ('column_heading', 'supplier_page_url', 'site__site_name', 'site__domain')
    raw_id_fields = ('site', 'partner_company')


@admin.register(TenantSitePartnerShowcaseItem)
class TenantSitePartnerShowcaseItemAdmin(admin.ModelAdmin):
    list_display = ('title', 'block', 'slot_index', 'detail_url', 'is_deleted')
    list_filter = ('is_deleted', 'slot_index')
    search_fields = ('title', 'detail_url', 'block__column_heading')
    raw_id_fields = ('block',)


@admin.register(TenantSitePrivacyPolicySection)
class TenantSitePrivacyPolicySectionAdmin(admin.ModelAdmin):
    list_display = ('title', 'language', 'site', 'sort_order', 'is_visible', 'is_deleted')
    list_filter = ('language', 'is_visible', 'is_deleted')
    search_fields = ('title', 'body', 'site__site_name', 'site__domain')
    raw_id_fields = ('site',)
    ordering = ('site', 'language', 'sort_order')


@admin.register(TenantSiteNavItem)
class TenantSiteNavItemAdmin(admin.ModelAdmin):
    list_display = ('title', 'language', 'site', 'parent', 'partner_company', 'location', 'target_type', 'sort_order', 'is_visible')
    list_filter = ('location', 'target_type', 'is_visible', 'language')
    search_fields = ('title', 'target_value', 'site__site_name', 'site__domain')
    raw_id_fields = ('site', 'parent', 'partner_company')


@admin.register(TenantSiteNavItemTranslation)
class TenantSiteNavItemTranslationAdmin(admin.ModelAdmin):
    list_display = ('nav_item', 'language', 'title', 'subtitle')
    list_filter = ('language',)
    search_fields = ('title', 'subtitle', 'nav_item__title')
