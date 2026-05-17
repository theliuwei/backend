"""
一键写入前台/管理端联调用的演示数据（租户 + 账号 + 多 schema 产品 + 客户 + 菜单 + 询盘/报价/订单）。

用法（在 backend 目录、已激活 venv）::

    python manage.py seed_frontend_demo

可选：同时写入「南京鹏耀泽」独立站大块演示（较慢）::

    python manage.py seed_frontend_demo --with-pengyaoze-site
"""

from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = '一键 seed：公司、测试账号、全 schema 产品、客户、侧栏菜单、询盘/报价/订单。'

    def add_arguments(self, parser):
        parser.add_argument(
            '--with-pengyaoze-site',
            action='store_true',
            help='额外执行 seed_pengyaoze_independent_site_demo（独立站导航/轮播等，耗时长）。',
        )

    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING('>>> 租户与公司登记 seed_mock_companies'))
        call_command('seed_mock_companies')

        self.stdout.write(self.style.MIGRATE_HEADING('>>> 租户测试账号与 RBAC seed_mock_partner_accounts'))
        call_command('seed_mock_partner_accounts')

        self.stdout.write(self.style.MIGRATE_HEADING('>>> 全 schema 产品 seed_mock_products --all-tenant-schemas'))
        call_command('seed_mock_products', '--all-tenant-schemas')

        self.stdout.write(self.style.MIGRATE_HEADING('>>> 客户 seed_mock_customers'))
        call_command('seed_mock_customers')

        self.stdout.write(self.style.MIGRATE_HEADING('>>> 后台导航 seed_nav_menu --all-schemas'))
        call_command('seed_nav_menu', '--all-schemas')

        self.stdout.write(self.style.MIGRATE_HEADING('>>> 询盘 / 报价 / 订单 seed_mock_crm_orders'))
        call_command('seed_mock_crm_orders')

        if options.get('with_pengyaoze_site'):
            self.stdout.write(self.style.MIGRATE_HEADING('>>> 独立站演示 seed_pengyaoze_independent_site_demo'))
            call_command('seed_pengyaoze_independent_site_demo')

        self.stdout.write(
            self.style.SUCCESS(
                '\n演示数据已就绪。登录：租户子域如 http://ningbo_huaxin_export.localhost:8000/admin/ '
                '或前端配置的同域名；测试密码见 seed_mock_partner_accounts（默认 Achievers@123456）。'
            )
        )
