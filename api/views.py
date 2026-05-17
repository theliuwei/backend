from drf_spectacular.utils import extend_schema
import django_filters
from django.conf import settings
from django.db.models import Q
from django.http import Http404
from django.utils.translation import gettext_lazy as _
from django_filters.rest_framework import DjangoFilterBackend
from django_tenants.utils import schema_context
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from brands.models import Brand
from company.models import CompanyAbout, CompanyContact
from core.viewsets import SoftDeleteModelViewSet
from customers.models import Customer
from products.models import Product, ProductCategory, ProductCategoryTranslation, ProductTranslation
from tenant_registry.models import Tenant
from tenant_registry.utils import get_registry_tenant_for_connection
from users.models import (
    TenantMembership,
    UserKind,
    resolve_membership_for_rbac,
)
from users.permissions import HasRBACForViewAction, HasRBACPermission

from .filters import ProductCategoryFilter, ProductFilter
from .models import (
    ConsentLog,
    Inquiry,
    Quotation,
    QuotationItem,
    TenantPartnerCompany,
    TenantSite,
    TenantSiteFeaturedCard,
    TenantSiteHeroSlide,
    TenantSiteHomeSpotlight,
    TenantSiteNavItem,
    TenantSitePartnerShowcaseBlock,
    TenantSitePartnerShowcaseItem,
    TenantSitePrivacyPolicySection,
    VATRate,
)
from .serializers import (
    ConsentLogSerializer,
    BrandSerializer,
    CompanyAboutSerializer,
    CompanyContactSerializer,
    CustomerSerializer,
    InquirySerializer,
    ProductCategorySerializer,
    ProductCategoryTranslationSerializer,
    ProductSerializer,
    ProductTranslationSerializer,
    QuotationItemSerializer,
    QuotationSerializer,
    TenantPartnerCompanySerializer,
    TenantSiteFeaturedCardSerializer,
    TenantSiteHeroSlideSerializer,
    TenantSiteHomeSpotlightSerializer,
    TenantSiteNavItemSerializer,
    TenantSitePartnerShowcaseBlockSerializer,
    TenantSitePartnerShowcaseItemSerializer,
    TenantSitePrivacyPolicySectionSerializer,
    TenantSiteSerializer,
    VATRateSerializer,
)


class AdminProductFilter(django_filters.FilterSet):
    id = django_filters.NumberFilter(field_name='id')
    sku = django_filters.CharFilter(field_name='sku', lookup_expr='icontains')
    name = django_filters.CharFilter(field_name='name', lookup_expr='icontains')
    slug = django_filters.CharFilter(field_name='slug', lookup_expr='icontains')
    summary = django_filters.CharFilter(field_name='summary', lookup_expr='icontains')
    hs_code = django_filters.CharFilter(field_name='hs_code', lookup_expr='icontains')
    origin_country = django_filters.CharFilter(field_name='origin_country', lookup_expr='icontains')
    external_id = django_filters.CharFilter(field_name='external_id', lookup_expr='icontains')
    partner_company = django_filters.NumberFilter(field_name='partner_company')

    class Meta:
        model = Product
        fields = [
            'id',
            'sku',
            'name',
            'slug',
            'summary',
            'category',
            'partner_company',
            'hs_code',
            'origin_country',
            'default_currency',
            'external_id',
            'status',
        ]


class CustomerFilter(django_filters.FilterSet):
    id = django_filters.NumberFilter(field_name='id')
    company_name = django_filters.CharFilter(field_name='company_name', lookup_expr='icontains')
    contact_person = django_filters.CharFilter(field_name='contact_person', lookup_expr='icontains')
    country = django_filters.CharFilter(field_name='country', lookup_expr='icontains')
    email = django_filters.CharFilter(field_name='email', lookup_expr='icontains')
    phone = django_filters.CharFilter(field_name='phone', lookup_expr='icontains')

    class Meta:
        model = Customer
        fields = [
            'id',
            'company_name',
            'contact_person',
            'country',
            'email',
            'phone',
            'currency',
            'is_active',
        ]


class InquiryFilter(django_filters.FilterSet):
    id = django_filters.NumberFilter(field_name='id')
    subject = django_filters.CharFilter(field_name='subject', lookup_expr='icontains')
    product_name = django_filters.CharFilter(field_name='product_name', lookup_expr='icontains')
    country = django_filters.CharFilter(field_name='country', lookup_expr='icontains')
    source = django_filters.CharFilter(field_name='source', lookup_expr='icontains')
    assignee = django_filters.NumberFilter(field_name='assignee')

    class Meta:
        model = Inquiry
        fields = [
            'id',
            'customer',
            'subject',
            'product_name',
            'country',
            'source',
            'status',
            'assignee',
        ]


