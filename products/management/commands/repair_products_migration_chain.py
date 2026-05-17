"""
修复 products 应用在 django_migrations 中的「子迁移已记录、父迁移未记录」链
（例如 0010 已记、0009 未记）。

- 若 Product 已有 0009 的列（如 hs_code），只补记 django_migrations。
- 若 0010 的表结构已生效（Product / ProductCategory 无 tenant_id）但缺 0009 的列，
  默认会执行 `sqlmigrate products 0009` 的 DDL，再补记 0009（避免只造假记录导致 ORM 缺列）。

用法：
  python manage.py repair_products_migration_chain --all-schemas
  python manage.py repair_products_migration_chain --all-schemas --dry-run
  python manage.py repair_products_migration_chain --all-schemas --skip-ddl
    # 仅当库里已有 0009 对应列时使用；否则改用默认（会跑 DDL）。
"""

from __future__ import annotations

from io import StringIO

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.recorder import MigrationRecorder
from django.utils.translation import gettext as get_
from django_tenants.utils import get_public_schema_name, schema_context

from tenant_registry.models import Tenant

MIG_0007 = ('products', '0007_productcategory_partner_company')
MIG_0008 = ('products', '0008_tenant_scope_product_and_category')
MIG_0009 = ('products', '0009_product_trade_fields')
MIG_0010 = ('products', '0010_remove_product_tenant')


def _norm_key(node_or_key: object) -> tuple[str, str]:
    """Django migration graph uses Node objects in .parents; recorder uses (app, name) tuples."""
    if isinstance(node_or_key, tuple) and len(node_or_key) == 2:
        return (str(node_or_key[0]), str(node_or_key[1]))
    key = getattr(node_or_key, 'key', None)
    if isinstance(key, tuple) and len(key) == 2:
        return (str(key[0]), str(key[1]))
    raise TypeError(f'Expected migration key or Node, got {type(node_or_key)!r}')


def _column_exists(schema: str, table: str, column: str) -> bool:
    vendor = connection.vendor
    with connection.cursor() as cursor:
        if vendor == 'postgresql':
            cursor.execute(
                """
                SELECT 1
                FROM pg_catalog.pg_attribute a
                JOIN pg_catalog.pg_class c ON a.attrelid = c.oid
                JOIN pg_catalog.pg_namespace n ON c.relnamespace = n.oid
                WHERE n.nspname = %s
                  AND lower(c.relname) = lower(%s)
                  AND a.attname = %s
                  AND a.attnum > 0
                  AND NOT a.attisdropped
                LIMIT 1
                """,
                [schema, table, column],
            )
            if cursor.fetchone():
                return True
        cursor.execute(
            """
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = %s
              AND column_name = %s
              AND LOWER(table_name) = LOWER(%s)
            LIMIT 1
            """,
            [schema, column, table],
        )
        return cursor.fetchone() is not None


def _table_exists(schema: str, table: str) -> bool:
    with connection.cursor() as cursor:
        if connection.vendor == 'postgresql':
            cursor.execute(
                """
                SELECT 1 FROM pg_catalog.pg_class c
                JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = %s AND lower(c.relname) = lower(%s)
                  AND c.relkind IN ('r', 'p')
                LIMIT 1
                """,
                [schema, table],
            )
        else:
            cursor.execute(
                """
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = %s AND LOWER(table_name) = LOWER(%s)
                LIMIT 1
                """,
                [schema, table],
            )
        return cursor.fetchone() is not None


def _products_0010_effects_present(schema: str) -> bool:
    """Product / ProductCategory exist and tenant_id columns are gone (0010 DDL state)."""
    if not _table_exists(schema, 'products_product') or not _table_exists(schema, 'products_productcategory'):
        return False
    if _column_exists(schema, 'products_product', 'tenant_id'):
        return False
    if _column_exists(schema, 'products_productcategory', 'tenant_id'):
        return False
    return True


def _execute_sqlmigrate(app_label: str, migration_name: str) -> int:
    """Run DDL from sqlmigrate (semicolon-separated statements)."""
    buf = StringIO()
    call_command(
        'sqlmigrate',
        app_label,
        migration_name,
        stdout=buf,
        no_color=True,
        verbosity=0,
    )
    raw = buf.getvalue()
    statements: list[str] = []
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith('--'):
            continue
        statements.append(s)
    text = '\n'.join(statements)
    n = 0
    for chunk in text.split(';'):
        stmt = chunk.strip()
        if not stmt:
            continue
        head = stmt.split(None, 1)[0].lower()
        if head in ('begin', 'commit', 'rollback'):
            continue
        with connection.cursor() as cursor:
            cursor.execute(stmt)
        n += 1
    return n


