from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .public_site_views import (
    PublicIndependentSiteHomeView,
    PublicIndependentSitePartnerShowcaseView,
    PublicIndependentSitePrivacyPolicyView,
)
from .views import (
    AboutView,
    AdminBrandViewSet,
    AdminProductCategoryViewSet,
    AdminProductCategoryTranslationViewSet,
    AdminProductViewSet,
    AdminProductTranslationViewSet,
    BrandViewSet,
    ContactView,
    ConsentLogViewSet,
    GDPRDataDeleteView,
    GDPRDataExportView,
    InquiryViewSet,
    ProductCategoryViewSet,
    ProductViewSet,
    QuotationItemViewSet,
    QuotationViewSet,
    TenantPartnerCompanyViewSet,
    TenantSiteProductViewSet,
    TenantSiteProductCategoryViewSet,
    TenantSiteHeroSlideViewSet,
    TenantSiteHomeSpotlightViewSet,
    TenantSiteFeaturedCardViewSet,
    TenantSitePartnerShowcaseBlockViewSet,
    TenantSitePartnerShowcaseItemViewSet,
    TenantSitePrivacyPolicySectionViewSet,
    TenantSiteNavItemViewSet,
    TenantSiteViewSet,
    VATRateViewSet,
)

router = DefaultRouter()
router.register('brands', BrandViewSet, basename='brand')
router.register('product-categories', ProductCategoryViewSet, basename='product-category')
router.register('products', ProductViewSet, basename='product')
router.register('admin-brands', AdminBrandViewSet, basename='admin-brand')
router.register('admin-product-categories', AdminProductCategoryViewSet, basename='admin-product-category')
router.register('admin-products', AdminProductViewSet, basename='admin-product')
router.register('admin-product-translations', AdminProductTranslationViewSet, basename='admin-product-translation')
router.register('admin-product-category-translations', AdminProductCategoryTranslationViewSet, basename='admin-product-category-translation')
router.register('inquiries', InquiryViewSet, basename='inquiry')
router.register('quotations', QuotationViewSet, basename='quotation')
router.register('quotation-items', QuotationItemViewSet, basename='quotation-item')
router.register('tenant-sites', TenantSiteViewSet, basename='tenant-site')
router.register('tenant-partner-companies', TenantPartnerCompanyViewSet, basename='tenant-partner-company')
router.register('tenant-site-products', TenantSiteProductViewSet, basename='tenant-site-product')
router.register(
    'tenant-site-product-categories',
    TenantSiteProductCategoryViewSet,
    basename='tenant-site-product-category',
)
router.register('tenant-site-nav-items', TenantSiteNavItemViewSet, basename='tenant-site-nav-item')
router.register('tenant-site-hero-slides', TenantSiteHeroSlideViewSet, basename='tenant-site-hero-slide')
router.register(
    'tenant-site-home-spotlights',
    TenantSiteHomeSpotlightViewSet,
    basename='tenant-site-home-spotlight',
)
router.register(
    'tenant-site-featured-cards',
    TenantSiteFeaturedCardViewSet,
    basename='tenant-site-featured-card',
)
router.register(
    'tenant-site-partner-showcase-blocks',
    TenantSitePartnerShowcaseBlockViewSet,
    basename='tenant-site-partner-showcase-block',
)
router.register(
    'tenant-site-partner-showcase-items',
    TenantSitePartnerShowcaseItemViewSet,
    basename='tenant-site-partner-showcase-item',
)
router.register(
    'tenant-site-privacy-policy-sections',
    TenantSitePrivacyPolicySectionViewSet,
    basename='tenant-site-privacy-policy-section',
)
router.register('vat-rates', VATRateViewSet, basename='vat-rate')
router.register('consent-logs', ConsentLogViewSet, basename='consent-log')

urlpatterns = [
    path(
        'public/independent-site/<slug:tenant_code>/home/',
        PublicIndependentSiteHomeView.as_view(),
        name='public-independent-site-home',
    ),
    path(
        'public/independent-site/<slug:tenant_code>/partner-showcase/',
        PublicIndependentSitePartnerShowcaseView.as_view(),
        name='public-independent-site-partner-showcase',
    ),
    path(
        'public/independent-site/<slug:tenant_code>/privacy-policy/',
        PublicIndependentSitePrivacyPolicyView.as_view(),
        name='public-independent-site-privacy-policy',
    ),
    path('about/', AboutView.as_view(), name='about'),
    path('contact/', ContactView.as_view(), name='contact'),
    path('gdpr/export/', GDPRDataExportView.as_view(), name='gdpr-export'),
    path('gdpr/delete/', GDPRDataDeleteView.as_view(), name='gdpr-delete'),
    path('', include(router.urls)),
]