class QuotationFilter(django_filters.FilterSet):
    id = django_filters.NumberFilter(field_name='id')
    quote_no = django_filters.CharFilter(field_name='quote_no', lookup_expr='icontains')
    currency = django_filters.CharFilter(field_name='currency', lookup_expr='icontains')
    trade_term = django_filters.CharFilter(field_name='trade_term', lookup_expr='icontains')
    owner = django_filters.NumberFilter(field_name='owner')

    class Meta:
        model = Quotation
        fields = [
            'id',
            'customer',
            'inquiry',
            'quote_no',
            'currency',
            'trade_term',
            'status',
            'owner',
        ]


class TenantSiteFilter(django_filters.FilterSet):
    id = django_filters.NumberFilter(field_name='id')
    domain = django_filters.CharFilter(field_name='domain', lookup_expr='icontains')
    site_name = django_filters.CharFilter(field_name='site_name', lookup_expr='icontains')

    class Meta:
        model = TenantSite
        fields = ['id', 'domain', 'site_name', 'default_language', 'default_currency', 'is_active']


class TenantSiteHeroSlideFilter(django_filters.FilterSet):
    class Meta:
        model = TenantSiteHeroSlide
        fields = ['site', 'language', 'is_visible']


class TenantSiteHomeSpotlightFilter(django_filters.FilterSet):
    class Meta:
        model = TenantSiteHomeSpotlight
        fields = ['site', 'is_visible']


class TenantSiteFeaturedCardFilter(django_filters.FilterSet):
    class Meta:
        model = TenantSiteFeaturedCard
        fields = ['site', 'is_visible']


class TenantSitePartnerShowcaseBlockFilter(django_filters.FilterSet):
    class Meta:
        model = TenantSitePartnerShowcaseBlock
        fields = ['site', 'is_visible', 'partner_company']


class TenantSitePartnerShowcaseItemFilter(django_filters.FilterSet):
    site = django_filters.NumberFilter(field_name='block__site')

    class Meta:
        model = TenantSitePartnerShowcaseItem
        fields = ['block', 'site']


class TenantSitePrivacyPolicySectionFilter(django_filters.FilterSet):
    class Meta:
        model = TenantSitePrivacyPolicySection
        fields = ['site', 'language', 'is_visible']


class TenantSiteNavItemFilter(django_filters.FilterSet):
    id = django_filters.NumberFilter(field_name='id')
    title = django_filters.CharFilter(field_name='title', lookup_expr='icontains')
    target_value = django_filters.CharFilter(field_name='target_value', lookup_expr='icontains')

    class Meta:
        model = TenantSiteNavItem
        fields = ['id', 'site', 'parent', 'title', 'language', 'location', 'target_type', 'is_visible', 'partner_company']


class TenantPartnerCompanyFilter(django_filters.FilterSet):
    id = django_filters.NumberFilter(field_name='id')
    name = django_filters.CharFilter(field_name='name', lookup_expr='icontains')
    short_name = django_filters.CharFilter(field_name='short_name', lookup_expr='icontains')
    country = django_filters.CharFilter(field_name='country', lookup_expr='icontains')

    class Meta:
        model = TenantPartnerCompany
        fields = ['id', 'name', 'short_name', 'country', 'is_active']


@extend_schema(tags=['站点内容'])
class AboutView(APIView):
    """关于我们（单条配置）。"""

    permission_classes = [AllowAny]

    def get(self, request):
        obj = CompanyAbout.objects.filter(is_deleted=False).first()
        if not obj:
            return Response({'detail': _('About page is not configured.')}, status=404)
        return Response(
            CompanyAboutSerializer(obj, context={'request': request}).data,
        )


@extend_schema(tags=['站点内容'])
class ContactView(APIView):
    """联系我们（页头信息 + 启用中的联系人）。"""

    permission_classes = [AllowAny]

    def get(self, request):
        obj = CompanyContact.objects.filter(is_deleted=False).prefetch_related('persons').first()
        if not obj:
            return Response({'detail': _('Contact page is not configured.')}, status=404)
        return Response(
            CompanyContactSerializer(obj, context={'request': request}).data,
        )


