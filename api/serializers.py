from decimal import Decimal, ROUND_HALF_UP

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from tenant_registry.utils import get_registry_tenant_for_connection

from brands.models import Brand
from company.models import CompanyAbout, CompanyContact, ContactPerson
from customers.models import Customer
from products.models import (
    Product,
    ProductCategory,
    ProductCategoryTranslation,
    ProductImage,
    ProductTranslation,
)
from users.models import UserKind, resolve_membership_for_rbac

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
    TenantSiteNavItemTranslation,
    TenantSitePartnerShowcaseBlock,
    TenantSitePartnerShowcaseItem,
    TenantSitePrivacyPolicySection,
    VATRate,
)


def _normalize_language_code(raw: str | None) -> str:
    value = (raw or '').strip().lower()
    if not value:
        return 'en'
    # Accept-Language may include region, e.g. zh-CN / en-US.
    if value.startswith('zh'):
        return 'zh-hans'
    if '-' in value:
        return value.split('-', 1)[0]
    return value


def _pick_translation(translations, language: str):
    if not translations:
        return None
    # 1) exact requested language
    for item in translations:
        if item.language == language:
            return item
    # 2) english fallback
    for item in translations:
        if item.language == 'en':
            return item
    # 3) any available translation
    return translations[0]


def _upsert_translations(instance, translations_payload, model_cls, foreign_key_name: str):
    if not translations_payload:
        return
    for item in translations_payload:
        language = _normalize_language_code(item.get('language'))
        if not language:
            continue
        defaults = {
            'name': item.get('name', ''),
            'description': item.get('description', ''),
        }
        if model_cls is ProductTranslation:
            defaults['summary'] = item.get('summary', '')
        defaults['seo_title'] = item.get('seo_title', '')
        defaults['seo_description'] = item.get('seo_description', '')
        model_cls.objects.update_or_create(
            **{foreign_key_name: instance, 'language': language},
            defaults=defaults,
        )


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = [
            'id',
            'name',
            'slug',
            'short_name',
            'description',
            'website',
            'sort_order',
            'is_active',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ['id', 'image_url', 'alt_text', 'sort_order', 'is_primary']


class ProductSerializer(serializers.ModelSerializer):
    category_detail = serializers.SerializerMethodField()
    category_display = serializers.SerializerMethodField()
    partner_company_display = serializers.SerializerMethodField()
    brand = BrandSerializer(source='category.brand', read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    localized_name = serializers.SerializerMethodField()
    localized_summary = serializers.SerializerMethodField()
    localized_description = serializers.SerializerMethodField()
    translations = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        write_only=True,
    )

    class Meta:
        model = Product
        fields = [
            'id',
            'sku',
            'name',
            'localized_name',
            'slug',
            'summary',
            'localized_summary',
            'description',
            'localized_description',
            'cover_image_url',
            'video_url',
            'attributes',
            'hs_code',
            'origin_country',
            'unit_weight',
            'unit_volume',
            'moq',
            'lead_time_days',
            'price_usd',
            'price_eur',
            'price_cny',
            'default_currency',
            'source_url',
            'external_id',
            'status',
            'sort_order',
            'category',
            'category_display',
            'category_detail',
            'partner_company',
            'partner_company_display',
            'brand',
            'images',
            'translations',
            'created_at',
            'updated_at',
        ]

    def get_category_display(self, obj):
        request = self.context.get('request')
        language = _normalize_language_code(getattr(request, 'LANGUAGE_CODE', None))
        cached = getattr(obj.category, '_prefetched_objects_cache', {})
        category_translations = list(
            cached.get('translations') or obj.category.translations.all()
        )
        category_translation = _pick_translation(category_translations, language)
        if category_translation and category_translation.name:
            return category_translation.name
        return obj.category.name

    def get_partner_company_display(self, obj):
        if not obj.partner_company:
            return None
        return obj.partner_company.name

    def get_category_detail(self, obj):
        return ProductCategorySerializer(obj.category, context=self.context).data

    def _get_translation(self, obj):
        request = self.context.get('request')
        language = _normalize_language_code(getattr(request, 'LANGUAGE_CODE', None))
        cached = getattr(obj, '_prefetched_objects_cache', {})
        translations = list(cached.get('translations') or obj.translations.all())
        return _pick_translation(translations, language)

    def get_localized_name(self, obj):
        translation = self._get_translation(obj)
        return translation.name if translation and translation.name else obj.name

    def get_localized_summary(self, obj):
        translation = self._get_translation(obj)
        return (
            translation.summary
            if translation and translation.summary
            else obj.summary
        )

    def get_localized_description(self, obj):
        translation = self._get_translation(obj)
        return (
            translation.description
            if translation and translation.description
            else obj.description
        )

    def validate(self, attrs):
        instance = getattr(self, 'instance', None)
        category = attrs.get('category')
        partner_company = attrs.get('partner_company')
        if category is None and instance is not None:
            category = instance.category
        if partner_company is None and instance is not None:
            partner_company = instance.partner_company

        if category is None:
            return attrs

        cat_id = getattr(category, 'pk', category)
        cat = ProductCategory.objects.filter(pk=cat_id).first()
        if cat is None:
            raise serializers.ValidationError({'category': _('Invalid category.')})

        prod_partner_id = getattr(partner_company, 'pk', partner_company)
        cat_partner_id = cat.partner_company_id

        if prod_partner_id:
            if cat_partner_id != prod_partner_id:
                raise serializers.ValidationError(
                    {'category': _('Category must belong to the selected partner company.')},
                )
        elif cat_partner_id:
            raise serializers.ValidationError(
                {'category': _('Products without a partner company cannot use partner-specific categories.')},
            )

        return attrs

    def create(self, validated_data):
        translations_payload = validated_data.pop('translations', [])
        instance = super().create(validated_data)
        _upsert_translations(
            instance,
            translations_payload,
            ProductTranslation,
            'product',
        )
        return instance

    def update(self, instance, validated_data):
        translations_payload = validated_data.pop('translations', None)
        instance = super().update(instance, validated_data)
        if translations_payload is not None:
            _upsert_translations(
                instance,
                translations_payload,
                ProductTranslation,
                'product',
            )
        return instance


class ProductCategorySerializer(serializers.ModelSerializer):
    brand_detail = BrandSerializer(source='brand', read_only=True)
    parent_display = serializers.SerializerMethodField()
    partner_company_display = serializers.SerializerMethodField()
    localized_name = serializers.SerializerMethodField()
    localized_description = serializers.SerializerMethodField()
    translations = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        write_only=True,
    )

    class Meta:
        model = ProductCategory
        fields = [
            'id',
            'brand',
            'brand_detail',
            'partner_company',
            'partner_company_display',
            'parent',
            'parent_display',
            'name',
            'localized_name',
            'slug',
            'description',
            'localized_description',
            'external_slug',
            'sort_order',
            'is_active',
            'translations',
            'created_at',
            'updated_at',
        ]

    def get_partner_company_display(self, obj):
        if not obj.partner_company_id:
            return None
        return obj.partner_company.name

    def validate(self, attrs):
        instance = getattr(self, 'instance', None)
        brand = attrs.get('brand', getattr(instance, 'brand', None))
        partner_company = attrs.get('partner_company', getattr(instance, 'partner_company', None))
        parent = attrs.get('parent', getattr(instance, 'parent', None))

        brand_id = getattr(brand, 'pk', brand)
        partner_id = getattr(partner_company, 'pk', partner_company)
        parent_id = getattr(parent, 'pk', parent)

        if instance is not None and parent_id is not None and parent_id == instance.pk:
            raise serializers.ValidationError({'parent': _('Category cannot be its own parent.')})

        if parent_id is None:
            return attrs

        parent_obj = (
            ProductCategory.objects.select_related('brand', 'partner_company').filter(pk=parent_id).first()
        )
        if parent_obj is None:
            raise serializers.ValidationError({'parent': _('Invalid parent category.')})

        if brand_id is not None and parent_obj.brand_id != brand_id:
            raise serializers.ValidationError(
                {'parent': _('Parent category must belong to the same brand.')},
            )

        if partner_id != parent_obj.partner_company_id:
            raise serializers.ValidationError(
                {'parent': _('Parent category must belong to the same partner company.')},
            )

        return attrs

    def get_parent_display(self, obj):
        if not obj.parent:
            return None
        return obj.parent.name

    def _get_translation(self, obj):
        request = self.context.get('request')
        language = _normalize_language_code(getattr(request, 'LANGUAGE_CODE', None))
        cached = getattr(obj, '_prefetched_objects_cache', {})
        translations = list(cached.get('translations') or obj.translations.all())
        return _pick_translation(translations, language)

    def get_localized_name(self, obj):
        translation = self._get_translation(obj)
        return translation.name if translation and translation.name else obj.name

    def get_localized_description(self, obj):
        translation = self._get_translation(obj)
        return (
            translation.description
            if translation and translation.description
            else obj.description
        )

    def create(self, validated_data):
        translations_payload = validated_data.pop('translations', [])
        instance = super().create(validated_data)
        _upsert_translations(
            instance,
            translations_payload,
            ProductCategoryTranslation,
            'category',
        )
        return instance

    def update(self, instance, validated_data):
        translations_payload = validated_data.pop('translations', None)
        instance = super().update(instance, validated_data)
        if translations_payload is not None:
            _upsert_translations(
                instance,
                translations_payload,
                ProductCategoryTranslation,
                'category',
            )
        return instance


