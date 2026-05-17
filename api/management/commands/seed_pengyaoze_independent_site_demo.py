"""
将独立站相关演示数据统一挂到租户「南京鹏耀泽商贸有限公司」（tenant code: nanjing-pengyaoze）：
基础配置 TenantSite、合作商 TenantPartnerCompany、按合作商归集的类目与产品、页脚/顶部导航菜单。
可重复执行（幂等按关键字段 update_or_create）。默认语言为 zh-hans 时会额外写入一套 language=en 的顶栏/页脚英文菜单。
"""

from django.core.management import call_command
from django.core.management.base import BaseCommand

from api.models import (
    TenantPartnerCompany,
    TenantSite,
    TenantSiteHeroSlide,
    TenantSiteHomeSpotlight,
    TenantSiteNavItem,
    TenantSiteNavItemTranslation,
)
from api.serializers import _normalize_language_code
from brands.models import Brand
from products.models import Product, ProductCategory
from django_tenants.utils import schema_context
from tenant_registry.models import Tenant

TENANT_CODE = 'nanjing-pengyaoze'
TENANT_NAME = '南京鹏耀泽商贸有限公司'
# TenantSite.domain：与 django_tenants.Domain 中公网主入口一致（公网带 www）。
TENANT_SITE_CANON_DOMAIN = 'www.bhsupplier.com'
TENANT_SITE_LEGACY_DOMAIN = 'pengyaoze-trade-demo.example.com'

# 真实联系信息（用于 TenantSite 联系字段以及 footer 「邮件」入口的 mailto:）。
CONTACT_ADDRESS = '中国（江苏）自由贸易试验区南京片区望江路5号3号楼3楼X-124'
CONTACT_PHONE = '13222790196'
CONTACT_EMAIL = 'yumizhang0723@gmail.com'

# via.placeholder.com 在部分网络下会连接失败，改用 placehold.co（同等用途的占位图）
MEDIA_PLACEHOLDER_COVER = 'https://placehold.co/800x450/eaeaea/666666/png?text=Product'
MEDIA_PLACEHOLDER_VIDEO = 'https://www.youtube.com/watch?v=dQw4w9WgXcQ'


def _seed_nav_i18n(nav_item: TenantSiteNavItem, zh_title: str, en_title: str) -> None:
    TenantSiteNavItemTranslation.objects.update_or_create(
        nav_item=nav_item,
        language='zh-hans',
        defaults={'title': zh_title, 'subtitle': ''},
    )
    TenantSiteNavItemTranslation.objects.update_or_create(
        nav_item=nav_item,
        language='en',
        defaults={'title': en_title, 'subtitle': ''},
    )