class StorefrontTenantQueryParamMixin:
    """When ``tenant_code`` is in query params, run the view in that tenant's schema.

    Storefront SPA uses path-based ``/:tenantCode/...`` while the API may be called from a host
    that does not map to a tenant domain (e.g. localhost + Vite proxy). Passing ``tenant_code``
    aligns list/retrieve with the same schema as ``/api/v1/public/independent-site/<code>/``.
    """

    def dispatch(self, request, *args, **kwargs):
        # Mixin 先于 DRF ``APIView.initialize_request`` 运行，此时常为 Django ``HttpRequest``，无 ``query_params``。
        params = getattr(request, 'query_params', None)
        tenant_code = (params if params is not None else request.GET).get('tenant_code')
        if tenant_code:
            # Tenant 登记表只在 public schema；须在 public 解析，避免因中间件已将连接切到租户库而查询失败。
            public_schema = getattr(settings, 'PUBLIC_SCHEMA_NAME', 'public')
            with schema_context(public_schema):
                tenant = Tenant.objects.filter(code=tenant_code, is_deleted=False, is_active=True).first()
            if tenant is None:
                raise Http404(_('Tenant not found or inactive.'))
            with schema_context(tenant.schema_name):
                return super().dispatch(request, *args, **kwargs)
        return super().dispatch(request, *args, **kwargs)


@extend_schema(tags=['产品目录'])
class BrandViewSet(viewsets.ReadOnlyModelViewSet):
    """品牌列表与详情（按 slug 查详情）。"""

    permission_classes = [AllowAny]
    serializer_class = BrandSerializer
    queryset = Brand.objects.filter(is_active=True)
    lookup_field = 'slug'
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ['name', 'slug', 'short_name']
    ordering_fields = ['sort_order', 'name', 'id']
    ordering = ['sort_order', 'name']

    def get_queryset(self):
        return Brand.objects.filter(is_active=True).order_by('sort_order', 'name')


@extend_schema(tags=['产品目录'])
class ProductCategoryViewSet(StorefrontTenantQueryParamMixin, viewsets.ReadOnlyModelViewSet):
    """产品线 / 类目。详情按主键 id；slug 在同一品牌下唯一，列表可用 brand_slug 筛选。"""

    permission_classes = [AllowAny]
    serializer_class = ProductCategorySerializer
    queryset = (
        ProductCategory.objects.filter(is_active=True)
        .select_related('brand', 'parent', 'partner_company')
        .prefetch_related('translations')
    )
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_class = ProductCategoryFilter
    ordering_fields = ['sort_order', 'name', 'id', 'updated_at']
    ordering = ['sort_order', 'name']

    def get_queryset(self):
        return (
            ProductCategory.objects.filter(is_active=True)
            .select_related('brand', 'parent', 'partner_company')
            .prefetch_related('translations')
        )


# 早期落地页占位 slug → 演示种子真实 slug（仅在请求带同名 ``tenant_code`` 时解析，避免误匹配）。
STOREFRONT_LEGACY_PRODUCT_SLUGS_BY_TENANT_CODE = {
    'nanjing-pengyaoze': {
        'mtl': 'pyz-mtl-4600',
        'pf': 'pyz-pf-kfd2-sr2',
        'wika': 'pyz-eh-fmu90',
        'turck': 'pyz-ab-1756-if16',
        'ifm': 'pyz-ab-1756-l83e',
    },
}


@extend_schema(tags=['产品目录'])
class ProductViewSet(StorefrontTenantQueryParamMixin, viewsets.ReadOnlyModelViewSet):
    """产品列表与详情；仅返回上架状态。"""

    permission_classes = [AllowAny]
    serializer_class = ProductSerializer
    queryset = (
        Product.objects.filter(status=Product.Status.ACTIVE)
        .select_related('category', 'category__brand', 'category__partner_company', 'partner_company')
        .prefetch_related('images', 'translations', 'category__translations')
    )
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = ProductFilter
    search_fields = ['name', 'sku', 'summary']
    ordering_fields = ['sort_order', 'updated_at', 'name', 'id', 'created_at']
    ordering = ['sort_order', 'name']
    lookup_field = 'slug'
    # Default DRF excludes ``.`` which breaks slugified model/part numbers containing dots.
    lookup_value_regex = r'[^/]+'

    def get_queryset(self):
        return (
            Product.objects.filter(status=Product.Status.ACTIVE)
            .select_related('category', 'category__brand', 'category__partner_company', 'partner_company')
            .prefetch_related('images', 'translations', 'category__translations')
        )

    def get_object(self):
        lookup_url_kwarg = self.lookup_url_kwarg or self.lookup_field
        slug = self.kwargs[lookup_url_kwarg]
        tenant_code = self.request.query_params.get('tenant_code')
        if tenant_code:
            mapped = STOREFRONT_LEGACY_PRODUCT_SLUGS_BY_TENANT_CODE.get(tenant_code, {}).get(slug)
            if mapped:
                self.kwargs = {**self.kwargs, lookup_url_kwarg: mapped}
        return super().get_object()


@extend_schema(tags=['后台管理'])
class AdminBrandViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, IsAdminUser]
    serializer_class = BrandSerializer
    queryset = Brand.objects.all().order_by('sort_order', 'name')
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['is_active']
    search_fields = ['name', 'slug', 'short_name', 'description']
    ordering_fields = ['sort_order', 'name', 'id', 'created_at', 'updated_at']

    def get_queryset(self):
        qs = super().get_queryset()
        return qs


