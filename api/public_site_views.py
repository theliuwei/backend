"""
面向访客独立站：无需登录的只读接口。
"""

from django.db.models import Prefetch, Q
from django.http import Http404
from django.utils import translation
from django.utils.translation import gettext as _
from django_tenants.utils import schema_context
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from products.models import Product, ProductCategory
from tenant_registry.models import Tenant

from .models import (
    TenantSite,
    TenantSiteFeaturedCard,
    TenantSiteHeroSlide,
    TenantSiteHomeSpotlight,
    TenantSiteNavItem,
    TenantSiteNavItemTranslation,
    TenantSitePartnerShowcaseBlock,
    TenantSitePartnerShowcaseItem,
    TenantSitePrivacyPolicySection,
)
from .serializers import ProductSerializer, TenantSiteSerializer, _normalize_language_code


def _public_product_partner_company_allow_q(prefix: str = '') -> Q:
    """Catalog products may omit partner_company; otherwise partner must be active."""
    return Q(**{f'{prefix}partner_company__isnull': True}) | (
        Q(**{f'{prefix}partner_company__is_deleted': False})
        & Q(**{f'{prefix}partner_company__is_active': True})
    )


def _public_homepage_featured_badge(raw: str) -> str | None:
    key = (raw or '').strip().lower()
    return key if key in ('hot', 'new') else None


def _site_prefix(tenant_code: str) -> str:
    """访客端站点路由前缀（独立 storefront 应用：`/:tenantCode/...`）。"""
    return f'/{tenant_code}'


def _hero_slide_href(tenant_code: str, link_url: str) -> str:
    raw = (link_url or '').strip()
    if not raw:
        return ''
    lower = raw.lower()
    if lower.startswith(('http://', 'https://', 'mailto:', 'tel:')):
        return raw
    base = _site_prefix(tenant_code)
    path = raw if raw.startswith('/') else f'/{raw}'
    return f'{base}{path}'


def _public_hero_slides(site: TenantSite, tenant_code: str, requested_lang: str) -> list[dict]:
    req = _normalize_language_code(requested_lang or site.default_language or 'zh-hans')
    slides = (
        TenantSiteHeroSlide.objects.filter(
            site=site,
            is_deleted=False,
            is_visible=True,
            language=req,
        )
        .order_by('sort_order', 'id')
    )
    return [
        {
            'id': s.id,
            'image_url': s.image_url,
            'title': (s.title or '').strip(),
            'subtitle': (s.subtitle or '').strip(),
            'href': _hero_slide_href(tenant_code, s.link_url),
            'open_in_new_tab': s.open_in_new_tab,
            'sort_order': s.sort_order,
        }
        for s in slides
    ]


def _public_home_spotlight_products(request, tenant_code: str, site: TenantSite):
    showcase_only = Q(product__isnull=True)
    linked_product_ok = Q(product__status=Product.Status.ACTIVE, product__is_deleted=False) & (
        _public_product_partner_company_allow_q('product__')
    )
    slots = (
        TenantSiteHomeSpotlight.objects.filter(site=site, is_deleted=False, is_visible=True)
        .filter(showcase_only | linked_product_ok)
        .select_related('product', 'product__category', 'product__category__brand', 'product__partner_company')
        .prefetch_related(
            'product__images',
            'product__translations',
            'product__category__translations',
        )
        .order_by('sort_order', 'id')[:24]
    )

    out: list[dict] = []
    for row in slots:
        if row.product_id:
            data = ProductSerializer(row.product, context={'request': request}).data
            if (row.spotlight_image_url or '').strip():
                data['cover_image_url'] = row.spotlight_image_url.strip()
            if (row.spotlight_display_name or '').strip():
                dn = row.spotlight_display_name.strip()
                data['name'] = dn
                data['localized_name'] = dn
            link = (row.supplier_page_url or '').strip()
            if link:
                data['spotlight_link_url'] = link
            data['spotlight_row_id'] = row.id
            out.append(data)
            continue

        out.append(
            {
                'id': None,
                'sku': None,
                'name': row.spotlight_display_name.strip(),
                'localized_name': row.spotlight_display_name.strip(),
                'slug': '',
                'summary': '',
                'localized_summary': '',
                'description': '',
                'localized_description': '',
                'cover_image_url': row.spotlight_image_url.strip(),
                'video_url': '',
                'origin_country': '',
                'source_url': row.supplier_page_url.strip(),
                'external_id': '',
                'status': '',
                'sort_order': 0,
                'category': None,
                'category_display': '',
                'category_detail': None,
                'partner_company': None,
                'partner_company_display': None,
                'brand': None,
                'images': [],
                'translations': [],
                'created_at': None,
                'updated_at': None,
                'spotlight_link_url': row.supplier_page_url.strip(),
                'spotlight_row_id': row.id,
            }
        )

    return out


