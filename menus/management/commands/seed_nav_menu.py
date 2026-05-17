from django.core.management.base import BaseCommand
from django_tenants.utils import get_public_schema_name, schema_context

from menus.models import NavMenuItem
from tenant_registry.models import Tenant


class Command(BaseCommand):
    help = '写入默认后台导航菜单（树形；系统设置下含子菜单）。可选 --all-schemas 一次性写入 public + 全部租户 schema。'

    def add_arguments(self, parser):
        parser.add_argument(
            '--all-schemas',
            action='store_true',
            help='为 public 和所有 Tenant.schema_name 都写一遍菜单。',
        )

    def handle(self, *args, **options):
        if options.get('all_schemas'):
            schemas = [get_public_schema_name()]
            schemas.extend(
                Tenant.objects.filter(is_deleted=False).values_list('schema_name', flat=True)
            )
            for schema in schemas:
                self.stdout.write(self.style.MIGRATE_HEADING(f'\n=== 写入 schema={schema} ==='))
                with schema_context(schema):
                    self._seed_one_schema()
            return
        # 默认在当前 schema 执行（命令通常会在 public 跑；测试租户菜单需切换域名或加 --all-schemas）
        self._seed_one_schema()

    def _seed_one_schema(self):
        # 移除旧版「系统概览」叶子，当前菜单以明确业务模块为主。
        NavMenuItem.objects.filter(path='/admin/settings').delete()

        root_menus = [
            ('/admin', '工作台', 'DashboardOutlined', '', 0),
            ('/admin/companies', '公司管理', 'BankOutlined', 'tenants.view', 1),
            ('/admin/members', '成员管理', 'TeamOutlined', 'members.view', 2),
            ('/admin/products', '产品管理', 'ShoppingOutlined', 'products.view', 3),
            ('/admin/inquiries', '询盘管理', 'MessageOutlined', 'inquiries.view', 4),
            ('/admin/customers', '客户管理', 'ContactsOutlined', 'customers.view', 5),
            ('/admin/quotations', '报价管理', 'FileTextOutlined', 'quotations.view', 6),
        ]

        for path, title, icon, perm, sort in root_menus:
            obj, created = NavMenuItem.objects.update_or_create(
                parent=None,
                path=path,
                defaults={
                    'title': title,
                    'icon': icon,
                    'permission_code': perm,
                    'sort_order': sort,
                    'is_active': True,
                },
            )
            self.stdout.write(
                self.style.SUCCESS(
                    f'{"创建" if created else "更新"} 菜单: {obj.title} ({obj.path})'
                )
            )

        settings_root, c1 = NavMenuItem.objects.update_or_create(
            parent=None,
            title='系统设置',
            path='',
            defaults={
                'icon': 'SettingOutlined',
                'permission_code': 'users.view_rbac',
                'sort_order': 20,
                'is_active': True,
            },
        )
        self.stdout.write(
            self.style.SUCCESS(
                f'{"创建" if c1 else "更新"} 分组: {settings_root.title}（子菜单见下）'
            )
        )

        children = [
            (
                '/admin/settings/menus',
                '菜单管理',
                'MenuOutlined',
                'users.view_rbac',
                0,
            ),
            (
                '/admin/settings/roles',
                '角色管理',
                'TeamOutlined',
                'users.view_rbac',
                1,
            ),
            (
                '/admin/settings/users',
                '用户管理',
                'UserOutlined',
                'users.view_rbac',
                2,
            ),
            (
                '/admin/settings/approvals',
                '审批管理',
                'AuditOutlined',
                'users.approve_registrations',
                3,
            ),
            (
                '/admin/settings/vat',
                'VAT 税率',
                'PercentageOutlined',
                'vat.view',
                4,
            ),
            (
                '/admin/settings/consents',
                '同意记录',
                'SafetyCertificateOutlined',
                'consent.view',
                5,
            ),
        ]

        for path, title, icon, perm, sort in children:
            obj, created = NavMenuItem.objects.update_or_create(
                parent=settings_root,
                path=path,
                defaults={
                    'title': title,
                    'icon': icon,
                    'permission_code': perm,
                    'sort_order': sort,
                    'is_active': True,
                },
            )
            self.stdout.write(
                self.style.SUCCESS(
                    f'{"创建" if created else "更新"} 子菜单: {obj.title} ({obj.path})'
                )
            )

        site_root, site_created = NavMenuItem.objects.update_or_create(
            parent=None,
            title='独立站配置',
            path='',
            defaults={
                'icon': 'GlobalOutlined',
                'permission_code': 'site_config.view',
                'sort_order': 10,
                'is_active': True,
            },
        )
        self.stdout.write(
            self.style.SUCCESS(
                f'{"创建" if site_created else "更新"} 分组: {site_root.title}（子菜单见下）'
            )
        )

        site_children = [
            (
                '/admin/site/config',
                '基础配置',
                'SettingOutlined',
                'site_config.view',
                0,
            ),
            (
                '/admin/site/partners',
                '合作商管理',
                'TeamOutlined',
                'site_partner.view',
                1,
            ),
            (
                '/admin/site/categories',
                '类目管理',
                'FolderOutlined',
                'site_category.view',
                2,
            ),
            (
                '/admin/site/products',
                '产品管理',
                'ShoppingOutlined',
                'site_product.view',
                3,
            ),
            (
                '/admin/site/hero-carousel',
                '首页轮播',
                'PictureOutlined',
                'site_config.view',
                4,
            ),
            (
                '/admin/site/home-spotlight',
                '首页主推产品',
                'StarOutlined',
                'site_config.view',
                5,
            ),
            (
                '/admin/site/featured-cards',
                '首页精选产品',
                'FireOutlined',
                'site_config.view',
                6,
            ),
            (
                '/admin/site/partner-showcase-blocks',
                '产品页合作商区块',
                'AppstoreOutlined',
                'site_config.view',
                7,
            ),
            (
                '/admin/site/partner-showcase-items',
                '产品页合作商条目',
                'FileTextOutlined',
                'site_config.view',
                8,
            ),
            (
                '/admin/site/footer',
                '页脚模块',
                'LayoutOutlined',
                'site_config.view',
                9,
            ),
            (
                '/admin/site/nav-menus',
                '导航菜单',
                'MenuOutlined',
                'site_nav.view',
                10,
            ),
        ]

        for path, title, icon, perm, sort in site_children:
            obj, created = NavMenuItem.objects.update_or_create(
                parent=site_root,
                path=path,
                defaults={
                    'title': title,
                    'icon': icon,
                    'permission_code': perm,
                    'sort_order': sort,
                    'is_active': True,
                },
            )
            self.stdout.write(
                self.style.SUCCESS(
                    f'{"创建" if created else "更新"} 子菜单: {obj.title} ({obj.path})'
                )
            )

        self.stdout.write(
            self.style.NOTICE(
                '菜单已按「外贸 SaaS 后台」结构初始化；重复执行会更新，不会重复插入。'
            )
        )