@extend_schema(tags=['后台管理'])
class AdminProductCategoryViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, IsAdminUser]
    serializer_class = ProductCategorySerializer
    queryset = (
        ProductCategory.objects.select_related('brand', 'parent', 'partner_company')
        .prefetch_related('translations')
        .all()
        .order_by('brand', 'sort_order', 'name')
    )
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['brand', 'parent', 'is_active', 'partner_company']
    search_fields = ['name', 'slug', 'description', 'external_slug']
    ordering_fields = ['sort_order', 'name', 'id', 'created_at', 'updated_at']


    def get_queryset(self):
        qs = super().get_queryset()
        return qs


@extend_schema(tags=['后台管理'])
class AdminProductViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, IsAdminUser]
    serializer_class = ProductSerializer
    queryset = (
        Product.objects.select_related('category', 'category__brand', 'category__partner_company', 'partner_company')
        .prefetch_related('images', 'translations', 'category__translations')
        .all()
    )
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = AdminProductFilter
    search_fields = ['name', 'sku', 'slug', 'summary', 'external_id', 'cover_image_url', 'video_url', 'partner_company__name']
    ordering_fields = ['sort_order', 'name', 'id', 'created_at', 'updated_at']

    def get_queryset(self):
        qs = super().get_queryset()
        return qs


@extend_schema(tags=['独立站配置'])
class TenantSiteProductViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = ProductSerializer
    queryset = (
        Product.objects.select_related('category', 'category__brand', 'category__partner_company', 'partner_company')
        .prefetch_related('images', 'translations', 'category__translations')
        .all()
    )
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = AdminProductFilter
    search_fields = ['name', 'sku', 'slug', 'summary', 'external_id', 'cover_image_url', 'video_url', 'partner_company__name']
    ordering_fields = ['sort_order', 'name', 'id', 'created_at', 'updated_at']
    rbac_action_map = {
        'list': 'site_product.view',
        'retrieve': 'site_product.view',
        'create': 'site_product.create',
        'update': 'site_product.update',
        'partial_update': 'site_product.update',
        'destroy': 'site_product.delete',
    }

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return qs
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            return qs.none()
        return qs

    def _assert_partner_accessible(self, partner_company):
        if partner_company is None:
            raise PermissionDenied(_('Partner company is required for independent site products.'))
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            raise PermissionDenied(_('No permission to manage products for this partner company.'))

    def perform_create(self, serializer):
        self._assert_partner_accessible(serializer.validated_data.get('partner_company'))
        serializer.save()

    def perform_update(self, serializer):
        partner_company = serializer.validated_data.get('partner_company') or serializer.instance.partner_company
        self._assert_partner_accessible(partner_company)
        serializer.save()


@extend_schema(tags=['独立站配置'])
class TenantSiteProductCategoryViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = ProductCategorySerializer
    queryset = ProductCategory.objects.select_related('brand', 'parent', 'partner_company').prefetch_related(
        'translations',
    )
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['brand', 'parent', 'is_active', 'partner_company']
    search_fields = ['name', 'slug', 'description', 'external_slug']
    ordering_fields = ['sort_order', 'name', 'id', 'created_at', 'updated_at']
    rbac_action_map = {
        'list': 'site_category.view',
        'retrieve': 'site_category.view',
        'create': 'site_category.create',
        'update': 'site_category.update',
        'partial_update': 'site_category.update',
        'destroy': 'site_category.delete',
    }

    def get_queryset(self):
        qs = (
            ProductCategory.objects.select_related('brand', 'parent', 'partner_company')
            .prefetch_related('translations')
            .order_by('brand', 'sort_order', 'name')
        )
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return qs
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            return qs.none()
        partner_param = self.request.query_params.get('partner_company')
        if partner_param:
            qs = qs.filter(partner_company_id=partner_param)
        return qs

    def _assert_partner_accessible(self, partner_company):
        if partner_company is None:
            raise PermissionDenied(_('Partner company is required for independent site categories.'))
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            raise PermissionDenied(_('No permission to manage categories for this partner company.'))

    def perform_create(self, serializer):
        self._assert_partner_accessible(serializer.validated_data.get('partner_company'))
        serializer.save()

    def perform_update(self, serializer):
        partner_company = serializer.validated_data.get('partner_company') or serializer.instance.partner_company
        self._assert_partner_accessible(partner_company)
        serializer.save()


