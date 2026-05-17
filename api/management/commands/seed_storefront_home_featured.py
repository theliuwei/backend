"""
为独立站首页「精选核心产品」区块写入真实商品数据。

数据流：
    /api/v1/public/independent-site/<code>/home/
        └── featured_products           ← api_tenantsitefeaturedcard + card_badge（本命令写入）
        └── home_spotlight_products     ← api_tenantsitehomespotlight（仍可单独维护）

首页 ``HomeLanding`` 精选区块优先使用 ``featured_products``；无数据时再回落主推与 i18n 占位。
只要 featured 表有可见行，访客即看到站内真实 SKU（无合作商的导入商品也可用）。

用法（在 backend 目录、已激活 venv）::

    # 默认 5 张精选卡片（与首页「了解更多」占位 6 格里 5 品 + 入口一致）；可选 HOT/NEW 角标
    python manage.py seed_storefront_home_featured

    # 指定数量 & 租户
    python manage.py seed_storefront_home_featured --tenant nanjing-pengyaoze --featured-count 5

    # 同时维护首页主推 spotlight（按需）
    python manage.py seed_storefront_home_featured --count 5

    # 只写 spotlight，不写 featured
    python manage.py seed_storefront_home_featured --no-featured

    # 重新选片：先清掉旧的 spotlight / featured 行再重建
    python manage.py seed_storefront_home_featured --reset

幂等：按 (site, sort_order) 主键 update_or_create。
"""

from __future__ import annotations

from typing import Iterable

from django.core.management.base import BaseCommand, CommandError
from django_tenants.utils import schema_context

from api.models import TenantSite, TenantSiteFeaturedCard, TenantSiteHomeSpotlight
from products.models import Product
from tenant_registry.models import Tenant

CARD_BADGE_BY_INDEX: dict[int, str] = {
    0: 'hot',
    1: 'new',
}


def _pick_products_by_brand(count: int) -> list[Product]:
    """优先按品牌均匀挑选，保证首页视觉多样：每个 brand 第一件优质商品。"""
    qs = (
        Product.objects.filter(status=Product.Status.ACTIVE, is_deleted=False)
        .exclude(cover_image_url='')
        .select_related('category', 'category__brand')
        .order_by('category__brand__name', 'sort_order', 'id')
    )

    seen_brand_ids: set[int] = set()
    picked: list[Product] = []
    # 第一轮：每个品牌挑 1 件
    for prod in qs.iterator():
        brand_id = prod.category.brand_id
        if brand_id in seen_brand_ids:
            continue
        seen_brand_ids.add(brand_id)
        picked.append(prod)
        if len(picked) >= count:
            return picked

    # 不够则用剩余商品补齐
    if len(picked) < count:
        picked_ids = {p.id for p in picked}
        for prod in qs.iterator():
            if prod.id in picked_ids:
                continue
            picked.append(prod)
            if len(picked) >= count:
                break

    return picked


class Command(BaseCommand):
    help = '将真实商品写入独立站首页精选区块（TenantSiteHomeSpotlight / TenantSiteFeaturedCard）。'

    def add_arguments(self, parser):
        parser.add_argument('--tenant', default='nanjing-pengyaoze',
                            help='目标租户 code（默认 nanjing-pengyaoze）。')
        parser.add_argument('--count', type=int, default=5,
                            help='spotlight 槽位数量（首页常见 5 个，默认 5）。')
        parser.add_argument('--featured-count', type=int, default=5,
                            help='精选卡片槽位数（Landing 常为 5，默认 5）。')
        parser.add_argument('--no-featured', action='store_true',
                            help='只写 spotlight，不写 featured。')
        parser.add_argument('--reset', action='store_true',
                            help='先清空已存在的 spotlight / featured 行，再重建。')

    def handle(self, *args, **opts):
        tenant_code: str = opts['tenant']
        count: int = max(1, int(opts['count']))
        featured_count: int = max(1, int(opts['featured_count']))
        write_featured: bool = not bool(opts.get('no_featured'))
        reset: bool = bool(opts.get('reset'))

        tenant = Tenant.objects.filter(code=tenant_code, is_deleted=False, is_active=True).first()
        if tenant is None:
            raise CommandError(f'租户 code={tenant_code} 未找到或未启用。')

        self.stdout.write(self.style.MIGRATE_HEADING(
            f'>>> 首页精选：tenant={tenant.code} (schema={tenant.schema_name})，'
            f'spotlight={count}，featured={"-" if not write_featured else featured_count}，reset={reset}',
        ))

        with schema_context(tenant.schema_name):
            site = TenantSite.objects.filter(is_deleted=False).order_by('id').first()
            if site is None:
                raise CommandError(
                    f'租户 {tenant.code} 下未配置 TenantSite，请先执行 seed_pengyaoze_independent_site_demo 或在管理后台配置。',
                )
            self.stdout.write(f'  · site_id={site.id} ({site.site_name or site.domain})')

            picked = _pick_products_by_brand(max(count, featured_count if write_featured else count))
            if not picked:
                raise CommandError('当前 schema 没有任何上架商品，先执行 import_spider_products 导入产品。')

            self._write_spotlight(site, picked[:count], reset=reset)
            if write_featured:
                self._write_featured(site, picked[:featured_count], reset=reset)

        self.stdout.write(self.style.SUCCESS('\n完成。刷新独立站首页即可在「精选核心产品」中看到 api featured_products 对应数据。'))

    # ---------- 写入 ----------

    def _write_spotlight(self, site: TenantSite, products: Iterable[Product], *, reset: bool) -> None:
        if reset:
            removed = TenantSiteHomeSpotlight.objects.filter(site=site).delete()
            self.stdout.write(f'  · 清空旧 spotlight 行 {removed} 条')

        for idx, prod in enumerate(products):
            obj, created = TenantSiteHomeSpotlight.objects.update_or_create(
                site=site,
                sort_order=idx,
                defaults={
                    'product': prod,
                    'spotlight_image_url': '',          # 留空 → 走 product.cover_image_url
                    'spotlight_display_name': '',       # 留空 → 走 product.localized_name
                    'supplier_page_url': '',            # 留空 → 卡片走站内详情链接
                    'is_visible': True,
                    'is_deleted': False,
                },
            )
            self.stdout.write(self.style.SUCCESS(
                f'  · spotlight[{idx}] {"+" if created else "~"} {prod.slug[:64]}',
            ))

    def _write_featured(self, site: TenantSite, products: Iterable[Product], *, reset: bool) -> None:
        if reset:
            removed = TenantSiteFeaturedCard.objects.filter(site=site).delete()
            self.stdout.write(f'  · 清空旧 featured 行 {removed} 条')

        for idx, prod in enumerate(products):
            badge = CARD_BADGE_BY_INDEX.get(idx, '')
            obj, created = TenantSiteFeaturedCard.objects.update_or_create(
                site=site,
                sort_order=idx,
                defaults={
                    'product': prod,
                    'card_image_url': '',
                    'card_title': '',
                    'card_summary': '',
                    'card_badge': badge,
                    'product_detail_url': '',
                    'is_visible': True,
                    'is_deleted': False,
                },
            )
            self.stdout.write(self.style.SUCCESS(
                f'  · featured[{idx}] {"+" if created else "~"} {prod.slug[:64]}',
            ))