class ProductTranslationSerializer(serializers.ModelSerializer):
    product_display = serializers.SerializerMethodField()

    class Meta:
        model = ProductTranslation
        fields = [
            'id',
            'created_at',
            'updated_at',
            'product',
            'product_display',
            'language',
            'name',
            'summary',
            'description',
            'seo_title',
            'seo_description',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'product_display']

    def get_product_display(self, obj):
        return obj.product.name


class ProductCategoryTranslationSerializer(serializers.ModelSerializer):
    category_display = serializers.SerializerMethodField()

    class Meta:
        model = ProductCategoryTranslation
        fields = [
            'id',
            'created_at',
            'updated_at',
            'category',
            'category_display',
            'language',
            'name',
            'description',
            'seo_title',
            'seo_description',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'category_display']

    def get_category_display(self, obj):
        return obj.category.name


class CustomerSerializer(serializers.ModelSerializer):
    tenant_display = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = [
            'id',
            'created_at',
            'updated_at',
            'tenant_display',
            'company_name',
            'contact_person',
            'email',
            'phone',
            'country',
            'address',
            'tax_number',
            'credit_limit',
            'currency',
            'is_active',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'tenant_display']

    def get_tenant_display(self, obj):
        reg = get_registry_tenant_for_connection()
        return reg.name if reg else None