@extend_schema(tags=['后台管理'])
class AdminProductTranslationViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = ProductTranslationSerializer
    queryset = ProductTranslation.objects.select_related('product').all().order_by('-updated_at')
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['product', 'language']
    search_fields = ['name', 'summary', 'product__name', 'product__sku', 'seo_title']
    ordering_fields = ['updated_at', 'created_at', 'id', 'language']
    rbac_action_map = {
        'list': 'product_translations.view',
        'retrieve': 'product_translations.view',
        'create': 'product_translations.create',
        'update': 'product_translations.update',
        'partial_update': 'product_translations.update',
        'destroy': 'product_translations.delete',
    }

    def get_queryset(self):
        qs = super().get_queryset()
        return qs


@extend_schema(tags=['后台管理'])
class AdminProductCategoryTranslationViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = ProductCategoryTranslationSerializer
    queryset = ProductCategoryTranslation.objects.select_related('category').all().order_by('-updated_at')
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['category', 'language']
    search_fields = ['name', 'description', 'category__name', 'seo_title']
    ordering_fields = ['updated_at', 'created_at', 'id', 'language']
    rbac_action_map = {
        'list': 'category_translations.view',
        'retrieve': 'category_translations.view',
        'create': 'category_translations.create',
        'update': 'category_translations.update',
        'partial_update': 'category_translations.update',
        'destroy': 'category_translations.delete',
    }

    def get_queryset(self):
        qs = super().get_queryset()
        return qs


class TenantScopedOwnerMixin:
    owner_field: str | None = None

    def get_queryset(self):
        qs = super().get_queryset()
        return qs

    def _tenant_save_kwargs(self, serializer):
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return {}
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            raise PermissionDenied(_('No available tenant context for current user.'))
        kwargs: dict = {}
        if self.owner_field:
            owner = (
                serializer.validated_data.get(self.owner_field)
                or getattr(serializer.instance, self.owner_field, None)
                or user
            )
            accessible_user_ids = membership.get_accessible_user_ids()
            if accessible_user_ids is not None and owner.id not in accessible_user_ids:
                raise PermissionDenied(_('Cannot assign data to user outside current data scope.'))
            kwargs[self.owner_field] = owner
        return kwargs

    def perform_create(self, serializer):
        serializer.save(**self._tenant_save_kwargs(serializer))

    def perform_update(self, serializer):
        serializer.save(**self._tenant_save_kwargs(serializer))


@extend_schema(tags=['外贸业务'])
class CustomerViewSet(TenantScopedOwnerMixin, SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = CustomerSerializer
    queryset = Customer.objects.select_related('owner').all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = CustomerFilter
    search_fields = ['company_name', 'contact_person', 'country', 'email', 'phone', 'tax_number']
    ordering_fields = ['id', 'created_at', 'updated_at', 'company_name', 'credit_limit']
    rbac_action_map = {
        'list': 'customers.view',
        'retrieve': 'customers.view',
        'create': 'customers.create',
        'update': 'customers.update',
        'partial_update': 'customers.update',
        'destroy': 'customers.delete',
    }


@extend_schema(tags=['外贸业务'])
class InquiryViewSet(TenantScopedOwnerMixin, SoftDeleteModelViewSet):
    owner_field = 'assignee'
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = InquirySerializer
    queryset = Inquiry.objects.select_related('customer', 'assignee').all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = InquiryFilter
    search_fields = ['subject', 'product_name', 'message', 'country', 'source']
    ordering_fields = ['id', 'created_at', 'updated_at', 'subject']
    rbac_action_map = {
        'list': 'inquiries.view',
        'retrieve': 'inquiries.view',
        'create': 'inquiries.create',
        'update': 'inquiries.update',
        'partial_update': 'inquiries.update',
        'destroy': 'inquiries.delete',
    }


@extend_schema(tags=['外贸业务'])
class QuotationViewSet(TenantScopedOwnerMixin, SoftDeleteModelViewSet):
    owner_field = 'owner'
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = QuotationSerializer
    queryset = Quotation.objects.select_related('customer', 'inquiry', 'owner').prefetch_related('items').all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = QuotationFilter
    search_fields = ['quote_no', 'currency', 'trade_term']
    ordering_fields = ['id', 'created_at', 'updated_at', 'quote_no', 'total_amount']
    rbac_action_map = {
        'list': 'quotations.view',
        'retrieve': 'quotations.view',
        'create': 'quotations.create',
        'update': 'quotations.update',
        'partial_update': 'quotations.update',
        'destroy': 'quotations.delete',
    }


@extend_schema(tags=['外贸业务'])
class QuotationItemViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, IsAdminUser]
    serializer_class = QuotationItemSerializer
    queryset = QuotationItem.objects.select_related('quotation', 'product').all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['quotation', 'product']
    search_fields = ['product_name', 'sku', 'remark']
    ordering_fields = ['id', 'created_at', 'updated_at', 'quantity', 'total_price']

    def get_queryset(self):
        qs = super().get_queryset()
        return qs