def _ensure_products_0009_columns(
    schema: str, *, dry_run: bool, skip_ddl: bool
) -> bool:
    """
    True if Product already has 0009 trade columns, or dry_run would fix, or DDL applied.
    """
    if _column_exists(schema, 'products_product', 'hs_code'):
        return True
    if not _products_0010_effects_present(schema):
        return False
    if skip_ddl:
        raise CommandError(
            get_(
                'Schema %(schema)s: migration products.0009 is not recorded and products_product.hs_code '
                'is missing. Re-run without --skip-ddl to apply the SQL from products.0009, or run '
                '`sqlmigrate products 0009` manually.'
            )
            % {'schema': schema}
        )
    if dry_run:
        return True
    n = _execute_sqlmigrate('products', '0009_product_trade_fields')
    if not _column_exists(schema, 'products_product', 'hs_code'):
        raise CommandError(
            get_(
                'Ran %(n)s SQL statements from products.0009 but products_product.hs_code is still '
                'missing on schema %(schema)s; inspect sqlmigrate output manually.'
            )
            % {'n': n, 'schema': schema}
        )
    return True


def _can_record_parent(
    parent: tuple[str, str], child: tuple[str, str], applied: set[tuple[str, str]], schema: str
) -> bool:
    """Return True if DB looks consistent with parent having been applied before child."""
    _p, parent_name = parent
    _c, child_name = child

    if parent == MIG_0008 and child_name in (MIG_0009[1], MIG_0010[1]):
        if MIG_0009 in applied and _column_exists(schema, 'products_product', 'hs_code'):
            return True
        if MIG_0010 in applied and _products_0010_effects_present(schema):
            return True
        return False

    if parent == MIG_0007 and child_name == MIG_0008[1]:
        return _column_exists(schema, 'products_productcategory', 'partner_company_id')

    return False


def _product_parent_gaps(
    applied: set[tuple[str, str]], loader: MigrationLoader
) -> list[tuple[tuple[str, str], tuple[str, str]]]:
    gaps: list[tuple[tuple[str, str], tuple[str, str]]] = []
    for key in applied:
        if key[0] != 'products':
            continue
        node = loader.graph.node_map.get(key)
        if node is None:
            continue
        for parent in node.parents:
            pk = _norm_key(parent)
            if pk[0] == 'products' and pk not in applied:
                gaps.append((pk, key))
    return gaps


def repair_one_schema(*, dry_run: bool, skip_ddl: bool) -> list[tuple[str, str]]:
    recorder = MigrationRecorder(connection)
    if not recorder.has_table():
        raise CommandError(get_('django_migrations is missing.'))

    loader = MigrationLoader(connection, ignore_no_migrations=True)
    recorded: list[tuple[str, str]] = []
    simulated = set(recorder.applied_migrations())
    max_passes = len(loader.graph.nodes) + 2

    for _ in range(max_passes):
        gaps = _product_parent_gaps(simulated, loader)
        if not gaps:
            break

        schema = connection.schema_name
        progressed = False
        for parent, child in gaps:
            if parent == MIG_0009 and child == MIG_0010:
                if _ensure_products_0009_columns(
                    schema, dry_run=dry_run, skip_ddl=skip_ddl
                ):
                    recorded.append(parent)
                    if not dry_run:
                        recorder.record_applied(parent[0], parent[1])
                    simulated.add(parent)
                    progressed = True
                    break
                continue
            if _can_record_parent(parent, child, simulated, schema):
                recorded.append(parent)
                if not dry_run:
                    recorder.record_applied(parent[0], parent[1])
                simulated.add(parent)
                progressed = True
                break

        if not progressed:
            raise CommandError(
                get_(
                    'Cannot auto-repair products migration gaps on schema %(schema)s: %(gaps)s. '
                    'Align the database with migrations or fix django_migrations manually.'
                )
                % {'schema': schema, 'gaps': gaps}
            )

    return recorded


class Command(BaseCommand):
    help = get_(
        'Record missing parent products.* migrations when children are already recorded '
        'and the schema matches.'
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

        parser.add_argument(
            '--skip-ddl',
            action='store_true',
            help=get_(
                'Do not run sqlmigrate for products.0009 when columns are missing '
                '(only record if DB already matches).'
            ),
        )

    def handle(self, *args, **options):
        dry_run: bool = options['dry_run']
        skip_ddl: bool = options['skip_ddl']

        def run_schema():
            items = repair_one_schema(dry_run=dry_run, skip_ddl=skip_ddl)
            for app, name in items:
                label = (
                    get_('  would record %(app)s.%(name)s')
                    if dry_run
                    else get_('  recorded %(app)s.%(name)s')
                )
                msg = label % {'app': app, 'name': name}
                self.stdout.write(self.style.WARNING(msg) if dry_run else self.style.SUCCESS(msg))
            if not items:
                self.stdout.write(get_('  products migration chain: no gaps.'))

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