class InquirySerializer(serializers.ModelSerializer):
    tenant_display = serializers.SerializerMethodField()
    customer_display = serializers.SerializerMethodField()
    assignee_display = serializers.SerializerMethodField()

    class Meta:
        model = Inquiry
        fields = [
            'id',
            'created_at',
            'updated_at',
            'tenant_display',
            'customer',
            'customer_display',
            'subject',
            'product_name',
            'message',
            'country',
            'source',
            'status',
            'assignee',
            'assignee_display',
        ]
        read_only_fields = [
            'id',
            'created_at',
            'updated_at',
            'tenant_display',
            'customer_display',
            'assignee_display',
        ]

    def get_tenant_display(self, obj):
        reg = get_registry_tenant_for_connection()
        return reg.name if reg else None

    def get_customer_display(self, obj):
        if not obj.customer:
            return None
        return obj.customer.company_name

    def get_assignee_display(self, obj):
        if not obj.assignee:
            return None
        return obj.assignee.username


class QuotationItemSerializer(serializers.ModelSerializer):
    quotation_display = serializers.SerializerMethodField()
    product_display = serializers.SerializerMethodField()

    class Meta:
        model = QuotationItem
        fields = [
            'id',
            'created_at',
            'updated_at',
            'quotation',
            'quotation_display',
            'product',
            'product_display',
            'product_name',
            'sku',
            'quantity',
            'unit_price',
            'total_price',
            'remark',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'quotation_display', 'product_display']

    def validate_quotation(self, value):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated:
            return value
        if user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM:
            return value
        membership = resolve_membership_for_rbac(user, request)
        if membership is None or value.tenant_id != membership.tenant_id:
            raise serializers.ValidationError(_('Quotation must belong to your current tenant.'))
        return value

    def get_quotation_display(self, obj):
        return obj.quotation.quote_no

    def get_product_display(self, obj):
        if not obj.product:
            return None
        return obj.product.name