@extend_schema(tags=['独立站配置'])
class TenantSiteViewSet(TenantScopedOwnerMixin, SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = TenantSiteSerializer
    queryset = TenantSite.objects.all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = TenantSiteFilter
    search_fields = ['domain', 'site_name']
    ordering_fields = ['id', 'created_at', 'updated_at', 'domain', 'site_name']
    rbac_action_map = {
        'list': 'site_config.view',
        'retrieve': 'site_config.view',
        'create': 'site_config.create',
        'update': 'site_config.update',
        'partial_update': 'site_config.update',
        'destroy': 'site_config.delete',
    }


@extend_schema(tags=['独立站配置'])
class TenantPartnerCompanyViewSet(TenantScopedOwnerMixin, SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = TenantPartnerCompanySerializer
    queryset = TenantPartnerCompany.objects.all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = TenantPartnerCompanyFilter
    search_fields = ['name', 'short_name', 'country', 'contact_name', 'contact_email']
    ordering_fields = ['id', 'created_at', 'updated_at', 'name', 'country']
    rbac_action_map = {
        'list': 'site_partner.view',
        'retrieve': 'site_partner.view',
        'create': 'site_partner.create',
        'update': 'site_partner.update',
        'partial_update': 'site_partner.update',
        'destroy': 'site_partner.delete',
    }

    def perform_create(self, serializer):
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            serializer.save()
            return
        super().perform_create(serializer)


@extend_schema(tags=['独立站配置'])
class TenantSiteHeroSlideViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = TenantSiteHeroSlideSerializer
    queryset = TenantSiteHeroSlide.objects.select_related('site').all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = TenantSiteHeroSlideFilter
    search_fields = ['title', 'subtitle', 'link_url', 'language', 'site__domain', 'site__site_name']
    ordering_fields = ['id', 'created_at', 'updated_at', 'sort_order', 'language']
    ordering = ['site_id', 'language', 'sort_order', 'id']
    rbac_action_map = {
        'list': 'site_config.view',
        'retrieve': 'site_config.view',
        'create': 'site_config.create',
        'update': 'site_config.update',
        'partial_update': 'site_config.update',
        'destroy': 'site_config.delete',
    }

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return qs
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            return qs.none()
        return qs

    def _assert_site_accessible(self, site):
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            raise PermissionDenied(_('No permission to manage this site hero carousel.'))

    def perform_create(self, serializer):
        self._assert_site_accessible(serializer.validated_data['site'])
        serializer.save()

    def perform_update(self, serializer):
        site = serializer.validated_data.get('site') or serializer.instance.site
        self._assert_site_accessible(site)
        serializer.save()


@extend_schema(tags=['独立站配置'])
class TenantSiteHomeSpotlightViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = TenantSiteHomeSpotlightSerializer
    queryset = (
        TenantSiteHomeSpotlight.objects.select_related('site', 'product', 'product__partner_company')
        .all()
    )
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = TenantSiteHomeSpotlightFilter
    search_fields = ['site__domain', 'site__site_name', 'product__name', 'product__sku', 'spotlight_display_name']
    ordering_fields = ['id', 'created_at', 'updated_at', 'sort_order']
    ordering = ['site_id', 'sort_order', 'id']
    rbac_action_map = {
        'list': 'site_config.view',
        'retrieve': 'site_config.view',
        'create': 'site_config.create',
        'update': 'site_config.update',
        'partial_update': 'site_config.update',
        'destroy': 'site_config.delete',
    }

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return qs
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            return qs.none()
        return qs

    def _assert_site_accessible(self, site):
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            raise PermissionDenied(_('No permission to manage homepage spotlight products.'))

    def perform_create(self, serializer):
        self._assert_site_accessible(serializer.validated_data['site'])
        serializer.save()

    def perform_update(self, serializer):
        site = serializer.validated_data.get('site') or serializer.instance.site
        self._assert_site_accessible(site)
        serializer.save()


@extend_schema(tags=['独立站配置'])
class TenantSiteFeaturedCardViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = TenantSiteFeaturedCardSerializer
    queryset = (
        TenantSiteFeaturedCard.objects.select_related('site', 'product', 'product__partner_company')
        .all()
    )
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = TenantSiteFeaturedCardFilter
    search_fields = ['site__domain', 'site__site_name', 'product__name', 'product__sku', 'card_title']
    ordering_fields = ['id', 'created_at', 'updated_at', 'sort_order']
    ordering = ['site_id', 'sort_order', 'id']
    rbac_action_map = {
        'list': 'site_config.view',
        'retrieve': 'site_config.view',
        'create': 'site_config.create',
        'update': 'site_config.update',
        'partial_update': 'site_config.update',
        'destroy': 'site_config.delete',
    }

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return qs
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            return qs.none()
        return qs

    def _assert_site_accessible(self, site):
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            raise PermissionDenied(_('No permission to manage homepage featured product cards.'))

    def perform_create(self, serializer):
        self._assert_site_accessible(serializer.validated_data['site'])
        serializer.save()

    def perform_update(self, serializer):
        site = serializer.validated_data.get('site') or serializer.instance.site
        self._assert_site_accessible(site)
        serializer.save()


@extend_schema(tags=['独立站配置'])
class TenantSitePartnerShowcaseBlockViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = TenantSitePartnerShowcaseBlockSerializer
    queryset = TenantSitePartnerShowcaseBlock.objects.select_related(
        'site',
        'partner_company',
    ).all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = TenantSitePartnerShowcaseBlockFilter
    search_fields = ['column_heading', 'supplier_page_url', 'site__domain', 'site__site_name']
    ordering_fields = ['id', 'created_at', 'updated_at', 'sort_order']
    ordering = ['site_id', 'sort_order', 'id']
    rbac_action_map = {
        'list': 'site_config.view',
        'retrieve': 'site_config.view',
        'create': 'site_config.create',
        'update': 'site_config.update',
        'partial_update': 'site_config.update',
        'destroy': 'site_config.delete',
    }

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return qs
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            return qs.none()
        return qs

    def _assert_site_accessible(self, site):
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            raise PermissionDenied(_('No permission to manage product-page partner showcase blocks.'))

    def perform_create(self, serializer):
        self._assert_site_accessible(serializer.validated_data['site'])
        serializer.save()

    def perform_update(self, serializer):
        site = serializer.validated_data.get('site') or serializer.instance.site
        self._assert_site_accessible(site)
        serializer.save()


@extend_schema(tags=['独立站配置'])
class TenantSitePartnerShowcaseItemViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = TenantSitePartnerShowcaseItemSerializer
    queryset = TenantSitePartnerShowcaseItem.objects.select_related(
        'block',
        'block__site',
    ).all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = TenantSitePartnerShowcaseItemFilter
    search_fields = ['title', 'detail_url', 'block__column_heading']
    ordering_fields = ['id', 'created_at', 'updated_at', 'slot_index']
    ordering = ['block_id', 'slot_index', 'id']
    rbac_action_map = {
        'list': 'site_config.view',
        'retrieve': 'site_config.view',
        'create': 'site_config.create',
        'update': 'site_config.update',
        'partial_update': 'site_config.update',
        'destroy': 'site_config.delete',
    }

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return qs
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            return qs.none()
        return qs

    def _assert_block_accessible(self, block):
        site = block.site
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            raise PermissionDenied(_('No permission to manage partner showcase product cards.'))

    def perform_create(self, serializer):
        self._assert_block_accessible(serializer.validated_data['block'])
        serializer.save()

    def perform_update(self, serializer):
        block = serializer.validated_data.get('block') or serializer.instance.block
        self._assert_block_accessible(block)
        serializer.save()


@extend_schema(tags=['独立站配置'])
class TenantSitePrivacyPolicySectionViewSet(SoftDeleteModelViewSet):
    """Storefront privacy policy sections (one row per language per heading)."""

    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = TenantSitePrivacyPolicySectionSerializer
    queryset = TenantSitePrivacyPolicySection.objects.select_related('site').all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = TenantSitePrivacyPolicySectionFilter
    search_fields = ['title', 'body', 'site__site_name', 'site__domain']
    ordering_fields = ['id', 'created_at', 'updated_at', 'sort_order', 'language']
    ordering = ['site_id', 'language', 'sort_order', 'id']
    rbac_action_map = {
        'list': 'site_config.view',
        'retrieve': 'site_config.view',
        'create': 'site_config.create',
        'update': 'site_config.update',
        'partial_update': 'site_config.update',
        'destroy': 'site_config.delete',
    }

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return qs
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            return qs.none()
        return qs

    def _assert_site_accessible(self, site):
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            raise PermissionDenied(_('No permission to manage privacy policy sections.'))

    def perform_create(self, serializer):
        self._assert_site_accessible(serializer.validated_data['site'])
        serializer.save()

    def perform_update(self, serializer):
        site = serializer.validated_data.get('site') or serializer.instance.site
        self._assert_site_accessible(site)
        serializer.save()


@extend_schema(tags=['独立站配置'])
class TenantSiteNavItemViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = TenantSiteNavItemSerializer
    queryset = TenantSiteNavItem.objects.select_related('site', 'parent', 'partner_company').prefetch_related('translations').all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = TenantSiteNavItemFilter
    search_fields = ['title', 'target_value', 'language', 'site__domain', 'site__site_name']
    ordering_fields = ['id', 'created_at', 'updated_at', 'sort_order', 'title', 'language']
    ordering = ['site_id', 'language', 'location', 'sort_order', 'id']
    rbac_action_map = {
        'list': 'site_nav.view',
        'retrieve': 'site_nav.view',
        'create': 'site_nav.create',
        'update': 'site_nav.update',
        'partial_update': 'site_nav.update',
        'destroy': 'site_nav.delete',
    }

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return qs
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            return qs.none()
        return qs

    def _assert_site_accessible(self, site):
        user = self.request.user
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return
        membership = resolve_membership_for_rbac(user, self.request)
        if membership is None:
            raise PermissionDenied(_('No permission to manage this site navigation.'))

    def perform_create(self, serializer):
        self._assert_site_accessible(serializer.validated_data['site'])
        serializer.save()

    def perform_update(self, serializer):
        site = serializer.validated_data.get('site') or serializer.instance.site
        self._assert_site_accessible(site)
        serializer.save()


@extend_schema(tags=['税务与合规'])
class VATRateViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = VATRateSerializer
    queryset = VATRate.objects.all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['country_code', 'is_active', 'is_price_included_default']
    search_fields = ['country_code', 'name']
    ordering_fields = ['country_code', 'effective_from', 'rate', 'id']
    ordering = ['country_code', '-effective_from']
    rbac_action_map = {
        'list': 'vat.view',
        'retrieve': 'vat.view',
        'create': 'vat.create',
        'update': 'vat.update',
        'partial_update': 'vat.update',
        'destroy': 'vat.delete',
    }

    def get_queryset(self):
        qs = super().get_queryset()
        return qs


@extend_schema(tags=['税务与合规'])
class ConsentLogViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = ConsentLogSerializer
    queryset = ConsentLog.objects.select_related('user').all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['consent_type', 'action', 'user']
    search_fields = ['policy_version', 'ip_address', 'user_agent', 'user__username']
    ordering_fields = ['created_at', 'updated_at', 'id']
    ordering = ['-created_at']
    rbac_action_map = {
        'list': 'consent.view',
        'retrieve': 'consent.view',
    }

    def get_queryset(self):
        qs = super().get_queryset()
        return qs


@extend_schema(tags=['税务与合规'])
class GDPRDataExportView(APIView):
    permission_classes = [IsAuthenticated, HasRBACPermission]
    required_rbac_permission = 'gdpr.export'

    def get(self, request):
        user = request.user
        memberships = TenantMembership.objects.filter(
            user=user,
            is_deleted=False,
        ).select_related('department')
        reg = get_registry_tenant_for_connection()
        payload = {
            'user': {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'first_name': user.first_name,
                'last_name': user.last_name,
                'phone': user.phone,
                'account_status': user.account_status,
                'user_kind': user.user_kind,
                'date_joined': user.date_joined,
            },
            'memberships': [
                {
                    'tenant_id': reg.id if reg else None,
                    'tenant_name': reg.name if reg else None,
                    'status': item.status,
                    'title': item.title,
                    'department': item.department.name if item.department else None,
                }
                for item in memberships
            ],
            'consents': list(
                ConsentLog.objects.filter(user=user)
                .values(
                    'id',
                    'created_at',
                    'consent_type',
                    'action',
                    'policy_version',
                    'ip_address',
                    'user_agent',
                    'metadata',
                )
                .order_by('-created_at')
            ),
            'exported_at': timezone.now(),
        }
        return Response(payload)


@extend_schema(tags=['税务与合规'])
class GDPRDataDeleteView(APIView):
    permission_classes = [IsAuthenticated, HasRBACPermission]
    required_rbac_permission = 'gdpr.delete'

    def post(self, request):
        user = request.user
        # Keep auditability while disabling login and anonymizing personal data.
        user.is_active = False
        user.account_status = user.AccountStatus.CLOSED
        user.email = None
        user.first_name = ''
        user.last_name = ''
        user.phone = ''
        user.avatar_url = ''
        user.extra = {}
        user.save(
            update_fields=[
                'is_active',
                'account_status',
                'email',
                'first_name',
                'last_name',
                'phone',
                'avatar_url',
                'extra',
                'updated_at',
            ]
        )
        ConsentLog.objects.create(
            user=user,
            consent_type=ConsentLog.ConsentType.PRIVACY_POLICY,
            action=ConsentLog.Action.REVOKED,
            policy_version='self-service-delete',
            metadata={'source': 'gdpr_delete_api'},
        )
        return Response({'detail': _('User data anonymized and account disabled.')})
