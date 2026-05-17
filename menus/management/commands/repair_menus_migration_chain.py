"""
修复 menus 在 django_migrations 中的顺序问题：
menus.0004_remove_navmenuitem_tenant 已记录，但 menus.0003_navmenuitem_tenant 未记录。

0003 会向 users.Tenant 添加外键；若 0004 已生效（tenant 列已删），绝不能对当前库再跑 0003 的 DDL。
此处仅补记 0003，使迁移历史与「已执行 0004」的表结构一致。

用法：
  python manage.py repair_menus_migration_chain --all-schemas
  python manage.py repair_menus_migration_chain --all-schemas --dry-run
"""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.utils.translation import gettext as get_
from django_tenants.utils import get_public_schema_name, schema_context

from tenant_registry.models import Tenant

M3 = ('menus', '0003_navmenuitem_tenant')
M4 = ('menus', '0004_remove_navmenuitem_tenant')


def repair_one_schema(*, dry_run: bool) -> list[tuple[str, str]]:
    recorder = MigrationRecorder(connection)
    if not recorder.has_table():
        raise CommandError(get_('django_migrations is missing.'))

    applied = recorder.applied_migrations()
    if M4 not in applied or M3 in applied:
        return []
    if dry_run:
        return [M3]
    recorder.record_applied(M3[0], M3[1])
    return [M3]


class Command(BaseCommand):
    help = get_(
        'Record menus.0003 when menus.0004 is already recorded (fake parent only; no DDL).'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--all-schemas',
            action='store_true',
            help=get_('public + every tenant schema'),
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help=get_('Do not write django_migrations.'),
        )

    def handle(self, *args, **options):
        dry_run: bool = options['dry_run']

        def run_schema():
            items = repair_one_schema(dry_run=dry_run)
            for app, name in items:
                label = (
                    get_('  would record %(app)s.%(name)s')
                    if dry_run
                    else get_('  recorded %(app)s.%(name)s')
                )
                msg = label % {'app': app, 'name': name}
                self.stdout.write(self.style.WARNING(msg) if dry_run else self.style.SUCCESS(msg))
            if not items:
                self.stdout.write(get_('  menus migration chain: no gaps.'))

        if options['all_schemas']:
            names = [get_public_schema_name()]
            names.extend(
                Tenant.objects.filter(is_deleted=False).values_list('schema_name', flat=True)
            )
            for schema in names:
                self.stdout.write(self.style.MIGRATE_HEADING(f'\n=== schema={schema} ==='))
                with schema_context(schema):
                    run_schema()
        else:
            run_schema()

        if not dry_run:
            self.stdout.write(
                self.style.SUCCESS(get_('\nDone. Next: python manage.py migrate_schemas'))
            )