def _public_featured_products(request, tenant_code: str, site: TenantSite):
    """首页「精选产品」网格：若配置了 TenantSiteFeaturedCard 则用 curated 数据，否则回落到上架商品列表。"""
    showcase_only = Q(product__isnull=True)
    linked_product_ok = Q(product__status=Product.Status.ACTIVE, product__is_deleted=False) & (
        _public_product_partner_company_allow_q('product__')
    )
    curated_rows = list(
        TenantSiteFeaturedCard.objects.filter(site=site, is_deleted=False, is_visible=True)
        .filter(showcase_only | linked_product_ok)
        .select_related('product', 'product__category', 'product__category__brand', 'product__partner_company')
        .prefetch_related(
            'product__images',
            'product__translations',
            'product__category__translations',
        )
        .order_by('sort_order', 'id')[:48]
    )

    if curated_rows:
        out: list[dict] = []
        for row in curated_rows:
            if row.product_id:
                data = ProductSerializer(row.product, context={'request': request}).data
                if (row.card_image_url or '').strip():
                    data['cover_image_url'] = row.card_image_url.strip()
                if (row.card_title or '').strip():
                    ct = row.card_title.strip()
                    data['name'] = ct
                    data['localized_name'] = ct
                link = (row.product_detail_url or '').strip()
                if link:
                    data['featured_link_url'] = link
                summary_override = (row.card_summary or '').strip()
                if summary_override:
                    data['summary'] = summary_override
                    data['localized_summary'] = summary_override
                data['featured_row_id'] = row.id
                badge_key = _public_homepage_featured_badge(row.card_badge or '')
                if badge_key:
                    data['homepage_featured_badge'] = badge_key
                out.append(data)
                continue

            title = row.card_title.strip()
            img = row.card_image_url.strip()
            link = row.product_detail_url.strip()
            sub = (row.card_summary or '').strip()
            row_dict = {
                'id': None,
                'sku': None,
                'name': title,
                'localized_name': title,
                'slug': '',
                'summary': sub,
                'localized_summary': sub,
                'description': '',
                'localized_description': '',
                'cover_image_url': img,
                'video_url': '',
                'origin_country': '',
                'source_url': link,
                'external_id': '',
                'status': '',
                'sort_order': 0,
                'category': None,
                'category_display': '',
                'category_detail': None,
                'partner_company': None,
                'partner_company_display': None,
                'brand': None,
                'images': [],
                'translations': [],
                'created_at': None,
                'updated_at': None,
                'featured_link_url': link,
                'featured_row_id': row.id,
            }
            badge_key = _public_homepage_featured_badge(row.card_badge or '')
            if badge_key:
                row_dict['homepage_featured_badge'] = badge_key
            out.append(row_dict)
        return out

    featured = (
        Product.objects.filter(
            status=Product.Status.ACTIVE,
            is_deleted=False,
        )
        .filter(_public_product_partner_company_allow_q())
        .select_related('category', 'category__brand', 'category__partner_company', 'partner_company')
        .prefetch_related('images', 'translations', 'category__translations')
        .order_by('sort_order', 'id')[:12]
    )
    return ProductSerializer(featured, many=True, context={'request': request}).data