class QuotationSerializer(serializers.ModelSerializer):
    items = QuotationItemSerializer(many=True, read_only=True)
    tenant_display = serializers.SerializerMethodField()
    customer_display = serializers.SerializerMethodField()
    inquiry_display = serializers.SerializerMethodField()
    owner_display = serializers.SerializerMethodField()
    vat_rate_id = serializers.IntegerField(write_only=True, required=False)
    is_price_included = serializers.BooleanField(write_only=True, required=False)
    subtotal_amount = serializers.SerializerMethodField()
    tax_amount = serializers.SerializerMethodField()
    total_with_tax = serializers.SerializerMethodField()

    class Meta:
        model = Quotation
        fields = [
            'id',
            'created_at',
            'updated_at',
            'tenant_display',
            'customer',
            'customer_display',
            'inquiry',
            'inquiry_display',
            'quote_no',
            'currency',
            'total_amount',
            'trade_term',
            'status',
            'valid_until',
            'owner',
            'owner_display',
            'vat_rate_id',
            'is_price_included',
            'subtotal_amount',
            'tax_amount',
            'total_with_tax',
            'items',
        ]
        read_only_fields = [
            'id',
            'created_at',
            'updated_at',
            'tenant_display',
            'customer_display',
            'inquiry_display',
            'owner_display',
            'subtotal_amount',
            'tax_amount',
            'total_with_tax',
            'items',
        ]

    @staticmethod
    def _quantize(value: Decimal) -> Decimal:
        return value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    def _resolve_tax_rate(self, obj, validated_data=None) -> Decimal:
        payload = validated_data or {}
        vat_rate_id = payload.get('vat_rate_id')
        if not vat_rate_id:
            request = self.context.get('request')
            if request:
                vat_rate_id = request.query_params.get('vat_rate_id')
        if vat_rate_id:
            vat = VATRate.objects.filter(pk=vat_rate_id, is_active=True).first()
            if vat:
                return Decimal(vat.rate or 0)
        return Decimal('0')

    def _split_amounts(self, obj, validated_data=None):
        payload = validated_data or {}
        total = Decimal(payload.get('total_amount', getattr(obj, 'total_amount', 0)) or 0)
        total = self._quantize(total)
        tax_rate = self._resolve_tax_rate(obj, payload)
        included = payload.get('is_price_included')
        if included is None:
            request = self.context.get('request')
            if request:
                raw = request.query_params.get('is_price_included')
                included = str(raw).lower() in {'1', 'true', 'yes', 'on'}
            else:
                included = False
        if tax_rate <= 0:
            return total, Decimal('0.00'), total
        factor = Decimal('1') + (tax_rate / Decimal('100'))
        if included:
            subtotal = self._quantize(total / factor)
            tax = self._quantize(total - subtotal)
            gross = total
        else:
            subtotal = total
            tax = self._quantize(subtotal * (tax_rate / Decimal('100')))
            gross = self._quantize(subtotal + tax)
        return subtotal, tax, gross

    def get_tenant_display(self, obj):
        reg = get_registry_tenant_for_connection()
        return reg.name if reg else None

    def get_customer_display(self, obj):
        if not obj.customer:
            return None
        return obj.customer.company_name

    def get_inquiry_display(self, obj):
        if not obj.inquiry:
            return None
        return obj.inquiry.subject

    def get_owner_display(self, obj):
        if not obj.owner:
            return None
        return obj.owner.username

    def get_subtotal_amount(self, obj):
        subtotal, _, _ = self._split_amounts(obj)
        return subtotal

    def get_tax_amount(self, obj):
        _, tax, _ = self._split_amounts(obj)
        return tax

    def get_total_with_tax(self, obj):
        _, _, gross = self._split_amounts(obj)
        return gross

    def create(self, validated_data):
        validated_data.pop('vat_rate_id', None)
        validated_data.pop('is_price_included', None)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data.pop('vat_rate_id', None)
        validated_data.pop('is_price_included', None)
        return super().update(instance, validated_data)


