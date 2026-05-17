"""
将 ``a/spider/products_detail.json`` 中的爬虫商品数据，导入到独立站租户 schema。

数据流：``a/media/*`` 的图片/视频/PDF 已通过 ``backend/media/spider/`` 符号链接对外暴露，
Django dev server 在 ``/media/spider/...`` 路径下直接服务这些静态文件。

用法（在 backend 目录、已激活 venv）::

    # 默认导入到 nanjing-pengyaoze（鹏耀泽）独立站
    python manage.py import_spider_products

    # 指定其它租户 code
    python manage.py import_spider_products --tenant nanjing-pengyaoze

    # 调试导入：仅导入前 5 条
    python manage.py import_spider_products --limit 5

    # 用绝对地址写入图片 URL（默认相对 /media/... 让 Vite/前端代理）
    python manage.py import_spider_products --absolute-base http://127.0.0.1:8000

幂等：按 ``Product.slug`` / ``ProductCategory.slug`` 更新，可重复执行。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction
from django.utils.text import slugify
from django_tenants.utils import schema_context

from brands.models import Brand
from products.models import Product, ProductCategory, ProductImage
from tenant_registry.models import Tenant


# 默认 JSON 来源：``a/spider/products_detail.json``（脚本调用方在 backend 目录运行）
DEFAULT_JSON_PATH = Path(__file__).resolve().parents[4] / 'a' / 'spider' / 'products_detail.json'

# 媒体前缀：JSON 中是 ``../media/...``，落库后改为 ``/media/spider/...``（与 backend/media 软链对齐）
MEDIA_URL_PREFIX = '/media/spider/'

# 已知品牌：按小写前缀做最长匹配，剩余的字符串作为类目名称
# 来源：爬虫 21 个分类对应的供应商品牌
KNOWN_BRANDS: list[tuple[str, str]] = [
    ('allen bradley', 'Allen-Bradley'),
    ('pepperl fuchs', 'Pepperl+Fuchs'),
    ('endress+hauser', 'Endress+Hauser'),
    ('bently nevada', 'Bently Nevada'),
    ('emerson', 'Emerson'),
    ('rosemount', 'Rosemount'),
    ('honeywell', 'Honeywell'),
    ('siemens', 'Siemens'),
    ('yokogawa', 'Yokogawa'),
    ('beckhoff', 'Beckhoff'),
    ('teledyne', 'Teledyne'),
    ('festo', 'Festo'),
    ('vega', 'VEGA'),
    ('auma', 'AUMA'),
    ('asco', 'ASCO'),
    ('sick', 'SICK'),
    ('mtl', 'MTL'),
    ('smc', 'SMC'),
    ('ifm', 'IFM'),
    ('abb', 'ABB'),
]


def _localize_media_path(raw: str | None, absolute_base: str = '') -> str:
    """``../media/products/x.jpg`` → ``/media/spider/products/x.jpg``（或绝对 URL）。"""
    if not raw or not isinstance(raw, str):
        return ''
    cleaned = raw.strip()
    if not cleaned:
        return ''
    # 已是 http(s) 链接：原样返回
    if cleaned.lower().startswith(('http://', 'https://')):
        return cleaned
    # 去掉相对前缀
    cleaned = re.sub(r'^(\.\./|\./)+', '', cleaned)
    # 去掉开头的 media/
    cleaned = re.sub(r'^media/', '', cleaned)
    url = f'{MEDIA_URL_PREFIX}{cleaned}'
    if absolute_base:
        url = absolute_base.rstrip('/') + url
    return url


def _slugify_safe(text: str, max_len: int = 200) -> str:
    """slugify 兜底（含中文/符号），并裁剪到指定长度。"""
    s = slugify(text or '', allow_unicode=False)
    if not s:
        s = re.sub(r'[^a-z0-9-]+', '-', (text or '').lower()).strip('-')
    return s[:max_len].strip('-') or 'item'


def _detect_brand(category_name: str) -> tuple[str, str]:
    """返回 (brand_display_name, remaining_category_name)。"""
    lower = (category_name or '').lower()
    for prefix, brand in KNOWN_BRANDS:
        if lower.startswith(prefix):
            remain = category_name[len(prefix):].strip(' -/')
            return brand, remain or category_name
    # 兜底：取首个全大写词为品牌
    first_token = (category_name or '').split(' ', 1)[0]
    return first_token or 'Achievers', category_name


def _merge_attributes(detail: dict[str, Any] | None, fallback_props: dict[str, Any] | None) -> dict[str, Any]:
    """整合 product_info / specifications / payment_info 为统一 attributes JSON。"""
    out: dict[str, Any] = {}
    detail = detail or {}
    for group in ('product_info', 'specifications', 'payment_info'):
        block = detail.get(group)
        if isinstance(block, dict):
            for k, v in block.items():
                # 跳过非简单值（如 Document 嵌套对象）
                if isinstance(v, (str, int, float, bool)):
                    out[str(k)] = v
                elif isinstance(v, dict) and isinstance(v.get('text'), str):
                    # 比如 Document: {text, href}
                    out[str(k)] = v.get('text', '')
    # 抓取概要 properties 兜底，避免 detail 缺失时丢规格
    if isinstance(fallback_props, dict):
        for k, v in fallback_props.items():
            if k not in out and isinstance(v, (str, int, float, bool)):
                out[str(k)] = v
    return out


def _summary_text(product: dict[str, Any]) -> str:
    """优先 SEO description，其次截取主描述。"""
    seo = product.get('seo') or {}
    raw = (seo.get('description') or product.get('description') or '').strip()
    raw = re.sub(r'\s+', ' ', raw)
    return raw[:1000]


def _description_text(product: dict[str, Any]) -> str:
    detail = product.get('detail') or {}
    text = (detail.get('description_text') or product.get('description') or '').strip()
    return text


def _build_unique_slug(name: str, pid: str) -> str:
    """name 转 slug 后拼接 pid，保证全局唯一。"""
    base = _slugify_safe(name, max_len=480)
    if pid and pid not in base:
        base = f'{base[:480 - len(str(pid)) - 1]}-{pid}'.strip('-')
    return base or f'p-{pid}'


class Command(BaseCommand):
    help = '将 a/spider/products_detail.json 导入到独立站租户（默认 nanjing-pengyaoze）。'

    def add_arguments(self, parser):
        parser.add_argument('--tenant', default='nanjing-pengyaoze',
                            help='目标租户 code（默认 nanjing-pengyaoze）。')
        parser.add_argument('--json', type=Path, default=DEFAULT_JSON_PATH,
                            help=f'JSON 来源（默认 {DEFAULT_JSON_PATH}）。')
        parser.add_argument('--limit', type=int, default=0,
                            help='每个分类最多导入 N 条（0=全部，调试用）。')
        parser.add_argument('--absolute-base', default='',
                            help='图片/视频 URL 前缀，默认相对 /media/...，可填 http://127.0.0.1:8000。')
        parser.add_argument('--reset-images', action='store_true',
                            help='重新导入时先清空已存在商品的 ProductImage（再重建图库）。')

    def handle(self, *args, **opts):
        json_path: Path = opts['json']
        if not json_path.is_file():
            raise CommandError(f'JSON 文件不存在：{json_path}')

        tenant_code: str = opts['tenant']
        tenant = Tenant.objects.filter(code=tenant_code, is_deleted=False, is_active=True).first()
        if tenant is None:
            raise CommandError(
                f'租户 code={tenant_code} 未找到。先执行 seed_mock_companies。',
            )

        bundle = json.loads(json_path.read_text(encoding='utf-8'))
        categories = bundle.get('categories') or []
        if not categories:
            raise CommandError('JSON 中 categories 为空。')

        absolute_base: str = (opts.get('absolute_base') or '').strip()
        limit: int = opts.get('limit') or 0
        reset_images: bool = bool(opts.get('reset_images'))

        self.stdout.write(self.style.MIGRATE_HEADING(
            f'>>> 导入到租户 {tenant.code} (schema={tenant.schema_name})，'
            f'分类 {len(categories)} 个，源文件 {json_path.name}',
        ))

        stats = {
            'brands_created': 0,
            'categories_created': 0,
            'categories_updated': 0,
            'products_created': 0,
            'products_updated': 0,
            'images_created': 0,
            'images_deleted': 0,
            'skipped': 0,
        }

        with schema_context(tenant.schema_name):
            for cat in categories:
                self._import_one_category(
                    cat,
                    absolute_base=absolute_base,
                    limit=limit,
                    reset_images=reset_images,
                    stats=stats,
                )

        self.stdout.write(self.style.SUCCESS(
            '\n导入完成：'
            f"新增品牌 {stats['brands_created']}；"
            f"分类 +{stats['categories_created']} / 更新 {stats['categories_updated']}；"
            f"商品 +{stats['products_created']} / 更新 {stats['products_updated']}；"
            f"图片 +{stats['images_created']}（清理 {stats['images_deleted']}）；"
            f"跳过 {stats['skipped']}。",
        ))

    # ------------------------------------------------------------------
    # 内部实现
    # ------------------------------------------------------------------

    def _import_one_category(
        self,
        cat: dict[str, Any],
        *,
        absolute_base: str,
        limit: int,
        reset_images: bool,
        stats: dict[str, int],
    ) -> None:
        cat_name = (cat.get('name') or '').strip()
        if not cat_name:
            stats['skipped'] += 1
            return

        brand_name, category_short_name = _detect_brand(cat_name)
        brand_slug = _slugify_safe(brand_name, max_len=200)

        brand, brand_created = Brand.objects.update_or_create(
            slug=brand_slug,
            defaults={
                'name': brand_name,
                'short_name': brand_name[:120],
                'is_active': True,
            },
        )
        if brand_created:
            stats['brands_created'] += 1

        category_slug = _slugify_safe(cat_name, max_len=260)
        external_slug = ''
        url = cat.get('url') or ''
        m = re.search(r'/([^/]*supplier[^/]*)$', url)
        if m:
            external_slug = m.group(1)

        category, cat_created = ProductCategory.objects.update_or_create(
            brand=brand,
            slug=category_slug,
            defaults={
                'name': cat_name,
                'description': '',
                'sort_order': 100,
                'is_active': True,
                'external_slug': external_slug or '',
                'partner_company': None,
            },
        )
        stats['categories_created' if cat_created else 'categories_updated'] += 1

        products = cat.get('products') or []
        if limit > 0:
            products = products[:limit]

        for idx, prod in enumerate(products, start=1):
            try:
                self._import_one_product(
                    prod,
                    category=category,
                    absolute_base=absolute_base,
                    reset_images=reset_images,
                    sort_order=idx * 10,
                    stats=stats,
                )
            except Exception as exc:  # pragma: no cover - log & continue
                self.stderr.write(self.style.WARNING(
                    f'  ! 跳过商品 pid={prod.get("pid")}：{exc}',
                ))
                stats['skipped'] += 1

        self.stdout.write(
            f"  · {cat_name} → brand={brand.name}, "
            f"category_slug={category.slug}, products={len(products)}",
        )

    def _import_one_product(
        self,
        prod: dict[str, Any],
        *,
        category: ProductCategory,
        absolute_base: str,
        reset_images: bool,
        sort_order: int,
        stats: dict[str, int],
    ) -> None:
        pid = str(prod.get('pid') or '').strip()
        name = (prod.get('name') or '').strip()
        if not pid or not name:
            stats['skipped'] += 1
            return

        detail = prod.get('detail') or {}
        product_info: dict[str, Any] = detail.get('product_info') or {}

        sku = (product_info.get('Model Number')
               or product_info.get('Product No.')
               or pid)[:160]
        origin = (product_info.get('Place of Origin') or '')[:100]

        gallery = [g for g in (prod.get('gallery_local') or []) if isinstance(g, str)]
        description_imgs = [g for g in (prod.get('description_images_local') or []) if isinstance(g, str)]

        cover = ''
        if gallery:
            cover = _localize_media_path(gallery[0], absolute_base)
        elif prod.get('image'):
            cover = _localize_media_path(prod.get('image'), absolute_base)

        video_url = _localize_media_path(prod.get('video_local'), absolute_base)
        video_cover_url = _localize_media_path(prod.get('video_poster_local'), absolute_base)

        attributes = _merge_attributes(detail, prod.get('properties'))

        slug = _build_unique_slug(name, pid)

        defaults = {
            'category': category,
            'sku': sku,
            'name': name[:500],
            'summary': _summary_text(prod),
            'description': _description_text(prod),
            'cover_image_url': cover,
            'video_url': video_url,
            'video_cover_url': video_cover_url,
            'video_duration_seconds': int(prod.get('video_duration') or 0) or 0,
            'video_width': int(prod.get('video_width') or 0) or 0,
            'video_height': int(prod.get('video_height') or 0) or 0,
            'attributes': attributes,
            'origin_country': origin,
            'source_url': (prod.get('_detail_url') or prod.get('url') or '')[:800],
            'external_id': pid,
            'status': Product.Status.ACTIVE,
            'sort_order': sort_order if sort_order < 65535 else 65535,
        }

        # 同分类下 SKU 可能因爬虫重复（不同 pid 共用 Model Number）冲突；
        # 命中唯一约束时把 pid 附加到 SKU 保证落库成功。
        try:
            with transaction.atomic():
                product, created = Product.objects.update_or_create(
                    slug=slug,
                    defaults=defaults,
                )
        except IntegrityError as exc:
            if 'uniq_product_category_sku' not in str(exc):
                raise
            defaults['sku'] = f'{defaults["sku"][:150]}-{pid}'[:160]
            with transaction.atomic():
                product, created = Product.objects.update_or_create(
                    slug=slug,
                    defaults=defaults,
                )
        stats['products_created' if created else 'products_updated'] += 1

        if reset_images or created:
            deleted, _ = ProductImage.all_objects.filter(product=product).delete()
            stats['images_deleted'] += int(deleted or 0)
            self._create_image_rows(
                product,
                gallery,
                description_imgs,
                absolute_base=absolute_base,
                stats=stats,
            )

    def _create_image_rows(
        self,
        product: Product,
        gallery: list[str],
        description_imgs: list[str],
        *,
        absolute_base: str,
        stats: dict[str, int],
    ) -> None:
        rows: list[ProductImage] = []
        seen: set[str] = set()
        order = 0
        # gallery 优先；首张作为 primary
        for raw in gallery:
            url = _localize_media_path(raw, absolute_base)
            if not url or url in seen:
                continue
            seen.add(url)
            order += 10
            rows.append(ProductImage(
                product=product,
                image_url=url,
                alt_text=product.name[:255],
                sort_order=order,
                is_primary=(order == 10),
            ))
        # 描述区图片：补充展示
        for raw in description_imgs:
            url = _localize_media_path(raw, absolute_base)
            if not url or url in seen:
                continue
            seen.add(url)
            order += 10
            rows.append(ProductImage(
                product=product,
                image_url=url,
                alt_text=product.name[:255],
                sort_order=order,
                is_primary=False,
            ))
        if rows:
            ProductImage.objects.bulk_create(rows)
            stats['images_created'] += len(rows)