def _public_partner_showcase_blocks(site: TenantSite) -> list[dict]:
    """Product listing page: partner sections with up to four external product cards each."""
    blocks_qs = (
        TenantSitePartnerShowcaseBlock.objects.filter(site=site, is_deleted=False, is_visible=True)
        .select_related('partner_company')
        .prefetch_related(
            Prefetch(
                'items',
                queryset=TenantSitePartnerShowcaseItem.objects.filter(is_deleted=False).order_by(
                    'slot_index',
                    'id',
                ),
            ),
        )
        .order_by('sort_order', 'id')
    )
    out: list[dict] = []
    for b in blocks_qs:
        items_data = [
            {
                'slot_index': it.slot_index,
                'detail_url': it.detail_url,
                'image_url': it.image_url,
                'title': (it.title or '').strip(),
            }
            for it in b.items.all()
        ]
        if not items_data:
            continue
        out.append(
            {
                'id': b.id,
                'column_heading': (b.column_heading or '').strip(),
                'supplier_page_url': (b.supplier_page_url or '').strip(),
                'product_count_label': (b.product_count_label or '').strip(),
                'partner_company_id': b.partner_company_id,
                'sort_order': b.sort_order,
                'items': items_data,
            },
        )
    return out


def _build_nav_href(
    tenant_code: str,
    item: TenantSiteNavItem,
    category_slugs: dict[int, str],
    product_slugs: dict[int, str],
) -> str:
    tv = (item.target_value or '').strip()
    base = _site_prefix(tenant_code)
    tt = item.target_type

    if tt == TenantSiteNavItem.TargetType.HOME:
        return f'{base}/'
    if tt == TenantSiteNavItem.TargetType.CUSTOM_PATH:
        path = tv if tv.startswith('/') else f'/{tv}'
        return f'{base}{path}'
    if tt == TenantSiteNavItem.TargetType.EXTERNAL_URL:
        return tv
    if tt == TenantSiteNavItem.TargetType.PRODUCT_CATEGORY:
        pk = _safe_int(tv)
        slug = category_slugs.get(pk, '') if pk else ''
        if slug:
            return f'{base}/categories/{slug}'
        return f'{base}/categories/{tv}'
    if tt == TenantSiteNavItem.TargetType.PRODUCT:
        pk = _safe_int(tv)
        slug = product_slugs.get(pk, '') if pk else ''
        if slug:
            return f'{base}/products/{slug}'
        return f'{base}/products/{tv}'
    if tt == TenantSiteNavItem.TargetType.PAGE:
        slug = tv.strip('/').replace('/', '-') or 'page'
        return f'{base}/pages/{slug}'
    return f'{base}/'


def _safe_int(raw: str) -> int | None:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _resolved_nav_title(item: TenantSiteNavItem, site: TenantSite, requested_lang: str) -> str:
    """
    访客导航文案：单语种展示。
    - 条目自带 language 与访客语言一致时，只用主表 title（不按翻译表覆盖，避免同一物理菜单出现中英两套文案）。
    - 兼容早期数据（language 未区分）：再走翻译表与站点默认语言规则。
    """
    req = _normalize_language_code(requested_lang or site.default_language or 'zh-hans')
    site_default = _normalize_language_code(site.default_language or 'zh-hans')
    item_lang = _normalize_language_code(getattr(item, 'language', None) or '')

    if item_lang and item_lang == req:
        sole = (item.title or '').strip()
        if sole:
            return sole

    cached = getattr(item, '_prefetched_objects_cache', {})
    trans_list = list(cached.get('translations') or [])

    for tr in trans_list:
        if _normalize_language_code(tr.language) == req:
            t = (tr.title or '').strip()
            if t:
                return t

    if req == site_default:
        return (item.title or '').strip()

    if trans_list:
        return ''

    return ''