class CompanyAboutSerializer(serializers.ModelSerializer):
    hero_image = serializers.SerializerMethodField()

    class Meta:
        model = CompanyAbout
        fields = [
            'id',
            'company_name',
            'company_name_zh',
            'slogan',
            'business_type',
            'main_market',
            'year_established',
            'employees_range',
            'annual_sales_range',
            'export_percentage',
            'main_brands_text',
            'highlight_pillars',
            'content_introduction',
            'content_history',
            'content_service',
            'content_team',
            'legal_disclaimer',
            'contact_person',
            'contact_phone',
            'contact_email',
            'offices_description',
            'profile_video_url',
            'hero_image',
            'updated_at',
        ]

    def get_hero_image(self, obj: CompanyAbout):
        if not obj.hero_image:
            return None
        request = self.context.get('request')
        url = obj.hero_image.url
        if request:
            return request.build_absolute_uri(url)
        return url


class ContactPersonSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactPerson
        fields = [
            'id',
            'name',
            'job_title',
            'business_phone',
            'whatsapp',
            'wechat',
            'email',
            'sort_order',
        ]


class CompanyContactSerializer(serializers.ModelSerializer):
    persons = serializers.SerializerMethodField()

    class Meta:
        model = CompanyContact
        fields = [
            'id',
            'company_name',
            'registered_address',
            'factory_address',
            'work_hours',
            'business_phone_note',
            'inquiry_hint',
            'persons',
            'updated_at',
        ]

    def get_persons(self, obj: CompanyContact):
        qs = obj.persons.filter(is_active=True).order_by('sort_order', 'id')
        return ContactPersonSerializer(qs, many=True, context=self.context).data