# 合作商名称须与 seed_mock_partner_companies.PARTNER_COMPANIES 中的 name 完全一致（便于查找 FK）
DEMO_COLUMNS = [
    {
        'partner_name': 'ALLEN BRADLEY PLC Products',
        'brand_slug': 'allen-bradley',
        'category_display_name': 'ALLEN BRADLEY PLC',
        'products': [
            {
                'sku': '1756-L83E',
                'name': 'Allen Bradley 1756-L83E ControlLogix Controller',
                'slug': 'pyz-ab-1756-l83e',
                'summary': 'ControlLogix 5580 控制器，内置 EtherNet/IP。',
            },
            {
                'sku': '1756-IF16',
                'name': 'Allen Bradley 1756-IF16 Analog Input Module',
                'slug': 'pyz-ab-1756-if16',
                'summary': 'ControlLogix 16 通道模拟量输入模块。',
            },
            {
                'sku': '25B-D010N104',
                'name': 'Allen Bradley PowerFlex 525 AC Drive 5.5kW',
                'slug': 'pyz-ab-25b-d010n104',
                'summary': 'PowerFlex 525 紧凑型交流变频器。',
            },
        ],
    },
    {
        'partner_name': 'Endress+Hauser Instruments',
        'brand_slug': 'siemens',
        'category_display_name': 'Endress+Hauser Instruments',
        'products': [
            {
                'sku': 'EH-CPS12D-7PA21',
                'name': 'CPS12D-7PA21 Endress+Hauser Digital ORP Sensor',
                'slug': 'pyz-eh-cps12d',
                'summary': '数字 ORP 传感器，适用于过程水体监测。',
            },
            {
                'sku': 'EH-COM223-DX0005',
                'name': 'Endress+Hauser COM223-DX0005 Dissolved Oxygen Transmitter',
                'slug': 'pyz-eh-com223',
                'summary': '溶解氧变送器，工业过程分析。',
            },
            {
                'sku': 'EH-FMU90-R11CA131AA3A',
                'name': 'Endress+Hauser Prosonic S FMU90 Ultrasonic Measurement',
                'slug': 'pyz-eh-fmu90',
                'summary': '超声波物位/流量测量仪表。',
            },
        ],
    },
    {
        'partner_name': 'MTL Instruments',
        'brand_slug': 'schneider-electric',
        'category_display_name': 'MTL Instruments',
        'products': [
            {
                'sku': 'MTL-4600-GEN',
                'name': 'MTL4600 Series Isolating Interfaces',
                'slug': 'pyz-mtl-4600',
                'summary': '隔离式接口与安全栅系列产品。',
            },
            {
                'sku': 'MTL7715+',
                'name': 'MTL7715+ DIN-Rail Mounting Safety Barriers',
                'slug': 'pyz-mtl-7715',
                'summary': '导轨安装安全栅。',
            },
            {
                'sku': 'MTL5541',
                'name': 'MTL5541 Repeater Power Supply Safety Barrier',
                'slug': 'pyz-mtl-5541',
                'summary': '中继供电型安全栅。',
            },
        ],
    },
    {
        'partner_name': 'PEPPERL FUCHS Isolated Barrier',
        'brand_slug': 'allen-bradley',
        'category_display_name': 'PEPPERL FUCHS Isolated Barrier',
        'products': [
            {
                'sku': 'P+F-KFD2-SR2-EX2',
                'name': 'Pepperl+Fuchs KFD2-SR2-EX2.W Switch Amplifier Barrier',
                'slug': 'pyz-pf-kfd2-sr2',
                'summary': '双通道开关量隔离栅。',
            },
            {
                'sku': 'P+F-NBNBO-U4-A2',
                'name': 'PEPPERL FUCHS NBNBO-U4-A2 Proximity Sensor',
                'slug': 'pyz-pf-nbnbo',
                'summary': '坚固型接近开关。',
            },
            {
                'sku': 'P+F-NBN30-U4-A2',
                'name': 'Pepperl Fuchs NBN30-U4-A2 Inductive Sensor',
                'slug': 'pyz-pf-nbn30',
                'summary': 'PA 感应面电感式传感器。',
            },
        ],
    },
]