def _nav_tree_for_public(
    tenant_code: str,
    site: TenantSite,
    requested_lang: str,
    items: list[TenantSiteNavItem],
    category_slugs: dict[int, str],
    product_slugs: dict[int, str],
) -> list[dict]:
    by_parent: dict[int | None, list[TenantSiteNavItem]] = {}
    for item in items:
        pid = item.parent_id
        by_parent.setdefault(pid, []).append(item)

    for bucket in by_parent.values():
        bucket.sort(key=lambda x: (x.sort_order, x.id))

    def serialize(item: TenantSiteNavItem) -> dict | None:
        children = by_parent.get(item.id, [])
        serialized_children: list[dict] = []
        for ch in children:
            sch = serialize(ch)
            if sch is not None:
                serialized_children.append(sch)

        title_text = _resolved_nav_title(item, site, requested_lang).strip()
        if not title_text and not serialized_children:
            return None

        return {
            'id': item.id,
            'title': title_text,
            'target_type': item.target_type,
            'target_value': item.target_value,
            'href': _build_nav_href(tenant_code, item, category_slugs, product_slugs),
            'icon': item.icon,
            'open_in_new_tab': item.open_in_new_tab,
            'sort_order': item.sort_order,
            'children': serialized_children,
        }

    roots = by_parent.get(None, [])
    out: list[dict] = []
    for r in roots:
        sr = serialize(r)
        if sr is not None:
            out.append(sr)
    return out


def _fetch_public_nav_items(site: TenantSite, location: str, requested_lang: str) -> list[TenantSiteNavItem]:
    req = _normalize_language_code(requested_lang or site.default_language or 'zh-hans')

    base_qs = (
        TenantSiteNavItem.objects.filter(
            site=site,
            is_deleted=False,
            is_visible=True,
            location=location,
            language=req,
        )
        .select_related('parent')
        .prefetch_related(
            Prefetch(
                'translations',
                queryset=TenantSiteNavItemTranslation.objects.filter(is_deleted=False),
            ),
        )
        .order_by('sort_order', 'id')
    )

    return list(base_qs)


def _public_nav_tree_for_location(
    site: TenantSite,
    tenant_code: str,
    requested_lang: str,
    location: str,
) -> list[dict]:
    items = _fetch_public_nav_items(site, location, requested_lang)
    cat_slugs, prod_slugs = _slug_maps_from_nav(items)
    return _nav_tree_for_public(tenant_code, site, requested_lang, items, cat_slugs, prod_slugs)


def _slug_maps_from_nav(items: list[TenantSiteNavItem]) -> tuple[dict[int, str], dict[int, str]]:
    cat_ids: set[int] = set()
    prod_ids: set[int] = set()
    for item in items:
        pk = _safe_int((item.target_value or '').strip())
        if pk is None:
            continue
        if item.target_type == TenantSiteNavItem.TargetType.PRODUCT_CATEGORY:
            cat_ids.add(pk)
        elif item.target_type == TenantSiteNavItem.TargetType.PRODUCT:
            prod_ids.add(pk)

    cat_map = dict(ProductCategory.objects.filter(id__in=cat_ids).values_list('id', 'slug'))
    prod_map = dict(Product.objects.filter(id__in=prod_ids).values_list('id', 'slug'))
    return cat_map, prod_map