class VATRateSerializer(serializers.ModelSerializer):
    class Meta:
        model = VATRate
        fields = [
            'id',
            'created_at',
            'updated_at',
            'country_code',
            'name',
            'rate',
            'is_price_included_default',
            'effective_from',
            'effective_to',
            'is_active',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class ConsentLogSerializer(serializers.ModelSerializer):
    tenant_display = serializers.SerializerMethodField()
    user_display = serializers.SerializerMethodField()

    class Meta:
        model = ConsentLog
        fields = [
            'id',
            'created_at',
            'updated_at',
            'tenant_display',
            'user',
            'user_display',
            'consent_type',
            'action',
            'policy_version',
            'ip_address',
            'user_agent',
            'metadata',
        ]
        read_only_fields = fields

    def get_tenant_display(self, obj):
        reg = get_registry_tenant_for_connection()
        return reg.name if reg else None

    def get_user_display(self, obj):
        if not obj.user:
            return None
        return obj.user.username


class TenantSiteSerializer(serializers.ModelSerializer):
    tenant_display = serializers.SerializerMethodField()

    class Meta:
        model = TenantSite
        fields = [
            'id',
            'created_at',
            'updated_at',
            'tenant_display',
            'domain',
            'site_name',
            'logo_url',
            'default_language',
            'default_currency',
            'footer_privacy_policy_url',
            'footer_tagline',
            'footer_copyright',
            'contact_address',
            'contact_phone',
            'contact_email',
            'about_title',
            'about_intro',
            'about_body',
            'is_active',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'tenant_display']

    def get_tenant_display(self, obj):
        reg = get_registry_tenant_for_connection()
        return reg.name if reg else None


class TenantSiteHeroSlideSerializer(serializers.ModelSerializer):
    site_display = serializers.SerializerMethodField()

    class Meta:
        model = TenantSiteHeroSlide
        fields = [
            'id',
            'created_at',
            'updated_at',
            'site',
            'site_display',
            'language',
            'image_url',
            'title',
            'subtitle',
            'link_url',
            'open_in_new_tab',
            'sort_order',
            'is_visible',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'site_display']

    def get_site_display(self, obj):
        return obj.site.site_name if obj.site else None


class TenantSiteHomeSpotlightSerializer(serializers.ModelSerializer):
    site_display = serializers.SerializerMethodField()
    product_display = serializers.SerializerMethodField()

    class Meta:
        model = TenantSiteHomeSpotlight
        fields = [
            'id',
            'created_at',
            'updated_at',
            'site',
            'site_display',
            'product',
            'product_display',
            'supplier_page_url',
            'spotlight_image_url',
            'spotlight_display_name',
            'sort_order',
            'is_visible',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'site_display', 'product_display']
        extra_kwargs = {
            'product': {'allow_null': True, 'required': False},
        }

    def get_site_display(self, obj):
        return obj.site.site_name if obj.site else None

    def get_product_display(self, obj):
        return obj.product.name if getattr(obj, 'product', None) else None

    def validate_sort_order(self, value):
        if value < 0 or value > 7:
            raise serializers.ValidationError(_('Spot index must be 0–7.'))
        return value

    def validate(self, attrs):
        instance = self.instance
        site = attrs.get('site', getattr(instance, 'site', None))

        product = attrs['product'] if 'product' in attrs else getattr(instance, 'product', None)

        name_raw = attrs['spotlight_display_name'] if 'spotlight_display_name' in attrs else (
            getattr(instance, 'spotlight_display_name', '') if instance else ''
        )
        img_raw = attrs['spotlight_image_url'] if 'spotlight_image_url' in attrs else (
            getattr(instance, 'spotlight_image_url', '') if instance else ''
        )
        link_raw = attrs['supplier_page_url'] if 'supplier_page_url' in attrs else (
            getattr(instance, 'supplier_page_url', '') if instance else ''
        )

        display_name = (name_raw or '').strip()
        image_url = (img_raw or '').strip()
        supplier_url = (link_raw or '').strip()

        has_product = product is not None
        has_custom = bool(display_name and image_url and supplier_url)

        if not has_product and not has_custom:
            raise serializers.ValidationError(
                _(
                    'Either choose a catalog product, or fill supplier page URL, spotlight image URL, '
                    'and display name for an external supplier showcase.'
                ),
            )

        return attrs


class TenantSiteFeaturedCardSerializer(serializers.ModelSerializer):
    site_display = serializers.SerializerMethodField()
    product_display = serializers.SerializerMethodField()

    class Meta:
        model = TenantSiteFeaturedCard
        fields = [
            'id',
            'created_at',
            'updated_at',
            'site',
            'site_display',
            'product',
            'product_display',
            'product_detail_url',
            'card_image_url',
            'card_title',
            'card_summary',
            'card_badge',
            'sort_order',
            'is_visible',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'site_display', 'product_display']
        extra_kwargs = {
            'product': {'allow_null': True, 'required': False},
        }

    def get_site_display(self, obj):
        return obj.site.site_name if obj.site else None

    def get_product_display(self, obj):
        return obj.product.name if getattr(obj, 'product', None) else None

    def validate_sort_order(self, value):
        if value < 0 or value > 63:
            raise serializers.ValidationError(_('Sort order must be 0–63.'))
        return value

    def validate(self, attrs):
        instance = self.instance
        site = attrs.get('site', getattr(instance, 'site', None))

        product = attrs['product'] if 'product' in attrs else getattr(instance, 'product', None)

        title_raw = attrs['card_title'] if 'card_title' in attrs else (
            getattr(instance, 'card_title', '') if instance else ''
        )
        img_raw = attrs['card_image_url'] if 'card_image_url' in attrs else (
            getattr(instance, 'card_image_url', '') if instance else ''
        )
        link_raw = attrs['product_detail_url'] if 'product_detail_url' in attrs else (
            getattr(instance, 'product_detail_url', '') if instance else ''
        )

        card_title = (title_raw or '').strip()
        image_url = (img_raw or '').strip()
        detail_url = (link_raw or '').strip()

        has_product = product is not None
        has_custom = bool(card_title and image_url and detail_url)

        if not has_product and not has_custom:
            raise serializers.ValidationError(
                _(
                    'Either choose a catalog product, or fill product detail URL, card image URL, '
                    'and card title for an external listing.'
                ),
            )

        return attrs


class TenantSitePartnerShowcaseBlockSerializer(serializers.ModelSerializer):
    site_display = serializers.SerializerMethodField()
    partner_company_display = serializers.SerializerMethodField()

    class Meta:
        model = TenantSitePartnerShowcaseBlock
        fields = [
            'id',
            'created_at',
            'updated_at',
            'site',
            'site_display',
            'partner_company',
            'partner_company_display',
            'column_heading',
            'supplier_page_url',
            'product_count_label',
            'sort_order',
            'is_visible',
        ]
        read_only_fields = [
            'id',
            'created_at',
            'updated_at',
            'site_display',
            'partner_company_display',
        ]
        extra_kwargs = {
            'partner_company': {'allow_null': True, 'required': False},
        }

    def get_site_display(self, obj):
        return obj.site.site_name if obj.site else None

    def get_partner_company_display(self, obj):
        return obj.partner_company.name if getattr(obj, 'partner_company', None) else None

    def validate_sort_order(self, value):
        if value < 0 or value > 511:
            raise serializers.ValidationError(_('Sort order must be 0–511.'))
        return value

    def validate(self, attrs):
        site = attrs.get('site')
        if site is None and self.instance is not None:
            site = self.instance.site

        if 'partner_company' in attrs:
            partner_company = attrs['partner_company']
        else:
            partner_company = getattr(self.instance, 'partner_company', None) if self.instance else None

        if partner_company is not None and site is not None:
            pid = getattr(partner_company, 'pk', partner_company)
            pc_obj = TenantPartnerCompany.objects.filter(pk=pid).first()
            if pc_obj is None:
                raise serializers.ValidationError({'partner_company': _('Invalid partner company.')})

        return attrs


class TenantSitePartnerShowcaseItemSerializer(serializers.ModelSerializer):
    block_display = serializers.SerializerMethodField()
    site_display = serializers.SerializerMethodField()

    class Meta:
        model = TenantSitePartnerShowcaseItem
        fields = [
            'id',
            'created_at',
            'updated_at',
            'block',
            'block_display',
            'site_display',
            'slot_index',
            'detail_url',
            'image_url',
            'title',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'block_display', 'site_display']

    def get_block_display(self, obj):
        return obj.block.column_heading if getattr(obj, 'block', None) else None

    def get_site_display(self, obj):
        b = getattr(obj, 'block', None)
        if not b or not b.site:
            return None
        reg = get_registry_tenant_for_connection()
        return b.site.site_name or b.site.domain or (reg.name if reg else None)

    def validate_slot_index(self, value):
        if value > 3:
            raise serializers.ValidationError(_('Slot index must be 0–3.'))
        return value


class TenantSitePrivacyPolicySectionSerializer(serializers.ModelSerializer):
    site_display = serializers.SerializerMethodField()

    class Meta:
        model = TenantSitePrivacyPolicySection
        fields = [
            'id',
            'created_at',
            'updated_at',
            'site',
            'site_display',
            'language',
            'title',
            'body',
            'sort_order',
            'is_visible',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'site_display']

    def get_site_display(self, obj):
        return obj.site.site_name if obj.site else None


class TenantPartnerCompanySerializer(serializers.ModelSerializer):
    tenant_display = serializers.SerializerMethodField()

    class Meta:
        model = TenantPartnerCompany
        fields = [
            'id',
            'created_at',
            'updated_at',
            'tenant_display',
            'name',
            'short_name',
            'country',
            'website',
            'logo_url',
            'contact_name',
            'contact_email',
            'contact_phone',
            'address',
            'description',
            'is_active',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'tenant_display']

    def get_tenant_display(self, obj):
        reg = get_registry_tenant_for_connection()
        return reg.name if reg else None


class TenantSiteNavItemTranslationSerializer(serializers.ModelSerializer):
    nav_item_display = serializers.SerializerMethodField()

    class Meta:
        model = TenantSiteNavItemTranslation
        fields = [
            'id',
            'created_at',
            'updated_at',
            'nav_item',
            'nav_item_display',
            'language',
            'title',
            'subtitle',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'nav_item_display']

    def get_nav_item_display(self, obj):
        return obj.nav_item.title if obj.nav_item else None


class TenantSiteNavItemSerializer(serializers.ModelSerializer):
    site_display = serializers.SerializerMethodField()
    parent_display = serializers.SerializerMethodField()
    partner_company_display = serializers.SerializerMethodField()
    i18n_titles = TenantSiteNavItemTranslationSerializer(source='translations', many=True, read_only=True)
    translations = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        write_only=True,
    )

    class Meta:
        model = TenantSiteNavItem
        fields = [
            'id',
            'created_at',
            'updated_at',
            'site',
            'site_display',
            'parent',
            'parent_display',
            'partner_company',
            'partner_company_display',
            'title',
            'language',
            'location',
            'target_type',
            'target_value',
            'icon',
            'open_in_new_tab',
            'sort_order',
            'is_visible',
            'i18n_titles',
            'translations',
        ]
        read_only_fields = [
            'id',
            'created_at',
            'updated_at',
            'site_display',
            'parent_display',
            'partner_company_display',
        ]

    def get_site_display(self, obj):
        if not obj.site:
            return None
        reg = get_registry_tenant_for_connection()
        return obj.site.site_name or obj.site.domain or (reg.name if reg else None)

    def get_parent_display(self, obj):
        return obj.parent.title if obj.parent else None

    def get_partner_company_display(self, obj):
        if not obj.partner_company_id:
            return None
        return obj.partner_company.name

    def _upsert_translations(self, instance, translations_payload):
        if translations_payload is None:
            return
        for item in translations_payload:
            language = _normalize_language_code(item.get('language'))
            title = item.get('title', '').strip()
            if not language or not title:
                continue
            TenantSiteNavItemTranslation.objects.update_or_create(
                nav_item=instance,
                language=language,
                defaults={
                    'title': title,
                    'subtitle': item.get('subtitle', ''),
                },
            )

    def validate(self, attrs):
        site = attrs.get('site') or getattr(self.instance, 'site', None)
        parent = attrs.get('parent') or getattr(self.instance, 'parent', None)
        if parent and site and parent.site_id != site.id:
            raise serializers.ValidationError({'parent': _('Parent menu item must belong to the same site.')})
        if self.instance and parent and parent.id == self.instance.id:
            raise serializers.ValidationError({'parent': _('A menu item cannot use itself as parent.')})

        lang = attrs.get('language')
        if lang is None and self.instance is not None:
            lang = getattr(self.instance, 'language', None)
        lang_norm = _normalize_language_code(lang) if lang and str(lang).strip() else ''

        if not lang_norm and site:
            lang_norm = _normalize_language_code(site.default_language or 'zh-hans')

        resolved_parent = attrs.get('parent')
        if resolved_parent is None and self.instance is not None:
            resolved_parent = getattr(self.instance, 'parent', None)

        if resolved_parent is not None and lang_norm:
            plang = _normalize_language_code(getattr(resolved_parent, 'language', None) or '')
            if plang != lang_norm:
                raise serializers.ValidationError(
                    {'parent': _('Parent menu item must use the same menu language as this item.')},
                )

        location = attrs.get('location')
        if location is None and self.instance is not None:
            location = self.instance.location
        if location is None:
            location = TenantSiteNavItem.Location.HEADER
        partner_company = attrs.get('partner_company', getattr(self.instance, 'partner_company', None))

        if partner_company and location != TenantSiteNavItem.Location.FOOTER:
            raise serializers.ValidationError(
                {'partner_company': _('Partner column is only used when location is footer.')},
            )
        return attrs

    def create(self, validated_data):
        translations_payload = validated_data.pop('translations', [])
        site = validated_data.get('site')
        lang = validated_data.get('language')
        if not lang or not str(lang).strip():
            validated_data['language'] = _normalize_language_code(getattr(site, 'default_language', None) or 'zh-hans')
        else:
            validated_data['language'] = _normalize_language_code(lang)
        instance = super().create(validated_data)
        self._upsert_translations(instance, translations_payload)
        return instance

    def update(self, instance, validated_data):
        translations_payload = validated_data.pop('translations', None)
        if 'language' in validated_data:
            lng = validated_data.get('language')
            if lng and str(lng).strip():
                validated_data['language'] = _normalize_language_code(lng)
        instance = super().update(instance, validated_data)
        self._upsert_translations(instance, translations_payload)
        return instance
