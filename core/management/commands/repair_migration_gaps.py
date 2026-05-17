"""
一次性修复「子迁移已记入 django_migrations、同 app 父迁移未记」的典型残留
（tenant 列先加后删：不能对当前库再跑父迁移 DDL，只补记父迁移行）。

涵盖：menus / brands / company；租户内若已有 ``customers_customer`` 表但未记 ``customers.0001_initial``
（常见于旧 api.Customer 拆出后），会补记该迁移；并调用 products 链式修复。

用法（多租户，建库或恢复库后 migrate 报 InconsistentMigrationHistory 时）：
  python manage.py repair_migration_gaps --all-schemas
  python manage.py migrate_schemas --shared --noinput
  python manage.py migrate_schemas --noinput

若报表已存在类错误（新表名 ``customers_customer``，旧库可能为 ``Customer``），可先执行本命令再迁；或直接：
  python manage.py migrate_schemas --fake-initial --noinput
"""

from __future__ import annotations

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.utils.translation import gettext as get_
from django_tenants.utils import get_public_schema_name, schema_context

from customers.models import Customer
from tenant_registry.models import Tenant

# (parent, child)：child 已应用且 parent 未应用时，仅 record_applied(parent)
FAKE_PARENT_WHEN_CHILD_APPLIED: list[tuple[tuple[str, str], tuple[str, str]]] = [
    (
        ('menus', '0003_navmenuitem_tenant'),
        ('menus', '0004_remove_navmenuitem_tenant'),
    ),
    (
        ('brands', '0003_brand_tenant_and_slug_constraints'),
        ('brands', '0004_remove_brand_tenant'),
    ),
    (('company', '0003_add_tenant_fk'), ('company', '0004_remove_company_tenant')),
]


CUSTOMERS_0001 = ('customers', '0001_initial')


def _pg_relation_exists(schema: str, relname: str) -> bool:
    if connection.vendor != 'postgresql':
        return False
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT 1
            FROM pg_catalog.pg_class cl
            JOIN pg_catalog.pg_namespace n ON n.oid = cl.relnamespace
            WHERE n.nspname = %s
              AND cl.relkind IN ('r', 'p')
              AND lower(cl.relname) = lower(%s)
            LIMIT 1
            """,
            [schema, relname],
        )
        return cursor.fetchone() is not None


def _repair_customers_0001_if_customer_table_exists(*, dry_run: bool) -> list[tuple[str, str]]:
    """表已存在但 django_migrations 漏记 customers.0001 时补记（不跑 CREATE TABLE）。"""
    recorder = MigrationRecorder(connection)
    if not recorder.has_table():
        return []
    applied = recorder.applied_migrations()
    if CUSTOMERS_0001 in applied:
        return []
    schema = connection.schema_name
    if not _pg_relation_exists(schema, Customer._meta.db_table):
        return []
    if dry_run:
        return [CUSTOMERS_0001]
    recorder.record_applied(CUSTOMERS_0001[0], CUSTOMERS_0001[1])
    return [CUSTOMERS_0001]


def _repair_fake_parents(*, dry_run: bool) -> list[tuple[str, str]]:
    recorder = MigrationRecorder(connection)
    if not recorder.has_table():
        return []
    applied = recorder.applied_migrations()
    done: list[tuple[str, str]] = []
    for parent, child in FAKE_PARENT_WHEN_CHILD_APPLIED:
        if child not in applied or parent in applied:
            continue
        done.append(parent)
        if not dry_run:
            recorder.record_applied(parent[0], parent[1])
    return done


class Command(BaseCommand):
    help = get_(
        'Repair migration history gaps: menus/brands/company parents, products chain, '
        'customers.0001 when Customer table already exists (PostgreSQL).'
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
            help=get_('Print actions only.'),
        )
        parser.add_argument(
            '--skip-products-ddl',
            action='store_true',
            dest='skip_products_ddl',
            help=get_('Pass --skip-ddl to repair_products_migration_chain.'),
        )

    def handle(self, *args, **options):
        dry_run: bool = options['dry_run']
        skip_products_ddl: bool = options['skip_products_ddl']
        all_schemas: bool = options['all_schemas']

        def one_schema():
            schema = connection.schema_name
            for parent in _repair_fake_parents(dry_run=dry_run):
                label = (
                    get_('[%(schema)s] would record %(app)s.%(name)s')
                    if dry_run
                    else get_('[%(schema)s] recorded %(app)s.%(name)s')
                )
                msg = label % {
                    'schema': schema,
                    'app': parent[0],
                    'name': parent[1],
                }
                self.stdout.write(
                    self.style.WARNING(msg) if dry_run else self.style.SUCCESS(msg)
                )
            for key in _repair_customers_0001_if_customer_table_exists(dry_run=dry_run):
                label = (
                    get_('[%(schema)s] would record %(app)s.%(name)s (Customer table exists)')
                    if dry_run
                    else get_(
                        '[%(schema)s] recorded %(app)s.%(name)s (Customer table already existed)'
                    )
                )
                msg = label % {'schema': schema, 'app': key[0], 'name': key[1]}
                self.stdout.write(
                    self.style.WARNING(msg) if dry_run else self.style.SUCCESS(msg)
                )

        if all_schemas:
            with schema_context(get_public_schema_name()):
                tenant_schemas = list(
                    Tenant.objects.filter(is_deleted=False).values_list(
                        'schema_name', flat=True
                    )
                )
            names = [get_public_schema_name(), *tenant_schemas]
            for schema in names:
                self.stdout.write(self.style.MIGRATE_HEADING(f'\n=== schema={schema} ==='))
                with schema_context(schema):
                    one_schema()
                    call_command(
                        'repair_products_migration_chain',
                        dry_run=dry_run,
                        skip_ddl=skip_products_ddl,
                        verbosity=1,
                    )
        else:
            one_schema()
            call_command(
                'repair_products_migration_chain',
                dry_run=dry_run,
                skip_ddl=skip_products_ddl,
                verbosity=1,
            )

        if not dry_run:
            self.stdout.write(
                self.style.SUCCESS(
                    get_(
                        '\nNext: migrate_schemas --shared --noinput; migrate_schemas --noinput '
                        '(or add --fake-initial if tables already exist). '
                        'repair_users_0005_dependencies if still inconsistent.'
                    )
                )
            )