@extend_schema(tags=['独立站访客'])
class PublicIndependentSiteHomeView(APIView):
    """首页聚合：站点信息、导航、轮播、主推位（商品或外链供应商卡片）、精选列表等。"""

    permission_classes = [AllowAny]

    def get(self, request, tenant_code: str):
        tenant = Tenant.objects.filter(code=tenant_code, is_deleted=False, is_active=True).first()
        if tenant is None:
            raise Http404(_('Tenant not found or inactive.'))

        with schema_context(tenant.schema_name):
            site = TenantSite.objects.filter(is_deleted=False, is_active=True).first()
            if site is None:
                raise Http404(_('Independent site is not configured or inactive.'))

            lang_q = request.query_params.get('language') or request.query_params.get('lang')
            if lang_q:
                translation.activate(lang_q)
                requested_lang = _normalize_language_code(lang_q)
            else:
                requested_lang = _normalize_language_code(site.default_language or translation.get_language())

            header_nav = _public_nav_tree_for_location(
                site,
                tenant.code,
                requested_lang,
                TenantSiteNavItem.Location.HEADER,
            )
            footer_nav = _public_nav_tree_for_location(
                site,
                tenant.code,
                requested_lang,
                TenantSiteNavItem.Location.FOOTER,
            )

            setattr(request, 'LANGUAGE_CODE', translation.get_language())
            payload = {
                'tenant': {'code': tenant.code, 'name': tenant.name},
                'site': TenantSiteSerializer(site, context={'request': request}).data,
                'header_nav': header_nav,
                'footer_nav': footer_nav,
                'hero_slides': _public_hero_slides(site, tenant.code, requested_lang),
                'home_spotlight_products': _public_home_spotlight_products(request, tenant.code, site),
                'featured_products': _public_featured_products(request, tenant.code, site),
            }
            return Response(payload)


@extend_schema(tags=['独立站访客'])
class PublicIndependentSitePartnerShowcaseView(APIView):
    """Product catalog page: partner supplier sections scraped/imported as external listings."""

    permission_classes = [AllowAny]

    def get(self, request, tenant_code: str):
        tenant = Tenant.objects.filter(code=tenant_code, is_deleted=False, is_active=True).first()
        if tenant is None:
            raise Http404(_('Tenant not found or inactive.'))

        with schema_context(tenant.schema_name):
            site = TenantSite.objects.filter(is_deleted=False, is_active=True).first()
            if site is None:
                raise Http404(_('Independent site is not configured or inactive.'))

            return Response({'blocks': _public_partner_showcase_blocks(site)})


@extend_schema(tags=['独立站访客'])
class PublicIndependentSitePrivacyPolicyView(APIView):
    """Storefront privacy policy page: ordered list of section blocks for the requested language.

    Falls back to the site's default language (then to any available language) when no rows
    exist for the requested locale, so an admin only has to translate when ready.
    """

    permission_classes = [AllowAny]

    def get(self, request, tenant_code: str):
        tenant = Tenant.objects.filter(code=tenant_code, is_deleted=False, is_active=True).first()
        if tenant is None:
            raise Http404(_('Tenant not found or inactive.'))

        with schema_context(tenant.schema_name):
            site = TenantSite.objects.filter(is_deleted=False, is_active=True).first()
            if site is None:
                raise Http404(_('Independent site is not configured or inactive.'))

            requested = _normalize_language_code(
                request.query_params.get('language')
                or translation.get_language()
                or site.default_language
            )
            default_lang = _normalize_language_code(site.default_language or 'zh-hans')

            base_qs = TenantSitePrivacyPolicySection.objects.filter(
                site=site,
                is_deleted=False,
                is_visible=True,
            )

            candidates: list[str] = []
            for code in (requested, default_lang):
                if code and code not in candidates:
                    candidates.append(code)

            sections_qs = None
            resolved_language = requested
            for code in candidates:
                qs = base_qs.filter(language=code).order_by('sort_order', 'id')
                if qs.exists():
                    sections_qs = qs
                    resolved_language = code
                    break

            if sections_qs is None:
                sections_qs = base_qs.order_by('language', 'sort_order', 'id')
                first = sections_qs.first()
                resolved_language = first.language if first else requested

            sections = [
                {
                    'id': section.id,
                    'title': section.title,
                    'body': section.body,
                    'sort_order': section.sort_order,
                }
                for section in sections_qs
            ]
            return Response({
                'language': resolved_language,
                'sections': sections,
            })
