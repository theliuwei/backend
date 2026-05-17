"""
当 django_migrations 中已记录 users.0005_remove_tenant_primary_admin_and_more，
但其在 users.0005 中声明的依赖迁移未记录时，会触发 InconsistentMigrationHistory。

若当前 schema 下对应表的 tenant_id 已不存在（说明 DDL 已做过，只是漏记迁移），
本命令会补记这些依赖；否则报错并提示先回滚 users.0005 记录后再 migrate。

若曾对 products 只补记了 0010 而未补记 0009，请先执行：
  python manage.py repair_products_migration_chain --all-schemas

若报错 menus.0004 已应用但依赖 menus.0003 未应用，请先执行：
  python manage.py repair_menus_migration_chain --all-schemas

用法：
  python manage.py repair_users_0005_dependencies --all-schemas
  python manage.py repair_users_0005_dependencies --all-schemas --dry-run
"""

from __future__ import annotations

from dataclasses import dataclass

from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.utils.translation import gettext as _
from django_tenants.utils import get_public_schema_name, schema_context

from tenant_registry.models import Tenant

USERS_0005 = '0005_remove_tenant_primary_admin_and_more'

# users.0005 dependencies (excluding users.0004 — same app 线性前置).
# 每组：漏记时需校验「这些表」上不得仍有 tenant_id。
DEPENDENCIES: list[tuple[str, str, frozenset[str]]] = [
    ('api', '0018_alter_tenantpartnercompany_options_and_more', frozenset({
        'api_consentlog',
        'customers_customer',
        'api_inquiry',
        'api_quotation',
        'api_tenantsite',
        'api_tenantpartnercompany',
    })),
    ('menus', '0004_remove_navmenuitem_tenant', frozenset({'menus_navmenuitem'})),
    ('brands', '0004_remove_brand_tenant', frozenset({'brands_brand'})),
    ('company', '0004_remove_company_tenant', frozenset({
        'company_companyabout',
        'company_companycontact',
    })),
    ('products', '0010_remove_product_tenant', frozenset({
        'products_product',
        'products_productcategory',
    })),
]


def _tables_still_having_tenant_id(
    schema: str, expected_tables_lower: frozenset[str]
) -> list[str]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name
            FROM information_schema.columns
            WHERE table_schema = %s
              AND column_name = 'tenant_id'
            """,
            [schema],
        )
        hits: list[str] = []
        for (table_name,) in cursor.fetchall():
            if str(table_name).lower() in expected_tables_lower:
                hits.append(str(table_name))
        return hits


@dataclass(frozen=True)
class RepairResult:
    recorded: list[tuple[str, str]]
    skipped_ok: list[tuple[str, str]]
    skip_reason: str | None = None


def _repair_schema(dry_run: bool, *, require_users_0005: bool) -> RepairResult:
    recorder = MigrationRecorder(connection)
    if not recorder.has_table():
        raise CommandError(_('django_migrations is missing.'))

    applied = recorder.applied_migrations()
    if ('users', USERS_0005) not in applied:
        if require_users_0005:
            raise CommandError(
                _(
                    'users.%(u5)s is not applied on schema %(schema)s; nothing to repair.'
                )
                % {'u5': USERS_0005, 'schema': connection.schema_name}
            )
        return RepairResult(
            recorded=[],
            skipped_ok=[],
            skip_reason=(
                _('users.%(u5)s not applied; skip (expected for new tenant schemas).')
                % {'u5': USERS_0005}
            ),
        )

    recorded: list[tuple[str, str]] = []
    skipped_ok: list[tuple[str, str]] = []
    schema = connection.schema_name

    for app, migration_name, tables in DEPENDENCIES:
        key = (app, migration_name)
        if key in applied:
            skipped_ok.append(key)
            continue

        expected_lower = frozenset(t.lower() for t in tables)
        residual = _tables_still_having_tenant_id(schema, expected_lower)
        if residual:
            raise CommandError(
                _(
                    'Schema %(schema)s: %(app)s.%(name)s is not recorded, but tenant_id '
                    'still exists on %(tables)s. Delete the users.%(u5)s row from '
                    'django_migrations in this schema, then run migrate_schemas.'
                )
                % {
                    'schema': schema,
                    'app': app,
                    'name': migration_name,
                    'tables': residual,
                    'u5': USERS_0005,
                }
            )

        if dry_run:
            recorded.append(key)  # would record
            continue

        recorder.record_applied(app, migration_name)
        recorded.append(key)

    return RepairResult(recorded=recorded, skipped_ok=skipped_ok, skip_reason=None)


class Command(BaseCommand):
    help = _(
        'Record missing users.0005 dependency migrations when tenant columns are already removed.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--all-schemas',
            action='store_true',
            help=_('public + every tenant schema'),
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help=_('Do not write django_migrations.'),
        )

    def handle(self, *args, **options):
        dry_run: bool = options['dry_run']

        def run_one(require_u5: bool):
            res = _repair_schema(dry_run, require_users_0005=require_u5)
            if res.skip_reason:
                self.stdout.write(self.style.WARNING(f'  {res.skip_reason}'))
                return
            for app, name in res.skipped_ok:
                self.stdout.write(
                    self.style.SUCCESS(
                        _('  already recorded %(app)s.%(name)s') % {'app': app, 'name': name}
                    )
                )
            for app, name in res.recorded:
                if dry_run:
                    self.stdout.write(
                        self.style.WARNING(
                            _('  would record %(app)s.%(name)s') % {'app': app, 'name': name}
                        )
                    )
                else:
                    self.stdout.write(
                        self.style.SUCCESS(
                            _('  recorded %(app)s.%(name)s') % {'app': app, 'name': name}
                        )
                    )
            if not res.recorded and len(res.skipped_ok) == len(DEPENDENCIES):
                self.stdout.write(_('  all dependencies already consistent.'))

        if options['all_schemas']:
            names = [get_public_schema_name()]
            names.extend(
                Tenant.objects.filter(is_deleted=False).values_list('schema_name', flat=True)
            )
            for schema in names:
                self.stdout.write(self.style.MIGRATE_HEADING(f'\n=== schema={schema} ==='))
                with schema_context(schema):
                    run_one(require_u5=False)
            if not dry_run:
                self.stdout.write(
                    self.style.SUCCESS(_('\nDone. Next: python manage.py migrate_schemas'))
                )
            return

        run_one(require_u5=True)
        if not dry_run:
            self.stdout.write(
                self.style.SUCCESS(_('\nDone. Next: python manage.py migrate_schemas'))
            )