class Command(BaseCommand):
    help = '独立站演示数据：关联南京鹏耀泽商贸有限公司（站点、合作商、类目、产品、导航）。'

    def handle(self, *args, **options):
        call_command('seed_mock_companies')
        call_command('seed_mock_products')
        call_command(
            'seed_mock_partner_companies',
            '--tenant-code',
            TENANT_CODE,
            '--tenant-name',
            TENANT_NAME,
        )

        tenant = Tenant.objects.filter(code=TENANT_CODE, is_deleted=False).first()
        if tenant is None:
            self.stderr.write(self.style.ERROR(f'Tenant not found: {TENANT_CODE}'))
            return

        with schema_context(tenant.schema_name):
            # 旧演示域名仅在尚无 canonical 行时改名合并，避免与已有 www 主站行冲突。
            if TenantSite.objects.filter(domain=TENANT_SITE_LEGACY_DOMAIN).exists() and not TenantSite.objects.filter(
                domain=TENANT_SITE_CANON_DOMAIN,
            ).exists():
                TenantSite.objects.filter(domain=TENANT_SITE_LEGACY_DOMAIN).update(
                    domain=TENANT_SITE_CANON_DOMAIN,
                )

            site, site_created = TenantSite.objects.update_or_create(
                domain=TENANT_SITE_CANON_DOMAIN,
                defaults={
                    'site_name': TENANT_NAME,
                    'logo_url': '',
                    'default_language': 'zh-hans',
                    'default_currency': 'USD',
                    'footer_privacy_policy_url': '',
                    'footer_tagline': 'China Good Quality Industrial Automation Supplier.',
                    'footer_copyright': f'© 2024–2026 {TENANT_NAME}. All Rights Reserved.',
                    'contact_address': CONTACT_ADDRESS,
                    'contact_phone': CONTACT_PHONE,
                    'contact_email': CONTACT_EMAIL,
                    'is_active': True,
                },
            )
            self.stdout.write(
                self.style.SUCCESS(
                    f'{"创建" if site_created else "更新"} TenantSite: {site.site_name or site.domain} (tenant={tenant.name})'
                )
            )

            product_rows = []
            for col_index, col in enumerate(DEMO_COLUMNS):
                pc = TenantPartnerCompany.objects.filter(name=col['partner_name']).first()
                if pc is None:
                    self.stderr.write(
                        self.style.WARNING(f'Skip column: partner company not found → {col["partner_name"]}')
                    )
                    continue

                brand = Brand.objects.filter(slug=col['brand_slug']).first()
                if brand is None:
                    self.stderr.write(self.style.WARNING(f'Skip column: brand missing → {col["brand_slug"]}'))
                    continue

                cat_slug = f'nanjing-pyz-{pc.id}-catalog'
                category, cat_created = ProductCategory.objects.update_or_create(
                    partner_company=pc,
                    brand=brand,
                    slug=cat_slug,
                    defaults={
                        'name': col['category_display_name'],
                        'description': f'{pc.name} — 独立站演示类目（南京鹏耀泽）。',
                        'sort_order': (col_index + 1) * 10,
                        'is_active': True,
                        'external_slug': '',
                    },
                )
                self.stdout.write(
                    self.style.SUCCESS(
                        f'{"创建" if cat_created else "更新"} 类目: {category.name} (partner={pc.name})'
                    )
                )

                for pi, pdef in enumerate(col['products'], start=1):
                    prod, p_created = Product.objects.update_or_create(
                        slug=pdef['slug'],
                        defaults={
                            'category': category,
                            'partner_company': pc,
                            'sku': pdef['sku'],
                            'name': pdef['name'],
                            'summary': pdef['summary'],
                            'description': pdef['summary'],
                            'cover_image_url': MEDIA_PLACEHOLDER_COVER,
                            'video_url': MEDIA_PLACEHOLDER_VIDEO,
                            'attributes': {'demo_column': col['partner_name']},
                            'origin_country': 'China',
                            'source_url': '',
                            'external_id': f'PYZ-{pdef["sku"]}',
                            'status': Product.Status.ACTIVE,
                            'sort_order': pi * 10,
                        },
                    )
                    product_rows.append((pc, category, prod))
                    self.stdout.write(
                        self.style.SUCCESS(f'{"创建" if p_created else "更新"} 产品: {prod.name} ({pc.short_name})')
                    )

            self._seed_home_spotlight(site, product_rows)
            self._seed_hero_slides(site)
            self._seed_navigation(site, tenant.name, product_rows)
            self.stdout.write(self.style.NOTICE('完成。登录租户管理员账号可查看独立站各菜单（若已 seed_mock_partner_accounts）。'))

    def _seed_hero_slides(self, site: TenantSite) -> None:
        """首页轮播：中英文各三条，图片均来自 Achievers 官网素材。"""
        img_mtl = 'https://www.achievers-automation.com/photo/cl166557890-mtl_instruments.jpg'
        img_eh = 'https://www.achievers-automation.com/photo/cl166562523-endress_hauser_instruments.jpg'
        img_pf = 'https://www.achievers-automation.com/photo/cl166571277-pepperl_fuchs_isolated_barrier.jpg'
        pairs = [
            (
                'zh-hans',
                [
                    (0, 'MTL 仪表', '工业安全栅与隔离接口', '/products', img_mtl),
                    (10, 'Endress+Hauser 仪表', '过程测量与自动化', '/products', img_eh),
                    (20, 'Pepperl+Fuchs 隔离栅', '本安与隔离式接口', '/products', img_pf),
                ],
            ),
            (
                'en',
                [
                    (0, 'MTL Instruments', 'Isolators and safety interfaces', '/products', img_mtl),
                    (10, 'Endress+Hauser Instruments', 'Process measurement and automation', '/products', img_eh),
                    (20, 'Pepperl+Fuchs Isolated Barrier', 'Intrinsic safety barriers', '/products', img_pf),
                ],
            ),
        ]
        for lang, rows in pairs:
            for order, title, subtitle, link, image_url in rows:
                slide, created = TenantSiteHeroSlide.objects.update_or_create(
                    site=site,
                    language=lang,
                    sort_order=order,
                    defaults={
                        'image_url': image_url,
                        'title': title,
                        'subtitle': subtitle,
                        'link_url': link,
                        'open_in_new_tab': False,
                        'is_visible': True,
                        'is_deleted': False,
                    },
                )
                self.stdout.write(
                    self.style.SUCCESS(
                        f'{"创建" if created else "更新"} 首页轮播: lang={lang} sort={order} id={slide.id}'
                    )
                )

    def _seed_home_spotlight(self, site: TenantSite, product_rows: list) -> None:
        """首页 5 个主推商品槽位（演示取前五个不重复产品）。"""
        seen: set[int] = set()
        uniq = []
        for _pc, _cat, prod in product_rows:
            if prod.id in seen:
                continue
            seen.add(prod.id)
            uniq.append(prod)
            if len(uniq) >= 5:
                break
        for i, prod in enumerate(uniq):
            _, created = TenantSiteHomeSpotlight.objects.update_or_create(
                site=site,
                sort_order=i,
                defaults={
                    'product': prod,
                    'is_visible': True,
                    'is_deleted': False,
                },
            )
            self.stdout.write(self.style.SUCCESS(f'{"创建" if created else "更新"} 首页主推位: slot={i} product={prod.slug}'))

    def _seed_navigation(self, site: TenantSite, tenant_name: str, product_rows: list):
        """顶部简化导航 + 页脚（关于我们 / 合作商列 / 联系我们）。"""
        loc_h = TenantSiteNavItem.Location.HEADER
        loc_f = TenantSiteNavItem.Location.FOOTER
        nav_lang = _normalize_language_code(site.default_language or 'zh-hans')

        home_item, _ = TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=nav_lang,
            location=loc_h,
            parent=None,
            title='首页',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.HOME,
                'target_value': '',
                'sort_order': 0,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        _seed_nav_i18n(home_item, '首页', 'Home')
        prod_hub, _ = TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=nav_lang,
            location=loc_h,
            parent=None,
            title='产品中心',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                'target_value': '/products',
                'sort_order': 10,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        _seed_nav_i18n(prod_hub, '产品中心', 'Products')

        news_hdr, _ = TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=nav_lang,
            location=loc_h,
            parent=None,
            title='新闻资讯',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                'target_value': '/news',
                'sort_order': 20,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        _seed_nav_i18n(news_hdr, '新闻资讯', 'News')

        about_hdr, _ = TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=nav_lang,
            location=loc_h,
            parent=None,
            title='关于我们',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                'target_value': '/about',
                'sort_order': 25,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        _seed_nav_i18n(about_hdr, '关于我们', 'About Us')

        contact_hdr, _ = TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=nav_lang,
            location=loc_h,
            parent=None,
            title='联系我们',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                'target_value': '/contact',
                'sort_order': 35,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        _seed_nav_i18n(contact_hdr, '联系我们', 'Contact Us')

        portal_hdr, _ = TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=nav_lang,
            location=loc_h,
            parent=None,
            title='Achievers 门户',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.EXTERNAL_URL,
                'target_value': 'https://example.com/portal',
                'sort_order': 90,
                'is_visible': True,
                'open_in_new_tab': True,
                'icon': '',
                'partner_company': None,
            },
        )
        _seed_nav_i18n(portal_hdr, 'Achievers 门户', 'Achievers Portal')

        about, _ = TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=nav_lang,
            location=loc_f,
            parent=None,
            title='关于我们',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                'target_value': '/about',
                'sort_order': 0,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        _seed_nav_i18n(about, '关于我们', 'About Us')
        for sort_i, (subtitle_zh, subtitle_en, path) in enumerate(
            [
                ('公司简介', 'Company Profile', '/about'),
                ('工厂参观', 'Factory Tour', '/factory-tour'),
                ('质量控制', 'Quality Control', '/quality'),
            ],
            start=1,
        ):
            child_nav, _ = TenantSiteNavItem.objects.update_or_create(
                site=site,
                language=nav_lang,
                location=loc_f,
                parent=about,
                title=subtitle_zh,
                defaults={
                    'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                    'target_value': path,
                    'sort_order': sort_i * 10,
                    'is_visible': True,
                    'open_in_new_tab': False,
                    'icon': '',
                    'partner_company': None,
                },
            )
            _seed_nav_i18n(child_nav, subtitle_zh, subtitle_en)

        contact, _ = TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=nav_lang,
            location=loc_f,
            parent=None,
            title='联系我们',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                'target_value': '/contact',
                'sort_order': 900,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        _seed_nav_i18n(contact, '联系我们', 'Contact Us')
        for sort_i, (subtitle_zh, subtitle_en, target_type, target_value, new_tab) in enumerate(
            [
                ('联系我们', 'Contact Us', TenantSiteNavItem.TargetType.CUSTOM_PATH, '/contact', False),
                ('在线沟通', 'Live Chat', TenantSiteNavItem.TargetType.EXTERNAL_URL, 'https://example.com/chat', True),
                ('邮件', 'Email', TenantSiteNavItem.TargetType.EXTERNAL_URL, f'mailto:{CONTACT_EMAIL}', False),
                ('站点地图', 'Sitemap', TenantSiteNavItem.TargetType.CUSTOM_PATH, '/sitemap', False),
                ('移动站点', 'Mobile Site', TenantSiteNavItem.TargetType.CUSTOM_PATH, '/m', False),
            ],
            start=1,
        ):
            footer_nav, _ = TenantSiteNavItem.objects.update_or_create(
                site=site,
                language=nav_lang,
                location=loc_f,
                parent=contact,
                title=subtitle_zh,
                defaults={
                    'target_type': target_type,
                    'target_value': target_value,
                    'sort_order': sort_i * 10,
                    'is_visible': True,
                    'open_in_new_tab': new_tab,
                    'icon': 'MobileOutlined' if subtitle_zh == '移动站点' else '',
                    'partner_company': None,
                },
            )
            _seed_nav_i18n(footer_nav, subtitle_zh, subtitle_en)

        # 合作商产品列：父级绑定 partner_company，子级指向产品
        used_partners = []
        col_sort = 100
        for pc, category, _prod in product_rows:
            if pc in used_partners:
                continue
            used_partners.append(pc)
            parent, _ = TenantSiteNavItem.objects.update_or_create(
                site=site,
                language=nav_lang,
                location=loc_f,
                parent=None,
                title=pc.name,
                defaults={
                    'target_type': TenantSiteNavItem.TargetType.PRODUCT_CATEGORY,
                    'target_value': str(category.id),
                    'sort_order': col_sort,
                    'is_visible': True,
                    'open_in_new_tab': False,
                    'icon': '',
                    'partner_company': pc,
                },
            )
            _seed_nav_i18n(parent, pc.name, pc.name)
            col_sort += 10

            children = [(pr[2], pr[1]) for pr in product_rows if pr[0].id == pc.id]
            children.sort(key=lambda x: x[0].sort_order)
            for ci, (prod, _cat) in enumerate(children, start=1):
                title_cut = prod.name[:120]
                prod_nav, _ = TenantSiteNavItem.objects.update_or_create(
                    site=site,
                    language=nav_lang,
                    location=loc_f,
                    parent=parent,
                    title=title_cut,
                    defaults={
                        'target_type': TenantSiteNavItem.TargetType.PRODUCT,
                        'target_value': str(prod.id),
                        'sort_order': ci * 10,
                        'is_visible': True,
                        'open_in_new_tab': False,
                        'icon': '',
                        'partner_company': None,
                    },
                )
                _seed_nav_i18n(prod_nav, title_cut, title_cut)

        if nav_lang == 'zh-hans':
            self._seed_navigation_en(site, product_rows)

        self.stdout.write(self.style.SUCCESS(f'导航已写入：站点 id={site.id}（tenant={tenant_name}）'))

    def _seed_navigation_en(self, site: TenantSite, product_rows: list):
        """英文菜单树（language=en），与中文演示站点并行，供访客 en 语言直接渲染。"""
        loc_h = TenantSiteNavItem.Location.HEADER
        loc_f = TenantSiteNavItem.Location.FOOTER
        lang = 'en'

        TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=lang,
            location=loc_h,
            parent=None,
            title='Home',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.HOME,
                'target_value': '',
                'sort_order': 0,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=lang,
            location=loc_h,
            parent=None,
            title='Products',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                'target_value': '/products',
                'sort_order': 10,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=lang,
            location=loc_h,
            parent=None,
            title='News',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                'target_value': '/news',
                'sort_order': 20,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=lang,
            location=loc_h,
            parent=None,
            title='About Us',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                'target_value': '/about',
                'sort_order': 25,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=lang,
            location=loc_h,
            parent=None,
            title='Contact Us',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                'target_value': '/contact',
                'sort_order': 35,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=lang,
            location=loc_h,
            parent=None,
            title='Achievers Portal',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.EXTERNAL_URL,
                'target_value': 'https://example.com/portal',
                'sort_order': 90,
                'is_visible': True,
                'open_in_new_tab': True,
                'icon': '',
                'partner_company': None,
            },
        )

        about_f, _ = TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=lang,
            location=loc_f,
            parent=None,
            title='About Us',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                'target_value': '/about',
                'sort_order': 0,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        for sort_i, (subtitle_en, path) in enumerate(
            [
                ('Company Profile', '/about'),
                ('Factory Tour', '/factory-tour'),
                ('Quality Control', '/quality'),
            ],
            start=1,
        ):
            TenantSiteNavItem.objects.update_or_create(
                site=site,
                language=lang,
                location=loc_f,
                parent=about_f,
                title=subtitle_en,
                defaults={
                    'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                    'target_value': path,
                    'sort_order': sort_i * 10,
                    'is_visible': True,
                    'open_in_new_tab': False,
                    'icon': '',
                    'partner_company': None,
                },
            )

        contact_f, _ = TenantSiteNavItem.objects.update_or_create(
            site=site,
            language=lang,
            location=loc_f,
            parent=None,
            title='Contact Us',
            defaults={
                'target_type': TenantSiteNavItem.TargetType.CUSTOM_PATH,
                'target_value': '/contact',
                'sort_order': 900,
                'is_visible': True,
                'open_in_new_tab': False,
                'icon': '',
                'partner_company': None,
            },
        )
        for sort_i, (subtitle_en, target_type, target_value, new_tab) in enumerate(
            [
                ('Contact Us', TenantSiteNavItem.TargetType.CUSTOM_PATH, '/contact', False),
                ('Live Chat', TenantSiteNavItem.TargetType.EXTERNAL_URL, 'https://example.com/chat', True),
                ('Email', TenantSiteNavItem.TargetType.EXTERNAL_URL, f'mailto:{CONTACT_EMAIL}', False),
                ('Sitemap', TenantSiteNavItem.TargetType.CUSTOM_PATH, '/sitemap', False),
                ('Mobile Site', TenantSiteNavItem.TargetType.CUSTOM_PATH, '/m', False),
            ],
            start=1,
        ):
            TenantSiteNavItem.objects.update_or_create(
                site=site,
                language=lang,
                location=loc_f,
                parent=contact_f,
                title=subtitle_en,
                defaults={
                    'target_type': target_type,
                    'target_value': target_value,
                    'sort_order': sort_i * 10,
                    'is_visible': True,
                    'open_in_new_tab': new_tab,
                    'icon': 'MobileOutlined' if subtitle_en == 'Mobile Site' else '',
                    'partner_company': None,
                },
            )

        used_partners = []
        col_sort = 100
        for pc, category, _prod in product_rows:
            if pc in used_partners:
                continue
            used_partners.append(pc)
            parent, _ = TenantSiteNavItem.objects.update_or_create(
                site=site,
                language=lang,
                location=loc_f,
                parent=None,
                title=pc.name,
                defaults={
                    'target_type': TenantSiteNavItem.TargetType.PRODUCT_CATEGORY,
                    'target_value': str(category.id),
                    'sort_order': col_sort,
                    'is_visible': True,
                    'open_in_new_tab': False,
                    'icon': '',
                    'partner_company': pc,
                },
            )
            col_sort += 10

            children = [(pr[2], pr[1]) for pr in product_rows if pr[0].id == pc.id]
            children.sort(key=lambda x: x[0].sort_order)
            for ci, (prod, _cat) in enumerate(children, start=1):
                title_cut = prod.name[:120]
                TenantSiteNavItem.objects.update_or_create(
                    site=site,
                    language=lang,
                    location=loc_f,
                    parent=parent,
                    title=title_cut,
                    defaults={
                        'target_type': TenantSiteNavItem.TargetType.PRODUCT,
                        'target_value': str(prod.id),
                        'sort_order': ci * 10,
                        'is_visible': True,
                        'open_in_new_tab': False,
                        'icon': '',
                        'partner_company': None,
                    },
                )

        self.stdout.write(self.style.SUCCESS('  └─ 英文导航菜单（language=en）已同步写入'))
